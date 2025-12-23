"""
Exact Source Preservation Service

Ensures answers match the EXACT source wording, addressing the critical requirement:
"the reply should be exactly as the data structure and means the reply should match
the same words order style and everything like im reading it from the source"

Two Strategies:
- Strategy A (relevance > 0.9): Return chunk DIRECTLY with no LLM modification
- Strategy B (relevance 0.7-0.9): LLM formats text ONLY, preserving exact words

This prevents LLM paraphrasing and combining multiple sources.
"""

import sys
import copy
from pathlib import Path
from datetime import datetime, timezone

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from typing import Dict, List, Any, Optional, Tuple, TYPE_CHECKING
import re

from src.rag_knowledge_base.utils.whatsapp_logging import log_whatsapp_llm_request

if TYPE_CHECKING:
    from src.rag_knowledge_base.data_access.database_vector_store import DatabaseVectorStore


class ExactSourceService:
    
    def _clean_citation_artifacts(self, text: str) -> str:
        """
        Clean citation artifacts from text while preserving actual content.
        
        Removes patterns like "Direct from 1", "[...continued]", etc.
        that are formatting artifacts, not actual content.
        
        Args:
            text: Text to clean
            
        Returns:
            Cleaned text without citation artifacts
        """
        if not text:
            return text
        
        # Remove "Direct from X" patterns (these are citation artifacts)
        text = re.sub(r'Direct\s+from\s+\d+[.:]?\s*', '', text, flags=re.IGNORECASE)
        
        # Remove "[...continued]" patterns
        text = re.sub(r'\[\.\.\.\s*continued?\s*\]', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\[\.\.\.continued\]', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\[\.\.\.\s*\]', '', text, flags=re.IGNORECASE)
        
        # Clean up extra whitespace
        text = re.sub(r'\s+', ' ', text)  # Multiple spaces to single space
        text = re.sub(r'\n{3,}', '\n\n', text)  # Multiple newlines to double newline
        text = text.strip()
        
        return text
    """
    Service to preserve exact source wording in answers.

    Implements two strategies:
    1. Direct return for high confidence (>0.9)
    2. LLM-formatted but content-preserving for medium confidence (0.7-0.9)
    """

    def __init__(
        self,
        llm_service,
        vector_store: Optional['DatabaseVectorStore'] = None,
        base_chunks_per_source: int = 1,
        max_chunks_per_source: int = 5,
        score_window: float = 0.05,
        distance_window: float = 0.4
    ):
        """
        Initialize exact source service.

        Args:
            llm_service: LLM service for Strategy B formatting
        """
        self.llm_service = llm_service
        self.vector_store = vector_store
        self.base_chunks_per_source = max(1, base_chunks_per_source)
        self.max_chunks_per_source = max(self.base_chunks_per_source, max_chunks_per_source)
        self.chunk_score_window = max(0.0, score_window)
        self.chunk_distance_window = max(0.0, distance_window)

    def _prepare_chunk_with_context(
        self,
        top_chunk: Dict[str, Any],
        source_chunks: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Expand the top chunk's text by attaching adjacent chunks from the same source.
        This helps keep full recipes/sections intact when WhatsApp users ask for them.
        """
        if self.max_chunks_per_source <= 1 or not source_chunks or not top_chunk:
            return top_chunk

        source_identifier = self._get_source_identifier(top_chunk)
        same_source = [
            chunk for chunk in source_chunks
            if self._get_source_identifier(chunk) == source_identifier
        ]

        if not same_source:
            return top_chunk

        same_source_sorted = sorted(
            same_source,
            key=self._get_chunk_position
        )

        dynamic_limit = self._determine_dynamic_limit(same_source_sorted, top_chunk)
        collected = self._collect_chunks_for_source(
            same_source_sorted,
            top_chunk,
            dynamic_limit
        )
        if len(collected) <= 1:
            return top_chunk

        combined_text = self._combine_chunk_texts(collected)
        context_metadata = collected[0].get('metadata', {}) if collected else top_chunk.get('metadata', {})
        if self._requires_additional_sections(combined_text, context_metadata):
            additional_chunks = self._fetch_additional_chunks_from_store(
                top_chunk,
                {self._get_chunk_identifier(chunk) for chunk in collected}
            )
            for extra_chunk in additional_chunks:
                collected.append(extra_chunk)
                if len(collected) >= self.max_chunks_per_source:
                    break
            combined_text = self._combine_chunk_texts(collected)

        if not combined_text:
            return top_chunk

        chunk_copy = dict(top_chunk)
        chunk_copy['text'] = combined_text

        metadata = copy.deepcopy(top_chunk.get('metadata', {})) if top_chunk.get('metadata') else {}
        metadata['combined_chunk_ids'] = [self._get_chunk_identifier(chunk) for chunk in collected]
        metadata['combined_chunk_count'] = len(collected)
        metadata['combined_source_identifier'] = self._get_source_identifier(top_chunk)
        metadata['combined_chunk_limit'] = dynamic_limit
        chunk_copy['metadata'] = metadata

        return chunk_copy

    def _collect_chunks_for_source(
        self,
        same_source_chunks: List[Dict[str, Any]],
        reference_chunk: Dict[str, Any],
        limit: int
    ) -> List[Dict[str, Any]]:
        """Return chunks from the same document prioritizing logical blocks."""
        if not reference_chunk:
            return []

        limit = max(1, min(limit, self.max_chunks_per_source))
        collected: List[Dict[str, Any]] = []
        collected_keys = set()

        def add_chunk(chunk: Dict[str, Any]) -> None:
            if not chunk:
                return
            identifier = self._get_chunk_identifier(chunk) or id(chunk)
            if identifier in collected_keys:
                return
            collected.append(chunk)
            collected_keys.add(identifier)

        block_id = self._get_logical_block_id(reference_chunk)
        if block_id:
            same_block = [
                chunk for chunk in same_source_chunks
                if self._get_logical_block_id(chunk) == block_id
            ]
            same_block_sorted = sorted(same_block, key=self._get_chunk_position)
            for chunk in same_block_sorted:
                add_chunk(chunk)
                if len(collected) >= limit:
                    return collected

        add_chunk(reference_chunk)
        if len(collected) >= limit:
            return collected

        try:
            ref_index = same_source_chunks.index(reference_chunk)
        except ValueError:
            same_source_chunks = [reference_chunk] + same_source_chunks
            ref_index = 0

        forward_idx = ref_index + 1
        while forward_idx < len(same_source_chunks) and len(collected) < limit:
            add_chunk(same_source_chunks[forward_idx])
            forward_idx += 1

        backward_idx = ref_index - 1
        while backward_idx >= 0 and len(collected) < limit:
            add_chunk(same_source_chunks[backward_idx])
            backward_idx -= 1

        return collected

    def _determine_dynamic_limit(
        self,
        same_source_chunks: List[Dict[str, Any]],
        reference_chunk: Dict[str, Any]
    ) -> int:
        """
        Decide how many chunks to include based on score proximity and source dominance.
        """
        if not same_source_chunks:
            return self.base_chunks_per_source

        total_same_source = len(same_source_chunks)
        if total_same_source >= 10:
            return min(total_same_source, self.max_chunks_per_source)

        reference_raw_score = reference_chunk.get('score', 0)
        reference_score, reference_is_distance = self._normalize_similarity_score(reference_raw_score)
        close_chunks = 0

        for chunk in same_source_chunks:
            raw_score = chunk.get('score', 0)
            score, is_distance = self._normalize_similarity_score(raw_score)
            distance_close = (
                reference_is_distance
                and is_distance
                and abs(raw_score - reference_raw_score) <= self.chunk_distance_window
            )
            if abs(score - reference_score) <= self.chunk_score_window or distance_close:
                close_chunks += 1

        if close_chunks <= 1:
            limit = self.base_chunks_per_source
        else:
            limit = max(self.base_chunks_per_source, close_chunks)

        return min(limit, self.max_chunks_per_source)

    def _normalize_similarity_score(self, score: Optional[float]) -> Tuple[float, bool]:
        """
        Normalize raw vector score to similarity range [0,1].

        Returns tuple of (normalized_score, was_distance_metric)
        """
        if score is None:
            return 0.0, False

        if score > 1.0:
            normalized = 1.0 / (1.0 + score) if score > 0 else 0.0
            return normalized, True

        return max(0.0, min(1.0, score)), False

    def _get_source_identifier(self, chunk: Dict[str, Any]) -> str:
        """Create a stable identifier for a chunk's source document."""
        metadata = chunk.get('metadata', {}) if chunk else {}
        return (
            metadata.get('document_id')
            or metadata.get('source')
            or metadata.get('title')
            or metadata.get('file_path')
            or metadata.get('original_id')
            or chunk.get('chunk_id')
            or "unknown_source"
        )

    def _get_chunk_position(self, chunk: Dict[str, Any]) -> float:
        """Best-effort numeric position for sorting chunks from the same source."""
        metadata = chunk.get('metadata', {}) if chunk else {}
        candidate_keys = [
            'chunk_sequence',
            'chunk_index',
            'chunk_number',
            'chunk_id',
            'page_number',
            'order',
            'sequence'
        ]

        for key in candidate_keys:
            if key in metadata:
                value = metadata.get(key)
                parsed = self._parse_numeric(value)
                if parsed is not None:
                    return parsed

        fallback = self._parse_numeric(chunk.get('chunk_id'))
        return fallback if fallback is not None else 0

    def _parse_numeric(self, value: Any) -> Optional[float]:
        """Convert different value types into a comparable numeric position."""
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            digits = ''.join(ch for ch in value if ch.isdigit())
            if digits:
                try:
                    return float(digits)
                except ValueError:
                    return None
        return None

    def _combine_chunk_texts(self, chunks: List[Dict[str, Any]]) -> str:
        """Concatenate chunk texts while preserving order."""
        texts = []
        for chunk in chunks:
            text = chunk.get('text', '')
            if text:
                texts.append(text.strip())
        combined = "\n".join(texts).strip()
        return combined

    def _get_chunk_identifier(self, chunk: Dict[str, Any]) -> Optional[str]:
        if not chunk:
            return None
        metadata = chunk.get('metadata', {})
        candidates = [
            chunk.get('chunk_id'),
            metadata.get('chunk_id'),
            metadata.get('original_id')
        ]
        for candidate in candidates:
            if candidate is not None:
                return str(candidate)
        return None

    def _get_document_id(self, chunk: Dict[str, Any]) -> Optional[str]:
        if not chunk:
            return None
        metadata = chunk.get('metadata', {})
        if isinstance(metadata, dict):
            return metadata.get('document_id')
        return None

    def _fetch_additional_chunks_from_store(
        self,
        reference_chunk: Dict[str, Any],
        exclude_ids: Optional[set] = None
    ) -> List[Dict[str, Any]]:
        if not self.vector_store:
            return []
        document_id = self._get_document_id(reference_chunk)
        if not document_id:
            return []

        try:
            candidate_chunks = self.vector_store.get_chunks_by_document(
                document_id,
                limit=self.max_chunks_per_source * 3
            )
        except Exception as e:
            print(f"  ⚠️  Failed to fetch additional chunks from store: {e}")
            return []

        exclude_ids = exclude_ids or set()
        filtered = []
        for chunk in candidate_chunks:
            chunk_id = self._get_chunk_identifier(chunk)
            if chunk_id and chunk_id in exclude_ids:
                continue
            filtered.append(chunk)
            if len(filtered) >= self.max_chunks_per_source:
                break
        return filtered

    def _get_logical_block_id(self, chunk: Dict[str, Any]) -> Optional[str]:
        if not chunk:
            return None
        metadata = chunk.get('metadata', {})
        return metadata.get('logical_block_id')

    def _requires_additional_sections(self, text: str, metadata: Optional[Dict[str, Any]]) -> bool:
        """Detect if combined text is missing required sections based on metadata."""
        if not text:
            return True

        metadata = metadata or {}
        document_type = metadata.get('document_type')
        chunk_tags = metadata.get('chunk_tags') or []
        normalized = text.lower()

        if document_type == 'recipe' or 'recipe' in chunk_tags:
            has_ingredients = 'ingredients' in chunk_tags or 'ingredient' in normalized
            has_method = (
                'instructions' in chunk_tags or
                any(keyword in normalized for keyword in ["method", "instructions", "step ", "steps", "procedure"])
            )
            return not (has_ingredients and has_method)

        return False

    def get_answer(
        self,
        query: str,
        chunks: List[Dict[str, Any]],
        all_ranked_chunks: Optional[List[Dict[str, Any]]] = None,
        high_confidence_threshold: float = 0.9,
        medium_confidence_threshold: float = 0.7,
        request_context: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Dict[str, Any], bool]:
        """
        Get answer with exact source preservation.

        Decision tree:
        1. If top chunk score > 0.9 → Strategy A (direct return)
        2. If top chunk score 0.7-0.9 → Strategy B (LLM format only)
        3. If top chunk score < 0.7 → Strategy B with caution flag

        Args:
            query: User's question
            chunks: Retrieved and ranked chunks
            high_confidence_threshold: Threshold for Strategy A (default 0.9)
            medium_confidence_threshold: Threshold for Strategy B (default 0.7)

        Returns:
            Tuple of (answer, metadata, is_exact)
            - answer: The response text
            - metadata: Dict with source info, confidence, strategy used
            - is_exact: True if direct return (Strategy A), False if formatted (Strategy B)
        """
        if not chunks:
            return self._no_results_response()

        # Get best chunk (already ranked highest)
        top_chunk = chunks[0]
        source_pool = all_ranked_chunks if all_ranked_chunks else chunks
        chunk_with_context = self._prepare_chunk_with_context(top_chunk, source_pool)
        score = top_chunk.get('score', 0)
        normalized_score, was_distance = self._normalize_similarity_score(score)

        print(f"\n  🎯 Exact Source Preservation:")
        if was_distance:
            print(f"     Top chunk distance: {score:.3f} (normalized: {normalized_score:.3f})")
        else:
            print(f"     Top chunk score: {score:.3f} (normalized: {normalized_score:.3f})")

        use_strategy_a = normalized_score >= high_confidence_threshold
        use_strategy_b_medium = normalized_score >= medium_confidence_threshold

        # Strategy A: Direct return for high confidence
        if use_strategy_a:
            print(f"     Strategy: A (Direct Return - score ≥ {high_confidence_threshold})")
            return self._strategy_a_direct_return(query, chunk_with_context, request_context=request_context)

        # Strategy B: LLM formatting with exact content preservation
        elif use_strategy_b_medium:
            print(f"     Strategy: B (LLM Format Only - score ≥ {medium_confidence_threshold})")
            return self._strategy_b_llm_format_only(query, chunk_with_context, caution=False, request_context=request_context)

        # Low confidence: Use Strategy B with caution flag
        else:
            print(f"     Strategy: B with Caution (score < {medium_confidence_threshold})")
            return self._strategy_b_llm_format_only(query, chunk_with_context, caution=True, request_context=request_context)

    def _strategy_a_direct_return(
        self,
        query: str,
        chunk: Dict[str, Any],
        request_context: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Dict[str, Any], bool]:
        """
        Strategy A: Return chunk content DIRECTLY with no LLM modification.

        Used when relevance > 0.9 (very high confidence).

        Args:
            query: User's question
            chunk: Top-scoring chunk

        Returns:
            (answer, metadata, is_exact=True)
        """
        source_text = chunk.get('text', '').strip()
        
        # Clean citation artifacts but preserve content
        source_text = self._clean_citation_artifacts(source_text)
        
        # If source text is empty or too short after cleaning, something went wrong
        if not source_text or len(source_text.strip()) < 10:
            # Fall back to Strategy B to get a proper answer
            return self._strategy_b_llm_format_only(query, chunk, caution=False, request_context=request_context)

        # Simple friendly formatting (no LLM) - but don't add "Direct from Source" for WhatsApp
        # Just return the cleaned text directly
        answer = source_text

        # Don't add source citation for WhatsApp (it will be removed anyway)
        source_info = self._extract_source_info(chunk)

        metadata = {
            'strategy': 'A - Direct Return',
            'confidence': 'very_high',
            'score': chunk.get('score', 0),
            'source': source_info,
            'chunk_id': chunk.get('chunk_id'),
            'llm_used': False,
            'exact_match': True
        }

        if request_context and request_context.get("channel") == "whatsapp":
            self._log_whatsapp_llm_payload(
                request_context=request_context,
                payload={
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "channel": request_context.get("channel"),
                    "phone_number": request_context.get("phone_number"),
                    "session_id": request_context.get("session_id"),
                    "flow_id": request_context.get("flow_id"),
                    "node_id": request_context.get("node_id"),
                    "message_id": request_context.get("message_id"),
                    "rag_mode": "enhanced_exact_source",
                    "stage": "strategy_a_direct_return",
                    "user_question": query,
                    "chunk_metadata": chunk.get('metadata', {}),
                    "chunk_score": chunk.get('score'),
                    "chunk_id": chunk.get('chunk_id'),
                    "chunk_text": chunk.get('text')
                }
            )

        return answer, metadata, True

    def _strategy_b_llm_format_only(
        self,
        query: str,
        chunk: Dict[str, Any],
        caution: bool = False,
        request_context: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Dict[str, Any], bool]:
        """
        Strategy B: LLM formats text but preserves EXACT content.

        Two-stage process:
        1. Extract exact sentences from source
        2. LLM adds friendly formatting AROUND exact content

        Args:
            query: User's question
            chunk: Top-scoring chunk
            caution: If True, add disclaimer about confidence

        Returns:
            (answer, metadata, is_exact=False)
        """
        source_text = chunk.get('text', '').strip()
        
        # Clean citation artifacts but preserve content
        source_text = self._clean_citation_artifacts(source_text)
        
        source_info = self._extract_source_info(chunk)

        # Create constrained prompt for LLM
        whatsapp_mode = request_context and request_context.get("channel") == "whatsapp"
        if whatsapp_mode:
            system_prompt = """You are a WhatsApp responder. Return ONLY the relevant sentences from the source text, in order, with minimal formatting. 
- Do not add greetings, explanations, or closings.
- Do not add emojis or sources.
- Break into short lines if needed for readability on a phone.
- Use exactly the words from the source; no paraphrasing."""
        else:
            system_prompt = """You are LynxAI's Virtual EA Coach presenting exact information from source documents.

**CRITICAL RULES - MUST FOLLOW:**

1. **EXACT WORDS ONLY:** Use the EXACT words, phrases, and sentences from the source
   - DO NOT paraphrase
   - DO NOT rephrase
   - DO NOT change word order
   - DO NOT add synonyms

2. **ALLOWED ADDITIONS (ONLY):**
   ✅ Friendly greeting (e.g., "Here's what I found...")
   ✅ Formatting: bullets, numbering, headers, bold/italic
   ✅ Emojis for friendliness
   ✅ Friendly closing (e.g., "Hope this helps!")
   ✅ Source citation

3. **FORBIDDEN ACTIONS:**
   ❌ Changing source words
   ❌ Paraphrasing content
   ❌ Adding external information not in source
   ❌ Combining with other knowledge
   ❌ Interpreting or explaining beyond source text

**Your task:** Present the source text in a friendly, well-formatted way while keeping 100% of the original words."""

        if whatsapp_mode:
            user_prompt = f"""Source text:
{source_text}

Instructions:
- Answer the user's question: "{query}"
- Use only the wording provided above.
- Respond with a concise paragraph or short bullet list suited for WhatsApp.
- Do not add greetings, citations, or extra commentary."""
        else:
            user_prompt = f"""**User Question:** {query}

**Source Text (use EXACT words from this):**
{source_text}

**Instructions:**
1. Read the source text carefully
2. Present it in a friendly, formatted way
3. Use ONLY the exact words from the source text
4. Add formatting (bullets, headers, emojis) for readability
5. Add a source citation at the end

Present the information now:"""

        if request_context and request_context.get("channel") == "whatsapp":
            self._log_whatsapp_llm_payload(
                request_context=request_context,
                payload={
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "channel": request_context.get("channel"),
                    "phone_number": request_context.get("phone_number"),
                    "session_id": request_context.get("session_id"),
                    "flow_id": request_context.get("flow_id"),
                    "node_id": request_context.get("node_id"),
                    "message_id": request_context.get("message_id"),
                    "rag_mode": "enhanced_exact_source",
                    "stage": "strategy_b_llm_format",
                    "user_question": query,
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "chunk_metadata": chunk.get('metadata', {}),
                    "chunk_score": chunk.get('score'),
                    "chunk_id": chunk.get('chunk_id'),
                    "chunk_text": chunk.get('text'),
                    "caution": caution
                }
            )

        try:
            # Call LLM with constrained prompt
            formatted_answer = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.2,  # Low temperature for consistency
                max_tokens=1000
            )

            # Add caution disclaimer if needed
            if caution and not whatsapp_mode:
                formatted_answer += "\n\n⚠️ *Note: This answer is based on the closest available match. Please verify if this fully addresses your question.*"

            # Verify faithfulness (basic check)
            faithfulness_score = self._verify_faithfulness(formatted_answer, source_text)

            metadata = {
                'strategy': 'B - LLM Format Only',
                'confidence': 'medium' if not caution else 'low',
                'score': chunk.get('score', 0),
                'source': source_info,
                'chunk_id': chunk.get('chunk_id'),
                'llm_used': True,
                'exact_match': False,
                'faithfulness_score': faithfulness_score,
                'caution': caution
            }

            return formatted_answer, metadata, False

        except Exception as e:
            print(f"  ⚠️  LLM formatting failed: {e}")
            print("  → Falling back to Strategy A (direct return)")
            return self._strategy_a_direct_return(query, chunk, request_context=request_context)

    def _log_whatsapp_llm_payload(self, request_context: Optional[Dict[str, Any]], payload: Dict[str, Any]) -> None:
        """Log payloads for WhatsApp-triggered LLM calls within the exact source service."""
        if not request_context or request_context.get("channel") != "whatsapp":
            return
        try:
            log_whatsapp_llm_request(payload)
        except Exception as e:
            print(f"  ⚠️  Failed to log WhatsApp payload: {e}")

    def _verify_faithfulness(
        self,
        answer: str,
        source_text: str
    ) -> float:
        """
        Verify that answer preserves source content faithfully.

        Basic check: Calculate percentage of source words present in answer.

        Args:
            answer: Generated answer
            source_text: Original source text

        Returns:
            Faithfulness score (0-1), where 1 = perfect preservation
        """
        # Extract words from source (lowercase, alphanumeric only)
        source_words = set(re.findall(r'\b\w+\b', source_text.lower()))

        # Extract words from answer
        answer_words = set(re.findall(r'\b\w+\b', answer.lower()))

        # Calculate overlap
        if not source_words:
            return 1.0

        overlap = len(source_words.intersection(answer_words))
        faithfulness = overlap / len(source_words)

        if faithfulness < 0.8:
            print(f"  ⚠️  Faithfulness check: {faithfulness:.2f} (may have paraphrasing)")
        else:
            print(f"  ✓ Faithfulness check: {faithfulness:.2f} (good preservation)")

        return faithfulness

    def _extract_source_info(self, chunk: Dict[str, Any]) -> str:
        """
        Extract source citation information from chunk metadata.

        Args:
            chunk: Chunk with metadata

        Returns:
            Human-readable source citation
        """
        metadata = chunk.get('metadata', {})

        # Try different metadata fields
        if 'source_file' in metadata:
            return metadata['source_file']
        elif 'source' in metadata:
            return metadata['source']
        elif 'file_name' in metadata:
            return metadata['file_name']
        elif 'document_name' in metadata:
            return metadata['document_name']
        elif 'title' in metadata:
            return metadata['title']
        else:
            return "Internal Knowledge Base"

    def _no_results_response(self) -> Tuple[str, Dict[str, Any], bool]:
        """
        Response when no chunks are found.

        Returns:
            (answer, metadata, is_exact)
        """
        answer = """I couldn't find any relevant information in the knowledge base for your question.

Could you please:
- Rephrase your question
- Provide more specific details
- Check if the information exists in the system

I'm here to help! 😊"""

        metadata = {
            'strategy': 'No Results',
            'confidence': 'none',
            'score': 0.0,
            'source': None,
            'llm_used': False,
            'exact_match': False
        }

        return answer, metadata, False


# Example usage and testing
if __name__ == "__main__":
    print("\n" + "="*80)
    print("EXACT SOURCE PRESERVATION SERVICE TEST")
    print("="*80)

    # Mock LLM service for testing
    class MockLLMService:
        def generate_response(self, system_prompt, user_prompt, temperature=0.3, max_tokens=500):
            # Mock response that formats but preserves content
            return """Here's the information from the source:

**EOD Report Components:**
- Completed tasks
- Pending items
- Blockers

The EOD report should include completed tasks, pending items, and blockers.

Hope this helps! 😊

📚 Source: EOD Guide"""

    # Initialize service with mock LLM
    mock_llm = MockLLMService()
    exact_source_service = ExactSourceService(mock_llm)

    # Test chunks with different confidence levels
    test_chunks_high = [{
        'chunk_id': '1',
        'text': 'The EOD report should include completed tasks, pending items, and blockers. Submit by 5 PM daily.',
        'score': 0.95,  # High confidence
        'metadata': {'source_file': 'EOD_Guide.pdf'}
    }]

    test_chunks_medium = [{
        'chunk_id': '2',
        'text': 'SOP template provides structured format for documenting standard operating procedures.',
        'score': 0.80,  # Medium confidence
        'metadata': {'source_file': 'SOP_Template.pdf'}
    }]

    test_chunks_low = [{
        'chunk_id': '3',
        'text': 'Bio template helps create professional biographies.',
        'score': 0.65,  # Low confidence
        'metadata': {'source_file': 'Bio_Template.pdf'}
    }]

    # Test 1: High confidence (Strategy A - Direct Return)
    print("\n--- Test 1: High Confidence (Score 0.95) ---")
    answer1, metadata1, is_exact1 = exact_source_service.get_answer(
        "How do I write an EOD report?",
        test_chunks_high
    )
    print(f"\nStrategy Used: {metadata1['strategy']}")
    print(f"Exact Match: {is_exact1}")
    print(f"LLM Used: {metadata1['llm_used']}")
    print(f"\nAnswer Preview:\n{answer1[:150]}...")

    # Test 2: Medium confidence (Strategy B - LLM Format)
    print("\n--- Test 2: Medium Confidence (Score 0.80) ---")
    answer2, metadata2, is_exact2 = exact_source_service.get_answer(
        "What is the SOP template?",
        test_chunks_medium
    )
    print(f"\nStrategy Used: {metadata2['strategy']}")
    print(f"Exact Match: {is_exact2}")
    print(f"LLM Used: {metadata2['llm_used']}")
    print(f"Faithfulness Score: {metadata2.get('faithfulness_score', 'N/A'):.2f}")
    print(f"\nAnswer Preview:\n{answer2[:200]}...")

    # Test 3: Low confidence (Strategy B with Caution)
    print("\n--- Test 3: Low Confidence (Score 0.65) ---")
    answer3, metadata3, is_exact3 = exact_source_service.get_answer(
        "Tell me about the bio template",
        test_chunks_low
    )
    print(f"\nStrategy Used: {metadata3['strategy']}")
    print(f"Caution Flag: {metadata3.get('caution', False)}")
    print(f"Confidence: {metadata3['confidence']}")

    # Test 4: No results
    print("\n--- Test 4: No Results ---")
    answer4, metadata4, is_exact4 = exact_source_service.get_answer(
        "What is quantum computing?",
        []
    )
    print(f"\nStrategy Used: {metadata4['strategy']}")
    print(f"\nAnswer Preview:\n{answer4[:100]}...")

    print("\n" + "="*80)
    print("✓ Exact Source Preservation Service test complete!")
    print("="*80)
    print("\n📊 Summary:")
    print("   - Strategy A: Direct return for high confidence (≥0.9)")
    print("   - Strategy B: LLM format only for medium confidence (0.7-0.9)")
    print("   - Strategy B + Caution: For low confidence (<0.7)")
    print("   - Faithfulness verification checks content preservation")
    print("="*80)
