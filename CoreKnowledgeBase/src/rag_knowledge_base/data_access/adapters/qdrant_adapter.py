"""
Qdrant adapter implementation.
Wraps Qdrant client to conform to VectorDatabaseAdapter interface.
"""

from typing import List, Dict, Any, Optional
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue
from .base import VectorDatabaseAdapter


class QdrantAdapter(VectorDatabaseAdapter):
    """Adapter for Qdrant vector database."""
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize Qdrant client with configuration."""
        self.url = config.get("url", "http://localhost:6333")
        self.api_key = config.get("api_key", None)
        self.collection_name = config.get("collection_name", "tech-corps-docs")
        
        # Parse URL to extract host and port
        if self.url.startswith("http://") or self.url.startswith("https://"):
            # For cloud instances like https://cluster.qdrant.tech
            if self.api_key:
                self.client = QdrantClient(url=self.url, api_key=self.api_key)
            else:
                self.client = QdrantClient(url=self.url)
        else:
            # For local instances like localhost:6333
            host, port = self.url.split(":") if ":" in self.url else (self.url, "6333")
            if self.api_key:
                self.client = QdrantClient(host=host, port=int(port), api_key=self.api_key)
            else:
                self.client = QdrantClient(host=host, port=int(port))
        
        print(f"[OK] Connected to Qdrant at {self.url}")
        
        # Check if collection exists
        try:
            collections = self.client.get_collections()
            collection_names = [col.name for col in collections.collections]
            if self.collection_name in collection_names:
                print(f"[OK] Connected to Qdrant collection '{self.collection_name}'")
            else:
                print(f"[WARNING] Qdrant collection '{self.collection_name}' not found. Will create when needed.")
        except Exception as e:
            print(f"[WARNING] Could not check Qdrant collections: {e}")
    
    def create_index(self, name: str, dimension: int, metric: str = "cosine") -> bool:
        """Create a new Qdrant collection."""
        try:
            # Map metric names to Qdrant Distance enum
            distance_map = {
                "cosine": Distance.COSINE,
                "euclidean": Distance.EUCLID,
                "dot": Distance.DOT
            }
            distance = distance_map.get(metric, Distance.COSINE)
            
            # Delete existing collection if it exists
            try:
                self.client.delete_collection(collection_name=name)
                print(f"Deleted existing collection: {name}")
            except:
                pass
            
            # Create new collection
            self.client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(
                    size=dimension,
                    distance=distance
                )
            )
            print(f"Created Qdrant collection: {name}")
            
            self.collection_name = name
            return True
            
        except Exception as e:
            print(f"Error creating Qdrant collection: {e}")
            return False
    
    def delete_index(self, name: str) -> bool:
        """Delete a Qdrant collection."""
        try:
            self.client.delete_collection(collection_name=name)
            print(f"Deleted Qdrant collection: {name}")
            return True
        except Exception as e:
            print(f"Error deleting Qdrant collection: {e}")
            return False
    
    def upsert_vectors(self, vectors: List[Dict[str, Any]]) -> bool:
        """Insert or update vectors in Qdrant."""
        try:
            # Check if collection exists, create if it doesn't
            try:
                self.client.get_collection(self.collection_name)
            except Exception:
                # Collection doesn't exist, create it
                if vectors and len(vectors) > 0:
                    dimension = len(vectors[0]["values"])
                    print(f"Collection '{self.collection_name}' doesn't exist. Creating it with dimension {dimension}...")
                    self.client.create_collection(
                        collection_name=self.collection_name,
                        vectors_config=VectorParams(
                            size=dimension,
                            distance=Distance.COSINE
                        )
                    )
                    print(f"✓ Created Qdrant collection '{self.collection_name}'")
            
            # Format vectors for Qdrant
            points = []
            for vec in vectors:
                # Qdrant uses integer IDs, so we'll hash string IDs
                point_id = hash(vec["id"]) % (10 ** 8)  # Keep it positive and reasonable size
                
                point = PointStruct(
                    id=point_id,
                    vector=vec["values"],
                    payload={
                        "original_id": vec["id"],  # Store original ID in metadata
                        **vec.get("metadata", {})
                    }
                )
                points.append(point)
            
            # Upsert to Qdrant with timeout handling
            import time
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    self.client.upsert(
                        collection_name=self.collection_name,
                        points=points
                    )
                    return True
                except Exception as e:
                    if "timeout" in str(e).lower() or "timed out" in str(e).lower():
                        if attempt < max_retries - 1:
                            print(f"Timeout on attempt {attempt + 1}, retrying...")
                            time.sleep(2)  # Wait before retry
                            continue
                        else:
                            print(f"Error upserting vectors to Qdrant after {max_retries} attempts: {e}")
                            return False
                    else:
                        print(f"Error upserting vectors to Qdrant: {e}")
                        return False
            
            return False
            
        except Exception as e:
            print(f"Error upserting vectors to Qdrant: {e}")
            return False
    
    def _normalize_filter(self, filter_data):
        if not filter_data:
            return None
        if isinstance(filter_data, Filter):
            return filter_data
        conditions = []
        for key, value in filter_data.items():
            conditions.append(FieldCondition(key=key, match=MatchValue(value=value)))
        return Filter(must=conditions)
    
    def query(self, 
              vector: List[float], 
              top_k: int = 10, 
              include_metadata: bool = True,
              filter: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Query Qdrant for similar vectors."""
        try:
            # Check if collection exists, return empty if it doesn't
            try:
                self.client.get_collection(self.collection_name)
            except Exception:
                # Collection doesn't exist, return empty results
                return {"matches": []}
            
            qdrant_filter = self._normalize_filter(filter)
            # Use query_points - pass vector directly as query parameter
            # In newer qdrant-client versions, query can be a vector list directly
            query_params = {
                "collection_name": self.collection_name,
                "query": vector,  # Pass vector directly
                "limit": top_k,
                "with_payload": include_metadata
            }
            if qdrant_filter:
                query_params["filter"] = qdrant_filter
            
            search_result = self.client.query_points(**query_params).points
            
            # Format results to match Pinecone format
            matches = []
            for result in search_result:
                match = {
                    "id": result.payload.get("original_id", str(result.id)),
                    "score": result.score,  # Qdrant returns similarity score
                    "metadata": result.payload if include_metadata else {}
                }
                matches.append(match)
            
            return {"matches": matches}
            
        except Exception as e:
            print(f"Error querying Qdrant: {e}")
            # Return empty matches instead of failing completely
            return {"matches": []}
    
    def get_stats(self) -> Dict[str, Any]:
        """Get Qdrant collection statistics."""
        try:
            # Get collection info
            collection_info = self.client.get_collection(self.collection_name)

            # Handle vectors config - it can be a dict or direct object
            dimension = None
            if hasattr(collection_info.config.params, 'vectors'):
                vectors_config = collection_info.config.params.vectors
                if isinstance(vectors_config, dict):
                    # Get the first vector config (usually empty string key)
                    first_vector = next(iter(vectors_config.values()))
                    dimension = first_vector.size
                else:
                    dimension = vectors_config.size

            stats = {
                "total_vector_count": collection_info.points_count,
                "vectors_count": collection_info.points_count,
                "indexed_vectors_count": collection_info.indexed_vectors_count,
                "dimension": dimension,
                "status": collection_info.status
            }

            return stats

        except Exception as e:
            print(f"Error getting Qdrant stats: {e}")
            return {"total_vector_count": 0}
    
    def describe_index_stats(self) -> Dict[str, Any]:
        """Get detailed index statistics (for compatibility)."""
        return self.get_stats()
    
    def delete_by_filter(self, filter: Dict[str, Any]) -> int:
        """Delete vectors matching the given filter."""
        try:
            stats_before = self.get_stats()
            count_before = stats_before.get('total_vector_count', 0)
            
            # Convert filter to Qdrant format
            qdrant_filter = None
            if filter:
                from qdrant_client.models import Filter, FieldCondition, MatchValue
                conditions = []
                for key, value in filter.items():
                    conditions.append(FieldCondition(key=key, match=MatchValue(value=value)))
                qdrant_filter = Filter(must=conditions)
            
            # Delete vectors matching the filter
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=qdrant_filter
            )
            
            # Wait for deletion to propagate
            import time
            time.sleep(2)
            
            # Calculate deleted count
            stats_after = self.get_stats()
            count_after = stats_after.get('total_vector_count', 0)
            deleted_count = count_before - count_after
            
            return max(0, deleted_count)
            
        except Exception as e:
            print(f"Error deleting vectors from Qdrant: {e}")
            return 0
