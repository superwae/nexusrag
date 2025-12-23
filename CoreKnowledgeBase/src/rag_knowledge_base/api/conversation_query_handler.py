"""
Conversation-aware query handler

This module provides helper functions to handle queries within a conversation context.
It integrates:
- Query rewriting (de-contextualization)
- Conversation memory management
- Message storage
"""
import sys
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
import time
from datetime import datetime

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.auth.models import Conversation, ConversationMessage
from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.services.query_rewriter_service import QueryRewriterService
from src.rag_knowledge_base.services.adaptive_memory_service import AdaptiveMemoryService


class ConversationQueryHandler:
    """Handles queries within conversation context with adaptive memory strategies"""

    def __init__(self):
        """Initialize conversation services"""
        self.query_rewriter = QueryRewriterService()
        self.memory_service = AdaptiveMemoryService()  # NEW: Adaptive memory instead of fixed strategy

    def process_conversational_query(
        self,
        question: str,
        user_id: int,
        conversation_id: Optional[int],
        reasoning_agent,
        db_session=None
    ) -> Tuple[Dict[str, Any], int, Optional[str]]:
        """
        Process a query within conversation context

        Args:
            question: User's question
            user_id: User ID
            conversation_id: Optional conversation ID
            reasoning_agent: OptimizedReasoningAgentService instance
            db_session: Optional database session

        Returns:
            Tuple of (result_dict, conversation_id, rewritten_query)
        """
        # Get or create database session
        if db_session is None:
            db = get_db_session()
            should_close = True
        else:
            db = db_session
            should_close = False

        try:
            # Step 1: Get or create conversation
            conversation = self._get_or_create_conversation(
                user_id, conversation_id, db
            )

            # Step 2: Load conversation history
            conversation_history = self._load_conversation_history(
                conversation.id, db
            )

            # Step 3: Rewrite query for better RAG search
            rewritten_query = self.query_rewriter.rewrite_if_needed(
                question, conversation_history
            )

            print(f"📝 Rewritten Query: {rewritten_query}")

            # Step 4: Get optimal memory context using adaptive strategy
            adaptive_result = self.memory_service.get_optimal_context(
                conversation.id, question, db
            )

            memory_context = adaptive_result["context"]
            memory_metadata = adaptive_result["metadata"]

            print(f"🧠 Memory Strategy: {adaptive_result['strategy']}")
            print(f"   Messages: {memory_metadata['message_count']}, Tokens: ~{memory_metadata['token_estimate']}")
            print(f"   Reason: {memory_metadata['strategy_reason']}")

            # Step 5: Process with RAG
            result = reasoning_agent.process_query(
                rewritten_query,
                conversation_context=memory_context
            )

            # Step 6: Save messages
            self._save_messages(
                conversation, question, result,
                rewritten_query, db
            )

            # Step 7: Update conversation summary (adaptive service handles when to summarize)
            self.memory_service.update_conversation_summary(
                conversation.id, question, result.get('answer', ''), db
            )

            return result, conversation.id, rewritten_query

        finally:
            if should_close:
                db.close()

    def _get_or_create_conversation(
        self,
        user_id: int,
        conversation_id: Optional[int],
        db_session
    ) -> Conversation:
        """Get existing conversation or create new one"""
        if conversation_id:
            # Load existing conversation
            conversation = db_session.query(Conversation).filter(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
                Conversation.is_active == True
            ).first()

            if not conversation:
                raise ValueError(f"Conversation {conversation_id} not found or not accessible")

            return conversation
        else:
            # Create new conversation
            conversation = Conversation(
                user_id=user_id,
                title=None,  # Will be auto-generated from first message
                is_active=True,
                message_count=0
            )
            db_session.add(conversation)
            db_session.commit()
            db_session.refresh(conversation)

            print(f"✨ Created new conversation: {conversation.id}")
            return conversation

    def _load_conversation_history(
        self,
        conversation_id: int,
        db_session
    ) -> list:
        """Load conversation messages as list of dicts"""
        messages = db_session.query(ConversationMessage).filter(
            ConversationMessage.conversation_id == conversation_id
        ).order_by(ConversationMessage.sequence_number).all()

        return [
            {"role": msg.message_type, "content": msg.content}
            for msg in messages
        ]

    def _save_messages(
        self,
        conversation: Conversation,
        question: str,
        result: Dict[str, Any],
        rewritten_query: Optional[str],
        db_session
    ):
        """Save user question and assistant response to database"""
        # Get next sequence number
        next_seq = conversation.message_count + 1

        # Save user message
        user_message = ConversationMessage(
            conversation_id=conversation.id,
            user_id=conversation.user_id,
            message_type="user",
            content=question,
            sequence_number=next_seq,
            rewritten_query=rewritten_query
        )
        db_session.add(user_message)

        # Save assistant message
        assistant_message = ConversationMessage(
            conversation_id=conversation.id,
            user_id=conversation.user_id,
            message_type="assistant",
            content=result.get('answer', ''),
            sequence_number=next_seq + 1,
            sources=result.get('sources'),
            chunks_used=result.get('chunks_used'),
            model_used=result.get('model_used'),
            llm_provider=result.get('llm_provider', 'openai'),
            template_name=result.get('template_name')
        )
        db_session.add(assistant_message)

        # Update conversation metadata
        conversation.message_count += 2
        conversation.update_last_message_time()

        # Auto-generate title from first user message
        if conversation.title is None and next_seq == 1:
            # Use first 50 chars of question as title
            conversation.title = question[:50] + ("..." if len(question) > 50 else "")

        db_session.commit()

        print(f"💾 Saved messages to conversation {conversation.id}")
