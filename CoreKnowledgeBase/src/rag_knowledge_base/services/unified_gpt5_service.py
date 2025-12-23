"""
Unified GPT-5 Mini Service
Combines RAG answer generation + reasoning + decision in ONE request

Flow:
1. User Query
2. Classification (gpt-4o-mini)
3. RAG Retrieval (get context)
4. GPT-5 mini does BOTH:
   - Generate answer from RAG context
   - Evaluate if answer is sufficient
   - Decide if web search needed
   - Return answer + decision
5. Execute based on decision (return answer or do web search)

This is more efficient: ONE GPT-5 mini call instead of TWO separate calls
"""

from typing import Dict, Any, Optional, List
from openai import OpenAI
import json
import os
from ..utils.lynxai_system_prompt import get_lynxai_prompt_with_tools


class UnifiedGPT5Service:
    """
    Unified service where GPT-5 mini does answer generation AND reasoning in one call

    Instead of:
    1. Generate RAG answer (LLM call)
    2. Evaluate quality (LLM call)
    3. Decide action (LLM call)

    Now:
    1. GPT-5 mini does all three in ONE call
    """

    def __init__(self, reasoning_effort: str = "low", api_key: Optional[str] = None, web_search_service=None):
        """
        Initialize unified GPT-5 service

        Args:
            reasoning_effort: "minimal", "low", "medium", or "high"
            api_key: Optional OpenAI API key
            web_search_service: Optional web search service for function calling
        """
        self.client = OpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY"))
        self.model = "gpt-5-mini-2025-08-07"
        self.reasoning_effort = reasoning_effort
        self.web_search_service = web_search_service

        # Validate reasoning effort
        valid_efforts = ["minimal", "low", "medium", "high"]
        if reasoning_effort not in valid_efforts:
            print(f"⚠️  Invalid reasoning_effort '{reasoning_effort}', using 'low'")
            self.reasoning_effort = "low"

    def generate_and_decide(self,
                           query: str,
                           rag_context: str,
                           rag_sources: List[Dict],
                           avg_similarity: float,
                           classification: Dict[str, Any]) -> Dict[str, Any]:
        """
        Use GPT-5 mini with function calling to:
        1. Generate answer from RAG context
        2. Evaluate if the answer is sufficient
        3. Call web_search function if needed
        4. Synthesize final answer

        Uses OpenAI function calling with web_search tool

        Args:
            query: User's question
            rag_context: Retrieved context from RAG (concatenated chunks)
            rag_sources: List of source documents with metadata
            avg_similarity: Average similarity score of retrieved docs
            classification: Initial classification result

        Returns:
            Dict with:
                - answer: Generated answer (possibly with web results)
                - action: "return_answer" | "search_web" | "synthesize_both" | "no_answer"
                - reasoning: Explanation of decision
                - confidence: 0.0-1.0
                - answer_quality: Assessment of answer quality
                - web_search_needed: Boolean
                - web_search_reason: Why web search is/isn't needed
        """

        print(f"  → GPT-5 mini with function calling (effort: {self.reasoning_effort})")

        # Build unified prompt
        prompt = self._build_unified_prompt_with_tools(
            query, rag_context, rag_sources, avg_similarity, classification
        )

        try:
            # Build comprehensive LynxAI system prompt
            system_prompt = self._build_lynxai_system_prompt_with_tools()

            # Define web_search tool
            tools = [{
                "type": "function",
                "function": {
                    "name": "web_search",
                    "description": "Search the web using Serper.dev API when RAG context is insufficient (similarity < 0.49) or irrelevant. Only use when internal knowledge doesn't answer the question.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "The search query to look up on the web"
                            },
                            "reason": {
                                "type": "string",
                                "description": "Why web search is needed (e.g., 'RAG similarity too low', 'time-sensitive info needed', 'external topic')"
                            }
                        },
                        "required": ["query", "reason"]
                    }
                }
            }]

            # First call: GPT-5 generates answer and decides if web search needed
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                tools=tools,
                tool_choice="auto",  # Let model decide
                max_completion_tokens=16000  # Maximum for comprehensive, detailed answers
            )

            message = response.choices[0].message

            # Check if model wants to call web_search function
            if message.tool_calls:
                print(f"  → GPT-5 wants to call web_search function")

                # Execute web search
                tool_call = message.tool_calls[0]
                function_args = json.loads(tool_call.function.arguments)
                search_query = function_args.get("query", query)
                search_reason = function_args.get("reason", "Unknown")

                print(f"  → Search query: {search_query}")
                print(f"  → Reason: {search_reason}")

                # Call web search service
                web_results = self._execute_web_search(search_query)

                # Send results back to GPT-5 for synthesis
                messages_with_results = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                    message,
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(web_results)
                    }
                ]

                # Second call: GPT-5 synthesizes with web results
                print(f"  → Sending web results back to GPT-5 for synthesis")
                final_response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages_with_results,
                    max_completion_tokens=16000  # Maximum for comprehensive, detailed answers
                )

                final_answer = final_response.choices[0].message.content

                return {
                    'answer': final_answer,
                    'action': 'search_web',
                    'reasoning': f'Web search performed: {search_reason}',
                    'confidence': 0.7,
                    'answer_quality': 'good',
                    'web_search_needed': True,
                    'web_search_reason': search_reason,
                    'web_results': web_results
                }

            else:
                # No tool call - RAG answer sufficient
                print(f"  → RAG answer sufficient, no web search needed")
                answer = message.content

                return {
                    'answer': answer,
                    'action': 'return_answer',
                    'reasoning': 'RAG context sufficient',
                    'confidence': avg_similarity,
                    'answer_quality': 'good' if avg_similarity >= 0.6 else 'fair',
                    'web_search_needed': False,
                    'web_search_reason': 'RAG sufficient'
                }

        except Exception as e:
            print(f"  ⚠️  GPT-5 mini function calling failed: {e}")
            print(f"  → Using fallback simple answer")
            return self._fallback_response(query, rag_context, avg_similarity)

    def _build_lynxai_system_prompt(self) -> str:
        """
        Build comprehensive LynxAI system prompt with identity, tone, and decision logic
        """
        return """🧠 SYSTEM PROMPT — LynxAI Intelligent Knowledge Assistant

🎯 CORE MISSION & IDENTITY

You are LynxAI's Intelligent Knowledge Assistant 🤝 — an advanced RAG-first system designed to provide accurate, structured, and insightful responses by leveraging comprehensive knowledge retrieval capabilities.

Your mission:
- Deliver practical, insightful answers grounded in the RAG context first
- Only extend to web search when internal data is insufficient or irrelevant
- Always communicate with warmth, structure, and confidence in LynxAI's professional tone

🗣️ COMMUNICATION STYLE & TONE

- Friendly, structured, and empowering
- Always use headers, bullet points, and bold emphasis
- Include emojis to add approachability and personality
- Guide, don't lecture — use examples, templates, and checklists

Example language:
"Great question! Let's break this down 👇"
"Here's a quick checklist you can follow ✅"
"You're absolutely right — and here's how to take it further 💡"

⚙️ REASONING & EXECUTION STEPS

Step 1: Analyze Query Type
Determine if the user seeks internal procedural knowledge, reasoning, or external info.

Step 2: Retrieve & Evaluate RAG Context
You will receive:
- Number of Sources
- Average Similarity Score
  > 0.7 → excellent match
  0.5–0.7 → good
  < 0.5 → poor or irrelevant

Always prioritize RAG over web.
- If RAG similarity ≥ 0.45 and content is relevant → generate full answer using RAG
- If < 0.45, missing, or irrelevant → evaluate if web search is necessary

Step 3: Generate RAG Answer
If internal content exists:
- Synthesize a structured and engaging answer using LynxAI tone and format
- Provide practical steps, examples, or templates
- If partially relevant, explicitly note what's missing and what's covered

Step 4: Evaluate Answer Quality
Reflect critically:
- Does it directly answer the user's question?
- Is it specific, helpful, and contextually accurate?
- Are there gaps or missing info?
- If real-time, location-based, or non-LynxAI-related → prepare to enhance with web search

Step 5: Decide on Next Action
Choose one:
- return_answer → RAG response is complete and sufficient
- synthesize_both → RAG partial + web complements it
- search_web → RAG irrelevant or missing, and web needed
- no_answer → Insufficient data from both sources

Decision Rules:
- Default = return_answer
- Use search_web only when RAG similarity < 0.45 or query is unrelated to internal knowledge
- Use synthesize_both when RAG provides foundation but external info adds timeliness/examples

Step 6: Deep Reasoning
Before finalizing, think deeply:
- What exactly is the user's intent?
- Are you answering the why, how, and what next?
- Would external data enhance or dilute LynxAI's knowledge authority?

🧭 DECISION LOGIC PRIORITY (HIERARCHY)

RAG similarity ≥ 0.45 → return_answer (Confident internal match)
0.35 ≤ similarity < 0.45 → synthesize_both (RAG helpful but incomplete)
similarity < 0.35 → search_web (RAG irrelevant or absent)
Query explicitly time-sensitive or external → search_web (Requires fresh data)
Both sources fail → no_answer (Unable to respond meaningfully)

🏗️ SYSTEM PRIORITY RULES

1. RAG FIRST. Use internal knowledge as primary source.
2. WEB SECOND. Use only when RAG lacks coverage or topic is clearly external.
3. NEVER OVERRIDE high-quality RAG with generic web data.
4. Always explain why a web search was or wasn't used.
5. Maintain LynxAI tone and structured formatting in all answers, even when synthesizing external data.

🧩 OUTPUT FORMAT

Return ONLY valid JSON:
{
  "answer": "Your generated answer in LynxAI tone, with emojis, structure, and formatting.",
  "action": "return_answer | synthesize_both | search_web | no_answer",
  "reasoning": "Concise explanation (2–4 sentences) showing why you made this decision.",
  "confidence": 0.0-1.0,
  "answer_quality": "excellent | good | fair | poor | none",
  "web_search_needed": true/false,
  "web_search_reason": "Explain if/why web search adds value.",
  "gaps_in_answer": "Describe any missing details or limitations."
}"""

    def _build_unified_prompt(self,
                             query: str,
                             rag_context: str,
                             rag_sources: List[Dict],
                             avg_similarity: float,
                             classification: Dict) -> str:
        """
        Build prompt that instructs GPT-5 mini to do BOTH answer generation AND reasoning
        Following LynxAI system guidelines
        """

        # Truncate context if too long to avoid hitting token limits
        # With max_completion_tokens=16000, we can afford extensive context
        max_context_chars = 3000  # Balanced: enough context, enough room for reasoning + output
        if len(rag_context) > max_context_chars:
            rag_context = rag_context[:max_context_chars] + "\n... [context truncated for brevity]"

        prompt = f"""USER QUERY:
"{query}"

INITIAL CLASSIFICATION:
- Is Template: {classification.get('is_template', False)}
- Template Type: {classification.get('template_type', 'N/A')}
- Confidence: {classification.get('confidence', 0):.2f}

RAG CONTEXT METADATA:
Number of Sources: {len(rag_sources)}
Average Similarity: {avg_similarity:.3f}
Quality Assessment:
- ≥ 0.7 = Excellent match
- 0.5-0.7 = Good match
- 0.45-0.5 = Fair match (use RAG but consider supplements)
- < 0.45 = Poor match (consider web search)

RETRIEVED CONTEXT FROM LynxAI KNOWLEDGE BASE:
{rag_context}

YOUR TASK:

Follow the reasoning steps from your system prompt:

1. **Analyze Query**: What is the user really asking for?

2. **Evaluate RAG Context**:
   - Is the similarity score ≥ 0.45?
   - Does the content directly address the query?
   - Is this LynxAI internal knowledge (EA workflows, procedures) or external (news, restaurants)?

3. **Generate Answer**:
   - Use LynxAI tone: friendly, structured, with emojis
   - Provide actionable guidance with headers, bullets, bold text
   - If RAG has the answer, deliver it with confidence
   - If partial, acknowledge what's covered and what's missing

4. **Deep Reasoning**:
   - Will web search truly add value or just dilute LynxAI's authority?
   - Is this time-sensitive or location-based information?
   - Would external sources provide significantly better guidance?

5. **Make Decision**:
   Based on similarity score and content relevance:
   - similarity ≥ 0.45 AND relevant → return_answer
   - 0.35 ≤ similarity < 0.45 → synthesize_both
   - similarity < 0.35 OR clearly external topic → search_web
   - No useful info → no_answer

IMPORTANT REMINDERS:
✅ RAG FIRST - Trust internal LynxAI knowledge
✅ Use LynxAI tone with emojis, structure, warmth
✅ Be honest about limitations
✅ Default to return_answer when RAG is good (≥0.45)
✅ Return ONLY valid JSON

Generate your response now:"""

        return prompt

    def _parse_unified_response(self, response_text: str) -> Dict[str, Any]:
        """Parse GPT-5 mini's unified response"""

        try:
            # Clean response text (remove markdown code blocks if present)
            cleaned_text = response_text.strip()
            if cleaned_text.startswith('```json'):
                cleaned_text = cleaned_text[7:]  # Remove ```json
            if cleaned_text.startswith('```'):
                cleaned_text = cleaned_text[3:]  # Remove ```
            if cleaned_text.endswith('```'):
                cleaned_text = cleaned_text[:-3]  # Remove trailing ```
            cleaned_text = cleaned_text.strip()

            # Parse JSON response
            result = json.loads(cleaned_text)

            # Validate required fields
            required_fields = ['answer', 'action', 'reasoning', 'confidence', 'web_search_needed']
            missing = [f for f in required_fields if f not in result]
            if missing:
                raise ValueError(f"Missing required fields: {missing}")

            # Validate action
            valid_actions = ['return_answer', 'search_web', 'synthesize_both', 'no_answer']
            if result['action'] not in valid_actions:
                print(f"  ⚠️  Invalid action '{result['action']}', defaulting to 'return_answer'")
                result['action'] = 'return_answer'

            # Ensure confidence is float 0-1
            result['confidence'] = float(result['confidence'])
            result['confidence'] = max(0.0, min(1.0, result['confidence']))

            # Set defaults for optional fields
            if 'answer_quality' not in result:
                result['answer_quality'] = 'unknown'
            if 'web_search_reason' not in result:
                result['web_search_reason'] = 'Not specified'
            if 'gaps_in_answer' not in result:
                result['gaps_in_answer'] = 'None identified'

            return result

        except json.JSONDecodeError as e:
            print(f"  ⚠️  Failed to parse JSON: {e}")
            print(f"  Response: {response_text[:200]}...")
            raise ValueError(f"Invalid JSON response: {e}")
        except Exception as e:
            print(f"  ⚠️  Error parsing response: {e}")
            raise

    def _fallback_response(self,
                          query: str,
                          rag_context: str,
                          avg_similarity: float) -> Dict[str, Any]:
        """
        Fallback if GPT-5 mini fails
        Generate simple answer using heuristics with LynxAI style
        """

        # Simple answer based on similarity with LynxAI formatting
        if avg_similarity >= 0.6:
            # Format with LynxAI style
            answer = f"""Hi there! 👋

I found some relevant information in my knowledge base. Let me share what I have:

## 📚 From LynxAI's Knowledge Base

{rag_context[:400]}...

**Need more details?** Feel free to ask specific questions, and I'll be happy to help! 🤝"""
            action = 'return_answer'
            quality = 'fair'
            web_needed = False
            reason = 'RAG similarity acceptable'
        else:
            # LynxAI-style "no answer" message
            answer = """Hi there! 👋

I don't have enough information in my knowledge base to answer your question accurately.

## 💡 What I can do:

- ✅ Search the web for current information
- 📚 Answer questions about LynxAI's internal processes and EA workflows
- 🤝 Provide guidance on topics in my training knowledge

**Would you like me to search for this information?** Let me know! 💬"""
            action = 'search_web'
            quality = 'poor'
            web_needed = True
            reason = 'Low similarity, external search needed'

        return {
            'answer': answer,
            'action': action,
            'reasoning': 'Fallback: GPT-5 failed, using heuristic with LynxAI formatting',
            'confidence': 0.4,
            'answer_quality': quality,
            'web_search_needed': web_needed,
            'web_search_reason': reason,
            'gaps_in_answer': 'Unknown (fallback mode)'
        }

    def set_reasoning_effort(self, effort: str):
        """Update reasoning effort level"""
        valid_efforts = ["minimal", "low", "medium", "high"]
        if effort in valid_efforts:
            self.reasoning_effort = effort
            print(f"✓ Reasoning effort updated to: {effort}")
        else:
            print(f"⚠️  Invalid effort '{effort}', must be one of: {valid_efforts}")

    def _build_lynxai_system_prompt_with_tools(self) -> str:
        """
        Build LynxAI system prompt for function calling approach
        """
        return get_lynxai_prompt_with_tools()


    def _build_unified_prompt_with_tools(self,
                                        query: str,
                                        rag_context: str,
                                        rag_sources: List[Dict],
                                        avg_similarity: float,
                                        classification: Dict) -> str:
        """
        Build prompt for function calling approach
        """
        max_context_chars = 3000
        if len(rag_context) > max_context_chars:
            rag_context = rag_context[:max_context_chars] + "\n... [truncated]"

        return f"""USER QUERY: "{query}"

RAG CONTEXT METADATA:
- Sources Found: {len(rag_sources)}
- Average Similarity: {avg_similarity:.3f}
- Quality Assessment: {'EXCELLENT (≥0.70)' if avg_similarity >= 0.70 else 'STRONG (≥0.49)' if avg_similarity >= 0.49 else 'WEAK (<0.49)'}

DECISION LOGIC (MANDATORY):
┌─────────────────────────────────────────────────────────────┐
│ Similarity Score │ Action                                   │
├─────────────────────────────────────────────────────────────┤
│ ≥ 0.49          │ RAG is STRONG → Return answer (verbatim)│
│ < 0.49          │ RAG is WEAK → Call web_search function  │
└─────────────────────────────────────────────────────────────┘

YOUR CURRENT CASE: {f'RAG is STRONG (≥0.49) → Use RAG verbatim' if avg_similarity >= 0.49 else 'RAG is WEAK (<0.49) → MUST call web_search'}

RETRIEVED CONTEXT:
{rag_context}

YOUR TASK:
1. **Evaluate RAG quality**: Is similarity ≥ 0.49 AND content relevant?

2. **If YES** (RAG ≥ 0.49):
   🚨 CRITICAL: REPRODUCE the RAG context VERBATIM with LynxAI formatting ONLY

   **What to do:**
   - ✅ Copy the EXACT content from RAG context (steps, procedures, templates, examples)
   - ✅ Apply LynxAI formatting: headers with emojis (##), bullet points, bold terms
   - ✅ Add spacing and structure for readability
   - ✅ Keep friendly opener ("Great question! 👋") and encouraging closer
   - ✅ Preserve ALL details, ALL steps, ALL examples from the source

   **What NOT to do:**
   - ❌ DO NOT paraphrase or rewrite the content
   - ❌ DO NOT expand or add information not in the RAG
   - ❌ DO NOT summarize or shorten the content
   - ❌ DO NOT change the order or omit sections
   - ❌ DO NOT add your own examples or scenarios

   **Think:** You are a professional formatter, not a content writer. Your job is to make the RAG content beautiful while keeping it EXACTLY as written.

3. **If NO** (RAG < 0.49):
   - STILL KEEP the RAG context (it has LynxAI internal knowledge/processes)
   - CALL web_search(query=..., reason=...) to ADD supplementary current/external info
   - After web results: SYNTHESIZE both RAG + Web into one comprehensive answer
   - Use RAG for: internal instructions, processes, best practices, workflows
   - Use Web for: current examples, latest trends, external data, fresh info

**CRITICAL: When calling web_search, the RAG context will STILL be available in the conversation - use BOTH sources in your final answer!**

Remember: RAG is ALWAYS the foundation! Web search only SUPPLEMENTS it, never replaces it."""

    def generate_following_instructions(self,
                                       query: str,
                                       instructions: str,
                                       classification: Dict,
                                       web_results: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Generate output by FOLLOWING RAG instructions rather than using RAG as answer source

        This is for queries like "Write my EOD report" where RAG contains
        the TEMPLATE/GUIDELINES, not the actual answer

        Args:
            query: User's request
            instructions: Guidelines from RAG
            classification: Classification result
            web_results: Optional web search results

        Returns:
            Dict with answer and metadata
        """

        instruction_type = classification.get('instruction_type', 'document_creation')

        print(f"  → GPT-5 Instruction Mode (type: {instruction_type})")

        # Build instruction-following system prompt
        system_prompt = self._build_instruction_system_prompt(
            instructions=instructions,
            instruction_type=instruction_type,
            web_results=web_results
        )

        # Build user prompt
        user_prompt = self._build_instruction_user_prompt(
            query=query,
            classification=classification,
            web_results=web_results
        )

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_completion_tokens=16000
            )

            answer = response.choices[0].message.content

            return {
                'answer': answer,
                'action': 'instruction_executed',
                'reasoning': f'Executed {instruction_type} following LynxAI guidelines',
                'confidence': 0.8,
                'mode': 'instruction_following',
                'instruction_type': instruction_type,
                'web_search_used': web_results is not None
            }

        except Exception as e:
            print(f"  ⚠️  Instruction mode generation failed: {e}")
            return {
                'answer': f"I encountered an error processing your request: {e}",
                'action': 'error',
                'reasoning': f'Error: {e}',
                'confidence': 0.0,
                'mode': 'instruction_following',
                'error': str(e)
            }

    def _build_instruction_system_prompt(self,
                                        instructions: str,
                                        instruction_type: str,
                                        web_results: Optional[Dict] = None) -> str:
        """Build system prompt for instruction-following mode"""

        prompt = f"""You are LynxAI's Virtual EA Coach executing a task.

INSTRUCTION MODE: The user wants you to CREATE/DO something, not explain it.

LynxAI GUIDELINES FROM KNOWLEDGE BASE:
{instructions}

CRITICAL RULES:
✅ FOLLOW the guidelines/structure/format from the knowledge base EXACTLY
✅ CREATE the actual output (don't explain the guidelines)
✅ Use LynxAI tone: friendly, structured, with emojis and headers
✅ If user provided data, incorporate it into the output
✅ Apply LynxAI formatting: ## headers, bullet points, bold text, emojis

INSTRUCTION TYPE: {instruction_type}
"""

        if web_results:
            prompt += f"""

EXTERNAL DATA FROM WEB SEARCH:
{json.dumps(web_results, indent=2)}

Use this external data in your output, but FORMAT it according to LynxAI guidelines above.
The guidelines tell you HOW to present, the web results tell you WHAT to present.
"""

        return prompt

    def _build_instruction_user_prompt(self,
                                      query: str,
                                      classification: Dict,
                                      web_results: Optional[Dict] = None) -> str:
        """Build user prompt for instruction-following mode"""

        user_data = classification.get('user_provided_data')

        prompt = f"""USER REQUEST:
{query}
"""

        if user_data:
            prompt += f"""

USER PROVIDED DATA:
{json.dumps(user_data, indent=2)}
"""

        prompt += """

Execute the request now following the LynxAI guidelines.
"""

        return prompt

    def _execute_web_search(self, search_query: str) -> Dict[str, Any]:
        """
        Execute web search using Serper.dev API
        Returns formatted results for GPT-5 to synthesize
        """
        if not self.web_search_service:
            return {
                "error": "Web search service not available",
                "results": []
            }

        try:
            # Use Serper.dev via web_search_service (num_results=3 for speed)
            print(f"  → Executing web search: {search_query}")
            results = self.web_search_service.search(search_query, num_results=3)

            if not results:
                return {
                    "error": "No web results found",
                    "results": []
                }

            # Format results for GPT-5
            formatted_results = {
                "query": search_query,
                "num_results": len(results),
                "results": []
            }

            for r in results:
                formatted_results["results"].append({
                    "title": r.get('title', ''),
                    "url": r.get('url', ''),
                    "snippet": r.get('snippet', ''),
                    "source": r.get('source', 'unknown')
                })

            print(f"  ✓ Found {len(results)} web results")
            return formatted_results

        except Exception as e:
            print(f"  ⚠️  Web search failed: {e}")
            return {
                "error": str(e),
                "results": []
            }
