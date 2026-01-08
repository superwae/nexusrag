"""
Optimized Reasoning Agent Service
Uses unified GPT-5 mini for answer generation + reasoning in ONE call

Flow:
1. Classification (gpt-4o-mini) - unchanged
2. RAG Retrieval (get context chunks)
3. GPT-5 mini does BOTH: generate answer + decide action - ONE CALL!
4. Execute based on decision

This is more efficient than previous approaches:
- Previous: 2-3 LLM calls (generate, evaluate, decide)
- Now: 1 GPT-5 mini call (does everything)
"""

from typing import Dict, Any, List, Optional
import datetime
from pathlib import Path
from .simple_classifier_service import SimpleClassifierService
from .web_search_service import WebSearchService
from .unified_gpt5_service import UnifiedGPT5Service
from .openai_provider import OpenAIProvider
from .llm_service import LLMService
from .blob_storage_service import BlobStorageService
from config.config import GPT5_MINI_ENABLED, GPT5_MINI_REASONING_EFFORT, WEB_SEARCH_ENABLED, OPENAI_API_KEY

from ..utils.lynxai_system_prompt import get_lynxai_prompt_simple

# Get project root for log file
import sys
project_root = Path(__file__).parent.parent.parent.parent

# Import template cache to get template URLs
try:
    from scripts.questionClassifier import get_templates_from_cache
    TEMPLATE_CACHE_AVAILABLE = True
except ImportError:
    TEMPLATE_CACHE_AVAILABLE = False
    print("⚠️  Warning: Template cache not available for template retrieval")


def log_to_file_and_console(message: str, log_file: Path = None) -> None:
    """
    Log message to file only (not console)
    
    Args:
        message: The message to log
        log_file: Path to log file (defaults to project_root/query_logs.txt)
    """
    # Write to file only (removed console printing)
    if log_file is None:
        log_file = project_root / 'query_logs.txt'
    
    try:
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(message + '\n')
    except Exception as e:
        print(f"⚠️ Warning: Could not write to log file: {e}")


class OptimizedReasoningAgentService:
    """
    Optimized agent using unified GPT-5 mini approach

    Most efficient flow:
    - Classification once
    - RAG retrieval once
    - GPT-5 mini ONCE (generates + reasons + decides)
    - Execute decision
    """

    def generate_response_stream(self, query: str, user_context: Dict[str, Any] = None, conversation_context: Dict[str, Any] = None):
        """
        REAL-TIME streaming: Stream the answer as it's generated from the LLM.

        This provides true real-time streaming, not fake chunking after generation.

        Args:
            query: User's question (may be rewritten for better RAG search)
            user_context: Optional user context
            conversation_context: Optional conversation history context from ConversationMemoryService
        """
        print("\n" + "=" * 80)
        print("🚀 STREAMING MODE - Real-time response generation")
        print("=" * 80)

        # STEP 1: RAG Retrieval (fast, no streaming needed)
        # Note: Template classification removed - now handled directly by RAG + LLM
        print("\n[Step 1/2] RAG Retrieval")
        rag_context, rag_sources, avg_similarity, rag_chunks = self._retrieve_rag_context(query)

        if rag_context:
            print(f"  ✓ Retrieved {len(rag_sources)} sources, avg similarity: {avg_similarity:.3f}")
        else:
            print("  ⚠️  No RAG context found - falling back to LLM general knowledge")
            # FALLBACK: Use LLM's general knowledge when RAG finds nothing
            system_prompt_content = get_lynxai_prompt_simple() + """

**Note:** No specific information was found in the knowledge base. Please answer using your general knowledge."""

            prompt = f"Question: {query}"

            # ============================================================
            # 📊 LOGGING: Final Query and Prompt (No RAG Fallback)
            # ============================================================
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            log_to_file_and_console(f"\n{'='*80}")
            log_to_file_and_console(f"📝 FINAL USER QUERY (No RAG - General Knowledge)")
            log_to_file_and_console(f"Timestamp: {timestamp}")
            log_to_file_and_console(f"{'='*80}")
            log_to_file_and_console(f"{query}")
            log_to_file_and_console(f"{'='*80}\n")

            log_to_file_and_console(f"\n{'='*80}")
            log_to_file_and_console(f"📤 FINAL PROMPT SENT TO MODEL (No RAG - General Knowledge)")
            log_to_file_and_console(f"{'='*80}")
            log_to_file_and_console(f"SYSTEM PROMPT:\n{system_prompt_content}")
            log_to_file_and_console(f"\nUSER PROMPT:\n{prompt}")
            log_to_file_and_console(f"{'='*80}\n")

            # Use conversation-aware streaming if context is available
            if conversation_context:
                messages = self._build_messages_with_context(system_prompt_content, prompt, conversation_context)
                full_response = ""
                for chunk in self.llm_service.provider.generate_chat_response_stream(
                    messages=messages,
                    temperature=0.7,
                    max_tokens=16384
                ):
                    full_response += chunk
                    yield chunk

                # ============================================================
                # 📥 LOGGING: Model Response (No RAG Fallback)
                # ============================================================
                log_to_file_and_console(f"\n{'='*80}")
                log_to_file_and_console(f"📥 RESPONSE RETURNED BY MODEL (No RAG - General Knowledge)")
                log_to_file_and_console(f"{'='*80}")
                log_to_file_and_console(f"{full_response}")
                log_to_file_and_console(f"{'='*80}\n")
            else:
                full_response = ""
                for chunk in self.llm_service.provider.generate_response_stream(
                    system_prompt="",
                    user_prompt=system_prompt_content + "\n" + prompt,
                    temperature=0.7,
                    max_tokens=16384
                ):
                    full_response += chunk
                    yield chunk

                # ============================================================
                # 📥 LOGGING: Model Response (No RAG Fallback)
                # ============================================================
                log_to_file_and_console(f"\n{'='*80}")
                log_to_file_and_console(f"📥 RESPONSE RETURNED BY MODEL (No RAG - General Knowledge)")
                log_to_file_and_console(f"{'='*80}")
                log_to_file_and_console(f"{full_response}")
                log_to_file_and_console(f"{'='*80}\n")

            print("\n" + "=" * 80)
            print("✓ Streaming Complete (General Knowledge Fallback)")
            print("=" * 80)
            return

        # STEP 2: Real-time streaming generation
        print("\n[Step 2/2] Streaming LLM Response")

        # Check fast track conditions
        if avg_similarity >= 0.49 and len(rag_sources) >= 3:
            print(f"  ⚡ FAST TRACK - Using GPT-4o with streaming")
            if conversation_context:
                ctx_type = conversation_context.get('type', 'unknown')
                summary = conversation_context.get('summary')
                print(f"  → With conversation context ({ctx_type})")
                if summary:
                    print(f"     Summary: {summary[:100]}...")
                else:
                    print(f"     Summary: None (first message)")
            else:
                print(f"  → No conversation context (new conversation)")

            # Build prompt for GPT-4o
            prompt = f""" Question: {query}

CRITICAL INSTRUCTIONS - READ CAREFULLY (INTERNAL ONLY, DO NOT MENTION IN ANSWER):
1. The context below comes from multiple sections. YOU MUST read through ALL of it before answering.
2. The answer may be in any part of the context – often not in the first section.
3. If the question asks about a SPECIFIC entity (like "ORION-SCAN"), carefully search the entire context for that entity name or related headings like "Service X: ORION-SCAN".
4. Look for patterns like: "Eligibility Rules:", "Execution Details:", "Output:", "Service N: [NAME]"
5. For questions about time, limits, formats, or requirements – quote the EXACT values (e.g., "01:00 and 05:00 UTC", "50,000 records", "CSV or Parquet").

IMPORTANT: Do NOT conclude "not specified" unless you have actually read ALL of the context and confirmed the information is missing.

Context:
{rag_context} """
            system_prompt_content = get_lynxai_prompt_simple() + """

**CRITICAL MANDATORY RULES (INTERNAL ONLY):**
1. **READ ALL CONTEXT** – The context may be split into multiple sections; read ALL of it before answering.
2. **ENTITY-SPECIFIC SEARCH** – If asked about "ORION-SCAN", find the section that clearly describes that entity.
3. **EXTRACT EXACT VALUES** – For rules/limits/time questions, copy the EXACT numbers from relevant sections such as eligibility rules and execution details.
4. **DON'T CONFUSE ENTITIES** – Multiple services may be mentioned. Answer ONLY about the specific one asked.
5. **NEVER SAY "not specified"** if the data IS in ANY part of the context – search thoroughly first!
6. **USER-FACING RULE** – Do NOT mention internal concepts like "chunks", "CHUNK 1", "CHUNK 2", or similar in your final answer."""

            # ============================================================
            # 📊 LOGGING: Final Query and Prompt (Fast Track - GPT-4o)
            # ============================================================
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            log_to_file_and_console(f"\n{'='*80}")
            log_to_file_and_console(f"📝 FINAL USER QUERY (Fast Track - GPT-4o)")
            log_to_file_and_console(f"Timestamp: {timestamp}")
            log_to_file_and_console(f"{'='*80}")
            log_to_file_and_console(f"{query}")
            log_to_file_and_console(f"{'='*80}\n")

            log_to_file_and_console(f"\n{'='*80}")
            log_to_file_and_console(f"📤 FINAL PROMPT SENT TO MODEL (Fast Track - GPT-4o)")
            log_to_file_and_console(f"{'='*80}")
            log_to_file_and_console(f"SYSTEM PROMPT:\n{system_prompt_content}")
            log_to_file_and_console(f"\nUSER PROMPT:\n{prompt}")
            log_to_file_and_console(f"{'='*80}\n")

            # Use conversation-aware streaming if context is available
            if conversation_context:
                # Build messages with conversation history
                messages = self._build_messages_with_context(system_prompt_content, prompt, conversation_context)
                # Stream with chat API (messages)
                full_response = ""
                for chunk in self.gpt4o_service.provider.generate_chat_response_stream(
                    messages=messages,
                    temperature=0.3,
                    max_tokens=16384
                ):
                    full_response += chunk
                    yield chunk
                
                # ============================================================
                # 📥 LOGGING: Model Response (Fast Track - GPT-4o)
                # ============================================================
                log_to_file_and_console(f"\n{'='*80}")
                log_to_file_and_console(f"📥 RESPONSE RETURNED BY MODEL (Fast Track - GPT-4o)")
                log_to_file_and_console(f"{'='*80}")
                log_to_file_and_console(f"{full_response}")
                log_to_file_and_console(f"{'='*80}\n")
            else:
                # Stream without conversation context (legacy mode)
                full_response = ""
                for chunk in self.gpt4o_service.provider.generate_response_stream(
                    system_prompt="",
                    user_prompt=system_prompt_content + "\n" + prompt,
                    temperature=0.3,
                    max_tokens=16384
                ):
                    full_response += chunk
                    yield chunk
                
                # ============================================================
                # 📥 LOGGING: Model Response (Fast Track - GPT-4o)
                # ============================================================
                log_to_file_and_console(f"\n{'='*80}")
                log_to_file_and_console(f"📥 RESPONSE RETURNED BY MODEL (Fast Track - GPT-4o)")
                log_to_file_and_console(f"{'='*80}")
                log_to_file_and_console(f"{full_response}")
                log_to_file_and_console(f"{'='*80}\n")

        else:
            print(f"  → Standard path - Using default LLM with streaming")
            if conversation_context:
                ctx_type = conversation_context.get('type', 'unknown')
                summary = conversation_context.get('summary')
                print(f"  → With conversation context ({ctx_type})")
                if summary:
                    print(f"     Summary: {summary[:100]}...")
                else:
                    print(f"     Summary: None (first message)")
            else:
                print(f"  → No conversation context (new conversation)")

            # Build prompt for standard response
            prompt = f""" Question: {query}

CRITICAL INSTRUCTIONS - READ CAREFULLY (INTERNAL ONLY, DO NOT MENTION IN ANSWER):
1. The context below comes from multiple sections. YOU MUST read through ALL of it before answering.
2. The answer may be in any part of the context – often not in the first section.
3. If the question asks about a SPECIFIC entity (like "ORION-SCAN"), carefully search the entire context for that entity name or related headings.
4. For questions about time, limits, formats, or requirements – quote the EXACT values from the context.

IMPORTANT: Do NOT conclude "not specified" unless you have actually read ALL of the context and confirmed the information is missing.

Context:
{rag_context} """
            system_prompt_content = get_lynxai_prompt_simple() + """

**CRITICAL MANDATORY RULES (INTERNAL ONLY):**
1. **READ ALL CONTEXT** – The context may be split into multiple sections; read ALL of it before answering.
2. **ENTITY-SPECIFIC SEARCH** – If asked about a specific entity, find that entity's section in the context.
3. **EXTRACT EXACT VALUES** – For rules/limits/time questions, copy the EXACT numbers from the context.
4. **DON'T CONFUSE ENTITIES** – Multiple entities may be mentioned. Answer ONLY about the one asked.
5. **NEVER SAY "not specified"** if the data IS in ANY part of the context – search thoroughly first!
6. **PRESERVE THE SEQUENCE/FLOW** – If the context presents Step 1→2→3, keep that exact order.
7. **USER-FACING RULE** – Do NOT mention internal concepts like "chunks", "CHUNK 1", "CHUNK 2", or similar in your final answer."""

            # ============================================================
            # 📊 LOGGING: Final Query and Prompt (Standard Path)
            # ============================================================
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            log_to_file_and_console(f"\n{'='*80}")
            log_to_file_and_console(f"📝 FINAL USER QUERY (Standard Path)")
            log_to_file_and_console(f"Timestamp: {timestamp}")
            log_to_file_and_console(f"{'='*80}")
            log_to_file_and_console(f"{query}")
            log_to_file_and_console(f"{'='*80}\n")

            log_to_file_and_console(f"\n{'='*80}")
            log_to_file_and_console(f"📤 FINAL PROMPT SENT TO MODEL (Standard Path)")
            log_to_file_and_console(f"{'='*80}")
            log_to_file_and_console(f"SYSTEM PROMPT:\n{system_prompt_content}")
            log_to_file_and_console(f"\nUSER PROMPT:\n{prompt}")
            log_to_file_and_console(f"{'='*80}\n")

            # Use conversation-aware streaming if context is available
            if conversation_context:
                # Build messages with conversation history
                messages = self._build_messages_with_context(system_prompt_content, prompt, conversation_context)
                # Stream with chat API (messages)
                full_response = ""
                for chunk in self.llm_service.provider.generate_chat_response_stream(
                    messages=messages,
                    temperature=0.3,
                    max_tokens=16384
                ):
                    full_response += chunk
                    yield chunk
                
                # ============================================================
                # 📥 LOGGING: Model Response (Standard Path)
                # ============================================================
                log_to_file_and_console(f"\n{'='*80}")
                log_to_file_and_console(f"📥 RESPONSE RETURNED BY MODEL (Standard Path)")
                log_to_file_and_console(f"{'='*80}")
                log_to_file_and_console(f"{full_response}")
                log_to_file_and_console(f"{'='*80}\n")
            else:
                # Stream without conversation context (legacy mode)
                full_response = ""
                for chunk in self.llm_service.provider.generate_response_stream(
                    system_prompt="",
                    user_prompt=system_prompt_content + "\n" + prompt,
                    temperature=0.3,
                    max_tokens=16384
                ):
                    full_response += chunk
                    yield chunk
                
                # ============================================================
                # 📥 LOGGING: Model Response (Standard Path)
                # ============================================================
                log_to_file_and_console(f"\n{'='*80}")
                log_to_file_and_console(f"📥 RESPONSE RETURNED BY MODEL (Standard Path)")
                log_to_file_and_console(f"{'='*80}")
                log_to_file_and_console(f"{full_response}")
                log_to_file_and_console(f"{'='*80}\n")

        print("\n" + "=" * 80)
        print("✓ Streaming Complete")
        print("=" * 80)

    def __init__(self,
                 llm_service,
                 embedding_service,
                 vector_store,
                 simple_classifier: Optional[SimpleClassifierService] = None,
                 web_search_service: Optional[WebSearchService] = None,
                 unified_gpt5_service: Optional[UnifiedGPT5Service] = None,
                 enable_web_search: bool = True,
                 enable_gpt5: bool = True):
        """
        Initialize optimized reasoning agent

        Args:
            llm_service: LLM service
            embedding_service: Embedding service (for RAG)
            vector_store: Vector store (for RAG)
            simple_classifier: Simple template detector (ONLY for templates)
            web_search_service: Web search service
            unified_gpt5_service: Unified GPT-5 service
            enable_web_search: Enable web search
            enable_gpt5: Enable GPT-5 mini unified approach
        """
        self.llm_service = llm_service
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.enable_web_search = enable_web_search and WEB_SEARCH_ENABLED
        self.enable_gpt5 = enable_gpt5 and GPT5_MINI_ENABLED

        # Initialize services
        self.simple_classifier = simple_classifier or SimpleClassifierService(llm_service)
        self.web_search_service = web_search_service or WebSearchService(llm_service)

        # Initialize blob storage service for template retrieval
        try:
            self.blob_storage_service = BlobStorageService()
            print("✓ Blob Storage Service initialized for template retrieval")
        except Exception as e:
            print(f"⚠️  Blob Storage Service initialization failed: {e}")
            self.blob_storage_service = None

        # Initialize gpt-4.1-2025-04-14 for fast track with deep thinking
        gpt4o_provider = OpenAIProvider(api_key=OPENAI_API_KEY, model="gpt-4.1-2025-04-14")
        self.gpt4o_service = LLMService(gpt4o_provider)
        print("✓ gpt-4.1-2025-04-14 initialized for fast track (deep thinking)")

        # Initialize unified GPT-5 service
        if self.enable_gpt5:
            self.unified_gpt5 = unified_gpt5_service or UnifiedGPT5Service(
                reasoning_effort=GPT5_MINI_REASONING_EFFORT,
                web_search_service=self.web_search_service
            )
            print(f"✓ Unified GPT-5 mini enabled (effort: {GPT5_MINI_REASONING_EFFORT})")
        else:
            self.unified_gpt5 = None
            print("ℹ️  GPT-5 mini disabled, using fallback")

    def _get_template_url_by_name(self, template_name: str) -> Optional[str]:
        """
        Get template URL from cache by template name

        Args:
            template_name: Name of the template

        Returns:
            Template URL or None if not found
        """
        if not TEMPLATE_CACHE_AVAILABLE:
            return None

        try:
            templates = get_templates_from_cache()
            for template in templates:
                if template.get('template_name') == template_name:
                    return template.get('url')
            return None
        except Exception as e:
            print(f"  ⚠️  Error getting template URL: {e}")
            return None

    def process_query(self, query: str, user_context: Dict[str, Any] = None, conversation_context: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Process query using optimized unified approach

        Flow:
        1. Classification (gpt-4o-mini)
        2. RAG Retrieval
        3. GPT-5 mini: answer + reasoning + decision (ONE CALL!)
        4. Execute

        Args:
            query: User's question
            user_context: Optional user context
            conversation_context: Optional conversation history context from ConversationMemoryService

        Returns:
            Dict with answer, sources, reasoning, etc.
        """
        print("\n" + "=" * 80)
        print("🚀 OPTIMIZED REASONING AGENT")
        print("   Simplified: RAG → GPT-5 Mini Decides")
        print("=" * 80)

        # Dummy classification for backward compatibility (template detection removed)
        classification = {
            'is_template': False,
            'template_name': None,
            'template_type': 'regular',
            'confidence': 1.0
        }

        # STEP 1: ALWAYS Try RAG First (no skipping!)
        # Note: Template classification removed - now handled directly by RAG + LLM
        print("\n[Step 1/3] RAG Retrieval (Always Attempted)")
        print("  → Retrieving RAG context...")
        rag_context, rag_sources, avg_similarity, rag_chunks = self._retrieve_rag_context(query)

        if rag_context:
            print(f"  ✓ Retrieved {len(rag_sources)} sources")
            print(f"  ✓ Avg similarity: {avg_similarity:.3f}")
        else:
            print("  ⚠️  No RAG context found")

        # STEP 2: GPT-5 Mini Unified Call (ONE CALL for everything)
        print("\n[Step 2/3] GPT-5 Mini: Generate + Reason + Decide")

        # Fast track for good RAG matches using GPT-4o (gpt-4.1) with deep thinking
        if rag_context and avg_similarity >= 0.35 and len(rag_sources) >= 3:
            print(f"  ⚡ FAST TRACK - Good RAG match detected")
            print(f"  → Similarity: {avg_similarity:.3f} (≥0.35 threshold)")
            print(f"  → Sources: {len(rag_sources)} (≥3 required)")
            print(f"  → Using GPT-4o (gpt-4.1) with deep thinking")
            if conversation_context:
                print(f"  → With conversation context ({conversation_context.get('type', 'unknown')})")

            result = self._generate_fast_answer(query, rag_context, rag_sources, avg_similarity, conversation_context)

        elif self.enable_gpt5 and self.unified_gpt5 and rag_context:
            # Use unified GPT-5 mini (most efficient!)
            result = self.unified_gpt5.generate_and_decide(
                query=query,
                rag_context=rag_context,
                rag_sources=rag_sources,
                avg_similarity=avg_similarity,
                classification=classification
            )
        elif rag_context:
            # Fallback: use standard LLM for answer generation
            print("  → GPT-5 disabled, using standard answer generation")
            result = self._fallback_generation(query, rag_context, avg_similarity)
        else:
            # No RAG context, need to search web or return no answer
            result = {
                'answer': '',
                'action': 'search_web' if self.enable_web_search else 'no_answer',
                'reasoning': 'No RAG context available',
                'confidence': 0.3,
                'answer_quality': 'none',
                'web_search_needed': True,
                'web_search_reason': 'No internal knowledge found'
            }

        print(f"  ✓ Action: {result['action']}")
        print(f"  ✓ Quality: {result.get('answer_quality', 'unknown')}")
        print(f"  ✓ Reasoning: {result.get('reasoning', 'N/A')[:80]}...")

        # STEP 3: Execute Decision
        print("\n[Step 3/3] Execute Decision")
        final_result = self._execute_decision(query, result, rag_sources, classification, rag_chunks)

        print("\n" + "=" * 80)
        print("✓ Optimized Agent Complete")
        print("=" * 80)

        return final_result

    def _retrieve_rag_context(self, query: str) -> tuple:
        """
        Retrieve RAG context using source-based retrieval strategy:
        1. Get initial top chunks
        2. Find the source with the MAXIMUM chunk score
        3. Retrieve ALL chunks from that source by name
        4. ALSO include any other chunks with score > 20%
        5. Exclude chunks with score < 10%
        6. Group and send to GPT

        Returns:
            (context_text, sources, avg_similarity, chunks_used)
            - context_text: Combined text from all chunks
            - sources: List of source metadata with similarity scores
            - avg_similarity: Average similarity score
            - chunks_used: List of chunk dictionaries with full metadata for logging
        """
        try:
            # Generate embedding
            query_embedding = self.embedding_service.generate_embedding(query)

            # STEP 1: Get initial top chunks
            from config.config import DEFAULT_TOP_K
            initial_results = self.vector_store.search(query_embedding, top_k=DEFAULT_TOP_K)

            if not initial_results:
                return None, [], 0.0, []

            # STEP 2: Find the chunk with MAXIMUM score
            print(f"  → Got {len(initial_results)} initial chunks")
            max_chunk = max(initial_results, key=lambda x: x.get('score', 0))
            max_score = max_chunk.get('score', 0)
            best_source_name = max_chunk['metadata'].get('source', 'Unknown')

            print(f"  → Maximum chunk score: {max_score:.3f}")
            print(f"  → Best source: {best_source_name}")

            # STEP 3: Get chunks from best source
            # First, check how many chunks from best source are in initial results
            best_source_chunks_initial = [
                chunk for chunk in initial_results
                if chunk['metadata'].get('source', 'Unknown') == best_source_name
            ]
            print(f"  → Found {len(best_source_chunks_initial)} chunks from best source in initial results")

            # If most initial results are from one source AND scores are high,
            # there might be MORE relevant chunks we're missing - fetch more from DB
            DEEP_RETRIEVAL_THRESHOLD = 0.50  # If best score > 50%, consider deep retrieval
            if (len(best_source_chunks_initial) >= DEFAULT_TOP_K * 0.6  # 60%+ from same source
                and max_score >= DEEP_RETRIEVAL_THRESHOLD):
                # Fetch more chunks from DB to find additional chunks from best source
                print(f"  → Deep retrieval: Fetching more chunks to find full source content...")
                try:
                    extended_results = self.vector_store.search(query_embedding, top_k=50)
                    # Filter to get all chunks from best source
                    best_source_chunks = [
                        chunk for chunk in extended_results
                        if chunk['metadata'].get('source', 'Unknown') == best_source_name
                    ]
                    print(f"  → Deep retrieval: Got {len(best_source_chunks)} chunks from source")
                except Exception as e:
                    print(f"  → Deep retrieval failed ({e}), using initial results")
                    best_source_chunks = best_source_chunks_initial
            else:
                best_source_chunks = best_source_chunks_initial

            # STEP 4: Add high-quality chunks from OTHER sources (score > 20%)
            HIGH_QUALITY_THRESHOLD = 0.20
            other_high_quality_chunks = [
                chunk for chunk in initial_results
                if chunk['metadata'].get('source', 'Unknown') != best_source_name
                and chunk.get('score', 0) > HIGH_QUALITY_THRESHOLD
            ]

            if other_high_quality_chunks:
                print(f"  → Adding {len(other_high_quality_chunks)} high-quality chunks (>20%) from other sources")

            # Combine: best source chunks + bonus chunks
            #all_source_chunks = best_source_chunks + other_high_quality_chunks
            all_source_chunks = best_source_chunks
            
            # STEP 5: Filter chunks with score >= 10% (exclude < 10%)
            MIN_SCORE_THRESHOLD = 0.10
            filtered_chunks = [
                chunk for chunk in all_source_chunks
                if chunk.get('score', 0) >= MIN_SCORE_THRESHOLD
            ]

            excluded_count = len(all_source_chunks) - len(filtered_chunks)
            if excluded_count > 0:
                print(f"  → Excluded {excluded_count} chunks with score < {MIN_SCORE_THRESHOLD:.0%}")

            # Sort by score (highest first)
            filtered_chunks.sort(key=lambda x: x.get('score', 0), reverse=True)

            # STEP 6: Limit to max chunks to stay within LLM context window
            # ~50 chunks * ~500 tokens/chunk = ~25,000 tokens (safe for most models)
            MAX_CHUNKS = 50
            if len(filtered_chunks) > MAX_CHUNKS:
                print(f"  → Limiting from {len(filtered_chunks)} to {MAX_CHUNKS} chunks (LLM context limit)")
                filtered_chunks = filtered_chunks[:MAX_CHUNKS]

            print(f"  ✓ Final: {len(filtered_chunks)} chunks total")

            # STEP 6: Extract context and metadata
            context_chunks = []
            sources = []
            similarities = []
            chunks_used = []

            for result in filtered_chunks:
                context_chunks.append(result['text'])

                # Extract similarity
                sim = result.get('score', 0)
                try:
                    similarities.append(float(sim))
                except:
                    pass

                # Build source metadata
                source = {
                    'file': result['metadata'].get('source', 'Unknown'),
                    'type': result['metadata'].get('file_type', ''),
                    'similarity': f"{sim:.3f}" if isinstance(sim, (int, float)) else str(sim)
                }
                sources.append(source)

                # Build chunk metadata for logging
                chunk_info = {
                    'text': result.get('text', '')[:500],  # Truncate for storage
                    'source': result['metadata'].get('source', 'Unknown'),
                    'score': float(sim) if isinstance(sim, (int, float)) else 0.0,
                    'file_type': result['metadata'].get('file_type', ''),
                    'chunk_id': result.get('id') or result['metadata'].get('chunk_id')
                }
                chunks_used.append(chunk_info)

            # Combine context WITH CHUNK NUMBERING for better LLM scanning
            numbered_chunks = []
            for i, chunk in enumerate(context_chunks):
                numbered_chunks.append(f"=== CHUNK {i+1} of {len(context_chunks)} ===\n{chunk}")
            context_text = "\n\n".join(numbered_chunks)
            avg_sim = sum(similarities) / len(similarities) if similarities else 0

            print(f"  ✓ Average similarity: {avg_sim:.3f}")

            return context_text, sources, avg_sim, chunks_used

        except Exception as e:
            print(f"  ⚠️  RAG retrieval error: {e}")
            import traceback
            traceback.print_exc()
            return None, [], 0.0, []

    def _fallback_generation(self, query: str, rag_context: str, avg_similarity: float) -> Dict[str, Any]:
        """Fallback answer generation if GPT-5 disabled - with LynxAI style"""

        # LynxAI-style prompt for answer generation
        prompt = f"""Context:{rag_context} Question: {query}"""

        try:
            answer = self.llm_service.generate_response(
                system_prompt="""
                    When presenting information, ensure the response is visually structured, clear, and professionally styled.
                    📋 Formatting Guidelines: Use tables for data comparison, attribute listings, or structured information.
                    Use bullet points and numbered lists for steps, summaries, or grouped ideas. Apply CSS styling or inline HTML where appropriate to enhance readability and hierarchy (e.g., headings, highlights, color-coded sections).
                    Maintain consistency in typography, spacing, and layout. Ensure that formatting improves clarity, not just aesthetics.""",
                user_prompt=get_lynxai_prompt_simple() + "\n" +query  ,
                temperature=0.3,  # Higher temp for more creative, expansive responses
                max_tokens=16384  # Maximum for comprehensive, detailed answers
            )

            # Simple decision logic
            if avg_similarity >= 0.6:
                action = 'return_answer'
                quality = 'good'
                web_needed = False
            else:
                action = 'search_web'
                quality = 'fair'
                web_needed = True

            return {
                'answer': answer,
                'action': action,
                'reasoning': 'Fallback: Standard LynxAI-style answer generation',
                'confidence': 0.6,
                'answer_quality': quality,
                'web_search_needed': web_needed,
                'web_search_reason': 'Using standard approach'
            }

        except Exception as e:
            print(f"  ⚠️  Fallback generation failed: {e}")
            # LynxAI-style error message
            return {
                'answer': """Hi there! 👋

I encountered an issue generating your answer.

## ⚠️ What happened:
There was a technical error processing your request.

## 💡 What you can do:
- ✅ Try asking your question again
- 📝 Rephrase your question if needed
- 🤝 Reach out to support if the issue persists

I'm here to help! 💪""",
                'action': 'no_answer',
                'reasoning': f'Error: {e}',
                'confidence': 0.0,
                'answer_quality': 'none',
                'web_search_needed': False,
                'web_search_reason': 'Generation failed'
            }

    def _build_messages_with_context(self, system_prompt: str, user_prompt: str, conversation_context: Dict[str, Any] = None) -> List[Dict[str, str]]:
        """
        Build message list for LLM including conversation summary

        Args:
            system_prompt: System instruction
            user_prompt: Current user prompt
            conversation_context: Optional conversation context with cumulative summary

        Returns:
            List of messages for LLM API
        """
        messages = [{"role": "system", "content": system_prompt}]

        # Add cumulative summary if available
        if conversation_context:
            summary = conversation_context.get("summary")
            
            print(f"\n[DEBUG] Building messages with conversation context:")
            print(f"  Context type: {conversation_context.get('type')}")
            
            if summary:
                print(f"  Adding cumulative summary: {summary[:100]}...")
                messages.append({
                    "role": "system",
                    "content": f"Previous conversation context: {summary}"
                })
            else:
                print(f"  No summary yet (first message in conversation)")
            
            print(f"  Total messages built: {len(messages)} (including system prompt)")
        else:
            print(f"\n[DEBUG] No conversation context - building single message")

        # Add current user prompt
        messages.append({"role": "user", "content": user_prompt})

        return messages

    def _generate_fast_answer(self,
                             query: str,
                             rag_context: str,
                             rag_sources: List[Dict],
                             avg_similarity: float,
                             conversation_context: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        P2 Optimization: Fast answer generation for good RAG matches

        Skips GPT-5 reasoning when RAG quality is good (similarity ≥0.35)
        Saves ~2 seconds per query by using lightweight generation

        Args:
            query: User's question
            rag_context: RAG context
            rag_sources: Source documents
            avg_similarity: Average similarity score

        Returns:
            Result dict with answer and metadata
        """
        print(f"  → Using GPT-4o (gpt-4.1) with deep thinking for fast track")

        # CRITICAL: Include ALL context (without exposing internal CHUNK numbering to the user)
        prompt = f"""Question: {query}

CRITICAL INSTRUCTIONS - READ CAREFULLY (INTERNAL ONLY, DO NOT MENTION IN ANSWER):
1. The context below comes from multiple chunks. YOU MUST read through ALL of it before answering.
2. The answer may be in any part of the context – often not in the first section.
3. If the question asks about a SPECIFIC entity (like \"ORION-SCAN\"), carefully search the entire context for that entity name or related headings.
4. Look for patterns like: \"Eligibility Rules:\", \"Execution Details:\", \"Output:\", \"Service N: [NAME]\".
5. For questions about time, limits, formats, or requirements – quote the EXACT values (e.g., \"01:00 and 05:00 UTC\", \"50,000 records\", \"CSV or Parquet\").

IMPORTANT: Do NOT conclude \"not specified\" unless you have actually read ALL of the context and confirmed the information is missing.

Context:
{rag_context}

LynxAI Answer Format:
- Start with a friendly greeting
- Use markdown headers with emojis
- Bold important terms
- End with encouragement
- NEVER mention chunk IDs, chunk numbers, or phrases like \"CHUNK 1\", \"CHUNK 2\" in the answer.
"""

        try:
            system_prompt_content = get_lynxai_prompt_simple() + """

**CRITICAL MANDATORY RULES (INTERNAL ONLY):**
1. **READ ALL CONTEXT** – The context may be split into multiple chunks; read ALL of it before answering.
2. **ENTITY-SPECIFIC SEARCH** – If asked about \"ORION-SCAN\", find the section that clearly describes that entity.
3. **EXTRACT EXACT VALUES** – For rules/limits/time questions, copy the EXACT numbers from relevant sections such as eligibility rules and execution details.
4. **DON'T CONFUSE ENTITIES** – Multiple services may be mentioned. Answer ONLY about the specific one asked.
5. **NEVER SAY \"not specified\"** if the data IS in ANY part of the context – search thoroughly first.
6. **PRESERVE DETAILS** – Include all exact values, formats, and constraints from the source.
7. **USER-FACING RULE** – Do NOT mention internal concepts like \"chunks\", \"CHUNK 3\", or similar in your final answer.
"""

            # Use chat messages if conversation context is available
            if conversation_context:
                messages = self._build_messages_with_context(system_prompt_content, prompt, conversation_context)
                answer = self.gpt4o_service.generate_chat_response(
                    messages=messages,
                    temperature=0.3,
                    max_tokens=16000
                )
            else:
                answer = self.gpt4o_service.generate_response(
                    system_prompt=system_prompt_content,
                    user_prompt=prompt,
                    temperature=0.3,  # Lower temp for faithful reproduction of source content
                    max_tokens=16000  # Maximum for comprehensive, detailed answers
                )

            return {
                'answer': answer,
                'action': 'return_answer',
                'reasoning': f'Excellent RAG match (similarity: {avg_similarity:.3f}) - GPT-4o (gpt-4.1) with deep thinking',
                'confidence': avg_similarity,
                'answer_quality': 'excellent',
                'web_search_needed': False,
                'web_search_reason': 'High-quality internal knowledge sufficient',
                'fast_track': True,
                'model_used': 'gpt-4o'
            }

        except Exception as e:
            print(f"  ⚠️  Fast generation failed: {e}, falling back to standard")
            # Fallback to normal GPT-5 reasoning if fast generation fails
            return self._fallback_generation(query, rag_context, avg_similarity)

    def _execute_decision(self,
                         query: str,
                         gpt5_result: Dict,
                         rag_sources: List[Dict],
                         classification: Dict,
                         rag_chunks: List[Dict] = None) -> Dict[str, Any]:
        """Execute the decision made by GPT-5 mini"""

        action = gpt5_result['action']
        rag_chunks = rag_chunks or []

        if action == 'return_answer':
            print("  → Returning GPT-5 generated answer")
            return self._format_rag_response(gpt5_result, rag_sources, rag_chunks)

        elif action == 'search_web':
            print("  → Performing web search + combining with RAG")
            return self._execute_web_search(query, gpt5_result, rag_sources, rag_chunks)

        elif action == 'synthesize_both':
            print("  → Synthesizing RAG + Web")
            return self._execute_synthesis(query, gpt5_result, rag_sources, rag_chunks)

        else:  # no_answer
            print("  → No sufficient answer available")
            return self._format_no_answer(gpt5_result)

    def _format_rag_response(self, gpt5_result: Dict, rag_sources: List[Dict], rag_chunks: List[Dict] = None) -> Dict[str, Any]:
        """Format response using GPT-5 generated answer"""

        sources = [{'source_type': 'knowledge_base', **s} for s in rag_sources]
        rag_chunks = rag_chunks or []

        return {
            'answer': gpt5_result['answer'],
            'sources': sources,
            'chunks_used': rag_chunks,
            'query_type': 'knowledge_base',
            'search_strategy': 'rag_only',
            'reasoning': gpt5_result.get('reasoning', ''),
            'gpt5_decision': gpt5_result,
            'answer_quality': gpt5_result.get('answer_quality', 'unknown')
        }

    def _execute_web_search(self, query: str, gpt5_result: Dict, rag_sources: List[Dict], rag_chunks: List[Dict] = None) -> Dict[str, Any]:
        """Execute web search - ALWAYS combined with RAG"""

        rag_chunks = rag_chunks or []

        if not self.enable_web_search:
            return {
                'answer': gpt5_result.get('answer', 'Web search is disabled.'),
                'sources': rag_sources,
                'chunks_used': rag_chunks,
                'query_type': 'rag_only',
                'search_strategy': 'web_disabled',
                'reasoning': 'Web search not enabled, using RAG only',
                'gpt5_decision': gpt5_result
            }

        try:
            # P1 Optimization: Reduce from 5 to 3 URLs for faster performance (~40% faster scraping)
            web_results = self.web_search_service.search(query, num_results=3)

            if web_results:
                web_summary = self.web_search_service.summarize_results(query, web_results)

                # ALWAYS combine RAG + Web (never web only!)
                rag_answer = gpt5_result.get('answer', '')

                # Synthesize RAG + Web with LynxAI style
                synthesis_prompt = f"""Combine knowledge base information with current web search results into a comprehensive LynxAI-style answer.

**Knowledge Base Information (Internal):**
{rag_answer}

**Current Web Information (External):**
{web_summary}

**Your Task:**
- Combine BOTH sources into one comprehensive answer
- Start with internal knowledge base info FIRST (it's most reliable)
- Add current web information to supplement and update
- Use LynxAI style: headers, emojis, bullet points, tables when appropriate
- Bold important terms
- End with encouragement
- Make it clear which info is from knowledge base vs web"""

                combined_answer = self.llm_service.generate_response(
                    system_prompt=get_lynxai_prompt_simple(),
                    user_prompt=synthesis_prompt,
                    temperature=0.5,
                    max_tokens=16000
                )

                # Combine sources: RAG first, then web
                all_sources = [{'source_type': 'knowledge_base', **s} for s in rag_sources]
                all_sources.extend([{
                    'source_type': 'web',
                    'file': r['title'],
                    'url': r['url'],
                    'snippet': r.get('snippet', ''),
                    'type': 'web_search'
                } for r in web_results])

                return {
                    'answer': combined_answer,
                    'sources': all_sources,
                    'chunks_used': rag_chunks,
                    'query_type': 'hybrid',
                    'search_strategy': 'rag_plus_web',
                    'reasoning': 'Combined RAG + Web search with LynxAI styling',
                    'gpt5_decision': gpt5_result
                }
            else:
                # Web search failed, return RAG only with LynxAI style
                print("  ⚠️  Web search returned no results, using RAG only")
                return {
                    'answer': gpt5_result.get('answer', ''),
                    'sources': rag_sources,
                    'chunks_used': rag_chunks,
                    'query_type': 'rag_only',
                    'search_strategy': 'web_failed_rag_fallback',
                    'reasoning': 'Web search returned no results, using RAG only',
                    'gpt5_decision': gpt5_result
                }

        except Exception as e:
            print(f"  ⚠️  Web search error: {e}, falling back to RAG only")
            return {
                'answer': gpt5_result.get('answer', ''),
                'sources': rag_sources,
                'chunks_used': rag_chunks,
                'query_type': 'rag_only',
                'search_strategy': 'web_error_rag_fallback',
                'reasoning': f'Web search error: {e}, using RAG only',
                'gpt5_decision': gpt5_result
            }

    def _execute_synthesis(self, query: str, gpt5_result: Dict, rag_sources: List[Dict], rag_chunks: List[Dict] = None) -> Dict[str, Any]:
        """Execute hybrid synthesis"""

        rag_chunks = rag_chunks or []

        # Get web results
        if not self.enable_web_search:
            return self._format_rag_response(gpt5_result, rag_sources, rag_chunks)

        try:
            # P1 Optimization: Reduce from 5 to 3 URLs for faster performance (~40% faster scraping)
            web_results = self.web_search_service.search(query, num_results=3)

            if not web_results:
                return self._format_rag_response(gpt5_result, rag_sources, rag_chunks)

            web_summary = self.web_search_service.summarize_results(query, web_results)

            # Synthesize with LynxAI style
            synthesis_prompt = f"""Combine knowledge base information with current web search results into a comprehensive LynxAI-style answer.

**Knowledge Base Information (Internal):**
{gpt5_result['answer']}

**Current Web Information (External):**
{web_summary}

**Your Task:**
- Combine BOTH sources into one comprehensive answer
- Start with internal knowledge base info FIRST (it's most reliable)
- Add current web information to supplement and update
- Use LynxAI style: headers, emojis, bullet points, tables when appropriate
- Bold important terms
- End with encouragement
- Make it clear which info is from knowledge base vs web"""

            synthesized = self.llm_service.generate_response(
                system_prompt=get_lynxai_prompt_simple(),
                user_prompt=synthesis_prompt,
                temperature=0.5,  # Higher temp for more creative, expansive responses
                max_tokens=16000  # Maximum for comprehensive, detailed answers
            )

            # Combine sources
            all_sources = [{'source_type': 'knowledge_base', **s} for s in rag_sources]
            all_sources.extend([{
                'source_type': 'web',
                'file': r['title'],
                'url': r['url'],
                'snippet': r.get('snippet', ''),
                'type': 'web_search'
            } for r in web_results])

            return {
                'answer': synthesized,
                'sources': all_sources,
                'chunks_used': rag_chunks,
                'query_type': 'hybrid',
                'search_strategy': 'hybrid',
                'reasoning': 'Synthesized RAG + Web',
                'gpt5_decision': gpt5_result
            }

        except Exception as e:
            print(f"  ⚠️  Synthesis failed: {e}")
            return self._format_rag_response(gpt5_result, rag_sources, rag_chunks)

    def _format_no_answer(self, gpt5_result: Dict) -> Dict[str, Any]:
        """Format no answer response with LynxAI style"""

        # Use answer from GPT-5 if available, otherwise use LynxAI-style default
        default_answer = """Hi there! 👋

I don't have sufficient information to answer your question at this moment.

## 💡 What I can do:

- ✅ Answer questions about LynxAI's internal processes and EA workflows
- 📚 Provide guidance from my training knowledge base
- 🔍 Search for external information if needed
- 🤝 Help clarify your question for better results

**Would you like to:**
- Rephrase your question?
- Ask about a related topic?
- Try a different approach?

I'm here to help! Feel free to ask! 💬"""

        return {
            'answer': gpt5_result.get('answer', default_answer),
            'sources': [],
            'chunks_used': [],  # No chunks used for no_answer
            'query_type': 'unknown',
            'search_strategy': 'none',
            'reasoning': gpt5_result.get('reasoning', 'No sufficient information'),
            'gpt5_decision': gpt5_result
        }
