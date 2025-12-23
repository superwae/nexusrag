"""
Startup Ingestion Service Implementation

Handles automatic ingestion of documents during application startup.
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import os
from typing import List, Dict, Any

from src.rag_knowledge_base.ingestion_layer.ingestion_service_interface import DocumentSource
from src.rag_knowledge_base.ingestion_layer.document_ingestion_service import DocumentIngestionService
from src.rag_knowledge_base.ingestion_layer.notion_ingestion_service import NotionIngestionService
from src.rag_knowledge_base.services.embedding_service import EmbeddingService
from src.rag_knowledge_base.data_access.database_vector_store import DatabaseVectorStore


class AppStartupIngestionService:
    """Handles automatic ingestion of documents during application startup"""
    
    def __init__(self):
        """Initialize the startup ingestion service"""
        self.embedding_service = EmbeddingService()
        self.vector_store = DatabaseVectorStore()
        self.ingestion_service = DocumentIngestionService(
            self.embedding_service, 
            self.vector_store
        )
        
        # Available document sources
        self._sources = []
        self._initialize_sources()
    
    def _initialize_sources(self):
        """Initialize available document sources"""
        # Initialize Notion source with automatic multi-key detection
        try:
            # Check for multiple keys
            notion_key_1 = os.getenv("NOTION_API_KEY")
            notion_key_2 = os.getenv("NOTION_API_KEY2")
            
            if notion_key_1 and notion_key_2:
                # Multi-key mode
                notion_tokens = [notion_key_1, notion_key_2]
                notion_source = NotionIngestionService(notion_tokens=notion_tokens)
                if notion_source.is_configured():
                    self._sources.append(notion_source)
                    stats = notion_source.get_stats()
                    print(f"✓ {notion_source.get_source_name().title()} source configured with {stats.get('active_clients', 0)} keys")
                else:
                    print(f"⚠️  Notion source not configured (multi-key mode failed)")
            else:
                # Single-key mode
                notion_source = NotionIngestionService()
                if notion_source.is_configured():
                    self._sources.append(notion_source)
                    print(f"✓ {notion_source.get_source_name().title()} source configured (single key)")
                else:
                    print(f"⚠️  Notion source not configured (no valid API keys found)")
        except Exception as e:
            print(f"⚠️  Error initializing Notion source: {e}")
        
        # Add other sources here as needed
        # e.g., GoogleDriveSource, FileSystemSource, etc.
    
    def should_run_ingestion(self) -> bool:
        """
        Determine if ingestion should run on startup
        
        Current logic:
        - Run if there are configured sources
        - Skip if database already has content (configurable)
        """
        # Check if we have any configured sources
        if not self._sources:
            print("ℹ️  No document sources configured - skipping startup ingestion")
            return False
        
        # Check environment variable to control startup ingestion
        skip_startup_ingestion = os.getenv("SKIP_STARTUP_INGESTION", "false").lower() == "true"
        if skip_startup_ingestion:
            print("ℹ️  Startup ingestion disabled via SKIP_STARTUP_INGESTION env var")
            return False
        
        # Check if database already has content
        try:
            stats = self.vector_store.get_stats()
            if stats and stats.get('total_vector_count', 0) > 0:
                # Database has content - check if we should re-ingest
                force_reingest = os.getenv("FORCE_STARTUP_INGESTION", "false").lower() == "true"
                if not force_reingest:
                    print(f"ℹ️  Database already contains {stats.get('total_vector_count', 0)} vectors")
                    print("ℹ️  Set FORCE_STARTUP_INGESTION=true to re-ingest on startup")
                    return False
        except Exception as e:
            print(f"⚠️  Could not check database stats: {e}")
        
        return True
    
    def run_startup_ingestion(self) -> Dict[str, int]:
        """Run ingestion during application startup"""
        if not self.should_run_ingestion():
            return {"chunks_created": 0, "vectors_stored": 0, "documents_processed": 0}

        print("\n" + "="*60)
        print("🚀 Running Startup Document Ingestion")
        print("="*60)

        total_stats = {"chunks_created": 0, "vectors_stored": 0, "documents_processed": 0}
        
        # Process each configured source
        for source in self._sources:
            try:
                print(f"\n📡 Processing {source.get_source_name().title()} source...")
                
                # Get ingestion parameters for this source
                ingestion_params = self._get_source_ingestion_params(source)
                
                # Run ingestion
                stats = self.ingestion_service.ingest_from_source(source, **ingestion_params)
                
                # Accumulate stats
                for key in total_stats:
                    total_stats[key] += stats.get(key, 0)
                
            except Exception as e:
                print(f"❌ Error ingesting from {source.get_source_name()}: {e}")
                continue
        
        print(f"\n✅ Startup ingestion completed:")
        print(f"   • Total sources processed: {len(self._sources)}")
        print(f"   • Total documents processed: {total_stats['documents_processed']}")
        print(f"   • Total chunks created: {total_stats['chunks_created']}")
        print(f"   • Total vectors stored: {total_stats['vectors_stored']}")
        print("="*60 + "\n")
        
        return total_stats
    
    def get_available_sources(self) -> List[DocumentSource]:
        """Get list of available and configured document sources"""
        return self._sources.copy()
    
    def _get_source_ingestion_params(self, source: DocumentSource) -> Dict[str, Any]:
        """
        Get ingestion parameters for a specific source
        
        This method can be extended to read source-specific configuration
        from environment variables or config files.
        """
        params = {}
        
        if source.get_source_name() == "notion":
            # Notion-specific parameters
            params.update({
                "limit": int(os.getenv("NOTION_STARTUP_LIMIT", "50")),
                "search_query": os.getenv("NOTION_STARTUP_QUERY", "")
            })
            
            # Check for specific page IDs or database ID
            page_ids_env = os.getenv("NOTION_PAGE_IDS", "")
            if page_ids_env:
                params["page_ids"] = [pid.strip() for pid in page_ids_env.split(",")]
            
            database_id_env = os.getenv("NOTION_DATABASE_ID", "")
            if database_id_env:
                params["database_id"] = database_id_env
        
        return params