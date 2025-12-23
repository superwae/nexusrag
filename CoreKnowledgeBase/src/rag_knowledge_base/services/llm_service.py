"""Main LLM service with dependency injection support for multiple providers"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import logging
from typing import Dict, List, Any

from .llm_provider_interface import LLMProvider
from .openai_provider import OpenAIProvider
from .gemini_provider import GeminiProvider
from .langchain_gemini_provider import LangChainGeminiProvider
from .exceptions import ConfigurationError, ModelValidationError
from config.config import (OPENAI_API_KEY, LLM_MODEL, GEMINI_API_KEY,
                    GEMINI_MODEL, DEFAULT_LLM_PROVIDER)

# Configure logger
logger = logging.getLogger(__name__)


class LLMService:
    """Service that handles text generation using any injected LLM provider"""

    def __init__(self, provider: LLMProvider):
        """Initialize with a specific LLM provider (OpenAI, Gemini, etc.)"""
        self.provider = provider

    def generate_response(self, system_prompt: str, user_prompt: str, 
                         temperature: float = 0.3, max_tokens: int = 800) -> str:
        """Generate a response using the injected provider"""
        return self.provider.generate_response(
            system_prompt, user_prompt, temperature, max_tokens
        )

    def generate_chat_response(self, messages: List[Dict[str, str]], 
                              temperature: float = 0.3, max_tokens: int = 800) -> str:
        """Generate a response using chat format with the injected provider"""
        # Validate messages format
        self._validate_messages(messages)
        return self.provider.generate_chat_response(
            messages, temperature, max_tokens
        )
    
    def generate_json_response(self, system_prompt: str, user_prompt: str,
                              temperature: float = 0.3, max_tokens: int = 800) -> Dict[str, Any]:
        """
        Generate a JSON response using the injected provider

        Args:
            system_prompt: System instruction
            user_prompt: User query
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate

        Returns:
            Parsed JSON dictionary
        """
        if hasattr(self.provider, 'generate_json_response'):
            return self.provider.generate_json_response(
                system_prompt, user_prompt, temperature, max_tokens
            )
        else:
            # Fallback for providers without JSON support
            response = self.provider.generate_response(
                system_prompt, user_prompt, temperature, max_tokens
            )
            import json
            return json.loads(response)

    def generate_chat_json_response(self, messages: List[Dict[str, str]],
                                   temperature: float = 0.3, max_tokens: int = 800) -> Dict[str, Any]:
        """
        Generate a JSON response using chat format with the injected provider

        Args:
            messages: List of message dictionaries
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate

        Returns:
            Parsed JSON dictionary
        """
        self._validate_messages(messages)

        if hasattr(self.provider, 'generate_chat_json_response'):
            return self.provider.generate_chat_json_response(
                messages, temperature, max_tokens
            )
        else:
            # Fallback for providers without JSON support
            response = self.provider.generate_chat_response(
                messages, temperature, max_tokens
            )
            import json
            return json.loads(response)

    def _validate_messages(self, messages: List[Dict[str, str]]) -> None:
        """Validate that messages have required keys"""
        if not isinstance(messages, list):
            raise ModelValidationError("Messages must be a list")

        for i, message in enumerate(messages):
            if not isinstance(message, dict):
                raise ModelValidationError(f"Message {i} must be a dictionary")

            if 'role' not in message:
                raise ModelValidationError(f"Message {i} missing required 'role' key")

            if 'content' not in message:
                raise ModelValidationError(f"Message {i} missing required 'content' key")

            if message['role'] not in ['system', 'user', 'assistant']:
                raise ModelValidationError(f"Message {i} has invalid role: {message['role']}")


# Factory functions for easy instantiation
def create_openai_service(api_key: str = None, model: str = None) -> LLMService:
    """Create an LLMService with OpenAI provider"""
    api_key = api_key or OPENAI_API_KEY
    model = model or LLM_MODEL
    provider = OpenAIProvider(api_key, model)
    return LLMService(provider)


def create_gemini_service(api_key: str = None, model: str = None) -> LLMService:
    """Create an LLMService with Gemini provider"""
    api_key = api_key or GEMINI_API_KEY
    model = model or GEMINI_MODEL
    provider = GeminiProvider(api_key, model)
    return LLMService(provider)


def create_langchain_gemini_service(api_key: str = None, model: str = None) -> LLMService:
    """Create an LLMService with LangChain-based Gemini provider"""
    api_key = api_key or GEMINI_API_KEY
    model = model or GEMINI_MODEL
    provider = LangChainGeminiProvider(api_key, model)
    return LLMService(provider)


def create_default_service() -> LLMService:
    """Create an LLMService with the default provider from configuration"""
    provider = DEFAULT_LLM_PROVIDER.lower()
    
    if provider == "gemini":
        if not GEMINI_API_KEY or GEMINI_API_KEY == "YOUR_GEMINI_API_KEY_HERE":
            logger.warning("Gemini selected but GEMINI_API_KEY not configured. Falling back to OpenAI.")
            if not OPENAI_API_KEY:
                raise ConfigurationError("Neither GEMINI_API_KEY nor OPENAI_API_KEY is configured. Get a Gemini key from: https://aistudio.google.com/apikey")
            return create_openai_service()
        # Use LangChain-based Gemini by default
        return create_langchain_gemini_service()
    elif provider == "openai":
        if not OPENAI_API_KEY:
            raise ConfigurationError("OPENAI_API_KEY not configured")
        return create_openai_service()
    else:
        raise ConfigurationError(f"Unknown provider: {DEFAULT_LLM_PROVIDER}. Supported providers: 'openai', 'gemini'")