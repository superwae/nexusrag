"""
Base abstract class for vector database adapters.
All database implementations must inherit from this class.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Tuple


class VectorDatabaseAdapter(ABC):
    """Abstract base class for vector database operations."""
    
    @abstractmethod
    def __init__(self, config: Dict[str, Any]):
        """Initialize the database adapter with configuration."""
        pass
    
    @abstractmethod
    def create_index(self, name: str, dimension: int, metric: str = "cosine") -> bool:
        """
        Create a new index/collection in the database.
        
        Args:
            name: Name of the index/collection
            dimension: Dimension of vectors
            metric: Distance metric (cosine, euclidean, etc.)
            
        Returns:
            bool: True if successful, False otherwise
        """
        pass
    
    @abstractmethod
    def delete_index(self, name: str) -> bool:
        """
        Delete an existing index/collection.
        
        Args:
            name: Name of the index/collection to delete
            
        Returns:
            bool: True if successful, False otherwise
        """
        pass
    
    @abstractmethod
    def upsert_vectors(self, vectors: List[Dict[str, Any]]) -> bool:
        """
        Insert or update vectors in the database.
        
        Args:
            vectors: List of dicts containing 'id', 'values', and 'metadata'
            
        Returns:
            bool: True if successful, False otherwise
        """
        pass
    
    @abstractmethod
    def query(self, 
              vector: List[float], 
              top_k: int = 5, 
              include_metadata: bool = True,
              filter: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Query the database for similar vectors.
        
        Args:
            vector: Query vector
            top_k: Number of results to return
            include_metadata: Whether to include metadata in results
            filter: Optional filter conditions
            
        Returns:
            Dict containing 'matches' with results
        """
        pass
    
    @abstractmethod
    def get_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the index/collection.
        
        Returns:
            Dict containing stats like vector count, dimension, etc.
        """
        pass
    
    @abstractmethod
    def describe_index_stats(self) -> Dict[str, Any]:
        """
        Get detailed index statistics (for compatibility with existing code).
        
        Returns:
            Dict containing stats with 'total_vector_count' key
        """
        pass
    
    @abstractmethod
    def delete_by_filter(self, filter: Dict[str, Any]) -> int:
        """
        Delete vectors matching the given filter.
        
        Args:
            filter: Filter conditions to match vectors for deletion
            
        Returns:
            int: Number of vectors deleted
        """
        pass
