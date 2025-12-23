"""
Hybrid Retrieval Service

Combines semantic (vector) search and keyword (BM25) search using
Reciprocal Rank Fusion (RRF) to get the best of both worlds.
"""

import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from typing import List, Dict, Any, Tuple
from collections import defaultdict


class HybridRetrievalService:
    """
    Hybrid search combining semantic and keyword search with RRF.

    Uses Reciprocal Rank Fusion (RRF) to merge results from:
    - Semantic search (vector similarity)
    - Keyword search (BM25)

    RRF Formula: score = Σ(1 / (k + rank_i))
    where k is a constant (typically 60) and rank_i is the rank in each list
    """

    def __init__(self, vector_store, bm25_service, embedding_service):
        """
        Initialize hybrid retrieval service.

        Args:
            vector_store: Vector store for semantic search
            bm25_service: BM25 service for keyword search
            embedding_service: Service to generate query embeddings
        """
        self.vector_store = vector_store
        self.bm25_service = bm25_service
        self.embedding_service = embedding_service

    def hybrid_search(
        self,
        query: str,
        top_k: int = 10,
        semantic_weight: float = 0.5,
        keyword_weight: float = 0.5,
        rrf_k: int = 60
    ) -> List[Dict[str, Any]]:
        """
        Perform hybrid search combining semantic and keyword search.

        Args:
            query: Search query string
            top_k: Number of final results to return
            semantic_weight: Weight for semantic search (0-1)
            keyword_weight: Weight for keyword search (0-1)
            rrf_k: Constant for RRF formula (typically 60)

        Returns:
            List of top-k results with combined scores
        """
        # Retrieve more results from each method to ensure good coverage
        retrieval_k = top_k * 2

        # 1. Semantic (Vector) Search
        print(f"  🔍 Performing semantic search (top {retrieval_k})...")
        try:
            query_embedding = self.embedding_service.generate_embedding(query)
            semantic_results = self.vector_store.search(query_embedding, top_k=retrieval_k)
        except Exception as e:
            print(f"  ⚠️  Semantic search failed: {e}")
            semantic_results = []

        # 2. Keyword (BM25) Search
        print(f"  🔑 Performing keyword search (top {retrieval_k})...")
        try:
            keyword_results = self.bm25_service.search(query, top_k=retrieval_k)
        except Exception as e:
            print(f"  ⚠️  Keyword search failed: {e}")
            keyword_results = []

        # 3. Reciprocal Rank Fusion (RRF)
        print(f"  🔀 Merging results with Reciprocal Rank Fusion...")
        merged_results = self._reciprocal_rank_fusion(
            semantic_results,
            keyword_results,
            semantic_weight,
            keyword_weight,
            rrf_k
        )

        # 4. Deduplicate and return top-k
        final_results = self._deduplicate_results(merged_results)[:top_k]

        print(f"  ✓ Hybrid search complete: {len(final_results)} results")
        return final_results

    def _reciprocal_rank_fusion(
        self,
        semantic_results: List[Dict],
        keyword_results: List[Dict],
        semantic_weight: float,
        keyword_weight: float,
        k: int = 60
    ) -> List[Dict[str, Any]]:
        """
        Merge results using Reciprocal Rank Fusion (RRF).

        RRF Formula: score(doc) = Σ(weight / (k + rank))

        Args:
            semantic_results: Results from semantic search
            keyword_results: Results from keyword search
            semantic_weight: Weight for semantic results
            keyword_weight: Weight for keyword results
            k: Constant for RRF (typical value: 60)

        Returns:
            Merged and ranked results
        """
        # Store scores for each unique chunk
        chunk_scores = defaultdict(lambda: {
            'rrf_score': 0.0,
            'semantic_score': 0.0,
            'keyword_score': 0.0,
            'text': None,
            'metadata': None
        })

        # Process semantic results
        for rank, result in enumerate(semantic_results, start=1):
            chunk_id = self._get_chunk_id(result)
            rrf_contribution = semantic_weight / (k + rank)

            chunk_scores[chunk_id]['rrf_score'] += rrf_contribution
            chunk_scores[chunk_id]['semantic_score'] = result.get('score', 0)
            chunk_scores[chunk_id]['text'] = result.get('text', '')
            chunk_scores[chunk_id]['metadata'] = result.get('metadata', {})

        # Process keyword results
        for rank, result in enumerate(keyword_results, start=1):
            chunk_id = self._get_chunk_id(result)
            rrf_contribution = keyword_weight / (k + rank)

            chunk_scores[chunk_id]['rrf_score'] += rrf_contribution
            chunk_scores[chunk_id]['keyword_score'] = result.get('score', 0)

            # If this chunk wasn't in semantic results, add its text/metadata
            if chunk_scores[chunk_id]['text'] is None:
                chunk_scores[chunk_id]['text'] = result.get('text', '')
                chunk_scores[chunk_id]['metadata'] = result.get('metadata', {})

        # Convert to list and sort by RRF score
        merged = []
        for chunk_id, scores in chunk_scores.items():
            merged.append({
                'chunk_id': chunk_id,
                'text': scores['text'],
                'metadata': scores['metadata'],
                'score': scores['rrf_score'],
                'semantic_score': scores['semantic_score'],
                'keyword_score': scores['keyword_score'],
                'score_type': 'rrf'  # Reciprocal Rank Fusion
            })

        # Sort by RRF score (descending)
        merged.sort(key=lambda x: x['score'], reverse=True)

        return merged

    def _get_chunk_id(self, result: Dict) -> str:
        """
        Extract a unique identifier for a chunk.

        Args:
            result: Search result dict

        Returns:
            Unique chunk identifier
        """
        # Try different ID fields
        if 'chunk_id' in result:
            return str(result['chunk_id'])
        elif 'id' in result:
            return str(result['id'])
        elif 'metadata' in result and 'id' in result['metadata']:
            return str(result['metadata']['id'])
        else:
            # Fall back to hash of text (not ideal but works)
            return str(hash(result.get('text', '')))

    def _deduplicate_results(self, results: List[Dict]) -> List[Dict]:
        """
        Remove duplicate chunks from results.

        Args:
            results: List of search results

        Returns:
            Deduplicated results
        """
        seen_ids = set()
        deduplicated = []

        for result in results:
            chunk_id = result.get('chunk_id')
            if chunk_id not in seen_ids:
                seen_ids.add(chunk_id)
                deduplicated.append(result)

        return deduplicated

    def get_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the hybrid retrieval service.

        Returns:
            Dictionary with service statistics
        """
        bm25_stats = self.bm25_service.get_index_stats()
        vector_stats = self.vector_store.get_stats()

        return {
            'bm25_documents': bm25_stats.get('total_documents', 0),
            'vector_documents': vector_stats.get('total_vector_count', 0) if vector_stats else 0,
            'indexes_aligned': bm25_stats.get('total_documents', 0) == (
                vector_stats.get('total_vector_count', 0) if vector_stats else 0
            )
        }


# Example usage and testing
if __name__ == "__main__":
    print("\n" + "="*80)
    print("HYBRID RETRIEVAL SERVICE TEST")
    print("="*80)
    print("\nNote: This test requires a working vector store and embedding service.")
    print("Run this in the context of the full RAG system for actual testing.")
    print("\n" + "="*80)
    print("✓ Hybrid Retrieval Service module loaded successfully")
    print("="*80)
