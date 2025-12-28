"""
Enhanced Template Classification Service

Detects template-related queries and classifies user intent into:
1. file_download: User wants the raw template file
2. fill_template: User wants template filled with their data
3. template_info: User asks about template structure/sections
4. template_question: User asks how to use/fill template
5. template_edit: User wants to refine/modify existing content using template

IMPROVEMENTS:
- Retrieves ALL template descriptions from PostgreSQL
- Includes templates in the classification prompt for accurate matching
- Uses GPT-4 (gpt-4o) for better classification
- Caches templates to avoid repeated DB queries
- Increased token limit to 2000 for comprehensive analysis
- Extracts user-provided data for template filling
- Classifies template intent for intelligent processing
"""

from typing import Dict, Any, Optional, List
import json
import os

# Import global template cache functions (initialized at startup)
# This avoids repeated database queries - cache is populated once at app startup
try:
    from scripts.questionClassifier import get_templates_from_cache
    CACHE_AVAILABLE = True
except ImportError:
    # Fallback if questionClassifier not available
    CACHE_AVAILABLE = False
    print("⚠️  Warning: Could not import template cache from questionClassifier")


class SimpleClassifierService:
    """
    Enhanced template classifier that detects template queries and classifies intent

    Classifies into 5 intent types:
    1. file_download: Return raw template file
    2. fill_template: Fill template with user-provided data
    3. template_info: Answer questions about template structure
    4. template_question: Provide guidance on template usage
    5. template_edit: Refine/modify existing content using template

    Also extracts user-provided data for filling templates and editing content.

    Does NOT decide:
    - Whether to use web search
    - Whether to use RAG
    - What action to take after classification

    GPT-5 mini makes routing decisions after seeing RAG content!
    """

    def __init__(self, llm_service, use_gpt4: bool = True):
        """
        Initialize simple classifier with Gemini primary and GPT fallback

        Args:
            llm_service: LLM service for classification (fallback)
            use_gpt4: If True, use GPT-4 as fallback when Gemini fails
        """
        self.llm_service = llm_service
        self.use_gpt4_fallback = use_gpt4

        # Try to initialize Gemini first (primary), GPT-4 as fallback
        self.gemini_llm = None
        self.gpt4_llm = None

        # Initialize Gemini (primary)
        try:
            from .langchain_gemini_provider import LangChainGeminiProvider
            from .llm_service import LLMService
            from config.config import GEMINI_API_KEY, GEMINI_MODEL

            if GEMINI_API_KEY:
                gemini_provider = LangChainGeminiProvider(api_key=GEMINI_API_KEY, model=GEMINI_MODEL or "gemini-2.0-flash")
                self.gemini_llm = LLMService(gemini_provider)
                print("✓ Simple Classifier: Using Gemini (primary) for query rewriting")
            else:
                print("⚠️  Simple Classifier: GEMINI_API_KEY not set, will use GPT-4 only")
        except Exception as e:
            print(f"⚠️  Simple Classifier: Gemini initialization failed: {e}")

        # Initialize GPT-4 fallback
        if use_gpt4:
            try:
                from .openai_provider import OpenAIProvider
                from .llm_service import LLMService
                from config.config import OPENAI_API_KEY

                if OPENAI_API_KEY:
                    gpt4_provider = OpenAIProvider(api_key=OPENAI_API_KEY, model="gpt-4o")
                    self.gpt4_llm = LLMService(gpt4_provider)
                    print("✓ Simple Classifier: GPT-4 (gpt-4o) ready as fallback")
            except Exception as e:
                print(f"⚠️  Simple Classifier: GPT-4 fallback initialization failed: {e}")

        # Set primary classifier (Gemini preferred, GPT-4 fallback)
        if self.gemini_llm:
            self.classifier_llm = self.gemini_llm
        elif self.gpt4_llm:
            self.classifier_llm = self.gpt4_llm
            print("ℹ️  Simple Classifier: Using GPT-4 as primary (Gemini not available)")
        else:
            self.classifier_llm = llm_service
            print("⚠️  Simple Classifier: Using default LLM (no Gemini or GPT-4 available)")

    def _get_templates_from_cache(self) -> List[Dict[str, str]]:
        """
        Retrieve templates from global in-memory cache (initialized at startup).
        This avoids repeated database queries.

        Returns:
            List of template dictionaries with name and description
        """

        if not CACHE_AVAILABLE:
            print("  ⚠️  Template cache not available, returning empty list")
            return []

        try:
            # Get templates from global cache (populated at app startup)
            templates_data = get_templates_from_cache()

            # Convert to simplified format (name + description only)
            template_list = []
            for template in templates_data:
                template_list.append({
                    'name': template.get('template_name', 'Unknown'),
                    'description': template.get('description', 'No description available')
                })

            if template_list:
                print(f"  → Using {len(template_list)} templates from startup cache")
            else:
                print("  ⚠️  Template cache is empty")

            return template_list

        except Exception as e:
            print(f"  ⚠️  Failed to retrieve templates from cache: {e}")
            # Return empty list if cache retrieval fails
            return []

    def classify_query(self, query: str, user_context: Dict[str, Any] = None, conversation_history: List[Dict] = None) -> Dict[str, Any]:
        """
        Classify if query is a template question, determine user intent, AND rewrite query if needed.

        Args:
            query: User's question
            user_context: Optional user context
            conversation_history: Optional conversation history for query rewriting

        Returns:
            Dict with:
                - is_template: Boolean
                - template_name: String (matched template name, if found)
                - template_type: String (type identifier, if found)
                - template_intent: String (file_download|fill_template|template_info|template_question|template_edit)
                - user_provided_data: Dict (extracted data for filling/editing, if any)
                - confidence: Float 0-1
                - reasoning: Brief explanation
                - needs_context: Boolean (NEW - does query need conversation context?)
                - rewritten_query: String (NEW - de-contextualized query)
                - context_confidence: Float 0-1 (NEW - confidence in rewrite)
        """

        # Get templates from global cache (initialized at startup)
        templates = self._get_templates_from_cache()

        # Build prompt with template descriptions AND conversation history
        classification_prompt = self._build_classification_prompt(query, user_context, templates, conversation_history)

        try:
            # Try Gemini first (primary), fallback to GPT-4 if it fails
            response = None
            used_fallback = False

            # Try Gemini (primary)
            if self.gemini_llm:
                try:
                    response = self.gemini_llm.generate_response(
                        system_prompt="Classify the below request",
                        user_prompt=self._get_system_prompt(templates) + "\n" + classification_prompt,
                        temperature=0.2,
                        max_tokens=16384
                    )
                except Exception as gemini_error:
                    print(f"⚠️  Gemini classification failed: {gemini_error}, trying GPT-4 fallback...")
                    used_fallback = True

            # Fallback to GPT-4 if Gemini failed or not available
            if response is None and self.gpt4_llm:
                response = self.gpt4_llm.generate_response(
                    system_prompt="Classify the below request",
                    user_prompt=self._get_system_prompt(templates) + "\n" + classification_prompt,
                    temperature=0.2,
                    max_tokens=16384
                )
                if used_fallback:
                    print("✓ GPT-4 fallback successful")

            # Last resort: use default LLM
            if response is None:
                response = self.classifier_llm.generate_response(
                    system_prompt="Classify the below request",
                    user_prompt=self._get_system_prompt(templates) + "\n" + classification_prompt,
                    temperature=0.2,
                    max_tokens=16384
                )

            classification = self._parse_classification_response(response)
            return classification

        except Exception as e:
            print(f"⚠️  Classification failed: {e}, defaulting to non-template")
            return {
                "is_template": False,
                "template_name": None,
                "template_type": None,
                "template_intent": None,
                "user_provided_data": None,
                "confidence": 0.5,
                "reasoning": f"Classification failed: {e}",
                "needs_context": False,
                "rewritten_query": query,
                "context_confidence": 1.0
            }

    def _get_system_prompt(self, templates: List[Dict[str, str]]) -> str:
        """
        Get system prompt with ALL template descriptions from database

        Args:
            templates: List of templates with names and descriptions
        """

        # Build template list for prompt
        template_list_text = "\n\n**AVAILABLE TEMPLATES IN OUR DATABASE:**\n\n"

        if templates:
            for idx, template in enumerate(templates, 1):
                template_list_text += f"{idx}. **{template['name']}**\n"
                template_list_text += f"   Description: {template['description']}\n\n"
        else:
            template_list_text += "(No templates loaded from database)\n\n"

        return f"""You are an intelligent multi-purpose query analyzer for LynxAI's RAG knowledge base system.

Your job is to perform FOUR tasks in ONE response:

**TASK 1: TEMPLATE DETECTION**
- Determine if query is about a template from our database
- If YES: Classify the user's INTENT
- Extract any data provided for filling templates

**TASK 2: QUERY INTENT CLASSIFICATION**
- Determine if user wants INFORMATION (asking about something) or ACTION (asking to create/do something)
- Classify into: information_seeking, instruction_following
- If instruction_following, determine type: document_creation, process_execution, style_application, web_research_with_style

**TASK 3: QUERY CONTEXTUALIZATION CHECK**
- Check if the query contains ambiguous references (it, this, that, one, them, etc.)
- Check if the query is incomplete without prior conversation context
- If YES: Rewrite the query to be standalone using conversation history
- If NO: Return the original query unchanged

{template_list_text}

**TEMPLATE INTENT CLASSIFICATION:**

Classify the user's intent into ONE of these categories:

1. **file_download**: User wants to receive/download the actual template file

2. **fill_template**: User wants the template completed with specific data they provide

3. **template_info**: User wants to know about the template's structure, sections, or content

4. **template_question**: User needs guidance or advice on how to use or complete the template

5. **template_edit**: User wants to refine, modify, or improve existing content using a template as reference

**QUERY INTENT TYPES:**

1. **information_seeking**: User wants to LEARN or KNOW about something
   - "What is an EOD report?"
   - "How do I manage my inbox?"
   - "Tell me about meeting bios"

2. **instruction_following**: User wants you to DO/CREATE something following LynxAI guidelines
   - Sub-types:
     a. **document_creation**: Create/write/draft documents (emails, reports, bios)
     b. **process_execution**: Execute a workflow/process (prioritize inbox, plan day)
     c. **style_application**: Rewrite/format content in LynxAI style
     d. **web_research_with_style**: Research external info AND present in LynxAI format

**OUTPUT FORMAT (JSON):**

{{
    "is_template": true/false,
    "template_name": "Exact template name from list above" or null,
    "template_type": "template|regular",
    "template_intent": "file_download|fill_template|template_info|template_question|template_edit" or null,
    "user_provided_data": {{...}} or null,
    "query_intent": "information_seeking|instruction_following",
    "instruction_type": "document_creation|process_execution|style_application|web_research_with_style" or null,
    "confidence": 0.0-1.0,
    "reasoning": "Brief explanation",
    "needs_context": true/false,
    "rewritten_query": "string (de-contextualized query or original)",
    "context_confidence": 0.0-1.0
}}

**RULES:**

- If not template-related: is_template=false, template_intent=null
- If confidence < 0.6: mark as regular question
- For fill_template: MUST extract user_provided_data
- template_name must match EXACTLY from list
- Be precise: only match if query clearly relates to a template
- ALWAYS include query_intent and instruction_type fields
- If query_intent=information_seeking: instruction_type=null
- If query_intent=instruction_following: instruction_type MUST be set
- ALWAYS include needs_context, rewritten_query, and context_confidence
- If no conversation history: needs_context=false, rewritten_query=original query
- Rewrite query ONLY if it contains ambiguous references or needs context"""

    def _build_classification_prompt(self, query: str, user_context: Dict[str, Any] = None,
                                     templates: List[Dict[str, str]] = None,
                                     conversation_history: List[Dict] = None) -> str:
        """
        Build the classification prompt with query, context, and conversation history

        Args:
            query: User's question
            user_context: Optional user context
            templates: List of templates (already included in system prompt)
            conversation_history: Optional conversation history for query rewriting
        """

        # Add conversation history if provided
        history_text = ""
        if conversation_history and len(conversation_history) > 0:
            history_text = "\n\n**CONVERSATION HISTORY (for query rewriting):**\n\n"
            # Include last 5 messages for context (avoid token bloat)
            for msg in conversation_history[-5:]:
                role = msg.get('role', 'unknown').capitalize()
                content = msg.get('content', '')
                # Truncate long messages to save tokens
                if len(content) > 200:
                    content = content[:200] + "..."
                history_text += f"{role}: {content}\n"

        prompt = f"""**USER QUERY:**

"{query}"
{history_text}"""

        if user_context:
            prompt += f"""
**USER CONTEXT:**

{json.dumps(user_context, indent=2)}
"""

        prompt += """

**YOUR TASK:**

Analyze the user query above and determine:

1. TEMPLATE DETECTION: Does this query match ANY template from the database?
2. If YES: Which template is the BEST match?
3. What is the user's INTENT? (file_download, fill_template, template_info, template_question, template_edit)
4. For fill_template or template_edit: Extract ALL user-provided data
5. QUERY REWRITING: Does the query need conversation context? If YES, rewrite it to be standalone.
6. How confident are you in template detection? (0.0 to 1.0)
7. How confident are you in the query rewriting? (0.0 to 1.0)

**THINK STEP-BY-STEP:**

1. What is the user asking for?
2. Does it semantically match any template description?
3. If multiple templates match, which is the BEST fit?
4. What is the user's underlying intent with this template?
5. If they're providing data to fill the template, extract it
6. What's my confidence level?

**RETURN YOUR CLASSIFICATION AS JSON:**

{
    "is_template": true or false,
    "template_name": "Exact template name" or null,
    "template_type": "template" or "regular",
    "template_intent": "file_download|fill_template|template_info|template_question|template_edit" or null,
    "user_provided_data": {...} or null,
    "confidence": 0.0-1.0,
    "reasoning": "Brief explanation"
}

**REMEMBER:**
- Be precise: only match if query clearly relates to a template
- If confidence < 0.6, mark as regular question
- Include the exact template name from the database list
- For fill_template: extract data as structured JSON
- Focus on semantic meaning, not just keywords
"""

        return prompt

    def _parse_classification_response(self, response: str) -> Dict[str, Any]:
        """
        Parse the LLM's classification response

        Returns:
            Dict with:
                - is_template: Boolean
                - template_name: String (matched template name)
                - template_type: String (template|regular)
                - template_intent: String (file_download|fill_template|template_info|template_question|template_edit)
                - user_provided_data: Dict (extracted data for filling/editing)
                - confidence: Float
                - reasoning: String
        """

        try:
            # Extract JSON from response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()
            else:
                json_str = response.strip()

            classification = json.loads(json_str)

            # Validate and normalize
            is_template = bool(classification.get("is_template", False))
            template_name = classification.get("template_name")
            confidence = float(classification.get("confidence", 0.7))
            template_intent = classification.get("template_intent")
            user_provided_data = classification.get("user_provided_data")

            # Ensure template_name is set if is_template=True
            if is_template and not template_name:
                print("⚠️  Warning: is_template=True but no template_name provided")
                is_template = False  # Downgrade to regular question
                template_intent = None
                user_provided_data = None

            # Validate template_intent if is_template=True
            valid_intents = ["file_download", "fill_template", "template_info", "template_question", "template_edit"]
            if is_template and template_intent not in valid_intents:
                print(f"⚠️  Warning: Invalid template_intent '{template_intent}', defaulting to 'file_download'")
                template_intent = "file_download"

            # For fill_template and template_edit, ensure user_provided_data exists
            if template_intent in ["fill_template", "template_edit"] and not user_provided_data:
                print(f"⚠️  Warning: {template_intent} intent but no user_provided_data, changing to template_question")
                template_intent = "template_question"

            # Extract query intent fields
            query_intent = classification.get("query_intent", "information_seeking")
            instruction_type = classification.get("instruction_type")

            # Validate query_intent
            valid_intents = ["information_seeking", "instruction_following"]
            if query_intent not in valid_intents:
                print(f"⚠️  Invalid query_intent '{query_intent}', defaulting to 'information_seeking'")
                query_intent = "information_seeking"

            # Validate instruction_type if instruction_following
            valid_instruction_types = ["document_creation", "process_execution", "style_application", "web_research_with_style"]
            if query_intent == "instruction_following":
                if not instruction_type or instruction_type not in valid_instruction_types:
                    print(f"⚠️  Invalid or missing instruction_type '{instruction_type}', defaulting to 'document_creation'")
                    instruction_type = "document_creation"
            else:
                instruction_type = None  # Clear if not instruction_following

            return {
                "is_template": is_template,
                "template_name": template_name,
                "template_type": classification.get("template_type", "regular" if not is_template else "template"),
                "template_intent": template_intent,
                "user_provided_data": user_provided_data,
                "query_intent": query_intent,  # NEW
                "instruction_type": instruction_type,  # NEW
                "confidence": confidence,
                "reasoning": classification.get("reasoning", "No reasoning provided"),
                "needs_context": classification.get("needs_context", False),
                "rewritten_query": classification.get("rewritten_query", ""),
                "context_confidence": classification.get("context_confidence", 1.0)
            }

        except (json.JSONDecodeError, ValueError, KeyError) as e:
            print(f"⚠️  Failed to parse classification: {e}")
            print(f"Response was: {response[:200]}...")  # Show first 200 chars
            # Default: regular question (not template)
            # Extract query from wherever we can
            query_text = ""  # Will be filled by caller if needed
            return {
                "is_template": False,
                "template_name": None,
                "template_type": "regular",
                "template_intent": None,
                "user_provided_data": None,
                "query_intent": "information_seeking",  # NEW - default
                "instruction_type": None,  # NEW - default
                "confidence": 0.5,
                "reasoning": "Failed to parse classification response",
                "needs_context": False,
                "rewritten_query": query_text,
                "context_confidence": 1.0
            }
