"""
Ingest Templates into Vector Database
======================================
This script ingests all template files from the templates folder
into the vector database so they can be searched via RAG.
"""

import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.ingestion_layer.ingestion_pipeline import DocumentIngestionPipeline
from src.rag_knowledge_base.data_access.database_vector_store import DatabaseVectorStore
from src.rag_knowledge_base.services.embedding_service import EmbeddingService
from config.config import CURRENT_DATABASE

def ingest_all_templates():
    """Ingest all template files into the vector database"""
    
    print("\n" + "="*70)
    print("INGESTING TEMPLATES INTO VECTOR DATABASE")
    print("="*70)
    
    # Get templates folder
    templates_folder = project_root / "templates"
    
    print(f"\nTemplates folder: {templates_folder}")
    print(f"Vector database: {CURRENT_DATABASE}")
    
    # Check if templates folder exists
    if not templates_folder.exists():
        print(f"\n✗ Error: Templates folder not found: {templates_folder}")
        return
    
    # Get all template files
    template_files = [f for f in templates_folder.iterdir() if f.is_file()]
    
    if not template_files:
        print(f"\n⚠️  No files found in templates folder")
        return
    
    print(f"\nFound {len(template_files)} template files:")
    for f in template_files:
        print(f"  - {f.name}")
    
    # Initialize services
    print(f"\n{'─'*70}")
    print("Initializing services...")
    print(f"{'─'*70}")
    
    try:
        embedding_service = EmbeddingService()
        vector_store = DatabaseVectorStore(db_type=CURRENT_DATABASE)
        pipeline = DocumentIngestionPipeline(embedding_service, vector_store)
        
        print("✓ Services initialized")
        
    except Exception as e:
        print(f"✗ Error initializing services: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # Ingest each template file
    print(f"\n{'─'*70}")
    print("INGESTING TEMPLATES")
    print(f"{'─'*70}\n")
    
    total_chunks = 0
    success_count = 0
    fail_count = 0
    
    for template_file in template_files:
        print(f"\nProcessing: {template_file.name}")
        print(f"  File size: {template_file.stat().st_size} bytes")
        
        try:
            # Ingest the template file
            chunks_created = pipeline.process_single_document(str(template_file))
            
            if chunks_created > 0:
                print(f"  ✓ Created {chunks_created} chunks")
                total_chunks += chunks_created
                success_count += 1
            else:
                print(f"  ⚠️  No chunks created")
                fail_count += 1
                
        except Exception as e:
            print(f"  ✗ Error: {e}")
            fail_count += 1
    
    # Summary
    print(f"\n{'='*70}")
    print("INGESTION SUMMARY")
    print(f"{'='*70}")
    print(f"Total files: {len(template_files)}")
    print(f"Successfully ingested: {success_count}")
    print(f"Failed: {fail_count}")
    print(f"Total chunks created: {total_chunks}")
    print(f"\n✓ Templates ingested into {CURRENT_DATABASE} vector database")
    print("="*70 + "\n")


if __name__ == "__main__":
    ingest_all_templates()
