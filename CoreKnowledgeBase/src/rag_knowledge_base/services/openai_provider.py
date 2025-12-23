"""
OpenAI implementation of the LLM provider interface
"""
import json
import logging
import re
from typing import Dict, List, Any
from openai import OpenAI

from .llm_provider_interface import LLMProvider
from .exceptions import OpenAIProviderError

# Configure logger
logger = logging.getLogger(__name__)


def sanitize_error_message(error_msg: str) -> str:
    """
    Remove sensitive information (API keys, tokens) from error messages

    Args:
        error_msg: Original error message

    Returns:
        Sanitized error message with API keys masked
    """
    # Pattern to match API keys (sk-proj-... or sk-...)
    api_key_pattern = r'sk-proj-[A-Za-z0-9_-]{100,}|sk-[A-Za-z0-9]{48}'
    sanitized = re.sub(api_key_pattern, 'sk-***REDACTED***', str(error_msg))

    # Also remove any Bearer tokens
    bearer_pattern = r'Bearer [A-Za-z0-9_-]+'
    sanitized = re.sub(bearer_pattern, 'Bearer ***REDACTED***', sanitized)

    return sanitized


class OpenAIProvider(LLMProvider):
    """OpenAI implementation of the LLM provider interface"""
    
    def __init__(self, api_key: str, model: str = "gpt-4o-mini"):
        """
        Initialize OpenAI provider
        
        Args:
            api_key: OpenAI API key
            model: Model name (e.g., 'gpt-4o-mini', 'gpt-4', 'gpt-3.5-turbo')
        """
        if not api_key:
            raise OpenAIProviderError("OpenAI API key is required")
        
        # Validate model name (basic validation for common models)
        valid_models = [
            "gpt-4o", "gpt-4o-mini", "gpt-4", "gpt-4-turbo", "gpt-4-turbo-preview",
            "gpt-3.5-turbo", "gpt-3.5-turbo-16k", "gpt-3.5-turbo-instruct"
        ]
        if model not in valid_models:
            logger.warning(f"Model '{model}' not in known valid models list. Proceeding anyway.")
        
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.provider_name = "openai"
    
    def generate_response(self, system_prompt: str, user_prompt: str,
                         temperature: float = 0.3, max_tokens: int = 800) -> str:
        """Generate a response using OpenAI's API"""
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=temperature,
                max_tokens=max_tokens
            )
            return response.choices[0].message.content
        except Exception as e:
            sanitized_error = sanitize_error_message(str(e))
            logger.error(f"Error generating OpenAI response: {sanitized_error}", exc_info=False)
            raise OpenAIProviderError(f"Failed to generate OpenAI response: {sanitized_error}") from e
    
    def generate_chat_response(self, messages: List[Dict[str, str]],
                              temperature: float = 0.3, max_tokens: int = 800) -> str:
        """Generate a response using OpenAI's chat format"""
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens
            )
            return response.choices[0].message.content
        except Exception as e:
            sanitized_error = sanitize_error_message(str(e))
            logger.error(f"Error generating OpenAI chat response: {sanitized_error}", exc_info=False)
            raise OpenAIProviderError(f"Failed to generate OpenAI chat response: {sanitized_error}") from e

    def generate_response_stream(self, system_prompt: str, user_prompt: str,
                                temperature: float = 0.3, max_tokens: int = 800):
        """Generate a streaming response using OpenAI's API (for real-time display)"""
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True
            )

            for chunk in response:
                if chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

        except Exception as e:
            sanitized_error = sanitize_error_message(str(e))
            logger.error(f"Error generating OpenAI streaming response: {sanitized_error}", exc_info=False)
            raise OpenAIProviderError(f"Failed to generate OpenAI streaming response: {sanitized_error}") from e

    def generate_chat_response_stream(self, messages: List[Dict[str, str]],
                                     temperature: float = 0.3, max_tokens: int = 800):
        """Generate a streaming chat response using OpenAI's API with conversation history"""
        try:
            # DEBUG: Log messages being sent to OpenAI
            print(f"\n[DEBUG - OpenAI] Sending {len(messages)} messages to OpenAI:")
            for i, msg in enumerate(messages):
                role = msg.get('role', 'unknown')
                content = msg.get('content', '')
                content_preview = content[:100].replace('\n', ' ') if content else ''
                print(f"  [{i}] {role}: {content_preview}...")
            
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True
            )

            for chunk in response:
                if chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

        except Exception as e:
            sanitized_error = sanitize_error_message(str(e))
            logger.error(f"Error generating OpenAI chat streaming response: {sanitized_error}", exc_info=False)
            raise OpenAIProviderError(f"Failed to generate OpenAI chat streaming response: {sanitized_error}") from e

    def generate_json_response(self, system_prompt: str, user_prompt: str,
                              temperature: float = 0.3, max_tokens: int = 800) -> Dict[str, Any]:
        """
        Generate a JSON response using OpenAI's structured output

        Args:
            system_prompt: System instruction
            user_prompt: User query
            temperature: Sampling temperature (0.0-2.0)
            max_tokens: Maximum tokens to generate

        Returns:
            Parsed JSON dictionary

        Raises:
            OpenAIProviderError: If API call fails or JSON parsing fails
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"}
            )

            content = response.choices[0].message.content

            # Parse JSON response
            try:
                return json.loads(content)
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON response: {e}")
                logger.error(f"Raw response: {content}")
                raise OpenAIProviderError(f"Invalid JSON response from model: {e}") from e

        except OpenAIProviderError:
            raise
        except Exception as e:
            sanitized_error = sanitize_error_message(str(e))
            logger.error(f"Error generating OpenAI JSON response: {sanitized_error}", exc_info=False)
            raise OpenAIProviderError(f"Failed to generate OpenAI JSON response: {sanitized_error}") from e

    def generate_chat_json_response(self, messages: List[Dict[str, str]],
                                   temperature: float = 0.3, max_tokens: int = 800) -> Dict[str, Any]:
        """
        Generate a JSON response using OpenAI's structured output with chat format

        Args:
            messages: List of message dictionaries with 'role' and 'content'
            temperature: Sampling temperature (0.0-2.0)
            max_tokens: Maximum tokens to generate

        Returns:
            Parsed JSON dictionary

        Raises:
            OpenAIProviderError: If API call fails or JSON parsing fails
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"}
            )

            content = response.choices[0].message.content

            # Parse JSON response
            try:
                return json.loads(content)
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON response: {e}")
                logger.error(f"Raw response: {content}")
                raise OpenAIProviderError(f"Invalid JSON response from model: {e}") from e

        except OpenAIProviderError:
            raise
        except Exception as e:
            sanitized_error = sanitize_error_message(str(e))
            logger.error(f"Error generating OpenAI chat JSON response: {sanitized_error}", exc_info=False)
            raise OpenAIProviderError(f"Failed to generate OpenAI chat JSON response: {sanitized_error}") from e