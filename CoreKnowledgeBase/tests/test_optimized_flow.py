"""
Test Optimized Flow with Unified GPT-5 Mini

Tests the new optimized approach where GPT-5 mini does:
1. Generate answer from RAG context
2. Evaluate answer quality
3. Decide next action
ALL IN ONE REQUEST!
"""

import sys
from pathlib import Path

project_root = Path(__file__).parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.services.llm_service import LLMService
from src.rag_knowledge_base.services.embedding_service import EmbeddingService
from src.rag_knowledge_base.data_access.database_vector_store import DatabaseVectorStore
from src.rag_knowledge_base.services.optimized_reasoning_agent_service import OptimizedReasoningAgentService
from config.config import GPT5_MINI_ENABLED, WEB_SEARCH_ENABLED


def print_result(result: dict):
    """Pretty print result"""
    print("\n" + "=" * 80)
    print("📊 FINAL RESULT")
    print("=" * 80)

    print(f"\n{'ANSWER':─<80}")
    print(result['answer'])

    print(f"\n{'METADATA':─<80}")
    print(f"  Strategy: {result.get('search_strategy', 'N/A')}")
    print(f"  Query Type: {result.get('query_type', 'N/A')}")
    print(f"  Reasoning: {result.get('reasoning', 'N/A')}")

    # Show GPT-5 decision if available
    if 'gpt5_decision' in result:
        decision = result['gpt5_decision']
        print(f"\n{'GPT-5 MINI UNIFIED DECISION':─<80}")
        print(f"  Action Chosen: {decision.get('action', 'N/A')}")
        print(f"  Answer Quality: {decision.get('answer_quality', 'N/A')}")
        print(f"  Confidence: {decision.get('confidence', 0):.2f}")
        print(f"  Web Search Needed: {decision.get('web_search_needed', False)}")
        print(f"  Reason: {decision.get('web_search_reason', 'N/A')}")
        print(f"  Gaps: {decision.get('gaps_in_answer', 'N/A')}")
        print(f"  Reasoning: {decision.get('reasoning', 'N/A')[:200]}...")

    print(f"\n{'SOURCES':─<80}")
    print(f"  Total: {len(result.get('sources', []))}")
    for i, source in enumerate(result.get('sources', [])[:3], 1):
        source_type = source.get('source_type', 'unknown')
        if source_type == 'knowledge_base':
            print(f"  [{i}] 📚 KB: {source.get('file', 'Unknown')[:60]}")
        elif source_type == 'web':
            print(f"  [{i}] 🌐 Web: {source.get('file', 'Unknown')[:60]}")

    print("=" * 80)


def test_config():
    """Test 1: Check configuration"""
    print("\n" + "=" * 80)
    print("TEST 1: Configuration Check")
    print("=" * 80)

    print(f"\nGPT-5 Mini Enabled: {GPT5_MINI_ENABLED}")
    print(f"Web Search Enabled: {WEB_SEARCH_ENABLED}")

    if not GPT5_MINI_ENABLED:
        print("\n⚠️  WARNING: GPT-5 mini is disabled!")
        print("Set GPT5_MINI_ENABLED=true in .env")


def test_knowledge_base_query():
    """Test 2: Query that should return RAG answer"""
    print("\n" + "=" * 80)
    print("TEST 2: Knowledge Base Query")
    print("=" * 80)

    # Initialize
    llm = LLMService()
    embedding = EmbeddingService()
    vector_store = DatabaseVectorStore()

    agent = OptimizedReasoningAgentService(
        llm_service=llm,
        embedding_service=embedding,
        vector_store=vector_store,
        enable_gpt5=GPT5_MINI_ENABLED
    )

    query = "What information is in the documentation?"
    print(f"\n📝 Query: '{query}'")
    print("\nExpected Flow:")
    print("1. Classification (gpt-4o-mini)")
    print("2. RAG Retrieval (get context)")
    print("3. GPT-5 mini: Generate answer + evaluate + decide (ONE CALL!)")
    print("4. Return answer (if sufficient)\n")

    result = agent.process_query(query)
    print_result(result)


def test_web_search_query():
    """Test 3: Query needing web search"""
    print("\n" + "=" * 80)
    print("TEST 3: Web Search Query")
    print("=" * 80)

    if not WEB_SEARCH_ENABLED:
        print("⚠️  Web search disabled, skipping")
        return

    # Initialize
    llm = LLMService()
    embedding = EmbeddingService()
    vector_store = DatabaseVectorStore()

    agent = OptimizedReasoningAgentService(
        llm_service=llm,
        embedding_service=embedding,
        vector_store=vector_store,
        enable_gpt5=GPT5_MINI_ENABLED
    )

    query = "How to create a chatbot in WhatsApp"
    print(f"\n📝 Query: '{query}'")
    print("\nExpected Flow:")
    print("1. Classification (suggests external)")
    print("2. RAG Retrieval (try anyway)")
    print("3. GPT-5 mini: Generate + evaluate + decide web search needed")
    print("4. Perform web search\n")

    result = agent.process_query(query)
    print_result(result)


def test_comparison():
    """Test 4: Compare with/without GPT-5 mini"""
    print("\n" + "=" * 80)
    print("TEST 4: Efficiency Comparison")
    print("=" * 80)

    # Initialize
    llm = LLMService()
    embedding = EmbeddingService()
    vector_store = DatabaseVectorStore()

    query = "What is mentioned in the documents?"

    import time

    # Test WITH GPT-5 mini unified
    print(f"\n{'WITH GPT-5 MINI UNIFIED':─<80}")
    agent_with = OptimizedReasoningAgentService(
        llm_service=llm,
        embedding_service=embedding,
        vector_store=vector_store,
        enable_gpt5=True
    )

    start = time.time()
    result_with = agent_with.process_query(query)
    time_with = time.time() - start

    print(f"⏱️  Time: {time_with:.2f}s")
    print(f"📊 LLM Calls: 2 (classification + unified GPT-5)")

    # Test WITHOUT GPT-5 mini (fallback)
    print(f"\n{'WITHOUT GPT-5 MINI (Fallback)':─<80}")
    agent_without = OptimizedReasoningAgentService(
        llm_service=llm,
        embedding_service=embedding,
        vector_store=vector_store,
        enable_gpt5=False
    )

    start = time.time()
    result_without = agent_without.process_query(query)
    time_without = time.time() - start

    print(f"⏱️  Time: {time_without:.2f}s")
    print(f"📊 LLM Calls: 2 (classification + standard generation)")

    print(f"\n{'COMPARISON':─<80}")
    print(f"Time difference: {abs(time_with - time_without):.2f}s")
    print(f"GPT-5 answer length: {len(result_with['answer'])} chars")
    print(f"Fallback answer length: {len(result_without['answer'])} chars")


def main():
    """Main test runner"""
    print("\n" + "=" * 80)
    print("🧪 OPTIMIZED FLOW TEST SUITE")
    print("   Unified GPT-5 Mini: Generate + Reason + Decide")
    print("=" * 80)

    print("\nThis tests the NEW optimized approach where GPT-5 mini does:")
    print("  1. Generate answer from RAG context")
    print("  2. Evaluate answer quality")
    print("  3. Decide if web search needed")
    print("  ALL IN ONE REQUEST!")

    print("\nAvailable Tests:")
    print("  1. Configuration Check")
    print("  2. Knowledge Base Query")
    print("  3. Web Search Query")
    print("  4. Efficiency Comparison")
    print("  5. Run All Tests")

    choice = input("\nSelect test (1-5): ").strip()

    if choice == "1":
        test_config()
    elif choice == "2":
        test_config()
        test_knowledge_base_query()
    elif choice == "3":
        test_config()
        test_web_search_query()
    elif choice == "4":
        test_config()
        test_comparison()
    elif choice == "5":
        print("\n🚀 Running all tests...")
        test_config()
        input("\nPress Enter to continue...")
        test_knowledge_base_query()
        input("\nPress Enter to continue...")
        if WEB_SEARCH_ENABLED:
            test_web_search_query()
        input("\nPress Enter to continue...")
        test_comparison()
    else:
        print("Invalid choice")


if __name__ == "__main__":
    main()
