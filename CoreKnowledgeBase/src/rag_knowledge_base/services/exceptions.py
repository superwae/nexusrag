"""
Custom exceptions for LLM service providers
"""


class LLMProviderError(Exception):
    """Base exception for LLM provider errors"""
    pass


class GeminiProviderError(LLMProviderError):
    """Gemini-specific errors"""
    pass


class OpenAIProviderError(LLMProviderError):
    """OpenAI-specific errors"""
    pass


class ConfigurationError(LLMProviderError):
    """Configuration-related errors"""
    pass


class ModelValidationError(LLMProviderError):
    """Model validation errors"""
    pass
