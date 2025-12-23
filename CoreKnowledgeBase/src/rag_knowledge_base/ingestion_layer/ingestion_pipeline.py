"""
Document ingestion pipeline, to ingest files from a specific folder
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import time
from typing import List, Tuple, Dict, Any

from src.rag_knowledge_base.ingestion_layer.document_loaders import DocumentLoader
from src.rag_knowledge_base.ingestion_layer.document_ingestion_service import DocumentIngestionService
from src.rag_knowledge_base.services.embedding_service import EmbeddingService
from src.rag_knowledge_base.data_access.vector_store_interface import VectorStore
from src.rag_knowledge_base.utils.text_utils import is_supported_file
from config.config import DATA_FOLDER


class DocumentIngestionPipeline:
    """Handles the complete document ingestion process"""

    def __init__(self, embedding_service: EmbeddingService, vector_store: VectorStore, 
                 enable_topic_extraction: bool = False):
        """
        Initialize the ingestion pipeline
        
        Args:
            embedding_service: Service for generating embeddings
            vector_store: Vector store for storing documents
            enable_topic_extraction: Whether to enable topic extraction and tagging (default: True)
        """
        self.document_loader = DocumentLoader()
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        
        # Use DocumentIngestionService for processing (includes topic extraction)
        self.ingestion_service = DocumentIngestionService(
            embedding_service, 
            vector_store,
            enable_topic_extraction=enable_topic_extraction
        )

    def process_folder(self, folder_path: str = DATA_FOLDER) -> None:
        """Process all documents in the specified folder"""
        print(f"{'='*60}")
        print(f"📂 Processing documents from: {folder_path}")
        print(f"{'='*60}\n")

        data_path = Path(folder_path)
        files = [f for f in data_path.glob("*") if f.is_file() and is_supported_file(str(f))]

        print(f"Found {len(files)} supported files to process\n")

        # Convert files to document dictionaries
        documents = []
        for file_path in files:
            print(f"📄 Loading: {file_path.name}")

            # Load document
            text = self.document_loader.load_document(str(file_path))

            if text:
                documents.append({
                    "id": str(file_path),
                    "title": file_path.name,
                    "content": text,
                    "metadata": {
                        "file_type": file_path.suffix,
                        "file_path": str(file_path)
                    },
                    "source": file_path.name
                })
                print(f"   ✓ Loaded successfully")
            else:
                print(f"   ✗ Failed to load")

            print()

        if not documents:
            print("⚠️  No documents loaded. Please check your data folder.")
            return

        print(f"{'='*60}")
        print(f"📊 Loaded {len(documents)} documents")
        print(f"{'='*60}\n")

        # Use DocumentIngestionService to process documents (with topic extraction)
        try:
            stats = self.ingestion_service.ingest_documents(documents)
            
            print(f"\n{'='*60}")
            print(f"✓ Ingestion complete!")
            print(f"  - Documents processed: {stats.get('documents_processed', 0)}")
            print(f"  - Chunks created: {stats.get('chunks_created', 0)}")
            print(f"  - Vectors stored: {stats.get('vectors_stored', 0)}")
            print(f"{'='*60}\n")
            
        except Exception as e:
            print(f"\n❌ Error during ingestion: {e}")
            import traceback
            traceback.print_exc()
            raise

    def process_single_document(self, file_path: str) -> int:
        """Process a single document and return number of chunks created"""
        print(f"📄 Processing single document: {file_path}")

        text = self.document_loader.load_document(file_path)
        if not text:
            print(f"   ✗ Failed to load document")
            return 0

        # Convert to document dictionary
        file_path_obj = Path(file_path)
        document = {
            "id": str(file_path_obj),
            "title": file_path_obj.name,
            "content": text,
            "metadata": {
                "file_type": file_path_obj.suffix,
                "file_path": str(file_path_obj)
            },
            "source": file_path_obj.name
        }

        # Use DocumentIngestionService to process (with topic extraction)
        try:
            stats = self.ingestion_service.ingest_documents([document])
            chunks_created = stats.get('chunks_created', 0)
            
            print(f"✓ Processed {file_path_obj.name}")
            print(f"  - Chunks created: {chunks_created}")
            print(f"  - Vectors stored: {stats.get('vectors_stored', 0)}")
            
            return chunks_created
            
        except Exception as e:
            print(f"   ✗ Error processing document: {e}")
            return 0
