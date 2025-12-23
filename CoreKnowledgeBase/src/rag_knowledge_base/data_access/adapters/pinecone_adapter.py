"""
Pinecone adapter implementation.
Wraps Pinecone client to conform to VectorDatabaseAdapter interface.
"""

import time
from typing import List, Dict, Any, Optional
from pinecone import Pinecone, ServerlessSpec
from .base import VectorDatabaseAdapter


class PineconeAdapter(VectorDatabaseAdapter):
    """Adapter for Pinecone vector database."""
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize Pinecone client with configuration."""
        self.api_key = config.get("api_key")
        self.environment = config.get("environment", "us-east-1")
        self.index_name = config.get("index_name", "tech-corps-docs")
        
        # Initialize Pinecone client
        self.client = Pinecone(api_key=self.api_key)
        self.index = None
        
        # Try to connect to existing index
        try:
            self.index = self.client.Index(self.index_name)
            print(f"[OK] Connected to Pinecone index '{self.index_name}'")
        except Exception as e:
            print(f"[WARNING] Pinecone index '{self.index_name}' not found. Will create when needed.")
    
    def create_index(self, name: str, dimension: int, metric: str = "cosine") -> bool:
        """Create a new Pinecone index."""
        try:
            # Delete existing index if it exists
            try:
                self.client.delete_index(name)
                print(f"Deleted existing index: {name}")
                time.sleep(10)  # Wait for deletion
            except:
                pass
            
            # Create new index
            self.client.create_index(
                name=name,
                dimension=dimension,
                metric=metric,
                spec=ServerlessSpec(
                    cloud="aws",
                    region=self.environment.split('-aws')[0] if '-aws' in self.environment else self.environment
                )
            )
            print(f"Created Pinecone index: {name}")
            time.sleep(10)  # Wait for index to be ready
            
            # Connect to the new index
            self.index = self.client.Index(name)
            self.index_name = name
            return True
            
        except Exception as e:
            print(f"Error creating Pinecone index: {e}")
            return False
    
    def delete_index(self, name: str) -> bool:
        """Delete a Pinecone index."""
        try:
            self.client.delete_index(name)
            print(f"Deleted Pinecone index: {name}")
            return True
        except Exception as e:
            print(f"Error deleting Pinecone index: {e}")
            return False
    
    def upsert_vectors(self, vectors: List[Dict[str, Any]]) -> bool:
        """Insert or update vectors in Pinecone."""
        try:
            if not self.index:
                self.index = self.client.Index(self.index_name)
            
            # Format vectors for Pinecone
            pinecone_vectors = []
            for vec in vectors:
                pinecone_vec = {
                    "id": vec["id"],
                    "values": vec["values"],
                    "metadata": vec.get("metadata", {})
                }
                pinecone_vectors.append(pinecone_vec)
            
            # Upsert to Pinecone
            self.index.upsert(vectors=pinecone_vectors)
            return True

        except Exception as e:
            print(f"Error upserting vectors to Pinecone: {e}")
            # Re-raise so calling code can handle the failure and return an appropriate HTTP error
            raise
    
    def query(self, 
              vector: List[float], 
              top_k: int = 10, 
              include_metadata: bool = True,
              filter: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Query Pinecone for similar vectors."""
        try:
            if not self.index:
                self.index = self.client.Index(self.index_name)
            
            # Query Pinecone
            results = self.index.query(
                vector=vector,
                top_k=top_k,
                include_metadata=include_metadata,
                filter=filter
            )
            
            return results

        except Exception as e:
            print(f"Error querying Pinecone: {e}")
            raise
    
    def get_stats(self) -> Dict[str, Any]:
        """Get Pinecone index statistics."""
        try:
            # Try to connect to the index if not already connected
            if not self.index:
                try:
                    self.index = self.client.Index(self.index_name)
                except Exception as e:
                    print(f"Cannot connect to Pinecone index '{self.index_name}': {e}")
                    return {"total_vector_count": 0, "dimension": 0}
            
            # Get stats from the index
            stats_obj = self.index.describe_index_stats()
            
            # Convert Pinecone stats object to plain dict for JSON serialization
            stats = {
                "total_vector_count": getattr(stats_obj, 'total_vector_count', 0),
                "dimension": getattr(stats_obj, 'dimension', 0),
                "index_fullness": getattr(stats_obj, 'index_fullness', 0),
                "namespaces": {}
            }
            
            # Add namespace info if available
            if hasattr(stats_obj, 'namespaces') and stats_obj.namespaces:
                for ns_name, ns_data in stats_obj.namespaces.items():
                    stats["namespaces"][ns_name] = {
                        "vector_count": getattr(ns_data, 'vector_count', 0)
                    }
            
            return stats
            
        except Exception as e:
            print(f"Error getting Pinecone stats: {e}")
            import traceback
            traceback.print_exc()
            raise
    
    def describe_index_stats(self) -> Dict[str, Any]:
        """Get detailed index statistics (for compatibility)."""
        return self.get_stats()
    
    def delete_by_filter(self, filter: Dict[str, Any]) -> int:
        """Delete vectors matching the given filter."""
        try:
            if not self.index:
                self.index = self.client.Index(self.index_name)
            
            # Get current stats to calculate deleted count
            stats_before = self.get_stats()
            count_before = stats_before.get('total_vector_count', 0)
            
            # Delete vectors matching the filter
            self.index.delete(filter=filter)
            
            # Wait a bit for deletion to propagate
            time.sleep(2)
            
            # Get stats after deletion
            stats_after = self.get_stats()
            count_after = stats_after.get('total_vector_count', 0)
            
            deleted_count = count_before - count_after
            return max(0, deleted_count)  # Ensure non-negative

        except Exception as e:
            print(f"Error deleting vectors from Pinecone: {e}")
            raise
