"""
Abstract interface for LLM providers

This module defines the contract that all LLM providers must implement.
"""
from abc import ABC, abstractmethod
from typing import Dict, List


class LLMProvider(ABC):
    """Abstract base class defining the interface for all LLM providers"""
    
    @abstractmethod
    def generate_response(self, system_prompt: str, user_prompt: str, 
                         temperature: float = 0.3, max_tokens: int = 800) -> str:
        """
        Generate a response using the language model
        
        Args:
            system_prompt: System instructions for the model
            user_prompt: User's input/question
            temperature: Controls randomness (0.0 to 1.0)
            max_tokens: Maximum tokens in response
            
        Returns:
            Generated response as string
        """
        pass
    
    @abstractmethod
    def generate_chat_response(self, messages: List[Dict[str, str]], 
                              temperature: float = 0.3, max_tokens: int = 800) -> str:
        """
        Generate a response using chat format with message history
        
        Args:
            messages: List of message dicts with 'role' and 'content' keys
            temperature: Controls randomness (0.0 to 1.0)
            max_tokens: Maximum tokens in response
            
        Returns:
            Generated response as string
        """
        pass