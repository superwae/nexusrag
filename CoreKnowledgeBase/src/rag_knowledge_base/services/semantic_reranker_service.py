"""
Semantic Reranker Service

Uses cross-encoder models to rerank retrieved chunks for better relevance.
Cross-encoders jointly embed the query and document for more accurate scoring.
"""

import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from typing import List, Dict, Any, Tuple
from sentence_transformers import CrossEncoder


class SemanticRerankerService:
    """
    Semantic reranking using cross-encoder models.

    Cross-encoders are more accurate than bi-encoders (used in initial retrieval)
    because they jointly encode query and document pairs.

    Model: ms-marco-MiniLM-L-12-v2
    - Trained on MS MARCO passage ranking dataset
    - Fast and accurate for reranking tasks
    """

    def __init__(self, model_name: str = 'cross-encoder/ms-marco-MiniLM-L-12-v2'):
        """
        Initialize reranker with a cross-encoder model.

        Args:
            model_name: Hugging Face model name for cross-encoder
        """
        print(f"🤖 Loading reranker model: {model_name}...")
        try:
            self.model = CrossEncoder(model_name)
            print(f"✓ Reranker model loaded successfully")
        except Exception as e:
            print(f"⚠️  Error loading reranker model: {e}")
            self.model = None

    def rerank(
        self,
        query: str,
        chunks: List[Dict[str, Any]],
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Rerank chunks by relevance to query using cross-encoder.

        Args:
            query: Search query
            chunks: List of retrieved chunks to rerank
            top_k: Number of top results to return

        Returns:
            Top-k chunks sorted by reranker score
        """
        if not self.model:
            print("⚠️  Reranker model not loaded, returning original results")
            return chunks[:top_k]

        if not chunks:
            return []

        # Create query-document pairs
        pairs = []
        for chunk in chunks:
            text = chunk.get('text', '')
            pairs.append([query, text])

        # Get reranker scores
        try:
            scores = self.model.predict(pairs)
        except Exception as e:
            print(f"⚠️  Reranking failed: {e}")
            return chunks[:top_k]

        # Attach scores to chunks
        for i, chunk in enumerate(chunks):
            chunk['reranker_score'] = float(scores[i])
            # Keep original score for reference
            if 'score' in chunk:
                chunk['original_score'] = chunk['score']
            chunk['score'] = chunk['reranker_score']  # Use reranker score as primary

        # Sort by reranker score (descending)
        reranked = sorted(chunks, key=lambda x: x['reranker_score'], reverse=True)

        return reranked[:top_k]

    def batch_rerank(
        self,
        query: str,
        chunk_batches: List[List[Dict[str, Any]]],
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Rerank multiple batches of chunks efficiently.

        Args:
            query: Search query
            chunk_batches: List of chunk batches
            top_k: Number of top results to return overall

        Returns:
            Top-k chunks from all batches
        """
        all_reranked = []

        for i, batch in enumerate(chunk_batches):
            print(f"  Reranking batch {i+1}/{len(chunk_batches)}...")
            reranked_batch = self.rerank(query, batch, top_k=len(batch))
            all_reranked.extend(reranked_batch)

        # Final sort and top-k selection
        all_reranked.sort(key=lambda x: x.get('reranker_score', 0), reverse=True)

        return all_reranked[:top_k]

    def get_relevance_score(self, query: str, text: str) -> float:
        """
        Get relevance score for a single query-text pair.

        Args:
            query: Query string
            text: Document text

        Returns:
            Relevance score (0-1 range typically)
        """
        if not self.model:
            return 0.0

        try:
            score = self.model.predict([[query, text]])
            return float(score[0])
        except Exception as e:
            print(f"⚠️  Error getting relevance score: {e}")
            return 0.0


# Example usage and testing
if __name__ == "__main__":
    print("\n" + "="*80)
    print("SEMANTIC RERANKER SERVICE TEST")
    print("="*80)

    # Initialize reranker (will download model on first run)
    reranker = SemanticRerankerService()

    # Test chunks
    query = "How do I write an EOD report?"

    test_chunks = [
        {
            'text': 'The SOP template provides structure for documenting procedures.',
            'metadata': {'source': 'sop_guide.pdf'},
            'score': 0.75
        },
        {
            'text': 'EOD reports should include completed tasks, pending items, and next day priorities. Use clear formatting.',
            'metadata': {'source': 'eod_guide.pdf'},
            'score': 0.72
        },
        {
            'text': 'Bio templates help create professional biographies.',
            'metadata': {'source': 'bio_template.pdf'},
            'score': 0.68
        }
    ]

    print(f"\n🔍 Query: \"{query}\"")
    print(f"📝 Reranking {len(test_chunks)} chunks...\n")

    # Rerank
    reranked = reranker.rerank(query, test_chunks, top_k=3)

    # Display results
    print("📊 Reranked Results:")
    for i, chunk in enumerate(reranked, 1):
        print(f"\n  [{i}] Reranker Score: {chunk['reranker_score']:.3f} (Original: {chunk['original_score']:.3f})")
        print(f"      Text: {chunk['text'][:80]}...")
        print(f"      Source: {chunk['metadata']['source']}")

    print("\n" + "="*80)
    print("✓ Semantic Reranker Service test complete!")
    print("="*80)
