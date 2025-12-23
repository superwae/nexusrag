"""
Document Ingestion Service Implementation

Implements the IngestionService interface for processing documents into the RAG system.
"""
import sys
from pathlib import Path
import re
import hashlib

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from typing import List, Dict, Any

from src.rag_knowledge_base.ingestion_layer.ingestion_service_interface import IngestionService, DocumentSource
from src.rag_knowledge_base.services.embedding_service import EmbeddingService
from src.rag_knowledge_base.data_access.vector_store_interface import VectorStore
from src.rag_knowledge_base.utils.text_utils import chunk_text, add_topic_tags_to_chunks
from src.rag_knowledge_base.services.topic_service import TopicService


class DocumentIngestionService(IngestionService):
    """Implementation of document ingestion service"""
    
    def __init__(self, embedding_service: EmbeddingService, vector_store: VectorStore, 
                 enable_topic_extraction: bool = False, topics_file_path: str = None):
        """
        Initialize the ingestion service
        
        Args:
            embedding_service: Service for generating embeddings
            vector_store: Vector store for storing documents
            enable_topic_extraction: Whether to enable topic extraction and tagging (default: True)
            topics_file_path: Path to topics database file (optional)
        """
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self._stats = {"chunks_created": 0, "vectors_stored": 0, "documents_processed": 0}
        
        # Initialize topic service if enabled
        self.enable_topic_extraction = enable_topic_extraction
        self.topic_service = None
        
        if enable_topic_extraction:
            try:
                self.topic_service = TopicService(topics_file_path)
                print("✓ Topic extraction enabled")
            except Exception as e:
                print(f"⚠️  Could not initialize topic service: {e}")
                print("   Continuing without topic extraction")
                self.enable_topic_extraction = False
    
    def ingest_from_source(self, source: DocumentSource, **kwargs) -> Dict[str, int]:
        """
        Ingest documents from a document source
        
        Args:
            source: Document source to ingest from
            **kwargs: Additional parameters passed to source.fetch_documents()
            
        Returns:
            Dictionary with ingestion statistics
        """
        if not source.is_configured():
            raise RuntimeError(f"Document source '{source.get_source_name()}' is not configured")
        
        print(f"🔍 Fetching documents from {source.get_source_name()}...")
        
        try:
            # Fetch documents from source
            documents = source.fetch_documents(**kwargs)
            
            if not documents:
                print(f"❌ No documents found from {source.get_source_name()}")
                return {"chunks_created": 0, "vectors_stored": 0, "documents_processed": 0}
            
            print(f"✓ Found {len(documents)} documents from {source.get_source_name()}")
            
            # Ingest the documents
            stats = self.ingest_documents(documents)
            
            print(f"✅ Ingestion from {source.get_source_name()} completed:")
            print(f"   • Documents processed: {stats.get('documents_processed', 0)}")
            print(f"   • Chunks created: {stats.get('chunks_created', 0)}")
            print(f"   • Vectors stored: {stats.get('vectors_stored', 0)}")
            
            return stats
            
        except Exception as e:
            print(f"❌ Error ingesting from {source.get_source_name()}: {e}")
            raise
    
    def ingest_documents(self, documents: List[Dict[str, Any]]) -> Dict[str, int]:
        """
        Ingest a list of documents directly
        
        Args:
            documents: List of document dictionaries with keys:
                      - id: str
                      - title: str  
                      - content: str
                      - metadata: Dict[str, Any]
                      - source: str
                      
        Returns:
            Dictionary with ingestion statistics
        """
        if not documents:
            return {"chunks_created": 0, "vectors_stored": 0, "documents_processed": 0}
        
        print(f"📊 Processing {len(documents)} documents...")
        
        all_chunks = []
        all_metadata = []
        chunk_counter = 0
        processed_docs = 0
        
        # Process each document
        for doc in documents:
            try:
                content = doc.get("content", "")
                if not content.strip():
                    print(f"   ⚠️  Skipping document '{doc.get('title', 'Unknown')}' - no content")
                    continue
                
                doc_title = doc.get("title", "Untitled")

                document_id = doc.get("id", "unknown")
                document_type = self._infer_document_type(doc)
                doc.setdefault("metadata", {})
                if document_type and not doc["metadata"].get("document_type"):
                    doc["metadata"]["document_type"] = document_type
                
                # Extract topics from the full document if enabled
                document_topics = []
                if self.enable_topic_extraction and self.topic_service:
                    try:
                        document_topics = self.topic_service.extract_topics_from_document(
                            content, doc_title
                        )
                    except Exception as e:
                        print(f"   ⚠️  Topic extraction failed for '{doc_title}': {e}")
                
                # Create chunks from the content
                chunks = chunk_text(content, doc_title)
                
                # Classify each chunk with a topic if enabled
                chunk_topics = []
                if self.enable_topic_extraction and self.topic_service and document_topics:
                    try:
                        print(f"   🏷️  Classifying {len(chunks)} chunks...")
                        chunk_topics = self.topic_service.classify_chunks_batch(chunks)
                        
                        # Add topic tags to chunks
                        chunks = add_topic_tags_to_chunks(chunks, chunk_topics)
                        
                        # Store chunk-to-topic mapping in JSON file
                        for chunk, topic in zip(chunks, chunk_topics):
                            if topic:
                                self.topic_service.add_chunk_to_topic(topic, chunk)
                        
                    except Exception as e:
                        print(f"   ⚠️  Chunk classification failed for '{doc_title}': {e}")
                        chunk_topics = [""] * len(chunks)
                else:
                    chunk_topics = [""] * len(chunks)
                
                # Create metadata for each chunk
                for idx, chunk in enumerate(chunks):
                    all_chunks.append(chunk)
                    
                    # Base metadata
                    metadata = {
                        "source": doc.get("source", f"unknown:{doc.get('id', 'unknown')}"),
                        "title": doc_title,
                        "chunk_id": chunk_counter,
                        "file_type": doc.get("metadata", {}).get("file_type", "unknown"),
                        "text": chunk,
                        "document_id": document_id
                    }

                    section_info = self._guess_section_info(chunk, doc_title)
                    logical_block_id = self._build_logical_block_id(document_id, section_info["title"])
                    chunk_tags = self._extract_chunk_tags(chunk, document_type)

                    metadata.update({
                        "document_type": document_type,
                        "section_title": section_info["title"],
                        "section_level": section_info["level"],
                        "chunk_sequence": idx,
                        "logical_block_id": logical_block_id,
                        "chunk_tags": chunk_tags
                    })
                    
                    # Add topic information to metadata
                    if chunk_topics and idx < len(chunk_topics) and chunk_topics[idx]:
                        metadata["topic"] = chunk_topics[idx]
                    
                    # Add document-level topics to metadata
                    if document_topics:
                        metadata["document_topics"] = document_topics
                    
                    # Add any additional metadata from the document
                    if "metadata" in doc and isinstance(doc["metadata"], dict):
                        metadata.update(doc["metadata"])
                    
                    all_metadata.append(metadata)
                    chunk_counter += 1
                
                processed_docs += 1
                print(f"   ✓ Processed: {doc_title} ({len(chunks)} chunks)")
                
            except Exception as e:
                print(f"   ✗ Error processing document '{doc.get('title', 'Unknown')}': {e}")
                continue
        
        if not all_chunks:
            print("❌ No chunks created from documents")
            return {"chunks_created": 0, "vectors_stored": 0, "documents_processed": processed_docs}
        
        # Generate embeddings and store
        print(f"   Generating embeddings for {len(all_chunks)} chunks...")

        # Generate embeddings (let exceptions propagate)
        embeddings = self.embedding_service.generate_embeddings_batch(all_chunks)

        # Store vectors in the vector store; propagate errors so caller can handle them
        print(f"   Storing vectors in database...")
        self.vector_store.add_documents(all_chunks, embeddings, all_metadata)

        # Update internal stats
        stats = {
            "chunks_created": len(all_chunks),
            "vectors_stored": len(all_chunks),
            "documents_processed": processed_docs
        }

        self._stats["chunks_created"] += stats["chunks_created"]
        self._stats["vectors_stored"] += stats["vectors_stored"] 
        self._stats["documents_processed"] += stats["documents_processed"]
        
        # Print topic summary if topic extraction is enabled
        if self.enable_topic_extraction and self.topic_service:
            try:
                topic_summary = self.topic_service.get_topics_summary()
                if topic_summary:
                    print(f"\n📊 Topic Distribution:")
                    for topic, count in sorted(topic_summary.items(), key=lambda x: x[1], reverse=True):
                        print(f"   • {topic}: {count} chunks")
            except Exception as e:
                print(f"   ⚠️  Could not generate topic summary: {e}")

        return stats
    
    def get_ingestion_stats(self) -> Dict[str, int]:
        """Get current ingestion statistics"""
        return self._stats.copy()

    # ========== Helper Methods ==========

    def _infer_document_type(self, doc: Dict[str, Any]) -> str:
        metadata = doc.get("metadata") or {}
        if metadata.get("document_type"):
            return str(metadata["document_type"]).lower()

        title = (doc.get("title") or "").lower()
        source = (doc.get("source") or "").lower()
        combined = f"{title} {source}"

        recipe_keywords = ["recipe", "menu", "restaurant", "kitchen", "meal", "cuisine"]
        legal_keywords = ["law", "legal", "regulation", "policy", "contract", "article", "section"]
        finance_keywords = ["finance", "budget", "invoice", "expense", "investment"]

        if any(keyword in combined for keyword in recipe_keywords):
            return "recipe"
        if any(keyword in combined for keyword in legal_keywords):
            return "legal"
        if any(keyword in combined for keyword in finance_keywords):
            return "finance"

        return metadata.get("document_category", "general").lower()

    def _guess_section_info(self, chunk_text_value: str, fallback_title: str) -> Dict[str, Any]:
        lines = [line.strip() for line in chunk_text_value.splitlines() if line.strip()]
        section_title = fallback_title or "Untitled"
        section_level = 1

        if lines:
            first_line = lines[0]
            heading_like = (
                len(first_line) <= 120 and
                (":" in first_line or len(first_line.split()) <= 10 or
                 bool(re.match(r"^([A-Z][A-Z0-9\\s\\-\\.:/()]+)$", first_line)))
            )
            if heading_like:
                section_title = first_line

        return {"title": section_title, "level": section_level}

    def _build_logical_block_id(self, document_id: str, section_title: str) -> str:
        base = f"{document_id}:{section_title}".encode("utf-8")
        hash_suffix = hashlib.md5(base).hexdigest()[:12]
        return f"{document_id}:{hash_suffix}"

    def _extract_chunk_tags(self, text: str, document_type: str) -> List[str]:
        tags: List[str] = []
        lower_text = text.lower()

        if "ingredient" in lower_text:
            tags.append("ingredients")
        if any(keyword in lower_text for keyword in ["method", "instructions", "step ", "steps", "procedure"]):
            tags.append("instructions")
        if "serve with" in lower_text or "serves" in lower_text:
            tags.append("serving")

        if "article" in lower_text or "section" in lower_text or "clause" in lower_text:
            tags.append("legal_section")
        if "penalty" in lower_text or "compliance" in lower_text:
            tags.append("legal_penalty")
        if "policy" in lower_text:
            tags.append("policy")

        if any(keyword in lower_text for keyword in ["budget", "cost", "invoice", "expense"]):
            tags.append("finance")

        if document_type and document_type not in tags:
            tags.append(document_type)

        return tags