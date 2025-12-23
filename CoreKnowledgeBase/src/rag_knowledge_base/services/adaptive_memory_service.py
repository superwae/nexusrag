"""
Adaptive Memory Service

Intelligently chooses the best memory strategy based on conversation state:
- FULL_HISTORY: 0-5 messages - Send complete conversation history
- SLIDING_WINDOW: 6-20 messages - Last N messages only
- CUMULATIVE_SUMMARY: 21-50 messages - Compressed summary (current approach)
- HIERARCHICAL: 50+ messages - Multi-level summaries

This ensures optimal context quality and token usage at each conversation stage.
"""

import sys
from pathlib import Path
from typing import List, Dict, Optional, Any
from enum import Enum
import logging

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.services.llm_service import LLMService, create_openai_service
from src.rag_knowledge_base.auth.models import Conversation, ConversationMessage
from src.rag_knowledge_base.auth.database import get_db_session

logger = logging.getLogger(__name__)


class MemoryStrategy(str, Enum):
    """Available memory strategies"""
    FULL_HISTORY = "full_history"           # 0-5 messages: Complete history
    SLIDING_WINDOW = "sliding_window"        # 6-20 messages: Last N messages
    CUMULATIVE_SUMMARY = "cumulative_summary" # 21-50 messages: Rolling summary
    HIERARCHICAL = "hierarchical"            # 50+ messages: Multi-level summaries


class AdaptiveMemoryService:
    """
    Intelligent memory management that adapts strategy based on conversation state.
    Ensures Q1 + A1 are always available for Q2 through the most appropriate method.
    """

    def __init__(self, llm_service: Optional[LLMService] = None):
        """
        Initialize the adaptive memory service

        Args:
            llm_service: LLM service for generating summaries (defaults to GPT-4o-mini)
        """
        self.llm_service = llm_service or create_openai_service(model="gpt-4o-mini")

    def get_optimal_context(
        self,
        conversation_id: int,
        current_query: str,
        db_session=None
    ) -> Dict[str, Any]:
        """
        Automatically choose and apply the best memory strategy

        Args:
            conversation_id: Conversation UUID
            current_query: Current user query
            db_session: Optional database session

        Returns:
            {
                "strategy": "full_history",
                "context": {...},  # Strategy-specific context
                "metadata": {
                    "message_count": 4,
                    "token_estimate": 450,
                    "strategy_reason": "Early conversation - full context"
                }
            }
        """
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
                return self._empty_context()

            message_count = conversation.message_count

            # Select strategy based on message count
            if message_count <= 5:
                strategy = MemoryStrategy.FULL_HISTORY
                context = self._get_full_history(conversation_id, db)
                reason = "Early conversation - full context provides best quality"

            elif message_count <= 20:
                strategy = MemoryStrategy.SLIDING_WINDOW
                context = self._get_sliding_window(conversation_id, db, window_size=10)
                reason = "Mid-length conversation - sliding window balances context and tokens"

            elif message_count <= 50:
                strategy = MemoryStrategy.CUMULATIVE_SUMMARY
                context = self._get_cumulative_summary(conversation_id, db)
                reason = "Long conversation - cumulative summary for efficiency"

            else:
                strategy = MemoryStrategy.HIERARCHICAL
                context = self._get_hierarchical_summary(conversation_id, db)
                reason = "Very long conversation - hierarchical summaries for scalability"

            # Calculate metadata
            token_estimate = self._estimate_tokens(context)

            logger.info(f"🧠 Adaptive Memory for conversation {conversation_id}:")
            logger.info(f"   Strategy: {strategy}")
            logger.info(f"   Message count: {message_count}")
            logger.info(f"   Estimated tokens: {token_estimate}")
            logger.info(f"   Reason: {reason}")

            return {
                "strategy": strategy,
                "context": context,
                "metadata": {
                    "message_count": message_count,
                    "token_estimate": token_estimate,
                    "strategy_reason": reason,
                    "strategy_used": strategy
                }
            }

        except Exception as e:
            logger.error(f"Error getting optimal context: {e}")
            return self._empty_context()

        finally:
            if should_close:
                db.close()

    def _get_full_history(self, conversation_id: int, db_session) -> Dict:
        """
        Get complete conversation history (for conversations with ≤5 messages)

        This ensures Q1 + A1 are ALWAYS available for Q2 with full detail.

        Returns:
            {
                "type": "full_history",
                "messages": [
                    {"role": "user", "content": "What is Azure VNet?"},
                    {"role": "assistant", "content": "Azure VNet is..."}
                ]
            }
        """
        messages = db_session.query(ConversationMessage).filter(
            ConversationMessage.conversation_id == conversation_id
        ).order_by(ConversationMessage.sequence_number).all()

        message_list = [
            {"role": msg.message_type, "content": msg.content}
            for msg in messages
        ]

        logger.info(f"   📜 Full history: {len(message_list)} messages")

        return {
            "type": "full_history",
            "messages": message_list
        }

    def _get_sliding_window(
        self,
        conversation_id: int,
        db_session,
        window_size: int = 10
    ) -> Dict:
        """
        Get last N messages (for conversations with 6-20 messages)

        Keeps recent context while discarding old messages.

        Returns:
            {
                "type": "sliding_window",
                "messages": [...],  # Last N messages
                "window_size": 10,
                "total_messages": 15
            }
        """
        # Get all messages
        all_messages = db_session.query(ConversationMessage).filter(
            ConversationMessage.conversation_id == conversation_id
        ).order_by(ConversationMessage.sequence_number).all()

        total_count = len(all_messages)

        # Take last window_size messages
        recent_messages = all_messages[-window_size:] if total_count > window_size else all_messages

        message_list = [
            {"role": msg.message_type, "content": msg.content}
            for msg in recent_messages
        ]

        logger.info(f"   🪟 Sliding window: {len(message_list)} of {total_count} messages")

        return {
            "type": "sliding_window",
            "messages": message_list,
            "window_size": window_size,
            "total_messages": total_count
        }

    def _get_cumulative_summary(self, conversation_id: int, db_session) -> Dict:
        """
        Get cumulative summary (for conversations with 21-50 messages)

        This is your current approach - works well for longer conversations.

        Returns:
            {
                "type": "cumulative_summary",
                "summary": "User asked about Azure VNets..."
            }
        """
        conversation = db_session.query(Conversation).filter(
            Conversation.id == conversation_id
        ).first()

        summary = None
        if conversation.conversation_metadata:
            summary = conversation.conversation_metadata.get('cumulative_summary')

        logger.info(f"   📝 Cumulative summary: {len(summary) if summary else 0} chars")

        return {
            "type": "cumulative_summary",
            "summary": summary
        }

    def _get_hierarchical_summary(self, conversation_id: int, db_session) -> Dict:
        """
        Get hierarchical summaries (for conversations with 50+ messages)

        Multi-level approach:
        - Overall summary (meta-level)
        - Recent messages (last 5)

        Returns:
            {
                "type": "hierarchical",
                "overall_summary": "...",
                "recent_messages": [...]
            }
        """
        conversation = db_session.query(Conversation).filter(
            Conversation.id == conversation_id
        ).first()

        # Get overall summary from metadata
        overall_summary = None
        if conversation.conversation_metadata:
            overall_summary = conversation.conversation_metadata.get('cumulative_summary')

        # Get last 5 messages for immediate context
        recent_messages_raw = db_session.query(ConversationMessage).filter(
            ConversationMessage.conversation_id == conversation_id
        ).order_by(ConversationMessage.sequence_number.desc()).limit(5).all()

        # Reverse to get chronological order
        recent_messages_raw = list(reversed(recent_messages_raw))

        recent_messages = [
            {"role": msg.message_type, "content": msg.content}
            for msg in recent_messages_raw
        ]

        logger.info(f"   🏗️ Hierarchical: Summary + {len(recent_messages)} recent messages")

        return {
            "type": "hierarchical",
            "overall_summary": overall_summary,
            "recent_messages": recent_messages
        }

    def _empty_context(self) -> Dict:
        """Return empty context for error cases"""
        return {
            "strategy": "none",
            "context": {"type": "empty", "messages": []},
            "metadata": {
                "message_count": 0,
                "token_estimate": 0,
                "strategy_reason": "Error or empty conversation"
            }
        }

    def _estimate_tokens(self, context: Dict) -> int:
        """
        Estimate token count for context (rough approximation: 1 token ≈ 4 chars)

        Args:
            context: Context dictionary

        Returns:
            Estimated token count
        """
        context_type = context.get("type", "")

        if context_type == "full_history" or context_type == "sliding_window":
            messages = context.get("messages", [])
            total_chars = sum(len(msg.get("content", "")) for msg in messages)
            return total_chars // 4

        elif context_type == "cumulative_summary":
            summary = context.get("summary", "")
            return len(summary) // 4 if summary else 0

        elif context_type == "hierarchical":
            summary = context.get("overall_summary", "")
            messages = context.get("recent_messages", [])
            summary_tokens = len(summary) // 4 if summary else 0
            messages_tokens = sum(len(msg.get("content", "")) for msg in messages) // 4
            return summary_tokens + messages_tokens

        return 0

    def format_context_for_prompt(self, context: Dict) -> str:
        """
        Format context into a string for inclusion in LLM prompts

        Args:
            context: Context dictionary from get_optimal_context

        Returns:
            Formatted string ready for prompt inclusion
        """
        context_type = context.get("type", "")

        if context_type == "full_history" or context_type == "sliding_window":
            # Format messages as conversation
            messages = context.get("messages", [])
            lines = []
            for msg in messages:
                role = msg["role"].capitalize()
                content = msg["content"]
                lines.append(f"{role}: {content}")
            return "\n\n".join(lines)

        elif context_type == "cumulative_summary":
            # Return summary
            summary = context.get("summary", "")
            if summary:
                return f"[Conversation summary: {summary}]"
            return ""

        elif context_type == "hierarchical":
            # Combine overall summary + recent messages
            lines = []

            overall = context.get("overall_summary", "")
            if overall:
                lines.append(f"[Overall conversation summary: {overall}]")
                lines.append("")

            # Add recent messages
            recent = context.get("recent_messages", [])
            for msg in recent:
                role = msg["role"].capitalize()
                content = msg["content"]
                lines.append(f"{role}: {content}")

            return "\n\n".join(lines)

        return ""

    def get_messages_for_api(self, context: Dict) -> List[Dict[str, str]]:
        """
        Convert context to message list format for LLM API calls

        Args:
            context: Context dictionary from get_optimal_context

        Returns:
            List of messages in format [{"role": "...", "content": "..."}]
        """
        context_type = context.get("type", "")

        if context_type == "full_history" or context_type == "sliding_window":
            # Return messages as-is
            return context.get("messages", [])

        elif context_type == "cumulative_summary":
            # Return summary as a system message
            summary = context.get("summary", "")
            if summary:
                return [{"role": "system", "content": f"Previous conversation summary: {summary}"}]
            return []

        elif context_type == "hierarchical":
            # Combine summary + recent messages
            messages = []

            overall = context.get("overall_summary", "")
            if overall:
                messages.append({
                    "role": "system",
                    "content": f"Overall conversation summary: {overall}"
                })

            # Add recent messages
            messages.extend(context.get("recent_messages", []))

            return messages

        return []

    def update_conversation_summary(
        self,
        conversation_id: int,
        new_user_message: str,
        new_assistant_message: str,
        db_session=None
    ):
        """
        Update conversation summary based on current strategy

        For full_history/sliding_window: No summary needed
        For cumulative_summary/hierarchical: Update the summary

        Args:
            conversation_id: Conversation ID
            new_user_message: New user message
            new_assistant_message: New assistant response
            db_session: Optional database session
        """
        # Get or create database session
        if db_session is None:
            db = get_db_session()
            should_close = True
        else:
            db = db_session
            should_close = False

        try:
            conversation = db.query(Conversation).filter(
                Conversation.id == conversation_id
            ).first()

            if not conversation:
                return

            message_count = conversation.message_count

            # Only generate summary for longer conversations (20+ messages)
            if message_count >= 20:
                self._update_cumulative_summary(
                    conversation,
                    new_user_message,
                    new_assistant_message,
                    db
                )

        finally:
            if should_close:
                db.close()

    def _update_cumulative_summary(
        self,
        conversation: Conversation,
        new_user_message: str,
        new_assistant_message: str,
        db_session
    ):
        """Update cumulative summary (same logic as ConversationMemoryService)"""
        try:
            # Get current summary
            current_summary = None
            if conversation.conversation_metadata:
                current_summary = conversation.conversation_metadata.get('cumulative_summary')

            # Generate updated summary
            if current_summary is None:
                # First summary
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
                # Update existing summary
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
            updated_summary = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.3,
                max_tokens=400
            )

            # Store updated summary in metadata
            from sqlalchemy.orm.attributes import flag_modified

            conv_metadata = conversation.conversation_metadata or {}
            conv_metadata['cumulative_summary'] = updated_summary.strip()
            conversation.conversation_metadata = conv_metadata

            # Mark metadata as modified for PostgreSQL JSONB column
            flag_modified(conversation, "conversation_metadata")
            db_session.commit()

            logger.info(f"✓ Updated cumulative summary for conversation {conversation.id} ({len(updated_summary)} chars)")

        except Exception as e:
            logger.error(f"Error updating cumulative summary: {e}")
