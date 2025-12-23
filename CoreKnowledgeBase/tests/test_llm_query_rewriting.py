"""
Test LLM-based Query Rewriting

Tests that the new SimpleClassifierService handles query rewriting correctly.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.services.simple_classifier_service import SimpleClassifierService
from src.rag_knowledge_base.services.llm_service import create_openai_service


def test_llm_query_rewriting():
    """Test that LLM-based query rewriting works correctly"""

    print("\n" + "="*80)
    print("🧪 TESTING LLM-BASED QUERY REWRITING")
    print("="*80 + "\n")

    # Initialize classifier
    llm_service = create_openai_service(model="gpt-4o-mini")
    classifier = SimpleClassifierService(llm_service, use_gpt4=True)

    # =========================================================================
    # TEST 1: Contextual query with "one"
    # =========================================================================
    print("--- TEST 1: Contextual query with 'one' ---")

    conversation_history = [
        {"role": "user", "content": "What is Azure VNet?"},
        {"role": "assistant", "content": "Azure VNet is a virtual network in Azure that allows resources to communicate securely."}
    ]

    result = classifier.classify_query(
        query="How do I create one?",
        conversation_history=conversation_history
    )

    print(f"\nQuery: 'How do I create one?'")
    print(f"History: {len(conversation_history)} messages")
    print(f"\nResult:")
    print(f"  needs_context: {result.get('needs_context')}")
    print(f"  rewritten_query: '{result.get('rewritten_query')}'")
    print(f"  context_confidence: {result.get('context_confidence')}")

    assert result.get('needs_context') == True, "Should detect query needs context"
    assert "Azure VNet" in result.get('rewritten_query', ''), "Rewrite should include 'Azure VNet'"

    print("\n✅ TEST 1 PASSED")

    # =========================================================================
    # TEST 2: Standalone query (no rewriting needed)
    # =========================================================================
    print("\n\n--- TEST 2: Standalone query ---")

    result = classifier.classify_query(
        query="What is Azure VNet?",
        conversation_history=[]
    )

    print(f"\nQuery: 'What is Azure VNet?'")
    print(f"History: No history")
    print(f"\nResult:")
    print(f"  needs_context: {result.get('needs_context')}")
    print(f"  rewritten_query: '{result.get('rewritten_query')}'")
    print(f"  context_confidence: {result.get('context_confidence')}")

    assert result.get('needs_context') == False, "Should detect query is standalone"
    assert result.get('rewritten_query') == "What is Azure VNet?", "Should not rewrite standalone query"

    print("\n✅ TEST 2 PASSED")

    # =========================================================================
    # TEST 3: Complex contextual query
    # =========================================================================
    print("\n\n--- TEST 3: Complex contextual query ---")

    conversation_history = [
        {"role": "user", "content": "Tell me about Kubernetes pods"},
        {"role": "assistant", "content": "Pods are the smallest deployable units in Kubernetes..."}
    ]

    result = classifier.classify_query(
        query="How do they communicate?",
        conversation_history=conversation_history
    )

    print(f"\nQuery: 'How do they communicate?'")
    print(f"History: {len(conversation_history)} messages (about Kubernetes pods)")
    print(f"\nResult:")
    print(f"  needs_context: {result.get('needs_context')}")
    print(f"  rewritten_query: '{result.get('rewritten_query')}'")
    print(f"  context_confidence: {result.get('context_confidence')}")

    assert result.get('needs_context') == True, "Should detect query needs context"
    rewritten = result.get('rewritten_query', '').lower()
    assert "pod" in rewritten or "kubernetes" in rewritten, "Rewrite should reference pods or Kubernetes"

    print("\n✅ TEST 3 PASSED")

    # =========================================================================
    # TEST 4: Backward compatibility via QueryRewriterService
    # =========================================================================
    print("\n\n--- TEST 4: Backward compatibility ---")

    from src.rag_knowledge_base.services.query_rewriter_service import QueryRewriterService

    rewriter = QueryRewriterService()

    conversation_history = [
        {"role": "user", "content": "What is Azure VNet?"},
        {"role": "assistant", "content": "Azure VNet is a virtual network..."}
    ]

    rewritten = rewriter.rewrite_if_needed(
        "How do I create one?",
        conversation_history
    )

    print(f"\nUsing QueryRewriterService (backward compatibility):")
    print(f"  Original: 'How do I create one?'")
    print(f"  Rewritten: '{rewritten}'")

    assert "Azure VNet" in rewritten, "Backward compat should work"

    print("\n✅ TEST 4 PASSED")

    # =========================================================================
    # SUMMARY
    # =========================================================================
    print("\n" + "="*80)
    print("✅ ALL TESTS PASSED!")
    print("="*80)
    print("\nSummary:")
    print("  ✓ LLM-based rewriting detects contextual queries")
    print("  ✓ LLM correctly rewrites 'How do I create one?' → 'How do I create an Azure VNet?'")
    print("  ✓ LLM detects standalone queries and doesn't rewrite unnecessarily")
    print("  ✓ Backward compatibility via QueryRewriterService works")
    print("\n🎉 LLM-based query rewriting is working perfectly!")
    print("="*80 + "\n")


if __name__ == "__main__":
    test_llm_query_rewriting()
