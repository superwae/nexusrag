"""
BM25 Keyword Search Service

Implements BM25 (Best Matching 25) algorithm for keyword-based search
to complement semantic vector search in the enhanced RAG system.
"""

import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from typing import List, Dict, Any, Optional
from rank_bm25 import BM25Okapi
import numpy as np


class BM25SearchService:
    """
    BM25 keyword-based search service for exact keyword matching.

    BM25 (Best Matching 25) is a ranking function used to estimate
    the relevance of documents to a given search query based on
    keyword frequency and document length.
    """

    def __init__(self, vector_store=None):
        """
        Initialize BM25 search service.

        Args:
            vector_store: Optional vector store to load chunks from
        """
        self.bm25_index = None
        self.chunks = []
        self.chunk_metadata = []

        if vector_store:
            self._build_index_from_vector_store(vector_store)

    def _build_index_from_vector_store(self, vector_store):
        """
        Build BM25 index from chunks in vector store.

        Args:
            vector_store: Vector store containing chunks
        """
        print("🔍 Building BM25 keyword search index...")

        try:
            # Get all chunks from vector store
            all_chunks = vector_store.get_all_chunks_for_indexing()

            if not all_chunks:
                print("⚠️  No chunks found in vector store")
                return

            # Extract text and metadata
            self.chunks = []
            self.chunk_metadata = []

            for chunk in all_chunks:
                self.chunks.append(chunk.get('text', ''))
                self.chunk_metadata.append({
                    'id': chunk.get('id'),
                    'metadata': chunk.get('metadata', {})
                })

            # Tokenize chunks for BM25
            tokenized_chunks = [self._tokenize(chunk) for chunk in self.chunks]

            # Build BM25 index
            self.bm25_index = BM25Okapi(tokenized_chunks)

            print(f"✓ BM25 index built successfully ({len(self.chunks)} chunks)")

        except Exception as e:
            print(f"⚠️  Error building BM25 index: {e}")
            self.bm25_index = None

    def index_documents(self, documents: List[Dict[str, Any]]):
        """
        Manually index documents for BM25 search.

        Args:
            documents: List of documents with 'text', 'id', and 'metadata'
        """
        print(f"🔍 Indexing {len(documents)} documents for BM25 search...")

        self.chunks = []
        self.chunk_metadata = []

        for doc in documents:
            self.chunks.append(doc.get('text', ''))
            self.chunk_metadata.append({
                'id': doc.get('id'),
                'metadata': doc.get('metadata', {})
            })

        # Tokenize and build index
        tokenized_chunks = [self._tokenize(chunk) for chunk in self.chunks]
        self.bm25_index = BM25Okapi(tokenized_chunks)

        print(f"✓ BM25 index created ({len(self.chunks)} documents)")

    def search(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        """
        Search for documents using BM25 keyword matching.

        Args:
            query: Search query string
            top_k: Number of top results to return

        Returns:
            List of search results with text, metadata, and BM25 score
        """
        if not self.bm25_index or not self.chunks:
            print("⚠️  BM25 index not initialized")
            return []

        # Tokenize query
        tokenized_query = self._tokenize(query)

        # Get BM25 scores for all documents
        scores = self.bm25_index.get_scores(tokenized_query)

        # Get top-k results
        top_indices = np.argsort(scores)[::-1][:top_k]

        results = []
        for idx in top_indices:
            if scores[idx] > 0:  # Only include results with positive scores
                results.append({
                    'text': self.chunks[idx],
                    'metadata': self.chunk_metadata[idx]['metadata'],
                    'chunk_id': self.chunk_metadata[idx]['id'],
                    'score': float(scores[idx]),
                    'score_type': 'bm25'
                })

        return results

    def _tokenize(self, text: str) -> List[str]:
        """
        Tokenize text for BM25 indexing.

        Simple tokenization: lowercase and split on whitespace.

        Args:
            text: Text to tokenize

        Returns:
            List of tokens
        """
        # Simple tokenization: lowercase and split
        # For better results, could use NLTK or spaCy
        return text.lower().split()

    def update_index(self, new_documents: List[Dict[str, Any]]):
        """
        Update BM25 index with new documents.

        Args:
            new_documents: List of new documents to add
        """
        # Append new documents
        for doc in new_documents:
            self.chunks.append(doc.get('text', ''))
            self.chunk_metadata.append({
                'id': doc.get('id'),
                'metadata': doc.get('metadata', {})
            })

        # Rebuild index
        tokenized_chunks = [self._tokenize(chunk) for chunk in self.chunks]
        self.bm25_index = BM25Okapi(tokenized_chunks)

        print(f"✓ BM25 index updated ({len(self.chunks)} total documents)")

    def get_index_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the BM25 index.

        Returns:
            Dictionary with index statistics
        """
        return {
            'total_documents': len(self.chunks),
            'index_built': self.bm25_index is not None,
            'avg_document_length': np.mean([len(self._tokenize(chunk)) for chunk in self.chunks]) if self.chunks else 0
        }


# Example usage and testing
if __name__ == "__main__":
    # Test BM25 search service
    print("\n" + "="*80)
    print("BM25 SEARCH SERVICE TEST")
    print("="*80)

    # Sample documents
    test_docs = [
        {
            'id': '1',
            'text': 'How to write an EOD report for executive assistants. The EOD report should include completed tasks and pending items.',
            'metadata': {'source': 'eod_guide.pdf'}
        },
        {
            'id': '2',
            'text': 'The SOP template provides a structured format for documenting standard operating procedures.',
            'metadata': {'source': 'sop_template.pdf'}
        },
        {
            'id': '3',
            'text': 'Bio template helps you create professional biographies with consistent formatting.',
            'metadata': {'source': 'bio_template.pdf'}
        }
    ]

    # Initialize service
    bm25_service = BM25SearchService()
    bm25_service.index_documents(test_docs)

    # Test queries
    queries = [
        "EOD report",
        "SOP template",
        "biography format"
    ]

    for query in queries:
        print(f"\n🔍 Query: \"{query}\"")
        results = bm25_service.search(query, top_k=2)

        for i, result in enumerate(results, 1):
            print(f"  [{i}] Score: {result['score']:.3f}")
            print(f"      Text: {result['text'][:80]}...")
            print(f"      Source: {result['metadata']['source']}")

    # Stats
    stats = bm25_service.get_index_stats()
    print(f"\n📊 Index Stats:")
    print(f"   Total documents: {stats['total_documents']}")
    print(f"   Avg document length: {stats['avg_document_length']:.1f} tokens")

    print("\n" + "="*80)
    print("✓ BM25 Search Service test complete!")
    print("="*80)
