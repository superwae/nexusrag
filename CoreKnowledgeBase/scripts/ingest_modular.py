"""
Modular document ingestion script
Uses the new architecture with DatabaseFactory support for multiple vector databases
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config.config import validate_config, CURRENT_DATABASE, INDEX_NAME
from src.rag_knowledge_base.services.embedding_service import EmbeddingService
from src.rag_knowledge_base.data_access.database_vector_store import DatabaseVectorStore
from src.rag_knowledge_base.ingestion_layer.ingestion_pipeline import DocumentIngestionPipeline


def main():
    """Main ingestion function"""
    print(f"\n{'='*60}")
    print(f"📦 Document Ingestion System")
    print(f"{'='*60}\n")

    # 1. Validate configuration
    print("🔍 Validating configuration...")
    if not validate_config():
        print("❌ Configuration validation failed. Please check your .env file.")
        sys.exit(1)

    print(f"✓ Configuration valid")
    print(f"✓ Using database: {CURRENT_DATABASE.upper()}")
    print(f"✓ Index/Collection: {INDEX_NAME}\n")

    # 2. Initialize services
    print("🚀 Initializing services...")
    try:
        embedding_service = EmbeddingService()
        print("✓ Embedding service initialized")

        vector_store = DatabaseVectorStore()
        print(f"✓ Vector store initialized ({CURRENT_DATABASE})")
    except Exception as e:
        print(f"❌ Error initializing services: {e}")
        sys.exit(1)

    # 3. Ask user if they want to recreate the index
    print(f"\n{'='*60}")
    response = input("Do you want to recreate the index? (This will delete existing data) [y/N]: ").strip().lower()
    recreate = response in ['y', 'yes']
    
    if recreate:
        print("\n🗑️  Recreating index...")
        try:
            vector_store.initialize_index(recreate=True)
            print("✓ Index recreated")
        except Exception as e:
            print(f"⚠️  Error recreating index: {e}")
            print("Continuing anyway...")
    else:
        print("\n📝 Using existing index (or creating if it doesn't exist)...")
        try:
            vector_store.initialize_index(recreate=False)
        except Exception as e:
            print(f"⚠️  Note: {e}")
    
    # 4. Initialize ingestion pipeline
    print("\n🔧 Initializing ingestion pipeline...")
    pipeline = DocumentIngestionPipeline(embedding_service, vector_store)
    print("✓ Pipeline ready\n")
    
    # 5. Process documents
    print(f"{'='*60}")
    try:
        pipeline.process_folder()
    except Exception as e:
        print(f"\n❌ Error during ingestion: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    # 6. Display final stats
    print(f"\n{'='*60}")
    print("✓ Ingestion completed successfully!")
    print(f"{'='*60}\n")
    
    try:
        stats = vector_store.get_stats()
        if stats:
            print("📊 Final Statistics:")
            if 'total_vector_count' in stats:
                print(f"  - Total vectors: {stats['total_vector_count']}")
            else:
                print(f"  - Stats: {stats}")
    except Exception as e:
        print(f"⚠️  Could not retrieve final stats: {e}")


if __name__ == "__main__":
    main()
