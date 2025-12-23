#!/usr/bin/env python3
"""
Create Qdrant collection/index for the RAG application
Useful for setting up a fresh database or recreating the index
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams
import os
from dotenv import load_dotenv
from config.config import EMBEDDING_DIMENSION, INDEX_NAME

def create_qdrant_collection():
    """Create Qdrant collection with proper configuration"""

    # Load environment variables
    load_dotenv()

    # Get configuration
    qdrant_url = os.getenv("QDRANT_URL")
    collection_name = INDEX_NAME
    vector_size = EMBEDDING_DIMENSION  # From config.py (matches embedding model)

    print(f"\n{'='*60}")
    print("🔨 Qdrant Collection Setup")
    print(f"{'='*60}\n")
    print(f"Connection: {qdrant_url}")
    print(f"Collection: {collection_name}")
    print(f"Vector size: {vector_size}")
    print(f"Distance metric: Cosine\n")

    try:
        # Connect to Qdrant
        client = QdrantClient(url=qdrant_url)
        print("✓ Connected to Qdrant")

        # Check if collection exists
        collections = client.get_collections().collections
        collection_exists = any(c.name == collection_name for c in collections)

        if collection_exists:
            print(f"\n⚠️  Collection '{collection_name}' already exists.")
            response = input("Delete and recreate? [y/N]: ").strip().lower()

            if response in ['y', 'yes']:
                print(f"🗑️  Deleting collection: {collection_name}")
                client.delete_collection(collection_name=collection_name)
                collection_exists = False
            else:
                print("ℹ️  Keeping existing collection.")
                return

        # Create collection
        print(f"\n🔨 Creating collection: {collection_name}")
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(
                size=vector_size,
                distance=Distance.COSINE
            )
        )

        # Verify collection
        info = client.get_collection(collection_name=collection_name)

        print(f"\n{'='*60}")
        print("✅ Collection Created Successfully!")
        print(f"{'='*60}")
        print(f"Name: {collection_name}")
        print(f"Vectors: {info.points_count}")
        print(f"Vector size: {info.config.params.vectors.size}")
        print(f"Distance: {info.config.params.vectors.distance}")
        print(f"{'='*60}\n")

    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

    return True


if __name__ == "__main__":
    create_qdrant_collection()
