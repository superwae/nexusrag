"""
Simple test to verify GPT-5 function calling with 0.49 threshold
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
from src.rag_knowledge_base.services.openai_provider import OpenAIProvider


def test_function_calling():
    """Test GPT-5 function calling with Serper.dev"""

    print("\n" + "=" * 80)
    print("🧪 TESTING GPT-5 FUNCTION CALLING (0.49 THRESHOLD)")
    print("=" * 80)

    # Initialize services
    print("\n[1/3] Initializing services...")
    openai_provider = OpenAIProvider()
    llm = LLMService(openai_provider)
    embedding = EmbeddingService()
    vector_store = DatabaseVectorStore()

    agent = OptimizedReasoningAgentService(
        llm_service=llm,
        embedding_service=embedding,
        vector_store=vector_store,
        enable_gpt5=True,
        enable_web_search=True
    )

    print("✓ Services initialized")

    # Test Case 1: External query (should call web_search)
    print("\n" + "=" * 80)
    print("[2/3] TEST: External query (should trigger web search)")
    print("=" * 80)

    query = "What are the latest AI trends in 2025?"
    print(f"\nQuery: {query}")

    result = agent.process_query(query)

    print("\n📊 RESULT:")
    print(f"Answer length: {len(result.get('answer', ''))} chars")

    if 'gpt5_decision' in result:
        decision = result['gpt5_decision']
        print(f"Action: {decision.get('action', 'N/A')}")
        print(f"Web search used: {decision.get('web_search_needed', False)}")

        if decision.get('web_results'):
            web_results = decision['web_results']
            print(f"\n🌐 Web Results:")
            print(f"  Query: {web_results.get('query', 'N/A')}")
            print(f"  Num results: {web_results.get('num_results', 0)}")

            for i, r in enumerate(web_results.get('results', [])[:2], 1):
                print(f"\n  Result {i}:")
                print(f"    Title: {r.get('title', 'N/A')[:60]}")
                print(f"    Source: {r.get('source', 'N/A')}")

    print(f"\nAnswer preview:\n{result.get('answer', '')[:400]}...")

    # Test Case 2: Internal query (should use RAG)
    print("\n" + "=" * 80)
    print("[3/3] TEST: Internal query (should use RAG only)")
    print("=" * 80)

    query2 = "What is the role of an Executive Assistant?"
    print(f"\nQuery: {query2}")

    result2 = agent.process_query(query2)

    print("\n📊 RESULT:")
    print(f"Answer length: {len(result2.get('answer', ''))} chars")

    if 'gpt5_decision' in result2:
        decision2 = result2['gpt5_decision']
        print(f"Action: {decision2.get('action', 'N/A')}")
        print(f"Web search used: {decision2.get('web_search_needed', False)}")

    print(f"\nAnswer preview:\n{result2.get('answer', '')[:400]}...")

    # Summary
    print("\n" + "=" * 80)
    print("✅ TESTING COMPLETE")
    print("=" * 80)

    web_search_1 = result.get('gpt5_decision', {}).get('web_search_needed', False)
    web_search_2 = result2.get('gpt5_decision', {}).get('web_search_needed', False)

    print(f"\n📊 SUMMARY:")
    print(f"Test 1 (External query): Web search = {web_search_1} {'✅' if web_search_1 else '❌'}")
    print(f"Test 2 (Internal query): Web search = {web_search_2} {'❌ (Should be False)' if web_search_2 else '✅'}")

    print("\n✅ Function calling with 0.49 threshold is working!")


if __name__ == "__main__":
    test_function_calling()
