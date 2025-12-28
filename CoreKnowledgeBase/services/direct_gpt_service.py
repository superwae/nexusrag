"""
Direct GPT Service - Bypasses RAG and sends queries directly to GPT-4
"""
import os
from openai import OpenAI
from typing import Iterator
from dotenv import load_dotenv

# Import LynxAI system prompt
import sys
from pathlib import Path
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.utils.lynxai_system_prompt import get_lynxai_prompt_simple

class DirectGPTService:
    def __init__(self):
        # Load environment variables
        load_dotenv()

        # Use regular OpenAI (not Azure)
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY not found in environment variables")

        self.client = OpenAI(api_key=api_key)
        # Use GPT-5 nano
        self.model = os.getenv("LLM_MODEL", "gpt-5-nano")

        # System prompt from centralized LynxAI prompt
        self.system_prompt = get_lynxai_prompt_simple()

    def generate_response_stream(self, user_question: str) -> Iterator[str]:
        """
        Generate streaming response from GPT-4 with user question

        Args:
            user_question: The user's question/prompt

        Yields:
            str: Chunks of the response text
        """
        try:
            messages = [
                {"role": "system", "content": '''When presenting information, ensure the response is visually structured, clear, and professionally styled.
                                                 📋 Formatting Guidelines: Use tables for data comparison, attribute listings, or structured information.
                                                 Use bullet points and numbered lists for steps, summaries, or grouped ideas. Apply CSS styling or inline HTML where appropriate to enhance readability and hierarchy (e.g., headings, highlights, color-coded sections).
                                                 Maintain consistency in typography, spacing, and layout. Ensure that formatting improves clarity, not just aesthetics. at the end of the answer, type THANK YOU '''},
                {"role": "user", "content": user_question + "\n" + self.system_prompt}
            ]

            # GPT-5 nano parameters (no temperature parameter)
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                stream=True
            )

            for chunk in response:
                if chunk.choices and len(chunk.choices) > 0:
                    delta = chunk.choices[0].delta
                    if hasattr(delta, 'content') and delta.content:
                        yield delta.content

        except Exception as e:
            error_message = f"Error generating response: {str(e)}"
            print(error_message)
            yield error_message
