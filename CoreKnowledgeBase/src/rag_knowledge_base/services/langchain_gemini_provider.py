"""LangChain-based Google Gemini provider for LLM operations with OpenAI fallback"""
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

# Check if OpenAI is available for fallback
try:
    from openai import OpenAI
    from config.config import OPENAI_API_KEY
    OPENAI_FALLBACK_AVAILABLE = bool(OPENAI_API_KEY)
    if not OPENAI_FALLBACK_AVAILABLE:
        logger.warning("OpenAI fallback not available - OPENAI_API_KEY not set")
except ImportError:
    OPENAI_FALLBACK_AVAILABLE = False
    OPENAI_API_KEY = None
    logger.warning("OpenAI package not installed - fallback not available")


class LangChainGeminiProvider(LLMProvider):
    """LangChain-based Google Gemini implementation of the LLM provider interface with OpenAI fallback"""

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash"):
        """
        Initialize LangChain Gemini provider with OpenAI fallback

        Args:
            api_key: Google AI API key
            model: Model name (e.g., 'gemini-2.0-flash', 'gemini-1.5-pro')
        """
        if not api_key or api_key == "YOUR_GEMINI_API_KEY_HERE":
            raise GeminiProviderError(
                "Gemini API key is required. Get one from: https://aistudio.google.com/apikey"
            )

        self.api_key = api_key
        self.model_name = model
        self.provider_name = "langchain_gemini"

        # Initialize OpenAI client for fallback
        self.openai_client = None
        if OPENAI_FALLBACK_AVAILABLE:
            self.openai_client = OpenAI(api_key=OPENAI_API_KEY)
            logger.info("OpenAI fallback initialized for Gemini provider")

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
        """Generate a streaming response using LangChain with Gemini, with OpenAI fallback"""
        gemini_error = None

        # Try Gemini first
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
                return  # Success - exit
            else:
                # Fallback to non-streaming
                response = self.generate_response(system_prompt, user_prompt, temperature, max_tokens)
                yield response
                return

        except Exception as e:
            gemini_error = e
            error_str = str(e)
            # Check for quota exceeded, rate limit, expired key, or model not found errors
            if "429" in error_str or "quota" in error_str.lower() or "rate" in error_str.lower() or "expired" in error_str.lower() or "INVALID" in error_str:
                logger.warning(f"Gemini failed (quota/expired/rate limit), falling back to OpenAI: {error_str[:200]}")
                print(f"\n⚠️  Gemini failed, falling back to OpenAI...")
            else:
                logger.warning(f"Gemini failed, falling back to OpenAI: {error_str[:200]}")
                print(f"\n⚠️  Gemini error, falling back to OpenAI...")

        # Try OpenAI fallback
        if self.openai_client:
            try:
                print(f"✅ Using OpenAI GPT-4o as fallback for streaming")
                # Convert to chat messages format for OpenAI
                messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ]
                for chunk in self._openai_chat_stream_fallback(messages, temperature, max_tokens):
                    yield chunk
                return
            except Exception as openai_error:
                logger.error(f"OpenAI fallback also failed: {openai_error}", exc_info=True)
                raise GeminiProviderError(
                    f"Both Gemini and OpenAI failed. Gemini: {gemini_error}, OpenAI: {openai_error}"
                ) from openai_error
        else:
            # No OpenAI fallback available
            logger.error(f"Gemini failed and OpenAI fallback not available: {gemini_error}", exc_info=True)
            raise GeminiProviderError(f"Failed to stream response: {gemini_error}") from gemini_error

    def generate_response_stream(self, system_prompt: str, user_prompt: str,
                                 temperature: float = 0.3, max_tokens: int = 800) -> Generator[str, None, None]:
        """Alias for generate_stream to match interface expected by OptimizedReasoningAgentService"""
        return self.generate_stream(system_prompt, user_prompt, temperature, max_tokens)

    def _openai_chat_stream_fallback(self, messages: List[Dict[str, str]],
                                       temperature: float = 0.3, max_tokens: int = 800) -> Generator[str, None, None]:
        """Fallback to OpenAI for streaming chat response when Gemini fails"""
        if not self.openai_client:
            raise GeminiProviderError("OpenAI fallback not available - no API key configured")

        print(f"\n[DEBUG - OpenAI Fallback] Sending {len(messages)} messages to OpenAI GPT-4o:")
        for i, msg in enumerate(messages):
            role = msg.get('role', 'unknown')
            content = msg.get('content', '')
            content_preview = content[:100].replace('\n', ' ') if content else ''
            print(f"  [{i}] {role}: {content_preview}...")

        response = self.openai_client.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True
        )

        for chunk in response:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def generate_chat_response_stream(self, messages: List[Dict[str, str]],
                                     temperature: float = 0.3, max_tokens: int = 800) -> Generator[str, None, None]:
        """Generate a streaming chat response using LangChain with Gemini and conversation history.
        Falls back to OpenAI if Gemini fails (quota exceeded, rate limit, or model not found)."""
        gemini_error = None

        # Try Gemini first
        try:
            if self.llm is not None:
                # Use LangChain streaming with chat format
                from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

                # DEBUG: Log messages being sent to Gemini
                print(f"\n[DEBUG - Gemini] Sending {len(messages)} messages to Gemini:")
                for i, msg in enumerate(messages):
                    role = msg.get('role', 'unknown')
                    content = msg.get('content', '')
                    content_preview = content[:100].replace('\n', ' ') if content else ''
                    print(f"  [{i}] {role}: {content_preview}...")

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

                for chunk in self.llm.stream(langchain_messages):
                    if chunk.content:
                        yield chunk.content
                return  # Success - exit the method
            else:
                # No LangChain LLM, try fallback
                response = self.generate_chat_response(messages, temperature, max_tokens)
                yield response
                return

        except Exception as e:
            gemini_error = e
            error_str = str(e)
            # Check for quota exceeded, rate limit, or model not found errors
            if "429" in error_str or "quota" in error_str.lower() or "rate" in error_str.lower():
                logger.warning(f"Gemini quota/rate limit exceeded, falling back to OpenAI: {error_str[:200]}")
                print(f"\n⚠️  Gemini quota exceeded, falling back to OpenAI...")
            elif "404" in error_str or "not found" in error_str.lower():
                logger.warning(f"Gemini model not found, falling back to OpenAI: {error_str[:200]}")
                print(f"\n⚠️  Gemini model not found, falling back to OpenAI...")
            else:
                logger.warning(f"Gemini failed, falling back to OpenAI: {error_str[:200]}")
                print(f"\n⚠️  Gemini failed, falling back to OpenAI...")

        # Try OpenAI fallback
        if self.openai_client:
            try:
                print(f"✅ Using OpenAI GPT-4o as fallback")
                for chunk in self._openai_chat_stream_fallback(messages, temperature, max_tokens):
                    yield chunk
                return
            except Exception as openai_error:
                logger.error(f"OpenAI fallback also failed: {openai_error}", exc_info=True)
                raise GeminiProviderError(
                    f"Both Gemini and OpenAI failed. Gemini: {gemini_error}, OpenAI: {openai_error}"
                ) from openai_error
        else:
            # No OpenAI fallback available
            logger.error(f"Gemini failed and OpenAI fallback not available: {gemini_error}", exc_info=True)
            raise GeminiProviderError(f"Failed to stream chat response: {gemini_error}") from gemini_error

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
