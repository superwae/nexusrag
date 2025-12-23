"""
Chunk Deduplication Service

Removes redundant and semantically similar chunks to ensure only the most
relevant and unique content is used for answer generation.

This addresses the user requirement: "exclude any other data talking about
same subject in other chunks" - ensuring single, best-match source is used.
"""

import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from typing import List, Dict, Any, Set
from collections import defaultdict
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np


class ChunkDeduplicationService:
    """
    Service to remove redundant and semantically similar chunks.

    Ensures only unique, most relevant chunks are used for answer generation,
    preventing the LLM from combining multiple similar sources.
    """

    def __init__(self, embedding_service=None):
        """
        Initialize chunk deduplication service.

        Args:
            embedding_service: Optional embedding service for semantic similarity
        """
        self.embedding_service = embedding_service

    def deduplicate_by_similarity(
        self,
        chunks: List[Dict[str, Any]],
        threshold: float = 0.85,
        keep_top_n: int = None
    ) -> List[Dict[str, Any]]:
        """
        Remove semantically similar chunks using cosine similarity.

        Algorithm:
        1. Calculate pairwise similarity between all chunks
        2. Group similar chunks (similarity > threshold)
        3. Keep only the highest-scored chunk from each group

        Args:
            chunks: List of chunks with text and scores
            threshold: Similarity threshold (0-1). Default 0.85
            keep_top_n: Optional limit on number of chunks to return

        Returns:
            Deduplicated list of chunks (highest score from each group)
        """
        if not chunks or len(chunks) <= 1:
            return chunks

        print(f"  🔍 Deduplicating {len(chunks)} chunks (threshold={threshold})...")

        # If no embedding service, fall back to exact text matching
        if not self.embedding_service:
            print("  ⚠️  No embedding service - using exact text deduplication")
            return self._deduplicate_by_text(chunks, keep_top_n)

        try:
            # Calculate semantic similarity matrix
            similarity_matrix = self._calculate_similarity_matrix(chunks)

            # Group similar chunks
            groups = self._group_similar_chunks(similarity_matrix, threshold)

            # Keep highest-scored chunk from each group
            deduplicated = self._select_best_from_groups(chunks, groups)

            # Apply top-n limit if specified
            if keep_top_n:
                deduplicated = deduplicated[:keep_top_n]

            removed_count = len(chunks) - len(deduplicated)
            print(f"  ✓ Removed {removed_count} similar chunks ({len(deduplicated)} remaining)")

            return deduplicated

        except Exception as e:
            print(f"  ⚠️  Deduplication failed: {e}")
            print("  → Falling back to original chunks")
            return chunks

    def deduplicate_by_text(
        self,
        chunks: List[Dict[str, Any]],
        keep_top_n: int = None
    ) -> List[Dict[str, Any]]:
        """
        Remove exact duplicate text chunks.

        Args:
            chunks: List of chunks
            keep_top_n: Optional limit on results

        Returns:
            Chunks with exact duplicates removed
        """
        return self._deduplicate_by_text(chunks, keep_top_n)

    def filter_by_source(
        self,
        chunks: List[Dict[str, Any]],
        keep_top_per_source: int = 1
    ) -> List[Dict[str, Any]]:
        """
        Limit number of chunks from the same source document.

        Ensures diversity across multiple source documents.

        Args:
            chunks: List of chunks with metadata
            keep_top_per_source: Max chunks to keep per source (default: 1)

        Returns:
            Filtered chunks with source diversity
        """
        if not chunks:
            return chunks

        print(f"  📚 Filtering by source (max {keep_top_per_source} per source)...")

        # Group chunks by source
        source_groups = defaultdict(list)

        for chunk in chunks:
            source = self._get_source_identifier(chunk)
            source_groups[source].append(chunk)

        # Keep top-scored chunks from each source
        filtered = []
        for source, source_chunks in source_groups.items():
            # Sort by score (descending)
            sorted_chunks = sorted(
                source_chunks,
                key=lambda x: x.get('score', 0),
                reverse=True
            )
            # Take top N from this source
            filtered.extend(sorted_chunks[:keep_top_per_source])

        # Re-sort by overall score
        filtered.sort(key=lambda x: x.get('score', 0), reverse=True)

        print(f"  ✓ Kept {len(filtered)} chunks from {len(source_groups)} sources")

        return filtered

    def get_best_single_chunk(
        self,
        chunks: List[Dict[str, Any]],
        min_score: float = 0.0
    ) -> Dict[str, Any]:
        """
        Get the single best chunk (highest score).

        Used for "exact source preservation" strategy when we want
        ONLY the top matching chunk, excluding all others.

        Args:
            chunks: List of chunks
            min_score: Minimum acceptable score

        Returns:
            Single best chunk, or None if no chunks meet threshold
        """
        if not chunks:
            return None

        # Sort by score descending
        sorted_chunks = sorted(
            chunks,
            key=lambda x: x.get('score', 0),
            reverse=True
        )

        best_chunk = sorted_chunks[0]

        if best_chunk.get('score', 0) >= min_score:
            print(f"  ✓ Selected best chunk (score: {best_chunk.get('score', 0):.3f})")
            return best_chunk
        else:
            print(f"  ⚠️  Best chunk score {best_chunk.get('score', 0):.3f} below threshold {min_score}")
            return None

    # ========== Private Methods ==========

    def _calculate_similarity_matrix(
        self,
        chunks: List[Dict[str, Any]]
    ) -> np.ndarray:
        """
        Calculate pairwise cosine similarity between chunks.

        Args:
            chunks: List of chunks with text

        Returns:
            Similarity matrix (n x n) where element [i,j] is similarity
            between chunk i and chunk j
        """
        # Generate embeddings for all chunks
        texts = [chunk.get('text', '') for chunk in chunks]
        embeddings = []

        for text in texts:
            try:
                embedding = self.embedding_service.generate_embedding(text)
                embeddings.append(embedding)
            except Exception as e:
                print(f"  ⚠️  Embedding generation failed: {e}")
                # Use zero vector as fallback
                embeddings.append([0.0] * 1536)  # Assuming 1536-dim embeddings

        # Calculate cosine similarity matrix
        embeddings_array = np.array(embeddings)
        similarity_matrix = cosine_similarity(embeddings_array)

        return similarity_matrix

    def _group_similar_chunks(
        self,
        similarity_matrix: np.ndarray,
        threshold: float
    ) -> List[Set[int]]:
        """
        Group chunks by similarity using connected components.

        Args:
            similarity_matrix: Pairwise similarity matrix
            threshold: Similarity threshold

        Returns:
            List of sets, where each set contains indices of similar chunks
        """
        n = len(similarity_matrix)
        visited = [False] * n
        groups = []

        def dfs(idx: int, group: Set[int]):
            """Depth-first search to find connected similar chunks."""
            visited[idx] = True
            group.add(idx)

            # Find all similar chunks
            for other_idx in range(n):
                if not visited[other_idx] and similarity_matrix[idx][other_idx] >= threshold:
                    dfs(other_idx, group)

        # Find all connected components
        for idx in range(n):
            if not visited[idx]:
                group = set()
                dfs(idx, group)
                groups.append(group)

        return groups

    def _select_best_from_groups(
        self,
        chunks: List[Dict[str, Any]],
        groups: List[Set[int]]
    ) -> List[Dict[str, Any]]:
        """
        Select highest-scored chunk from each similarity group.

        Args:
            chunks: Original chunks
            groups: Groups of similar chunk indices

        Returns:
            List with one chunk per group (the highest-scored one)
        """
        selected = []

        for group in groups:
            # Get chunks in this group
            group_chunks = [chunks[idx] for idx in group]

            # Find highest-scored chunk
            best_chunk = max(group_chunks, key=lambda x: x.get('score', 0))
            selected.append(best_chunk)

        # Sort by score (descending)
        selected.sort(key=lambda x: x.get('score', 0), reverse=True)

        return selected

    def _deduplicate_by_text(
        self,
        chunks: List[Dict[str, Any]],
        keep_top_n: int = None
    ) -> List[Dict[str, Any]]:
        """
        Remove chunks with exact duplicate text.

        Args:
            chunks: List of chunks
            keep_top_n: Optional limit

        Returns:
            Deduplicated chunks
        """
        seen_texts = set()
        deduplicated = []

        for chunk in chunks:
            text = chunk.get('text', '').strip()

            if text and text not in seen_texts:
                seen_texts.add(text)
                deduplicated.append(chunk)

        if keep_top_n:
            deduplicated = deduplicated[:keep_top_n]

        removed_count = len(chunks) - len(deduplicated)
        if removed_count > 0:
            print(f"  ✓ Removed {removed_count} exact duplicates ({len(deduplicated)} remaining)")

        return deduplicated

    def _get_source_identifier(self, chunk: Dict[str, Any]) -> str:
        """
        Extract source identifier from chunk metadata.

        Args:
            chunk: Chunk with metadata

        Returns:
            Source identifier string
        """
        metadata = chunk.get('metadata', {})

        # Try different metadata fields for source
        if 'source_file' in metadata:
            return metadata['source_file']
        elif 'source' in metadata:
            return metadata['source']
        elif 'file_name' in metadata:
            return metadata['file_name']
        elif 'document_id' in metadata:
            return metadata['document_id']
        else:
            # Fall back to chunk ID
            return chunk.get('chunk_id', 'unknown')


# Example usage and testing
if __name__ == "__main__":
    print("\n" + "="*80)
    print("CHUNK DEDUPLICATION SERVICE TEST")
    print("="*80)

    # Sample chunks with duplicates and similar content
    test_chunks = [
        {
            'chunk_id': '1',
            'text': 'The EOD report should include completed tasks, pending items, and blockers.',
            'score': 0.95,
            'metadata': {'source': 'eod_guide.pdf'}
        },
        {
            'chunk_id': '2',
            'text': 'The EOD report should include completed tasks, pending items, and blockers.',  # Exact duplicate
            'score': 0.90,
            'metadata': {'source': 'eod_template.pdf'}
        },
        {
            'chunk_id': '3',
            'text': 'EOD reports must contain finished work, upcoming tasks, and obstacles.',  # Similar
            'score': 0.85,
            'metadata': {'source': 'daily_reports.pdf'}
        },
        {
            'chunk_id': '4',
            'text': 'SOP templates provide structured documentation format.',  # Different
            'score': 0.75,
            'metadata': {'source': 'sop_guide.pdf'}
        },
        {
            'chunk_id': '5',
            'text': 'The SOP template helps create standard operating procedures.',  # Similar to 4
            'score': 0.70,
            'metadata': {'source': 'sop_template.pdf'}
        }
    ]

    # Initialize service (without embedding service for this test)
    dedup_service = ChunkDeduplicationService()

    print("\n📊 Original chunks: 5")
    print("   - 2 exact duplicates (chunks 1 & 2)")
    print("   - 2 pairs of similar content (chunks 1-3, chunks 4-5)")

    # Test 1: Exact text deduplication
    print("\n--- Test 1: Exact Text Deduplication ---")
    deduplicated_exact = dedup_service.deduplicate_by_text(test_chunks)
    print(f"Result: {len(deduplicated_exact)} chunks (removed exact duplicates)")

    # Test 2: Source filtering
    print("\n--- Test 2: Source Filtering (max 1 per source) ---")
    filtered_by_source = dedup_service.filter_by_source(test_chunks, keep_top_per_source=1)
    print(f"Result: {len(filtered_by_source)} chunks (one per source)")
    for chunk in filtered_by_source:
        print(f"  - {chunk['metadata']['source']} (score: {chunk['score']:.2f})")

    # Test 3: Get single best chunk
    print("\n--- Test 3: Get Best Single Chunk ---")
    best_chunk = dedup_service.get_best_single_chunk(test_chunks, min_score=0.8)
    if best_chunk:
        print(f"Best chunk: {best_chunk['chunk_id']} (score: {best_chunk['score']:.2f})")
        print(f"Text: {best_chunk['text'][:60]}...")

    print("\n" + "="*80)
    print("✓ Chunk Deduplication Service test complete!")
    print("="*80)
    print("\nNote: Semantic similarity deduplication requires embedding service.")
    print("Use deduplicate_by_similarity() with embedding_service for full functionality.")
    print("="*80)
