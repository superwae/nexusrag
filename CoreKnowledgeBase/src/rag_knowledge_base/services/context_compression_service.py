"""
Context Compression Service

Intelligently compresses retrieved RAG chunks to:
1. Reduce token usage by 40-60%
2. Improve answer quality by removing noise
3. Fit more relevant chunks within token limits

Strategies:
- Extract only query-relevant excerpts from chunks
- Remove redundant information
- Prioritize by relevance score
"""

import sys
from pathlib import Path
from typing import List, Dict, Optional, Any
import logging
import re

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.services.llm_service import LLMService, create_openai_service

logger = logging.getLogger(__name__)


class ContextCompressionService:
    """
    Compress retrieved RAG context to maximize relevance while minimizing tokens
    """

    def __init__(self, llm_service: Optional[LLMService] = None):
        """
        Initialize context compression service

        Args:
            llm_service: LLM service for extraction (defaults to GPT-4o-mini for cost)
        """
        self.llm_service = llm_service or create_openai_service(model="gpt-4o-mini")

    def compress_chunks(
        self,
        chunks: List[Dict[str, Any]],
        query: str,
        conversation_context: Optional[Dict] = None,
        max_tokens: int = 4000,
        compression_enabled: bool = True
    ) -> Dict[str, Any]:
        """
        Intelligently compress chunks to fit within token budget

        Args:
            chunks: List of retrieved chunks with 'text', 'score', 'metadata'
            query: User's query
            conversation_context: Optional conversation context from adaptive memory
            max_tokens: Maximum tokens to use for context
            compression_enabled: Enable/disable compression (for A/B testing)

        Returns:
            {
                "compressed_chunks": [...],  # Compressed chunks
                "original_token_count": 8000,
                "compressed_token_count": 3500,
                "compression_ratio": 0.44,  # 44% of original
                "chunks_kept": 12,
                "chunks_removed": 3
            }
        """
        if not chunks:
            return self._empty_result()

        # Estimate original token count
        original_tokens = self._estimate_total_tokens(chunks)

        logger.info(f"🗜️  Context Compression:")
        logger.info(f"   Original chunks: {len(chunks)}")
        logger.info(f"   Original tokens: {original_tokens}")
        logger.info(f"   Target max tokens: {max_tokens}")

        # If already under budget and compression disabled, return as-is
        if not compression_enabled or original_tokens <= max_tokens:
            logger.info(f"   ✓ No compression needed")
            return {
                "compressed_chunks": chunks,
                "original_token_count": original_tokens,
                "compressed_token_count": original_tokens,
                "compression_ratio": 1.0,
                "chunks_kept": len(chunks),
                "chunks_removed": 0,
                "compression_applied": False
            }

        # Step 1: Extract relevant excerpts from each chunk
        logger.info(f"   📄 Extracting relevant excerpts...")
        compressed_chunks = self._extract_relevant_excerpts(
            chunks, query, conversation_context
        )

        # Step 2: If still over budget, prioritize by relevance score
        compressed_tokens = self._estimate_total_tokens(compressed_chunks)

        if compressed_tokens > max_tokens:
            logger.info(f"   🎯 Prioritizing by relevance (still {compressed_tokens} tokens)...")
            compressed_chunks = self._prioritize_by_relevance(
                compressed_chunks, max_tokens
            )

        # Calculate final metrics
        final_tokens = self._estimate_total_tokens(compressed_chunks)
        compression_ratio = final_tokens / original_tokens if original_tokens > 0 else 1.0

        logger.info(f"   ✓ Compression complete:")
        logger.info(f"      Final chunks: {len(compressed_chunks)}")
        logger.info(f"      Final tokens: {final_tokens}")
        logger.info(f"      Compression ratio: {compression_ratio:.2%}")
        logger.info(f"      Token savings: {original_tokens - final_tokens}")

        return {
            "compressed_chunks": compressed_chunks,
            "original_token_count": original_tokens,
            "compressed_token_count": final_tokens,
            "compression_ratio": compression_ratio,
            "chunks_kept": len(compressed_chunks),
            "chunks_removed": len(chunks) - len(compressed_chunks),
            "compression_applied": True
        }

    def _extract_relevant_excerpts(
        self,
        chunks: List[Dict],
        query: str,
        conversation_context: Optional[Dict]
    ) -> List[Dict]:
        """
        Extract only relevant excerpts from each chunk using LLM

        This is the most impactful compression step.

        Args:
            chunks: Original chunks
            query: User query
            conversation_context: Conversation context

        Returns:
            Chunks with compressed 'text' field
        """
        compressed_chunks = []

        # Build context string for extraction
        context_str = ""
        if conversation_context:
            context_type = conversation_context.get("type", "")
            if context_type in ["cumulative_summary", "hierarchical"]:
                summary = conversation_context.get("summary") or conversation_context.get("overall_summary")
                if summary:
                    context_str = f"\n\nConversation context: {summary[:200]}..."  # Truncate for efficiency

        for i, chunk in enumerate(chunks):
            chunk_text = chunk.get('text', '')

            # Skip very short chunks (already concise)
            if len(chunk_text) < 200:
                compressed_chunks.append(chunk)
                continue

            # Extract relevant excerpt
            try:
                excerpt = self._extract_excerpt(chunk_text, query, context_str)

                # Create compressed chunk
                compressed_chunk = {
                    **chunk,
                    'text': excerpt,
                    'original_text': chunk_text,  # Keep original for reference
                    'compressed': True,
                    'original_length': len(chunk_text),
                    'compressed_length': len(excerpt),
                    'compression_ratio': len(excerpt) / len(chunk_text) if len(chunk_text) > 0 else 1.0
                }

                compressed_chunks.append(compressed_chunk)

            except Exception as e:
                logger.warning(f"   ⚠️  Excerpt extraction failed for chunk {i}: {e}")
                # Fallback: use original chunk
                compressed_chunks.append(chunk)

        return compressed_chunks

    def _extract_excerpt(self, chunk_text: str, query: str, context_str: str) -> str:
        """
        Use LLM to extract only relevant sentences from chunk

        Example:
        Input: 500 tokens about Azure VNets (general info)
        Query: "How do I configure peering?"
        Output: 150 tokens specifically about VNet peering configuration
        """
        system_prompt = """You are a text extraction assistant. Extract ONLY the sentences from the given text that are directly relevant to answering the user's query.

Rules:
1. Keep only information that helps answer the query
2. Maintain original wording (don't paraphrase)
3. Keep technical terms and specifics intact
4. Remove general background information unless essential
5. Be concise but complete"""

        user_prompt = f"""Query: {query}{context_str}

Text to extract from:
{chunk_text}

Extract only the relevant portions:"""

        try:
            excerpt = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,  # Low temperature for consistency
                max_tokens=400    # Limit excerpt length
            )

            excerpt = excerpt.strip()

            # If extraction failed or returned nothing, use smart truncation
            if not excerpt or len(excerpt) < 20:
                return self._smart_truncate(chunk_text, query, max_length=300)

            return excerpt

        except Exception as e:
            logger.warning(f"LLM extraction failed: {e}, using smart truncation")
            return self._smart_truncate(chunk_text, query, max_length=300)

    def _smart_truncate(self, text: str, query: str, max_length: int = 300) -> str:
        """
        Fallback: intelligently truncate text based on query keywords

        Finds sentences containing query keywords and includes those.
        """
        # Extract keywords from query
        query_words = set(re.findall(r'\w+', query.lower()))
        # Remove common stop words
        stop_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'from', 'is', 'are', 'was', 'were', 'be', 'been', 'how', 'what', 'when', 'where', 'why', 'do', 'does', 'did', 'i', 'you', 'we', 'they'}
        query_keywords = query_words - stop_words

        # Split into sentences
        sentences = re.split(r'[.!?]+', text)

        # Score sentences by keyword matches
        scored_sentences = []
        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) < 10:
                continue

            sentence_words = set(re.findall(r'\w+', sentence.lower()))
            matches = len(query_keywords & sentence_words)

            scored_sentences.append((matches, sentence))

        # Sort by score (descending)
        scored_sentences.sort(reverse=True, key=lambda x: x[0])

        # Take top sentences until max_length
        result_sentences = []
        current_length = 0

        for score, sentence in scored_sentences:
            if current_length + len(sentence) <= max_length:
                result_sentences.append(sentence)
                current_length += len(sentence)
            else:
                break

        # If no sentences found, take first part
        if not result_sentences:
            return text[:max_length] + "..."

        return ". ".join(result_sentences) + "."

    def _prioritize_by_relevance(
        self,
        chunks: List[Dict],
        max_tokens: int
    ) -> List[Dict]:
        """
        Keep only top chunks by relevance score until token budget is met

        Args:
            chunks: Chunks with 'score' field
            max_tokens: Maximum tokens allowed

        Returns:
            Filtered chunks
        """
        # Sort by score (descending)
        sorted_chunks = sorted(chunks, key=lambda x: x.get('score', 0), reverse=True)

        # Take chunks until we hit token limit
        selected_chunks = []
        current_tokens = 0

        for chunk in sorted_chunks:
            chunk_tokens = self._estimate_chunk_tokens(chunk)

            if current_tokens + chunk_tokens <= max_tokens:
                selected_chunks.append(chunk)
                current_tokens += chunk_tokens
            else:
                # Token budget exceeded
                break

        return selected_chunks

    def _estimate_chunk_tokens(self, chunk: Dict) -> int:
        """Estimate tokens for a single chunk (1 token ≈ 4 chars)"""
        text = chunk.get('text', '')
        return len(text) // 4

    def _estimate_total_tokens(self, chunks: List[Dict]) -> int:
        """Estimate total tokens for all chunks"""
        return sum(self._estimate_chunk_tokens(chunk) for chunk in chunks)

    def _empty_result(self) -> Dict:
        """Return empty compression result"""
        return {
            "compressed_chunks": [],
            "original_token_count": 0,
            "compressed_token_count": 0,
            "compression_ratio": 1.0,
            "chunks_kept": 0,
            "chunks_removed": 0,
            "compression_applied": False
        }

    def get_compression_stats(self, compression_result: Dict) -> str:
        """
        Format compression statistics for logging

        Args:
            compression_result: Result from compress_chunks()

        Returns:
            Formatted stats string
        """
        if not compression_result.get("compression_applied"):
            return "No compression applied"

        original = compression_result["original_token_count"]
        compressed = compression_result["compressed_token_count"]
        ratio = compression_result["compression_ratio"]
        saved = original - compressed

        return f"Compressed {original} → {compressed} tokens ({ratio:.1%} ratio, saved {saved} tokens)"
