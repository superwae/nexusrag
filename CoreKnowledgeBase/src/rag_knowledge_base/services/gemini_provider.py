"""Google Gemini implementation of the LLM provider interface"""
import logging
from typing import Dict, List
import google.generativeai as genai

from .llm_provider_interface import LLMProvider
from .exceptions import GeminiProviderError, ModelValidationError

# Configure logger
logger = logging.getLogger(__name__)


class GeminiProvider(LLMProvider):
    """Google Gemini implementation of the LLM provider interface"""
    
    def __init__(self, api_key: str, model: str = "gemini-1.5-flash"):
        """
        Initialize Gemini provider
        
        Args:
            api_key: Google AI API key
            model: Model name (e.g., 'gemini-1.5-flash', 'gemini-1.5-pro')
        """
        if not api_key:
            raise GeminiProviderError("Gemini API key is required")
        
        # Validate model name (basic validation for common models)
        valid_models = [
            "gemini-1.5-flash", "gemini-1.5-pro", "gemini-1.0-pro", 
            "gemini-pro", "gemini-pro-vision"
        ]
        if model not in valid_models:
            logger.warning(f"Model '{model}' not in known valid models list. Proceeding anyway.")
        
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel(model)
        self.model_name = model
        self.provider_name = "gemini"
    
    def generate_response(self, system_prompt: str, user_prompt: str, 
                         temperature: float = 0.3, max_tokens: int = 800) -> str:
        """Generate a response using Gemini's API"""
        try:
            # Combine system and user prompts for Gemini
            combined_prompt = f"System: {system_prompt}\n\nUser: {user_prompt}"
            
            generation_config = genai.types.GenerationConfig(
                temperature=temperature,
                max_output_tokens=max_tokens
            )
            
            response = self.model.generate_content(
                combined_prompt,
                generation_config=generation_config
            )
            return response.text
        except Exception as e:
            logger.error(f"Error generating Gemini response: {e}", exc_info=True)
            raise GeminiProviderError(f"Failed to generate Gemini response: {e}") from e

    def generate_chat_response(self, messages: List[Dict[str, str]], 
                              temperature: float = 0.3, max_tokens: int = 800) -> str:
        """Generate a response using Gemini's chat format"""
        try:
            # Convert messages to Gemini format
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
            
            response = self.model.generate_content(
                formatted_prompt.strip(),
                generation_config=generation_config
            )
            return response.text
        except Exception as e:
            logger.error(f"Error generating Gemini chat response: {e}", exc_info=True)
            raise GeminiProviderError(f"Failed to generate Gemini chat response: {e}") from e