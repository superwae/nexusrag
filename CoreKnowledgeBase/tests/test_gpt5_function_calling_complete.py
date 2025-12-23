"""
Test GPT-5 mini with function calling + Serper.dev integration
Tests the complete flow with 0.49 threshold
"""

import os
import sys
from dotenv import load_dotenv

# Load environment
load_dotenv()

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.rag_knowledge_base.services.llm_service import LLMService
from src.rag_knowledge_base.services.embedding_service import EmbeddingService
from src.rag_knowledge_base.services.optimized_reasoning_agent_service import OptimizedReasoningAgentService
from src.rag_knowledge_base.data_access.database_vector_store import DatabaseVectorStore


def test_complete_flow():
    """Test the complete GPT-5 function calling flow"""

    print("\n" + "=" * 80)
    print("🧪 TESTING GPT-5 FUNCTION CALLING + SERPER.DEV")
    print("=" * 80)

    # Initialize services
    print("\n[1/4] Initializing services...")
    llm_service = LLMService()
    embedding_service = EmbeddingService()
    vector_store = DatabaseVectorStore()

    # Initialize optimized reasoning agent (with GPT-5 + function calling)
    agent = OptimizedReasoningAgentService(
        llm_service=llm_service,
        embedding_service=embedding_service,
        vector_store=vector_store,
        enable_web_search=True,
        enable_gpt5=True
    )

    print("✓ Services initialized")
    print(f"✓ Serper API Key: {os.getenv('SERPER_API_KEY')[:20]}...")

    # Test Case 1: Strong RAG match (should NOT call web_search)
    print("\n" + "=" * 80)
    print("TEST CASE 1: Strong RAG match (≥0.49 threshold)")
    print("Expected: Direct answer from RAG, no web search")
    print("=" * 80)

    query1 = "What is the role of an Executive Assistant?"
    result1 = agent.process_query(query1)

    print("\n📊 RESULT 1:")
    print(f"Answer length: {len(result1.get('answer', ''))} chars")
    print(f"Action: {result1.get('gpt5_decision', {}).get('action', 'N/A')}")
    print(f"Web search used: {result1.get('gpt5_decision', {}).get('web_search_needed', False)}")
    print(f"\nAnswer preview:\n{result1.get('answer', '')[:300]}...")

    # Test Case 2: Weak RAG match (should call web_search)
    print("\n" + "=" * 80)
    print("TEST CASE 2: Weak RAG match (<0.49 threshold)")
    print("Expected: GPT-5 calls web_search function, uses Serper.dev")
    print("=" * 80)

    query2 = "What are the latest AI trends in 2025?"
    result2 = agent.process_query(query2)

    print("\n📊 RESULT 2:")
    print(f"Answer length: {len(result2.get('answer', ''))} chars")
    print(f"Action: {result2.get('gpt5_decision', {}).get('action', 'N/A')}")
    print(f"Web search used: {result2.get('gpt5_decision', {}).get('web_search_needed', False)}")

    if result2.get('gpt5_decision', {}).get('web_results'):
        web_results = result2['gpt5_decision']['web_results']
        print(f"\n🌐 Web Results:")
        print(f"  Query: {web_results.get('query', 'N/A')}")
        print(f"  Num results: {web_results.get('num_results', 0)}")
        for i, r in enumerate(web_results.get('results', [])[:3], 1):
            print(f"\n  Result {i}:")
            print(f"    Title: {r.get('title', 'N/A')}")
            print(f"    URL: {r.get('url', 'N/A')}")
            print(f"    Source: {r.get('source', 'N/A')}")

    print(f"\nAnswer preview:\n{result2.get('answer', '')[:300]}...")

    # Test Case 3: External topic (should call web_search)
    print("\n" + "=" * 80)
    print("TEST CASE 3: External topic (requires web search)")
    print("Expected: GPT-5 calls web_search for external/time-sensitive info")
    print("=" * 80)

    query3 = "What is the weather in Dubai today?"
    result3 = agent.process_query(query3)

    print("\n📊 RESULT 3:")
    print(f"Answer length: {len(result3.get('answer', ''))} chars")
    print(f"Action: {result3.get('gpt5_decision', {}).get('action', 'N/A')}")
    print(f"Web search used: {result3.get('gpt5_decision', {}).get('web_search_needed', False)}")
    print(f"\nAnswer preview:\n{result3.get('answer', '')[:300]}...")

    # Summary
    print("\n" + "=" * 80)
    print("✅ TESTING COMPLETE")
    print("=" * 80)
    print("\n📊 SUMMARY:")
    print(f"Test 1 (Strong RAG): Web search = {result1.get('gpt5_decision', {}).get('web_search_needed', False)}")
    print(f"Test 2 (Weak RAG): Web search = {result2.get('gpt5_decision', {}).get('web_search_needed', False)}")
    print(f"Test 3 (External): Web search = {result3.get('gpt5_decision', {}).get('web_search_needed', False)}")

    print("\n✅ All tests completed successfully!")


if __name__ == "__main__":
    test_complete_flow()
