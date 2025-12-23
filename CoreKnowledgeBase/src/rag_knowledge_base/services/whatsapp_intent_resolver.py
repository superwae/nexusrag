"""
WhatsApp Intent Resolver Service

Uses ChatGPT/LLM to classify user messages as either:
- COMMAND: User is trying to trigger a flow command (even with typos)
- QUESTION: User is asking a free-form question that should be answered via RAG

This service reuses the existing LLM integration to provide natural language
understanding for WhatsApp bot flows.
"""
import sys
from pathlib import Path
import json
import logging

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from typing import Dict, List, Any, Optional
from src.rag_knowledge_base.services.llm_service import LLMService

logger = logging.getLogger(__name__)

# System prompt for intent classification
INTENT_CLASSIFICATION_SYSTEM_PROMPT = """You are an intent classifier for a restaurant WhatsApp chatbot.

You will receive:
- a user message
- a list of possible commands with their keys and descriptions

Your job:
1. Decide whether the user is trying to trigger one of those commands, even if the text has typos or uses natural language, OR
2. The user is asking a free-form question that should be answered from the knowledge base.

Rules:
- If the user message is very close to one of the commands (e.g. "chek out" vs "checkout", "i want to check out now", "show me my cart", "view my items", etc.), classify as COMMAND and choose the most appropriate command_key.
- If the user is clearly asking about menu items, ingredients, opening hours, delivery areas, or any information-type question, classify as QUESTION.
- Never invent commands that are not in the provided list.
- If you are not sure, prefer QUESTION.

Output STRICTLY in this JSON format without any extra text:
{
  "type": "COMMAND" | "QUESTION",
  "matched_command_key": "string or null",
  "confidence": 0.0-1.0,
  "normalized_text": "user message cleaned up and normalized for logs",
  "reason": "short explanation"
}"""


class WhatsAppIntentResolver:
    """
    Resolves user intent from WhatsApp messages using LLM classification.
    
    This service helps distinguish between:
    - Flow commands (like "checkout", "view cart", "menu")
    - Free-form questions that should be answered via RAG/knowledge base
    """
    
    def __init__(self, llm_service: LLMService):
        """
        Initialize the intent resolver.
        
        Args:
            llm_service: LLM service instance (reuses existing OpenAI/ChatGPT integration)
        """
        self.llm_service = llm_service
        logger.info("WhatsAppIntentResolver initialized")
    
    def resolve_user_intent(
        self,
        user_message: str,
        options: List[Dict[str, Any]],
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Resolve user intent from message and available flow options.
        
        Args:
            user_message: The user's message text
            options: List of available command options at current node, each with:
                - command_key: Canonical command key (e.g. "CHECKOUT")
                - label: Display label (e.g. "checkout")
                - description: Description of what this command does
            context: Optional context (e.g. session state, previous messages)
        
        Returns:
            Dictionary with:
                - type: "COMMAND" or "QUESTION"
                - matched_command_key: Command key if type is COMMAND, else None
                - confidence: Confidence score 0.0-1.0
                - normalized_text: Normalized version of user message
                - reason: Explanation of the classification
        """
        try:
            # Build the user prompt with options
            options_text = self._format_options_for_prompt(options)
            
            user_prompt = f"""User message: "{user_message}"

Available commands:
{options_text}

Classify the user's intent."""

            # Use chat format for better results
            messages = [
                {"role": "system", "content": INTENT_CLASSIFICATION_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ]
            
            # Generate JSON response using chat format
            response_text = self.llm_service.generate_chat_response(
                messages,
                temperature=0.1,  # Low temperature for consistent classification
                max_tokens=200
            )
            
            # Parse JSON response
            result = self._parse_llm_response(response_text)
            
            # Validate result
            if result.get("type") not in ["COMMAND", "QUESTION"]:
                logger.warning(f"Invalid intent type: {result.get('type')}, defaulting to QUESTION")
                result["type"] = "QUESTION"
                result["matched_command_key"] = None
            
            if result.get("type") == "COMMAND" and not result.get("matched_command_key"):
                logger.warning("COMMAND type but no matched_command_key, defaulting to QUESTION")
                result["type"] = "QUESTION"
            
            # Validate matched_command_key exists in options
            if result.get("type") == "COMMAND" and result.get("matched_command_key"):
                valid_keys = [opt["command_key"] for opt in options]
                if result["matched_command_key"] not in valid_keys:
                    logger.warning(
                        f"Matched command_key '{result['matched_command_key']}' not in available options. "
                        f"Available: {valid_keys}. Defaulting to QUESTION."
                    )
                    result["type"] = "QUESTION"
                    result["matched_command_key"] = None
            
            logger.info(
                f"Intent resolved: type={result.get('type')}, "
                f"command={result.get('matched_command_key')}, "
                f"confidence={result.get('confidence')}"
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Error resolving intent: {e}", exc_info=True)
            # Default to QUESTION on error
            return {
                "type": "QUESTION",
                "matched_command_key": None,
                "confidence": 0.0,
                "normalized_text": user_message,
                "reason": f"Error during classification: {str(e)}"
            }
    
    def _format_options_for_prompt(self, options: List[Dict[str, Any]]) -> str:
        """Format options list for the LLM prompt."""
        if not options:
            return "No commands available."
        
        formatted = []
        for i, opt in enumerate(options, 1):
            command_key = opt.get("command_key", "")
            label = opt.get("label", "")
            description = opt.get("description", "")
            
            line = f"{i}. Command Key: {command_key}"
            if label:
                line += f" | Label: {label}"
            if description:
                line += f" | Description: {description}"
            
            formatted.append(line)
        
        return "\n".join(formatted)
    
    def _parse_llm_response(self, response_text: str) -> Dict[str, Any]:
        """
        Parse LLM response text into structured result.
        
        Handles cases where LLM might return JSON wrapped in markdown or extra text.
        """
        # Try to extract JSON from response
        response_text = response_text.strip()
        
        # Remove markdown code blocks if present
        if response_text.startswith("```"):
            # Find the JSON block
            lines = response_text.split("\n")
            json_lines = []
            in_json = False
            for line in lines:
                if line.strip().startswith("```json") or line.strip().startswith("```"):
                    in_json = True
                    continue
                if line.strip() == "```" and in_json:
                    break
                if in_json:
                    json_lines.append(line)
            response_text = "\n".join(json_lines)
        elif "```" in response_text:
            # Try to extract JSON between code blocks
            start = response_text.find("```")
            end = response_text.rfind("```")
            if start != -1 and end != -1 and end > start:
                response_text = response_text[start + 3:end].strip()
                if response_text.startswith("json"):
                    response_text = response_text[4:].strip()
        
        # Try to find JSON object in the text
        start_idx = response_text.find("{")
        end_idx = response_text.rfind("}")
        
        if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
            json_str = response_text[start_idx:end_idx + 1]
            try:
                return json.loads(json_str)
            except json.JSONDecodeError:
                pass
        
        # If no JSON found, try parsing the whole response
        try:
            return json.loads(response_text)
        except json.JSONDecodeError:
            logger.warning(f"Could not parse LLM response as JSON: {response_text}")
            # Return default structure
            return {
                "type": "QUESTION",
                "matched_command_key": None,
                "confidence": 0.0,
                "normalized_text": response_text,
                "reason": "Could not parse LLM response"
            }

