"""
Conversation Memory Service

Manages conversation context for LLM calls using cumulative summary strategy:
- Maintains a running summary of the entire conversation
- Updates summary after each user question + assistant response
- Sends summary (not full history) with each LLM call
- More efficient and scalable for long conversations
"""
import sys
from pathlib import Path
from typing import List, Dict, Optional
import logging
from datetime import datetime

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.services.llm_service import LLMService, create_openai_service
from src.rag_knowledge_base.auth.models import Conversation, ConversationMessage
from src.rag_knowledge_base.auth.database import get_db_session

logger = logging.getLogger(__name__)


class ConversationMemoryService:
    """
    Service for managing conversation memory and context
    """

    def __init__(
        self,
        llm_service: Optional[LLMService] = None
    ):
        """
        Initialize the memory service

        Args:
            llm_service: LLM service for generating summaries (defaults to GPT-4o-mini)
        """
        # Use GPT-4o-mini for cheap, fast summarization
        self.llm_service = llm_service or create_openai_service(model="gpt-4o-mini")

    def get_context_for_llm(
        self,
        conversation_id: int,
        db_session=None
    ) -> Dict:
        """
        Get conversation context as cumulative summary

        Always returns the cumulative summary (if available) - no rolling window

        Args:
            conversation_id: ID of the conversation
            db_session: Optional database session (creates new if not provided)

        Returns:
            {
                "type": "cumulative_summary",
                "summary": "..."  # Cumulative summary of all conversation so far
            }
        """
        try:
            # Get or create database session
            if db_session is None:
                db = get_db_session()
                should_close = True
            else:
                db = db_session
                should_close = False

            try:
                # Get conversation
                conversation = db.query(Conversation).filter(
                    Conversation.id == conversation_id
                ).first()

                if not conversation:
                    logger.warning(f"Conversation {conversation_id} not found")
                    return {"type": "cumulative_summary", "summary": None}

                # Get cumulative summary from metadata
                summary = None
                if conversation.conversation_metadata:
                    summary = conversation.conversation_metadata.get('cumulative_summary')

                if summary:
                    logger.info(f"Retrieved cumulative summary for conversation {conversation_id} ({len(summary)} chars)")
                else:
                    logger.info(f"No cumulative summary yet for conversation {conversation_id}")

                return {
                    "type": "cumulative_summary",
                    "summary": summary
                }

            finally:
                if should_close:
                    db.close()

        except Exception as e:
            logger.error(f"Error getting conversation context: {e}")
            return {"type": "cumulative_summary", "summary": None}

    def update_cumulative_summary(
        self,
        conversation_id: int,
        new_user_message: str,
        new_assistant_message: str,
        db_session=None
    ):
        """
        Update the cumulative summary after a new interaction

        Args:
            conversation_id: ID of the conversation
            new_user_message: The new user question
            new_assistant_message: The new assistant response
            db_session: Optional database session
        """
        try:
            # Get or create database session
            if db_session is None:
                db = get_db_session()
                should_close = True
            else:
                db = db_session
                should_close = False

            try:
                # Get conversation
                conversation = db.query(Conversation).filter(
                    Conversation.id == conversation_id
                ).first()

                if not conversation:
                    logger.warning(f"Conversation {conversation_id} not found")
                    return

                # Get current summary
                current_summary = None
                if conversation.conversation_metadata:
                    current_summary = conversation.conversation_metadata.get('cumulative_summary')

                # Generate updated summary
                updated_summary = self._generate_cumulative_summary(
                    current_summary,
                    new_user_message,
                    new_assistant_message
                )

                # Store updated summary in metadata
                from sqlalchemy.orm.attributes import flag_modified

                conv_metadata = conversation.conversation_metadata or {}
                conv_metadata['cumulative_summary'] = updated_summary
                conversation.conversation_metadata = conv_metadata

                # Mark metadata as modified for PostgreSQL JSONB column
                flag_modified(conversation, "conversation_metadata")
                db.commit()

                logger.info(f"Updated cumulative summary for conversation {conversation_id} ({len(updated_summary)} chars)")

            finally:
                if should_close:
                    db.close()

        except Exception as e:
            logger.error(f"Error updating cumulative summary: {e}")

    def _generate_cumulative_summary(
        self,
        current_summary: Optional[str],
        new_user_message: str,
        new_assistant_message: str
    ) -> str:
        """
        Generate updated cumulative summary incorporating new interaction

        Args:
            current_summary: Existing summary (None if first interaction)
            new_user_message: New user question
            new_assistant_message: New assistant response

        Returns:
            Updated cumulative summary
        """
        try:
            if current_summary is None:
                # First interaction - create initial summary
                system_prompt = """You are a conversation summarizer. Create a concise summary of this interaction that captures:
1. The topic/subject discussed
2. Key information provided
3. Important context for future messages

Keep the summary brief (2-4 sentences) but informative."""

                user_prompt = f"""Summarize this interaction:

User: {new_user_message}
Assistant: {new_assistant_message}

Summary:"""

            else:
                # Update existing summary with new interaction
                system_prompt = """You are a conversation summarizer. Update the existing conversation summary to incorporate the new interaction.

Rules:
1. Merge the new information with the existing summary
2. Keep the summary concise (3-5 sentences max)
3. Preserve important context from both old and new content
4. Focus on topics, key facts, and context for future messages
5. Remove redundant information"""

                user_prompt = f"""Current summary:
{current_summary}

New interaction:
User: {new_user_message}
Assistant: {new_assistant_message}

Updated summary:"""

            # Generate summary using LLM
            summary = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.3,
                max_tokens=400
            )

            return summary.strip()

        except Exception as e:
            logger.error(f"Error generating cumulative summary: {e}")
            # Fallback: simple concatenation
            if current_summary:
                return f"{current_summary} User asked about: {new_user_message[:50]}..."
            else:
                return f"User asked about: {new_user_message[:50]}..."

    def _apply_rolling_window(self, messages: List[Dict]) -> Dict:
        """
        Apply rolling window strategy - keep only last N messages

        Args:
            messages: All messages in conversation

        Returns:
            Rolling window context
        """
        recent_messages = messages[-self.rolling_window_size:] if len(messages) > self.rolling_window_size else messages

        logger.info(f"Using rolling window: {len(recent_messages)} messages (from {len(messages)} total)")

        return {
            "type": "rolling_window",
            "messages": recent_messages,
            "message_count": len(recent_messages),
            "total_messages": len(messages)
        }

    def _apply_summarization(
        self,
        conversation: Conversation,
        messages: List[Dict],
        db_session
    ) -> Dict:
        """
        Apply summarization strategy - summarize old messages, keep recent ones

        Args:
            conversation: Conversation object
            messages: All messages in conversation
            db_session: Database session

        Returns:
            Summarized context
        """
        try:
            # Split messages: old (to summarize) vs recent (keep as-is)
            split_point = len(messages) - self.recent_messages_count
            old_messages = messages[:split_point]
            recent_messages = messages[split_point:]

            # Check if we have a cached summary in conversation_metadata
            summary = None
            if conversation.conversation_metadata and 'summary' in conversation.conversation_metadata:
                cached_summary = conversation.conversation_metadata.get('summary', {})
                # Check if summary is up-to-date (covers all old messages)
                if cached_summary.get('messages_count') == len(old_messages):
                    summary = cached_summary.get('text')
                    logger.info(f"Using cached summary for conversation {conversation.id}")

            # Generate new summary if needed
            if summary is None:
                summary = self._generate_summary(old_messages)

                # Cache the summary in conversation metadata
                # PostgreSQL requires explicit flag_modified for JSON columns
                from sqlalchemy.orm.attributes import flag_modified

                conv_metadata = conversation.conversation_metadata or {}
                conv_metadata['summary'] = {
                    'text': summary,
                    'messages_count': len(old_messages),
                    'generated_at': datetime.utcnow().isoformat()
                }
                conversation.conversation_metadata = conv_metadata

                # Mark metadata as modified for PostgreSQL JSONB column
                flag_modified(conversation, "conversation_metadata")
                db_session.commit()

                logger.info(f"Generated and cached new summary for conversation {conversation.id}")

            return {
                "type": "summarized",
                "summary": summary,
                "recent_messages": recent_messages,
                "summary_covers_messages": len(old_messages),
                "recent_message_count": len(recent_messages),
                "total_messages": len(messages)
            }

        except Exception as e:
            logger.error(f"Error in summarization, falling back to rolling window: {e}")
            # Fallback to rolling window on error
            return self._apply_rolling_window(messages)

    def _generate_summary(self, messages: List[Dict]) -> str:
        """
        Generate a summary of conversation messages using LLM

        Args:
            messages: Messages to summarize

        Returns:
            Summary text
        """
        try:
            # Build conversation text
            conversation_text = []
            for msg in messages:
                role = msg['role']
                content = msg['content']
                if role == 'user':
                    conversation_text.append(f"User: {content}")
                elif role == 'assistant':
                    conversation_text.append(f"Assistant: {content}")

            conversation_str = "\n\n".join(conversation_text)

            # System prompt for summarization
            system_prompt = """You are a conversation summarizer. Create a concise summary of the conversation that captures:
1. Main topics discussed
2. Key information provided
3. Important context for future messages

Keep the summary brief (2-4 sentences) but informative. Focus on facts and context, not conversational details."""

            user_prompt = f"""Summarize this conversation:

{conversation_str}

Summary:"""

            # Generate summary
            summary = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.3,
                max_tokens=300
            )

            return summary.strip()

        except Exception as e:
            logger.error(f"Error generating summary: {e}")
            # Return a basic summary on error
            return f"Previous conversation with {len(messages)} messages."

    def _message_to_dict(self, message: ConversationMessage) -> Dict:
        """
        Convert ConversationMessage to dict format for LLM

        Args:
            message: ConversationMessage object

        Returns:
            Dictionary with role and content
        """
        return {
            "role": message.message_type,  # 'user' or 'assistant'
            "content": message.content
        }

    def format_context_for_prompt(self, context: Dict) -> str:
        """
        Format context dict into a string for inclusion in prompts

        Args:
            context: Context dictionary from get_context_for_llm

        Returns:
            Formatted string for prompt inclusion
        """
        if context["type"] == "rolling_window":
            # Simple message list
            lines = []
            for msg in context.get("messages", []):
                role = msg["role"].capitalize()
                content = msg["content"]
                lines.append(f"{role}: {content}")
            return "\n\n".join(lines)

        elif context["type"] == "summarized":
            # Summary + recent messages
            lines = []

            # Add summary
            summary = context.get("summary", "")
            if summary:
                lines.append(f"[Earlier conversation summary: {summary}]")
                lines.append("")

            # Add recent messages
            for msg in context.get("recent_messages", []):
                role = msg["role"].capitalize()
                content = msg["content"]
                lines.append(f"{role}: {content}")

            return "\n\n".join(lines)

        return ""

    def get_messages_for_api(self, context: Dict) -> List[Dict[str, str]]:
        """
        Convert context to message list format for LLM API calls

        Args:
            context: Context dictionary from get_context_for_llm

        Returns:
            List of messages in format [{"role": "...", "content": "..."}]
        """
        messages = []

        if context["type"] == "rolling_window":
            # Return messages as-is
            messages = context.get("messages", [])

        elif context["type"] == "summarized":
            # Add summary as a system message
            summary = context.get("summary", "")
            if summary:
                messages.append({
                    "role": "system",
                    "content": f"Previous conversation summary: {summary}"
                })

            # Add recent messages
            messages.extend(context.get("recent_messages", []))

        return messages
