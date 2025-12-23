"""
Instruction Processor Service

Handles instruction-following queries where RAG provides guidelines/style rather than direct answers.
This service processes queries where the user wants to CREATE something following LynxAI style,
rather than asking for information ABOUT something.
"""

from typing import Dict, Any, Optional, List
import json


class InstructionProcessorService:
    """
    Processes instruction-following queries where RAG provides guidelines/style

    Use cases:
    - document_creation: Write/draft documents (emails, reports, bios)
    - process_execution: Execute workflows (prioritize inbox, plan day)
    - style_application: Rewrite content in LynxAI style
    - web_research_with_style: Research + present in LynxAI format
    """

    def __init__(self, gpt5_service):
        """
        Initialize instruction processor

        Args:
            gpt5_service: GPT-5 service for generation
        """
        self.gpt5_service = gpt5_service

    def process_instruction_query(self,
                                  query: str,
                                  rag_instructions: str,
                                  rag_sources: List[Dict],
                                  classification: Dict,
                                  web_results: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Process instruction-following query

        Args:
            query: User's request
            rag_instructions: Guidelines/style from RAG
            rag_sources: Source metadata
            classification: Classification result
            web_results: Optional web search results

        Returns:
            Dict with answer, sources, and metadata
        """

        instruction_type = classification.get('instruction_type', 'document_creation')

        print(f"\n🎯 Instruction Processing Mode")
        print(f"  Type: {instruction_type}")
        print(f"  RAG provides: Guidelines/Style")
        print(f"  Task: Execute user request following guidelines")

        # Build system prompt for instruction mode
        system_prompt = self._build_instruction_system_prompt(
            rag_instructions=rag_instructions,
            instruction_type=instruction_type,
            web_results=web_results
        )

        # Build user prompt
        user_prompt = self._build_instruction_user_prompt(
            query=query,
            classification=classification,
            web_results=web_results
        )

        # Generate using GPT-5
        try:
            from openai import OpenAI
            import os

            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

            response = client.chat.completions.create(
                model="gpt-4o-mini",  # Use gpt-4o-mini for instruction following
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=16000,
                temperature=0.7
            )

            answer = response.choices[0].message.content

            return {
                'answer': answer,
                'sources': rag_sources,
                'mode': 'instruction_following',
                'instruction_type': instruction_type,
                'web_search_used': web_results is not None
            }

        except Exception as e:
            print(f"  ⚠️  Instruction processing failed: {e}")
            return {
                'answer': f"I encountered an error processing your request: {e}",
                'sources': rag_sources,
                'mode': 'instruction_following',
                'instruction_type': instruction_type,
                'error': str(e)
            }

    def _build_instruction_system_prompt(self,
                                        rag_instructions: str,
                                        instruction_type: str,
                                        web_results: Optional[Dict] = None) -> str:
        """Build system prompt for instruction mode"""

        prompt = f"""You are LynxAI's Virtual EA Coach executing a task for an Executive Assistant.

INSTRUCTION MODE: The user wants you to CREATE/DO something, not explain it.

LynxAI GUIDELINES FROM KNOWLEDGE BASE:
{rag_instructions}

CRITICAL RULES:
✅ FOLLOW the guidelines/structure/format from the knowledge base EXACTLY
✅ CREATE the actual output (don't explain the guidelines)
✅ Use LynxAI tone: friendly, structured, with emojis and headers
✅ If user provided data, incorporate it into the output
✅ Apply LynxAI formatting: ## headers, bullet points, bold text, emojis

INSTRUCTION TYPE: {instruction_type}
"""

        if instruction_type == 'document_creation':
            prompt += """
TASK: Create the requested document following the structure and tone from the guidelines.
"""
        elif instruction_type == 'process_execution':
            prompt += """
TASK: Execute the process/workflow described in the guidelines.
"""
        elif instruction_type == 'style_application':
            prompt += """
TASK: Rewrite/format the content following LynxAI style guidelines.
"""
        elif instruction_type == 'web_research_with_style':
            prompt += """
TASK: Present the research findings in LynxAI format/style.
"""

        if web_results:
            prompt += f"""

EXTERNAL DATA FROM WEB SEARCH:
{json.dumps(web_results, indent=2)}

Use this external data in your output, but FORMAT it according to LynxAI guidelines above.
RAG guidelines = HOW to present
Web results = WHAT to present
"""

        return prompt

    def _build_instruction_user_prompt(self,
                                      query: str,
                                      classification: Dict,
                                      web_results: Optional[Dict] = None) -> str:
        """Build user prompt for instruction mode"""

        user_data = classification.get('user_provided_data')

        prompt = f"""USER REQUEST:
{query}
"""

        if user_data:
            prompt += f"""

USER PROVIDED DATA:
{json.dumps(user_data, indent=2)}
"""

        if web_results:
            prompt += """

Note: Web search results are available in the system prompt. Use them in your response.
"""

        prompt += """

Execute the request now following the LynxAI guidelines.
"""

        return prompt
