"""
RAG query processing engine
"""
import sys
import re
from pathlib import Path
from datetime import datetime, timezone

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from typing import Tuple, List, Dict, Any, Optional

from src.rag_knowledge_base.services.embedding_service import EmbeddingService
from src.rag_knowledge_base.services.llm_service import LLMService
from src.rag_knowledge_base.services.fallback_response_service import FallbackResponseService
from src.rag_knowledge_base.data_access.vector_store_interface import VectorStore
from src.rag_knowledge_base.utils.prompt_templates import get_prompt_config
from src.rag_knowledge_base.utils.whatsapp_logging import log_whatsapp_llm_request
from config.config import (
    DEFAULT_TOP_K,
    ENHANCED_RAG_ENABLED,
    HYBRID_SEARCH_ENABLED,
    RERANKING_ENABLED,
    DEDUPLICATION_ENABLED,
    BASE_CHUNKS_PER_SOURCE,
    MAX_DYNAMIC_CHUNKS_PER_SOURCE
)

# Enhanced RAG services (optional)
try:
    from src.rag_knowledge_base.services.bm25_search_service import BM25SearchService
    from src.rag_knowledge_base.services.hybrid_retrieval_service import HybridRetrievalService
    from src.rag_knowledge_base.services.semantic_reranker_service import SemanticRerankerService
    from src.rag_knowledge_base.services.chunk_deduplication_service import ChunkDeduplicationService
    from src.rag_knowledge_base.services.exact_source_service import ExactSourceService
    ENHANCED_SERVICES_AVAILABLE = True
except ImportError as e:
    print(f"⚠️  Enhanced RAG services not available: {e}")
    ENHANCED_SERVICES_AVAILABLE = False


class RAGProcessor:
    """Handles the complete RAG query processing pipeline with optional enhanced features"""

    def __init__(self,
                 embedding_service: EmbeddingService,
                 llm_service: LLMService,
                 vector_store: VectorStore,
                 # Enhanced RAG services (optional)
                 bm25_service: Optional['BM25SearchService'] = None,
                 hybrid_service: Optional['HybridRetrievalService'] = None,
                 reranker_service: Optional['SemanticRerankerService'] = None,
                 dedup_service: Optional['ChunkDeduplicationService'] = None,
                 exact_source_service: Optional['ExactSourceService'] = None):
        """
        Initialize RAG processor with core and optional enhanced services.

        Args:
            embedding_service: Core embedding service
            llm_service: Core LLM service
            vector_store: Core vector store
            bm25_service: Optional BM25 keyword search service
            hybrid_service: Optional hybrid retrieval service
            reranker_service: Optional semantic reranking service
            dedup_service: Optional chunk deduplication service
            exact_source_service: Optional exact source preservation service
        """
        self.embedding_service = embedding_service
        self.llm_service = llm_service
        self.vector_store = vector_store

        # Enhanced RAG services
        self.bm25_service = bm25_service
        self.hybrid_service = hybrid_service
        self.reranker_service = reranker_service
        self.dedup_service = dedup_service
        self.exact_source_service = exact_source_service
        self.base_chunks_per_source = max(1, BASE_CHUNKS_PER_SOURCE)
        self.max_chunks_per_source_cap = max(self.base_chunks_per_source, MAX_DYNAMIC_CHUNKS_PER_SOURCE)

        # Fallback response service
        self.fallback_service = FallbackResponseService()

        # Check which enhancements are enabled
        self.use_enhanced_rag = (
            ENHANCED_SERVICES_AVAILABLE and
            ENHANCED_RAG_ENABLED and
            self.hybrid_service is not None
        )

        if self.use_enhanced_rag:
            print("✓ Enhanced RAG mode enabled")
        else:
            print("✓ Standard RAG mode enabled")
    
    def _clean_chunk_text(self, text: str) -> str:
        """
        Clean chunk text by removing unwanted formatting and citations.
        
        Args:
            text: Raw chunk text from vector database
            
        Returns:
            Cleaned text without citations and unwanted formatting
        """
        if not text:
            return text
        
        # Remove "Direct from X" patterns
        text = re.sub(r'Direct\s+from\s+\d+[.:]?\s*', '', text, flags=re.IGNORECASE)
        
        # Remove "[...continued]" patterns
        text = re.sub(r'\[\.\.\.\s*continued?\s*\]', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\[\.\.\.continued\]', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\[\.\.\.\s*\]', '', text, flags=re.IGNORECASE)
        
        # Remove source citations like [1], [Source: ...], etc.
        text = re.sub(r'\[Source[^\]]*\]', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\(Source[^\)]*\)', '', text, flags=re.IGNORECASE)
        text = re.sub(r'Source:\s*[^\n]+', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\[(\d+)\]', '', text)  # Citation numbers [1], [2], etc.
        
        # Clean up extra whitespace
        text = re.sub(r'\s+', ' ', text)  # Multiple spaces to single space
        text = re.sub(r'\n{3,}', '\n\n', text)  # Multiple newlines to double newline
        text = text.strip()
        
        return text

    def process_query(
        self,
        user_question: str,
        top_k: int = None,
        custom_system_prompt: Optional[str] = None,
        request_context: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Execute the Retrieval-Augmented Generation (RAG) flow.

        Supports two modes:
        1. Enhanced RAG (if enabled): Hybrid search + reranking + deduplication + exact source
        2. Standard RAG: Semantic search + standard LLM generation
        
        Args:
            user_question: The user's question
            top_k: Number of results to retrieve (optional)
            custom_system_prompt: Optional custom system prompt (e.g., for WhatsApp formatting)
        """
        if self.use_enhanced_rag:
            return self._process_query_enhanced(user_question, top_k, custom_system_prompt, request_context)
        else:
            return self._process_query_standard(user_question, top_k, custom_system_prompt, request_context)

    def _process_query_standard(
        self,
        user_question: str,
        top_k: int = None,
        custom_system_prompt: Optional[str] = None,
        request_context: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, List[Dict[str, Any]]]:
        """Standard RAG flow (semantic search + LLM generation)"""

        # 1. RETRIEVAL (R)
        print(f"\n🔍 Query: {user_question}")

        # Check if we should use demo mode (skip similarity search for small knowledge bases)
        from config.config import DEMO_MODE_THRESHOLD
        use_demo_mode = False
        if DEMO_MODE_THRESHOLD > 0:
            try:
                stats = self.vector_store.get_stats()
                if stats:
                    total_chunks = stats.get('total_vector_count', 0) or stats.get('vectors_count', 0) or stats.get('points_count', 0) or 0
                    if total_chunks > 0 and total_chunks <= DEMO_MODE_THRESHOLD:
                        use_demo_mode = True
                        print(f"🚀 Demo mode enabled: {total_chunks} chunks (≤{DEMO_MODE_THRESHOLD} threshold)")
                        print("   Skipping similarity search, using all chunks for faster response")
            except Exception as e:
                print(f"⚠️  Could not check demo mode: {e}, using normal search")

        # Use default Q&A prompt
        question_type = "default"
        prompt_config = get_prompt_config(question_type)
        # Use explicit top_k override if provided, otherwise use global DEFAULT_TOP_K
        n_results = top_k if top_k is not None else DEFAULT_TOP_K

        if not use_demo_mode:
            print(f"📊 Retrieving {n_results} chunks (global DEFAULT_TOP_K={DEFAULT_TOP_K})")
            print("─" * 60)

            # Convert the question into a vector using OpenAI embeddings
            try:
                query_embedding = self.embedding_service.generate_embedding(user_question)
            except Exception as e:
                print(f"Error generating query embedding: {e}")
                return f"Error generating embedding: {e}", []

            # Semantic Search
            try:
                search_results = self.vector_store.search(query_embedding, top_k=n_results)
            except Exception as e:
                print(f"Error querying vector store: {e}")
                return f"Error querying database: {e}", []
        else:
            # Demo mode: Get all chunks without similarity search
            print("─" * 60)
            try:
                search_results = self.vector_store.get_all_chunks()
                print(f"📊 Retrieved all {len(search_results)} chunks (demo mode)")
            except Exception as e:
                print(f"Error retrieving all chunks: {e}")
                return f"Error retrieving chunks: {e}", []

        # Extract context and metadata
        context_chunks = []
        sources = []

        print(f"📦 Processing {len(search_results)} search results")

        for i, result in enumerate(search_results, 1):
            # Clean chunk text before adding to context
            cleaned_text = self._clean_chunk_text(result['text'])
            context_chunks.append(cleaned_text)
            source_file = result['metadata'].get('source', 'Unknown')
            file_type = result['metadata'].get('file_type', '')
            similarity = result['score']

            print(f"  [{i}] {source_file} (similarity: {similarity:.3f})")
            sources.append({
                "file": source_file,
                "type": file_type,
                "similarity": f"{similarity:.3f}"
            })

        print(f"📊 Built sources list with {len(sources)} items")

        context = "\n---\n".join(context_chunks)

        # 2. AUGMENTATION (A) & 3. GENERATION (G)
        system_prompt = custom_system_prompt if custom_system_prompt else prompt_config["system"]
        user_prompt = f"Context:\n{context}\n\nQuestion: {user_question}"

        print(f"\n🤖 Generating answer with LLM...")

        if request_context and request_context.get("channel") == "whatsapp":
            self._log_whatsapp_llm_payload(
                request_context=request_context,
                payload={
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "channel": request_context.get("channel"),
                    "phone_number": request_context.get("phone_number"),
                    "session_id": request_context.get("session_id"),
                    "flow_id": request_context.get("flow_id"),
                    "node_id": request_context.get("node_id"),
                    "message_id": request_context.get("message_id"),
                    "rag_mode": "standard",
                    "stage": "llm_generation",
                    "user_question": user_question,
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "retrieved_chunks": [
                        {
                            "clean_text": context_chunks[idx],
                            "raw_text": search_results[idx].get('text') if idx < len(search_results) else None,
                            "score": search_results[idx].get('score') if idx < len(search_results) else None,
                            "metadata": search_results[idx].get('metadata') if idx < len(search_results) else {}
                        }
                        for idx in range(len(context_chunks))
                    ],
                    "sources": sources
                }
            )

        try:
            answer = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=prompt_config["temperature"],
                max_tokens=prompt_config["max_tokens"]
            )
        except Exception as e:
            print(f"Error generating LLM response: {e}")
            return f"Error generating response: {e}", sources

        # Check if we should use fallback response (LLM says "no info" but we have >40% similarity chunks)
        fallback_answer, use_fallback = self.fallback_service.create_fallback_response(
            original_answer=answer,
            sources=sources,
            search_results=search_results,
            question=user_question,
            threshold=0.4  # 40% similarity threshold
        )

        if use_fallback:
            print(f"\n⚠️  LLM returned 'no info' but found relevant chunks (>40% similarity)")
            print(f"✓ Using fallback response with best matching content")
            answer = fallback_answer
        else:
            print(f"\n✓ Answer generated")

        print("─" * 60)

        return answer, sources

    def _process_query_enhanced(
        self,
        user_question: str,
        top_k: int = None,
        custom_system_prompt: Optional[str] = None,
        request_context: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Enhanced RAG flow with:
        1. Hybrid Search (semantic + keyword)
        2. Semantic Reranking
        3. Chunk Deduplication
        4. Exact Source Preservation
        """
        print(f"\n🔍 Query: {user_question}")
        print(f"🚀 Using Enhanced RAG Pipeline")

        # Use default Q&A prompt
        question_type = "default"
        n_results = top_k if top_k is not None else DEFAULT_TOP_K

        print(f"📊 Target: {n_results} final results")
        print("─" * 60)

        # Check if we should use demo mode (skip similarity search for small knowledge bases)
        from config.config import DEMO_MODE_THRESHOLD
        use_demo_mode = False
        if DEMO_MODE_THRESHOLD > 0:
            try:
                stats = self.vector_store.get_stats()
                if stats:
                    total_chunks = stats.get('total_vector_count', 0) or stats.get('vectors_count', 0) or stats.get('points_count', 0) or 0
                    if total_chunks > 0 and total_chunks <= DEMO_MODE_THRESHOLD:
                        use_demo_mode = True
                        print(f"\n🚀 Demo mode enabled: {total_chunks} chunks (≤{DEMO_MODE_THRESHOLD} threshold)")
                        print("   Skipping similarity search, using all chunks for faster response")
            except Exception as e:
                print(f"⚠️  Could not check demo mode: {e}, using normal search")

        # STEP 1: Hybrid Search (Semantic + Keyword with RRF) OR Demo Mode (All Chunks)
        if use_demo_mode:
            print("\n[Step 1/4] Demo Mode - Retrieving All Chunks")
            try:
                search_results = self.vector_store.get_all_chunks()
                print(f"  ✓ Retrieved all {len(search_results)} chunks")
            except Exception as e:
                print(f"  ⚠️  Error retrieving all chunks: {e}")
                return f"Error retrieving chunks: {e}", []
        else:
            print("\n[Step 1/4] Hybrid Search")
            try:
                if HYBRID_SEARCH_ENABLED and self.hybrid_service:
                    # Retrieve more initially for reranking
                    retrieval_k = n_results * 3
                    search_results = self.hybrid_service.hybrid_search(
                        query=user_question,
                        top_k=retrieval_k,
                        semantic_weight=0.5,
                        keyword_weight=0.5
                    )
                else:
                    # Fall back to semantic only
                    print("  ⚠️  Hybrid search disabled, using semantic only")
                    query_embedding = self.embedding_service.generate_embedding(user_question)
                    search_results = self.vector_store.search(query_embedding, top_k=n_results * 2)
            except Exception as e:
                print(f"  ⚠️  Hybrid search failed: {e}")
                return f"Error during retrieval: {e}", []

        # STEP 2: Semantic Reranking (skip in demo mode)
        if not use_demo_mode:
            print("\n[Step 2/4] Semantic Reranking")
            try:
                if RERANKING_ENABLED and self.reranker_service and len(search_results) > 0:
                    search_results = self.reranker_service.rerank(
                        query=user_question,
                        chunks=search_results,
                        top_k=n_results * 2  # Keep more for deduplication
                    )
                else:
                    print("  ⚠️  Reranking disabled or no results")
            except Exception as e:
                print(f"  ⚠️  Reranking failed: {e}, continuing with original results")
        else:
            print("\n[Step 2/4] Semantic Reranking (skipped in demo mode)")

        if request_context and request_context.get("channel") == "whatsapp":
            self._log_whatsapp_llm_payload(
                request_context=request_context,
                payload={
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "channel": request_context.get("channel"),
                    "phone_number": request_context.get("phone_number"),
                    "session_id": request_context.get("session_id"),
                    "flow_id": request_context.get("flow_id"),
                    "node_id": request_context.get("node_id"),
                    "message_id": request_context.get("message_id"),
                    "rag_mode": "enhanced",
                    "stage": "retrieval_before_dedup",
                    "user_question": user_question,
                    "retrieved_chunks": [
                        {
                            "chunk_id": result.get('chunk_id') or result.get('id'),
                            "text_preview": (result.get('text') or '')[:400],
                            "score": result.get('score'),
                            "metadata": result.get('metadata', {})
                        }
                        for result in search_results[:50]
                    ]
                }
            )

        # Keep original ranked list (before dedup) for downstream context stitching
        ranked_results = list(search_results) if search_results else []

        # STEP 3: Chunk Deduplication (skip in demo mode)
        if not use_demo_mode:
            print("\n[Step 3/4] Chunk Deduplication")
            try:
                if DEDUPLICATION_ENABLED and self.dedup_service and len(search_results) > 0:
                    # First: Remove semantically similar chunks
                    similarity_limit = max(n_results, 1) * self.max_chunks_per_source_cap
                    search_results = self.dedup_service.deduplicate_by_similarity(
                        chunks=search_results,
                        threshold=0.85,
                        keep_top_n=similarity_limit
                    )
                    # Second: Ensure source diversity but allow multiple chunks per source
                    search_results = self.dedup_service.filter_by_source(
                        chunks=search_results,
                        keep_top_per_source=self.max_chunks_per_source_cap
                    )
                    # Keep final list reasonably bounded for downstream stages
                    search_results = search_results[:similarity_limit]
                else:
                    print("  ⚠️  Deduplication disabled")
            except Exception as e:
                print(f"  ⚠️  Deduplication failed: {e}, continuing with original results")
        else:
            print("\n[Step 3/4] Chunk Deduplication (skipped in demo mode)")

        # STEP 4: Exact Source Preservation
        print("\n[Step 4/4] Exact Source Preservation")
        try:
            if self.exact_source_service and len(search_results) > 0:
                answer, metadata, is_exact = self.exact_source_service.get_answer(
                    query=user_question,
                    chunks=search_results,
                    all_ranked_chunks=ranked_results,
                    high_confidence_threshold=0.9,
                    medium_confidence_threshold=0.7,
                    request_context=request_context
                )

                # Build sources list
                sources = []
                if metadata.get('source'):
                    sources.append({
                        "file": metadata['source'],
                        "type": "exact_match" if is_exact else "formatted",
                        "similarity": f"{metadata.get('score', 0):.3f}",
                        "strategy": metadata.get('strategy', 'Unknown'),
                        "confidence": metadata.get('confidence', 'unknown')
                    })

                print(f"\n✓ Answer generated using {metadata.get('strategy', 'Unknown')}")
                print(f"  Confidence: {metadata.get('confidence', 'unknown')}")
                print(f"  Exact Match: {is_exact}")
                print("─" * 60)

                return answer, sources
            else:
                print("  ⚠️  Exact source service not available, falling back to standard generation")
        except Exception as e:
            print(f"  ⚠️  Exact source preservation failed: {e}")

        # Fallback: Standard LLM generation if exact source fails
        print("\n🤖 Fallback: Standard LLM Generation")
        if not search_results:
            return "I couldn't find relevant information to answer your question.", []

        # Extract context and sources
        context_chunks = []
        sources = []
        for i, result in enumerate(search_results[:n_results], 1):
            # Clean chunk text before adding to context
            cleaned_text = self._clean_chunk_text(result['text'])
            context_chunks.append(cleaned_text)
            source_file = result.get('metadata', {}).get('source', 'Unknown')
            file_type = result.get('metadata', {}).get('file_type', '')
            similarity = result.get('score', 0)

            print(f"  [{i}] {source_file} (score: {similarity:.3f})")
            sources.append({
                "file": source_file,
                "type": file_type,
                "similarity": f"{similarity:.3f}"
            })

        context = "\n---\n".join(context_chunks)

        # Get prompt config and generate
        prompt_config = get_prompt_config(question_type)
        system_prompt = custom_system_prompt if custom_system_prompt else prompt_config["system"]
        user_prompt = f"Context:\n{context}\n\nQuestion: {user_question}"

        if request_context and request_context.get("channel") == "whatsapp":
            self._log_whatsapp_llm_payload(
                request_context=request_context,
                payload={
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "channel": request_context.get("channel"),
                    "phone_number": request_context.get("phone_number"),
                    "session_id": request_context.get("session_id"),
                    "flow_id": request_context.get("flow_id"),
                    "node_id": request_context.get("node_id"),
                    "message_id": request_context.get("message_id"),
                    "rag_mode": "enhanced_fallback",
                    "stage": "llm_generation",
                    "user_question": user_question,
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "retrieved_chunks": [
                        {
                            "clean_text": context_chunks[idx],
                            "raw_text": search_results[idx].get('text') if idx < len(search_results) else None,
                            "score": search_results[idx].get('score') if idx < len(search_results) else None,
                            "metadata": search_results[idx].get('metadata', {}) if idx < len(search_results) else {}
                        }
                        for idx in range(len(context_chunks))
                    ],
                    "sources": sources
                }
            )

        try:
            answer = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=prompt_config["temperature"],
                max_tokens=prompt_config["max_tokens"]
            )
        except Exception as e:
            print(f"Error generating LLM response: {e}")
            return f"Error generating response: {e}", sources

        # Check if we should use fallback response (LLM says "no info" but we have >40% similarity chunks)
        fallback_answer, use_fallback = self.fallback_service.create_fallback_response(
            original_answer=answer,
            sources=sources,
            search_results=search_results[:n_results],
            question=user_question,
            threshold=0.4  # 40% similarity threshold
        )

        if use_fallback:
            print(f"\n⚠️  LLM returned 'no info' but found relevant chunks (>40% similarity)")
            print(f"✓ Using fallback response with best matching content")
            answer = fallback_answer
        else:
            print(f"\n✓ Answer generated")

        print("─" * 60)

        return answer, sources

    def _log_whatsapp_llm_payload(self, request_context: Optional[Dict[str, Any]], payload: Dict[str, Any]) -> None:
        """Persist WhatsApp-related LLM payloads for debugging."""
        if not request_context or request_context.get("channel") != "whatsapp":
            return
        try:
            log_whatsapp_llm_request(payload)
        except Exception as e:
            print(f"  ⚠️  Failed to log WhatsApp LLM payload: {e}")