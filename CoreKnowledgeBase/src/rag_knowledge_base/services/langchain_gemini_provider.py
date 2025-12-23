"""LangChain-based Google Gemini provider for LLM operations"""
import logging
from typing import Dict, List, Any, Generator
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from .llm_provider_interface import LLMProvider
from .exceptions import GeminiProviderError

# Configure logger
logger = logging.getLogger(__name__)


class LangChainGeminiProvider(LLMProvider):
    """LangChain-based Google Gemini implementation of the LLM provider interface"""

    def __init__(self, api_key: str, model: str = "gemini-1.5-flash"):
        """
        Initialize LangChain Gemini provider

        Args:
            api_key: Google AI API key
            model: Model name (e.g., 'gemini-1.5-flash', 'gemini-1.5-pro', 'gemini-2.0-flash')
        """
        if not api_key or api_key == "YOUR_GEMINI_API_KEY_HERE":
            raise GeminiProviderError(
                "Gemini API key is required. Get one from: https://aistudio.google.com/apikey"
            )

        self.api_key = api_key
        self.model_name = model
        self.provider_name = "langchain_gemini"

        # Import LangChain dependencies
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            self.llm = ChatGoogleGenerativeAI(
                model=model,
                google_api_key=api_key,
                temperature=0.3,
                convert_system_message_to_human=True
            )
            logger.info(f"LangChain Gemini provider initialized with model: {model}")
        except ImportError:
            logger.warning("langchain-google-genai not installed, falling back to standard Gemini")
            # Fallback to standard google-generativeai
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            self.llm = None
            self.genai_model = genai.GenerativeModel(model)

    def generate_response(self, system_prompt: str, user_prompt: str,
                         temperature: float = 0.3, max_tokens: int = 800) -> str:
        """Generate a response using LangChain with Gemini"""
        try:
            if self.llm is not None:
                # Use LangChain
                from langchain_core.messages import SystemMessage, HumanMessage

                messages = [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_prompt)
                ]

                # Update temperature if different
                self.llm.temperature = temperature

                response = self.llm.invoke(messages)
                return response.content
            else:
                # Fallback to direct google-generativeai
                import google.generativeai as genai
                combined_prompt = f"System: {system_prompt}\n\nUser: {user_prompt}"
                generation_config = genai.types.GenerationConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens
                )
                response = self.genai_model.generate_content(
                    combined_prompt,
                    generation_config=generation_config
                )
                return response.text

        except Exception as e:
            logger.error(f"Error generating LangChain Gemini response: {e}", exc_info=True)
            raise GeminiProviderError(f"Failed to generate response: {e}") from e

    def generate_chat_response(self, messages: List[Dict[str, str]],
                              temperature: float = 0.3, max_tokens: int = 800) -> str:
        """Generate a response using LangChain chat format with Gemini"""
        try:
            if self.llm is not None:
                # Use LangChain
                from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

                langchain_messages = []
                for msg in messages:
                    role = msg.get("role", "user")
                    content = msg.get("content", "")

                    if role == "system":
                        langchain_messages.append(SystemMessage(content=content))
                    elif role == "user":
                        langchain_messages.append(HumanMessage(content=content))
                    elif role == "assistant":
                        langchain_messages.append(AIMessage(content=content))

                self.llm.temperature = temperature
                response = self.llm.invoke(langchain_messages)
                return response.content
            else:
                # Fallback to direct google-generativeai
                import google.generativeai as genai
                formatted_prompt = ""
                for message in messages:
                    role = message.get("role", "")
                    content = message.get("content", "")
                    if role == "system":
                        formatted_prompt += f"System: {content}\n\n"
                    elif role == "user":
                        formatted_prompt += f"User: {content}\n\n"
                    elif role == "assistant":
                        formatted_prompt += f"Assistant: {content}\n\n"

                generation_config = genai.types.GenerationConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens
                )
                response = self.genai_model.generate_content(
                    formatted_prompt.strip(),
                    generation_config=generation_config
                )
                return response.text

        except Exception as e:
            logger.error(f"Error generating LangChain Gemini chat response: {e}", exc_info=True)
            raise GeminiProviderError(f"Failed to generate chat response: {e}") from e

    def generate_stream(self, system_prompt: str, user_prompt: str,
                       temperature: float = 0.3, max_tokens: int = 800) -> Generator[str, None, None]:
        """Generate a streaming response using LangChain with Gemini"""
        try:
            if self.llm is not None:
                # Use LangChain streaming
                from langchain_core.messages import SystemMessage, HumanMessage

                messages = [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_prompt)
                ]

                self.llm.temperature = temperature

                for chunk in self.llm.stream(messages):
                    if chunk.content:
                        yield chunk.content
            else:
                # Fallback to non-streaming
                response = self.generate_response(system_prompt, user_prompt, temperature, max_tokens)
                yield response

        except Exception as e:
            logger.error(f"Error in LangChain Gemini streaming: {e}", exc_info=True)
            raise GeminiProviderError(f"Failed to stream response: {e}") from e

    def generate_json_response(self, system_prompt: str, user_prompt: str,
                              temperature: float = 0.3, max_tokens: int = 800) -> Dict[str, Any]:
        """Generate a JSON response using LangChain with Gemini"""
        import json

        # Add JSON instruction to system prompt
        json_system = f"{system_prompt}\n\nIMPORTANT: Respond ONLY with valid JSON, no markdown or other formatting."

        response = self.generate_response(json_system, user_prompt, temperature, max_tokens)

        # Clean up response if it has markdown formatting
        if response.startswith("```"):
            lines = response.split("\n")
            response = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])

        try:
            return json.loads(response)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {response[:200]}")
            raise GeminiProviderError(f"Invalid JSON response: {e}") from e
