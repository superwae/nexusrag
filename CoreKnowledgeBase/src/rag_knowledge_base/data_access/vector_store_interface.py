"""
Vector store abstract interface
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional


class VectorStore(ABC):
    """Abstract base class for vector stores"""

    @abstractmethod
    def add_documents(self, texts: List[str], embeddings: List[List[float]], 
                     metadata: List[Dict[str, Any]]) -> int:
        """Add documents to the vector store"""
        pass

    @abstractmethod
    def search(self, query_embedding: List[float], top_k: int = 5) -> List[Dict[str, Any]]:
        """Search for similar documents"""
        pass

    @abstractmethod
    def get_stats(self) -> Optional[Dict[str, Any]]:
        """Get vector store statistics"""
        pass

    @abstractmethod
    def delete_all(self) -> bool:
        """Delete all documents from the vector store"""
        pass

    @abstractmethod
    def get_available_sources(self) -> List[str]:
        """Get list of unique document sources in the vector store"""
        pass

    @abstractmethod
    def search_by_source(self, query_embedding: List[float], source_filter: str, top_k: int = 10) -> List[Dict[str, Any]]:
        """Search for similar documents within a specific source document"""
        pass

    @abstractmethod
    def clear_index(self):
        """Clear the index/collection and return a structured result and HTTP status.

        Implementations should return a tuple: (result_dict, status_code)
        where result_dict contains keys like 'status', 'deleted', 'deleted_count', 'previous_count',
        'current_database', 'index_name'.
        """
        pass

    @abstractmethod
    def get_all_chunks_for_indexing(self) -> List[Dict[str, Any]]:
        """Get all chunks with text and metadata for BM25 keyword indexing.

        Required for building the BM25 keyword search index.

        Returns:
            List of dicts with structure:
            [
                {
                    'id': chunk_id,
                    'text': chunk_text,
                    'metadata': {...}
                },
                ...
            ]
        """
        pass

    @abstractmethod
    def get_chunk_by_id(self, chunk_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a specific chunk by its ID.

        Required for retrieving full chunk details after keyword search.

        Args:
            chunk_id: Unique identifier for the chunk

        Returns:
            Dict with structure:
            {
                'id': chunk_id,
                'text': chunk_text,
                'metadata': {...}
            }
            or None if not found
        """
        pass