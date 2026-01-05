"""
WhatsApp Direct Service

Simplified WhatsApp message handling that bypasses the flow system.
Messages are processed directly through the AI service, similar to the web UI.
"""
import sys
from pathlib import Path
import logging
import re
from typing import Optional, Dict, Any

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.services.whatsapp_message_sender import WhatsAppMessageSender
from src.rag_knowledge_base.services.optimized_reasoning_agent_service import OptimizedReasoningAgentService
from src.rag_knowledge_base.utils.lynxai_system_prompt import get_lynxai_prompt_simple

logger = logging.getLogger(__name__)


class WhatsAppDirectService:
    """
    Direct message handling service for WhatsApp.

    This bypasses the flow/node system and sends messages directly to the AI,
    similar to how the web UI works. No streaming, just direct responses.
    """

    # Common greetings to detect
    GREETINGS = {
        "hi", "hey", "hello", "hola", "hii", "hiii", "yo", "sup",
        "good morning", "good afternoon", "good evening", "good night",
        "morning", "afternoon", "evening",
        "hi there", "hey there", "hello there",
        "what's up", "whats up", "wassup", "wazzup",
        "howdy", "greetings", "salaam", "salam", "marhaba",
        "ahlan", "hallo", "bonjour", "ciao",
    }

    # Default welcome message - customize this for your bot
    WELCOME_MESSAGE = """Hi there! 👋

I'm LynxAI, your intelligent assistant. I'm here to help answer your questions.

Just type your question and I'll do my best to help you!"""

    def __init__(
        self,
        reasoning_agent: OptimizedReasoningAgentService,
        message_sender: Optional[WhatsAppMessageSender] = None,
        welcome_message: Optional[str] = None
    ):
        """
        Initialize the WhatsApp direct service.

        Args:
            reasoning_agent: The OptimizedReasoningAgentService for AI responses
            message_sender: Optional message sender (creates one if not provided)
            welcome_message: Optional custom welcome message for greetings
        """
        self.reasoning_agent = reasoning_agent
        self.message_sender = message_sender or WhatsAppMessageSender()
        self.welcome_message = welcome_message or self.WELCOME_MESSAGE
        logger.info("WhatsAppDirectService initialized")

    def _is_greeting(self, text: str) -> bool:
        """
        Check if the message is a simple greeting.

        Args:
            text: The message text

        Returns:
            True if it's a greeting, False otherwise
        """
        # Normalize: lowercase, strip whitespace and punctuation
        normalized = text.lower().strip()
        normalized = re.sub(r'[^\w\s]', '', normalized).strip()

        # Check if it's a known greeting
        if normalized in self.GREETINGS:
            return True

        # Check if the message starts with a greeting and is short
        words = normalized.split()
        if len(words) <= 3:
            first_word = words[0] if words else ""
            if first_word in {"hi", "hey", "hello", "yo", "sup", "howdy", "morning", "evening", "afternoon"}:
                return True

        return False

    def handle_message(
        self,
        phone_number: str,
        message_text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Handle an incoming WhatsApp message directly through the AI service.

        Args:
            phone_number: User's WhatsApp phone number
            message_text: The message text from the user
            metadata: Optional additional metadata from webhook

        Returns:
            Dictionary with success status and response info
        """
        message_id = metadata.get("message_id") if metadata else None

        try:
            logger.info(f"[DIRECT MODE] Processing message from {phone_number}: {message_text[:100]}")

            # Check if it's a simple greeting - respond with welcome message
            if self._is_greeting(message_text):
                logger.info(f"[DIRECT MODE] Greeting detected, sending welcome message")
                self.message_sender.send_text_message(phone_number, self.welcome_message)
                return {
                    "success": True,
                    "response_sent": True,
                    "answer": self.welcome_message,
                    "sources": [],
                    "error": None,
                    "is_greeting": True
                }

            # Send typing indicator to show we're processing
            if message_id:
                self.message_sender.send_typing_indicator(phone_number, message_id)

            # Generate AI response using the reasoning agent (non-streaming)
            result = self.reasoning_agent.process_query(
                query=message_text,
                user_context={
                    "channel": "whatsapp",
                    "phone_number": phone_number,
                    "message_id": message_id
                }
            )

            # Remove typing indicator
            if message_id:
                self.message_sender.remove_typing_indicator(phone_number, message_id)

            # Extract the answer from the result
            answer = result.get("answer", "")

            if not answer or len(answer.strip()) < 5:
                answer = "I'm sorry, I couldn't generate a response. Please try rephrasing your question."

            # Clean up the response for WhatsApp (remove markdown formatting)
            answer = self._clean_for_whatsapp(answer)

            # WhatsApp has a max message length of ~4096 characters
            if len(answer) > 4000:
                answer = answer[:3997] + "..."

            # Send the response
            self.message_sender.send_text_message(phone_number, answer)

            logger.info(f"[DIRECT MODE] Sent response to {phone_number}: {answer[:100]}...")

            return {
                "success": True,
                "response_sent": True,
                "answer": answer,
                "sources": result.get("sources", []),
                "error": None
            }

        except Exception as e:
            logger.error(f"[DIRECT MODE] Error processing message: {e}", exc_info=True)

            # Remove typing indicator on error
            if message_id:
                try:
                    self.message_sender.remove_typing_indicator(phone_number, message_id)
                except:
                    pass

            # Send error message to user
            error_response = "I'm sorry, I encountered an error processing your message. Please try again."
            try:
                self.message_sender.send_text_message(phone_number, error_response)
            except Exception as send_error:
                logger.error(f"[DIRECT MODE] Failed to send error message: {send_error}")

            return {
                "success": False,
                "response_sent": True,
                "answer": error_response,
                "sources": [],
                "error": str(e)
            }

    def _clean_for_whatsapp(self, text: str) -> str:
        """
        Clean text for WhatsApp by removing markdown and formatting.

        Args:
            text: The text to clean

        Returns:
            Cleaned text suitable for WhatsApp
        """
        # Remove markdown bold
        text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
        text = re.sub(r'__(.+?)__', r'\1', text)

        # Remove markdown italic
        text = re.sub(r'\*(.+?)\*', r'\1', text)
        text = re.sub(r'_(.+?)_', r'\1', text)

        # Remove markdown headers
        text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)

        # Remove markdown code blocks
        text = re.sub(r'```[\s\S]*?```', '', text)
        text = re.sub(r'`([^`]+)`', r'\1', text)

        # Remove markdown links, keep text
        text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)

        # Remove citation markers like [1], [2], etc.
        text = re.sub(r'\[\d+\]', '', text)

        # Remove "Source:" or "Sources:" lines
        text = re.sub(r'^Sources?:.*$', '', text, flags=re.MULTILINE | re.IGNORECASE)

        # Remove emoji sequences that look like headers (e.g., "📧 What is HEY?")
        # Keep emojis but remove header-like patterns
        text = re.sub(r'^[^\w\s]*\s*What is [^?]+\?', '', text, flags=re.MULTILINE)

        # Clean up multiple blank lines
        text = re.sub(r'\n{3,}', '\n\n', text)

        # Trim whitespace
        text = text.strip()

        return text
