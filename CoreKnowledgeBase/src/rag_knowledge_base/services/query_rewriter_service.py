"""
Query Rewriting Service (DEPRECATED - Backward Compatibility Only)

This service now delegates to SimpleClassifierService which handles
query rewriting via LLM in the same classification call.

MIGRATION NOTE:
- Old approach: Regex-based contextual detection
- New approach: LLM-based rewriting in SimpleClassifierService.classify_query()

For new code, use SimpleClassifierService.classify_query() directly.
This service is kept for backward compatibility only.
"""
import sys
from pathlib import Path
from typing import List, Dict, Optional
import logging

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.services.llm_service import LLMService, create_openai_service

logger = logging.getLogger(__name__)


class QueryRewriterService:
    """
    Query rewriting service using Gemini (primary) with GPT fallback.

    This class handles query rewriting with automatic failover.
    """

    def __init__(self, llm_service: Optional[LLMService] = None):
        """
        Initialize the query rewriter with Gemini primary and GPT fallback

        Args:
            llm_service: LLM service (fallback)
        """
        self.gemini_llm = None
        self.gpt4_llm = None

        # Try to initialize Gemini first (primary)
        try:
            from src.rag_knowledge_base.services.langchain_gemini_provider import LangChainGeminiProvider
            from config.config import GEMINI_API_KEY, GEMINI_MODEL

            if GEMINI_API_KEY:
                gemini_provider = LangChainGeminiProvider(api_key=GEMINI_API_KEY, model=GEMINI_MODEL or "gemini-2.0-flash")
                self.gemini_llm = LLMService(gemini_provider)
                logger.info("QueryRewriterService: Using Gemini (primary)")
        except Exception as e:
            logger.warning(f"QueryRewriterService: Gemini initialization failed: {e}")

        # Initialize GPT-4 fallback
        try:
            from src.rag_knowledge_base.services.openai_provider import OpenAIProvider
            from config.config import OPENAI_API_KEY

            if OPENAI_API_KEY:
                gpt4_provider = OpenAIProvider(api_key=OPENAI_API_KEY, model="gpt-4o-mini")
                self.gpt4_llm = LLMService(gpt4_provider)
                logger.info("QueryRewriterService: GPT-4 ready as fallback")
        except Exception as e:
            logger.warning(f"QueryRewriterService: GPT-4 fallback initialization failed: {e}")

        # Set primary LLM (Gemini preferred, GPT-4 fallback)
        if self.gemini_llm:
            self.llm_service = self.gemini_llm
        elif self.gpt4_llm:
            self.llm_service = self.gpt4_llm
        else:
            self.llm_service = llm_service or create_openai_service(model="gpt-4o-mini")

        logger.info("QueryRewriterService initialized (Gemini primary, GPT fallback)")

    def rewrite_query(
        self,
        current_question: str,
        conversation_history: List[Dict[str, str]],
        max_history_turns: int = 5
    ) -> str:
        """
        Rewrite a conversational query to be standalone and self-contained

        Args:
            current_question: The user's current question (may contain pronouns, references)
            conversation_history: List of previous messages in format:
                [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]
            max_history_turns: Maximum conversation turns to consider (default: 5)

        Returns:
            Rewritten query that is standalone and searchable

        Example:
            Input: "How do I create one?"
            History: [{"role": "user", "content": "What is a VNet?"},
                     {"role": "assistant", "content": "A VNet is..."}]
            Output: "How do I create an Azure VNet?"
        """
        try:
            # If no history, return the question as-is
            if not conversation_history:
                return current_question

            # Take only the last N turns to keep context manageable
            recent_history = conversation_history[-(max_history_turns * 2):] if len(conversation_history) > max_history_turns * 2 else conversation_history

            # Build conversation context string
            context_lines = []
            for msg in recent_history:
                role = msg.get('role', 'unknown')
                content = msg.get('content', '')

                if role == 'user':
                    context_lines.append(f"User: {content}")
                elif role == 'assistant':
                    # Truncate long assistant responses to save tokens
                    if len(content) > 300:
                        content = content[:300] + "..."
                    context_lines.append(f"Assistant: {content}")

            conversation_context = "\n".join(context_lines)

            # System prompt for query rewriting
            system_prompt = """You are a query rewriting assistant. Your job is to rewrite conversational questions into standalone, self-contained queries that can be searched in a knowledge base.

Guidelines:
1. Replace pronouns (it, one, this, that, them, etc.) with the actual entities they refer to
2. Include all necessary context from the conversation
3. Keep the rewritten query concise but complete
4. Maintain the original intent and question type
5. If the question is already standalone, return it unchanged
6. Output ONLY the rewritten query, nothing else

Examples:
Input: "How do I create one?"
Context: User asked about Azure VNets
Output: How do I create an Azure VNet?

Input: "What are the benefits?"
Context: Discussion about Azure VPN Gateway
Output: What are the benefits of Azure VPN Gateway?

Input: "Can you explain that in simpler terms?"
Context: Assistant explained Kubernetes pods
Output: Can you explain Kubernetes pods in simpler terms?"""

            # User prompt
            user_prompt = f"""Conversation history:
{conversation_context}

User's new question: {current_question}

Rewrite this question to be standalone and self-contained:"""

            # Call LLM to rewrite (Gemini primary, GPT fallback)
            rewritten = None

            # Try Gemini first
            if self.gemini_llm:
                try:
                    rewritten = self.gemini_llm.generate_response(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        temperature=0.2,
                        max_tokens=150
                    )
                except Exception as gemini_error:
                    logger.warning(f"Gemini rewrite failed: {gemini_error}, trying GPT fallback...")

            # Fallback to GPT-4 if Gemini failed
            if rewritten is None and self.gpt4_llm:
                rewritten = self.gpt4_llm.generate_response(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=0.2,
                    max_tokens=150
                )

            # Last resort: use default LLM
            if rewritten is None:
                rewritten = self.llm_service.generate_response(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=0.2,
                    max_tokens=150
                )

            # Clean up the response
            rewritten = rewritten.strip()

            logger.info(f"Query rewriting: '{current_question}' → '{rewritten}'")

            return rewritten

        except Exception as e:
            logger.error(f"Error rewriting query: {e}")
            # If rewriting fails, return original question
            return current_question

    def is_query_contextual(self, question: str) -> bool:
        """
        Quick check if a query likely needs rewriting

        Returns True if the query contains pronouns or is short/vague

        Args:
            question: The user's question

        Returns:
            True if query likely needs context from conversation history
        """
        question_lower = question.lower().strip()

        # Common pronouns and references that indicate need for context
        contextual_markers = [
            'it', 'this', 'that', 'these', 'those',
            'one', 'ones', 'them', 'they',
            'he', 'she', 'his', 'her', 'their',
            'above', 'previous', 'earlier',
            'same', 'similar',
        ]

        # Check for contextual markers (word boundaries)
        for marker in contextual_markers:
            # Check if marker is a standalone word
            if f' {marker} ' in f' {question_lower} ' or \
               question_lower.startswith(marker + ' ') or \
               question_lower.endswith(' ' + marker) or \
               question_lower == marker:
                return True

        # Vague follow-up phrases that need context
        vague_patterns = [
            'more', 'example', 'examples', 'details', 'explain',
            'tell me', 'show me', 'give me', 'can you',
            'what about', 'how about', 'why is', 'when should',
            'elaborate', 'clarify', 'continue', 'go on',
        ]

        for pattern in vague_patterns:
            if pattern in question_lower:
                # If question is vague (contains pattern) AND short, it needs context
                words = question_lower.split()
                if len(words) <= 5:
                    return True

        # Very short questions (3 words or less) likely need context
        words = question.split()
        if len(words) <= 3:
            return True

        return False

    def rewrite_if_needed(
        self,
        current_question: str,
        conversation_history: List[Dict[str, str]],
        max_history_turns: int = 5,
        force: bool = False
    ) -> str:
        """
        Backward compatibility wrapper - delegates to SimpleClassifierService

        Args:
            current_question: The user's question
            conversation_history: Previous conversation messages
            max_history_turns: Maximum turns to consider (ignored - classifier handles this)
            force: If True, always rewrite (ignored - classifier decides)

        Returns:
            Rewritten query (or original if rewriting not needed)
        """
        # If no history, return original
        if not conversation_history:
            logger.info(f"No conversation history - returning original query")
            return current_question

        # Delegate to SimpleClassifierService (which now handles rewriting)
        try:
            from src.rag_knowledge_base.services.simple_classifier_service import SimpleClassifierService

            # Create classifier (uses GPT-4 by default)
            classifier = SimpleClassifierService(self.llm_service, use_gpt4=True)

            # Call classifier with conversation history
            classification = classifier.classify_query(
                query=current_question,
                conversation_history=conversation_history
            )

            # Extract rewritten query
            rewritten = classification.get('rewritten_query', current_question)
            needs_context = classification.get('needs_context', False)
            context_confidence = classification.get('context_confidence', 1.0)

            # Log the result
            if needs_context and rewritten != current_question:
                logger.info(f"🤖 LLM-based rewrite (confidence: {context_confidence:.2f}):")
                logger.info(f"   Original: '{current_question}'")
                logger.info(f"   Rewritten: '{rewritten}'")
            else:
                logger.info(f"Query is standalone, no rewrite needed: '{current_question}'")

            return rewritten

        except Exception as e:
            logger.error(f"Error during LLM-based rewriting: {e}, returning original query")
            return current_question
