"""
Database-backed vector store implementation
Bridges the DatabaseFactory adapters with the VectorStore interface
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from typing import List, Dict, Any, Optional

from src.rag_knowledge_base.data_access.vector_store_interface import VectorStore
from src.rag_knowledge_base.data_access.adapters.factory import DatabaseFactory
from config.config import CURRENT_DATABASE, INDEX_NAME, EMBEDDING_DIMENSION, DATABASE_BATCH_SIZE, DEFAULT_TOP_K


class DatabaseVectorStore(VectorStore):
    """Vector store implementation using DatabaseFactory adapters"""

    def __init__(self, db_type: str = None, index_name: str = None):
        """
        Initialize the database vector store
        
        Args:
            db_type: Database type ('pinecone', 'qdrant', 'azure'). Defaults to CURRENT_DATABASE
            index_name: Name of the index/collection. Defaults to INDEX_NAME from config
        """
        self.db_type = db_type or CURRENT_DATABASE
        self.index_name = index_name or INDEX_NAME
        self.db = DatabaseFactory.create_database(self.db_type)
        
    def initialize_index(self, recreate: bool = False):
        """
        Initialize or recreate the index/collection
        
        Args:
            recreate: If True, delete and recreate the index
        """
        if recreate:
            try:
                self.db.delete_index(self.index_name)
                print(f"✓ Deleted existing index/collection: {self.index_name}")
                import time
                time.sleep(5)  # Wait for deletion to complete
            except Exception as e:
                print(f"Index/collection {self.index_name} doesn't exist or couldn't be deleted: {e}")
        
        try:
            self.db.create_index(
                name=self.index_name,
                dimension=EMBEDDING_DIMENSION,
                metric="cosine"
            )
            print(f"✓ Created index/collection: {self.index_name}")
            import time
            time.sleep(5)  # Wait for index to be ready
        except Exception as e:
            print(f"Index/collection may already exist: {e}")

    def add_documents(self, texts: List[str], embeddings: List[List[float]], 
                     metadata: List[Dict[str, Any]]) -> int:
        """Add documents to the vector store"""
        total_added = 0
        
        for i in range(0, len(texts), DATABASE_BATCH_SIZE):
            batch_end = min(i + DATABASE_BATCH_SIZE, len(texts))
            batch_embeddings = embeddings[i:batch_end]
            batch_texts = texts[i:batch_end]
            batch_metadata = metadata[i:batch_end]
            
            # Prepare vectors for database
            vectors = []
            for j, (embedding, text, meta) in enumerate(zip(batch_embeddings, batch_texts, batch_metadata)):
                vectors.append({
                    "id": f"doc_{i+j}",
                    "values": embedding,
                    "metadata": {
                        **meta,
                        "text": text  # Store the actual text in metadata
                    }
                })
            
            try:
                self.db.upsert_vectors(vectors)
                total_added += len(vectors)
                print(f"  Added batch {i//DATABASE_BATCH_SIZE + 1}: {total_added}/{len(texts)} chunks")
            except Exception as e:
                print(f"Error adding batch to {self.db_type}: {e}")
                raise
        
        return total_added

    def search(self, query_embedding: List[float], top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        """Search for similar documents

        Args:
            query_embedding: The embedding vector for the query
            top_k: Number of nearest neighbors to return. If None, falls back to DEFAULT_TOP_K from config.
        """
        # Use configured global default when not provided
        top_k = top_k if top_k is not None else DEFAULT_TOP_K
        try:
            results = self.db.query(
                vector=query_embedding,
                top_k=top_k,
                include_metadata=True
            )
            
            # Convert database results to standard format
            search_results = []
            for match in results['matches']:
                payload = match.get('metadata', {}) or {}
                text = payload.get('text', '')
                metadata = {k: v for k, v in payload.items() if k != 'text'}
                search_results.append({
                    'text': text,
                    'score': match.get('score'),
                    'metadata': metadata
                })
            
            return search_results
        except Exception as e:
            print(f"Error querying {self.db_type}: {e}")
            raise

    def get_stats(self) -> Optional[Dict[str, Any]]:
        """Get vector store statistics"""
        try:
            return self.db.get_stats()
        except Exception as e:
            print(f"Error getting stats from {self.db_type}: {e}")
            return None

    def delete_all(self) -> bool:
        """Delete all documents from the vector store"""
        try:
            self.db.delete_index(self.index_name)
            # Recreate the index
            self.db.create_index(
                name=self.index_name,
                dimension=EMBEDDING_DIMENSION,
                metric="cosine"
            )
            return True
        except Exception as e:
            print(f"Error deleting all from {self.db_type}: {e}")
            return False

    def get_available_sources(self) -> List[str]:
        """Get list of unique document sources in the vector store"""
        try:
            # Query the database to get sample vectors and extract unique sources
            stats = self.db.describe_index_stats()
            
            # If no vectors, return empty list
            total_count = stats.get('total_vector_count', 0)
            if total_count == 0:
                return []
            
            # Get a sample of vectors to find available sources
            dummy_query = [0.0] * EMBEDDING_DIMENSION
            results = self.db.query(
                vector=dummy_query,
                top_k=min(100, total_count),
                include_metadata=True
            )
            
            # Extract unique sources from metadata
            sources = set()
            for match in results.get('matches', []):
                if 'metadata' in match and 'source' in match['metadata']:
                    sources.add(match['metadata']['source'])
            
            return sorted(list(sources))
            
        except Exception as e:
            print(f"Error getting available sources: {e}")
            return []

    def search_by_source(self, query_embedding: List[float], source_filter: str, top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        """Search for similar documents within a specific source document

        Args:
            query_embedding: The embedding vector for the query
            source_filter: Source identifier to filter results
            top_k: Number of nearest neighbors to return. If None, falls back to DEFAULT_TOP_K from config.
        """
        top_k = top_k if top_k is not None else DEFAULT_TOP_K
        try:
            # Use database-specific filtering
            results = self.db.query(
                vector=query_embedding,
                top_k=top_k,
                include_metadata=True,
                filter={"source": source_filter}  # This will be adapted by each database adapter
            )
            
            # Convert results to standard format
            search_results = []
            for match in results['matches']:
                payload = match.get('metadata', {}) or {}
                text = payload.get('text', '')
                metadata = {k: v for k, v in payload.items() if k != 'text'}
                search_results.append({
                    'text': text,
                    'score': match.get('score'),
                    'metadata': metadata
                })
            
            return search_results

        except Exception as e:
            print(f"Error querying {self.db_type} with source filter: {e}")
            raise

    def get_all_chunks_from_sources(self, source_list: List[str], query_embedding: List[float]) -> List[Dict[str, Any]]:
        """Get ALL chunks from specific source files

        Args:
            source_list: List of source file names to retrieve chunks from
            query_embedding: Query embedding for relevance scoring

        Returns:
            List of all chunks from the specified sources, sorted by relevance
        """
        try:
            all_chunks = []

            # Retrieve all chunks from each source
            for source in source_list:
                # Use a large top_k to get all chunks from this source
                source_chunks = self.search_by_source(
                    query_embedding=query_embedding,
                    source_filter=source,
                    top_k=1000  # Large number to get all chunks from the source
                )
                all_chunks.extend(source_chunks)

            # Sort by relevance score (highest first)
            all_chunks.sort(key=lambda x: x.get('score', 0), reverse=True)

            print(f"  ✓ Retrieved {len(all_chunks)} total chunks from {len(source_list)} source(s)")
            return all_chunks

        except Exception as e:
            print(f"  ⚠️  Error getting chunks from sources: {e}")
            return []

    def delete_by_source(self, source_filter: str) -> int:
        """Delete all documents from a specific source
        
        Args:
            source_filter: Source identifier to filter documents for deletion
            
        Returns:
            int: Number of documents deleted
        """
        try:
            return self.db.delete_by_filter({"source": source_filter})
        except Exception as e:
            print(f"Error deleting documents by source from {self.db_type}: {e}")
            return 0
    
    def delete_by_filter(self, filter: Dict[str, Any]) -> int:
        """Delete documents matching the given filter
        
        Args:
            filter: Dictionary of metadata fields to match for deletion
                   e.g., {"page_id": "123", "source": "notion"}
            
        Returns:
            int: Number of documents deleted
        """
        try:
            if hasattr(self.db, "delete_by_filter"):
                return self.db.delete_by_filter(filter)
            else:
                print(f"⚠️  Database adapter {self.db_type} does not support delete_by_filter")
                return 0
        except Exception as e:
            print(f"Error deleting documents by filter from {self.db_type}: {e}")
            import traceback
            traceback.print_exc()
            return 0

    def clear_index(self):
        """
        Clear the entire index/collection and return a structured result suitable for API responses.

        Returns:
            tuple: (result_dict, status_code)
        """
        current_db = getattr(self, 'db_type', 'unknown')
        index_name = getattr(self, 'index_name', None) or getattr(self, 'index', None) or 'unknown'

        # Try to get current count from stats
        previous_count = None
        try:
            stats = self.get_stats() or {}
            previous_count = stats.get('total_vector_count') or stats.get('vectors_count') or stats.get('points_count') or stats.get('indexed_vectors_count') or 0
        except Exception:
            previous_count = None

        # Perform deletion using the Database adapter
        try:
            deleted = self.delete_all()
        except Exception as e:
            return ({
                "status": "error",
                "message": f"Error deleting index: {str(e)}",
                "current_database": current_db,
                "index_name": index_name
            }, 500)

        deleted_count = previous_count if previous_count is not None else None

        result = {
            "status": "ok" if deleted else "failed",
            "deleted": bool(deleted),
            "deleted_count": deleted_count,
            "previous_count": previous_count,
            "current_database": current_db,
            "index_name": index_name
        }

        return result, 200

    def get_all_chunks(self) -> List[Dict[str, Any]]:
        """Get all chunks from the vector store without similarity search (for demo mode).
        
        Returns:
            List of dicts with structure:
            [
                {
                    'text': chunk_text,
                    'score': 1.0,  # Default score when not using similarity
                    'metadata': {...}
                },
                ...
            ]
        """
        try:
            # For Qdrant, use scroll to get all points
            if self.db_type.lower() == 'qdrant':
                from qdrant_client import QdrantClient

                chunks = []
                offset = None
                batch_size = 100

                while True:
                    # Scroll through points
                    result = self.db.client.scroll(
                        collection_name=self.index_name,
                        limit=batch_size,
                        offset=offset,
                        with_payload=True,
                        with_vectors=False  # Don't need vectors
                    )

                    points, next_offset = result

                    if not points:
                        break

                    # Extract text and metadata from each point
                    for point in points:
                        if 'text' in point.payload:
                            payload = point.payload
                            text = payload.get('text', '')
                            metadata = {k: v for k, v in payload.items() if k != 'text'}
                            chunks.append({
                                'text': text,
                                'score': 1.0,  # Default score for demo mode
                                'metadata': metadata
                            })

                    # Check if there are more points
                    if next_offset is None:
                        break

                    offset = next_offset

                return chunks

            # For other databases (Pinecone, Azure), use query with dummy vector
            else:
                stats = self.db.describe_index_stats()
                total_count = stats.get('total_vector_count', 0)

                if total_count == 0:
                    return []

                # Query with dummy vector to get all documents
                dummy_query = [0.0] * EMBEDDING_DIMENSION
                results = self.db.query(
                    vector=dummy_query,
                    top_k=min(10000, total_count),  # Get up to 10k chunks
                    include_metadata=True
                )

                chunks = []
                for match in results.get('matches', []):
                    payload = match.get('metadata', {}) or {}
                    text = payload.get('text', '')
                    metadata = {k: v for k, v in payload.items() if k != 'text'}
                    chunks.append({
                        'text': text,
                        'score': 1.0,  # Default score for demo mode
                        'metadata': metadata
                    })

                return chunks

        except Exception as e:
            print(f"⚠️  Error retrieving all chunks: {e}")
            return []

    def get_all_chunks_for_indexing(self) -> List[Dict[str, Any]]:
        """Get all chunks with text and metadata for BM25 keyword indexing.

        Scrolls through all points in the collection and returns them in
        a format suitable for building the BM25 index.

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
        try:
            # For Qdrant, use scroll to get all points
            if self.db_type.lower() == 'qdrant':
                from qdrant_client import QdrantClient

                chunks = []
                offset = None
                batch_size = 100

                while True:
                    # Scroll through points
                    result = self.db.client.scroll(
                        collection_name=self.index_name,
                        limit=batch_size,
                        offset=offset,
                        with_payload=True,
                        with_vectors=False  # Don't need vectors, just text
                    )

                    points, next_offset = result

                    if not points:
                        break

                    # Extract text and metadata from each point
                    for point in points:
                        if 'text' in point.payload:
                            chunks.append({
                                'id': point.payload.get('original_id', str(point.id)),
                                'text': point.payload['text'],
                                'metadata': {k: v for k, v in point.payload.items() if k != 'text'}
                            })

                    # Check if there are more points
                    if next_offset is None:
                        break

                    offset = next_offset

                print(f"✓ Retrieved {len(chunks)} chunks for BM25 indexing")
                return chunks

            # For other databases (Pinecone, Azure), use query with dummy vector
            else:
                stats = self.db.describe_index_stats()
                total_count = stats.get('total_vector_count', 0)

                if total_count == 0:
                    return []

                # Query with dummy vector to get all documents
                dummy_query = [0.0] * EMBEDDING_DIMENSION
                results = self.db.query(
                    vector=dummy_query,
                    top_k=min(10000, total_count),  # Get up to 10k chunks
                    include_metadata=True
                )

                chunks = []
                for match in results.get('matches', []):
                    if 'text' in match['metadata']:
                        chunks.append({
                            'id': match['id'],
                            'text': match['metadata']['text'],
                            'metadata': {k: v for k, v in match['metadata'].items() if k != 'text'}
                        })

                print(f"✓ Retrieved {len(chunks)} chunks for BM25 indexing")
                return chunks

        except Exception as e:
            print(f"⚠️  Error retrieving chunks for BM25 indexing: {e}")
            return []

    def get_chunk_by_id(self, chunk_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a specific chunk by its ID.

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
        try:
            # For Qdrant, retrieve by point ID
            if self.db_type.lower() == 'qdrant':
                # Convert string ID to Qdrant integer ID
                point_id = hash(chunk_id) % (10 ** 8)

                points = self.db.client.retrieve(
                    collection_name=self.index_name,
                    ids=[point_id],
                    with_payload=True,
                    with_vectors=False
                )

                if points and len(points) > 0:
                    point = points[0]
                    return {
                        'id': point.payload.get('original_id', chunk_id),
                        'text': point.payload.get('text', ''),
                        'metadata': {k: v for k, v in point.payload.items() if k not in ['text', 'original_id']}
                    }
                else:
                    return None

            # For other databases, query with metadata filter
            else:
                # This is a workaround - may not be efficient for all databases
                dummy_query = [0.0] * EMBEDDING_DIMENSION
                results = self.db.query(
                    vector=dummy_query,
                    top_k=1,
                    include_metadata=True,
                    filter={"original_id": chunk_id}
                )

                matches = results.get('matches', [])
                if matches:
                    match = matches[0]
                    return {
                        'id': match['id'],
                        'text': match['metadata'].get('text', ''),
                        'metadata': {k: v for k, v in match['metadata'].items() if k != 'text'}
                    }
                else:
                    return None

        except Exception as e:
            print(f"⚠️  Error retrieving chunk by ID: {e}")
            return None

    def get_chunks_by_document(
        self,
        document_id: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Return chunks that belong to a specific document (best-effort ordering).

        Note: for Qdrant we scan via scroll (acceptable for small collections).
        """
        if not document_id:
            return []

        results: List[Dict[str, Any]] = []
        try:
            if getattr(self, 'db_type', '').lower() == 'qdrant':
                client = getattr(self.db, 'client', None)
                if client is None:
                    return results

                offset = None
                while True:
                    points, offset = client.scroll(
                        collection_name=self.index_name,
                        limit=200,
                        offset=offset,
                        with_payload=True,
                        with_vectors=False
                    )
                    if not points:
                        break

                    for point in points:
                        payload = point.payload or {}
                        if payload.get('document_id') != document_id:
                            continue

                        chunk = {
                            'text': payload.get('text', ''),
                            'metadata': payload.copy(),
                            'score': payload.get('score', 0),
                            'chunk_id': payload.get('chunk_id') or payload.get('original_id'),
                        }
                        results.append(chunk)
                        if len(results) >= limit:
                            break

                    if len(results) >= limit or offset is None:
                        break
            else:
                # Fallback: use existing helper that returns all chunks
                all_chunks = self.get_all_chunks_for_indexing()
                for chunk in all_chunks:
                    if chunk.get('metadata', {}).get('document_id') == document_id:
                        results.append({
                            'text': chunk.get('text', ''),
                            'metadata': chunk.get('metadata', {}).copy(),
                            'score': chunk.get('metadata', {}).get('score', 0),
                            'chunk_id': chunk.get('id')
                        })
                        if len(results) >= limit:
                            break

            def sort_key(item):
                meta = item.get('metadata', {})
                candidates = [
                    item.get('chunk_id'),
                    meta.get('chunk_id'),
                    meta.get('chunk_sequence'),
                    meta.get('chunk_index'),
                    meta.get('chunk_number'),
                    meta.get('original_id')
                ]
                for value in candidates:
                    if isinstance(value, (int, float)):
                        return float(value)
                    if isinstance(value, str) and value.isdigit():
                        return float(value)
                    if isinstance(value, str):
                        digits = ''.join(ch for ch in value if ch.isdigit())
                        if digits:
                            return float(digits)
                return 0.0

            results.sort(key=sort_key)
            return results[:limit]

        except Exception as e:
            print(f"⚠️  Error retrieving chunks for document {document_id}: {e}")
            return []

