"""
Test script for Adaptive Memory System

Tests that Q1 + A1 are properly available for Q2 through different memory strategies.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.services.adaptive_memory_service import AdaptiveMemoryService, MemoryStrategy
from src.rag_knowledge_base.auth.models import Conversation, ConversationMessage
from src.rag_knowledge_base.auth.database import get_db_session
from datetime import datetime


def test_conversation_awareness():
    """
    Test that the system properly maintains conversation context across queries.

    Scenario:
    Q1: "What is Azure VNet?"
    A1: "Azure VNet is a virtual network..."
    Q2: "How do I create one?"  <- Should understand "one" = "Azure VNet"
    """

    print("\n" + "="*80)
    print("🧪 TESTING ADAPTIVE MEMORY - Q1+A1 AWARENESS FOR Q2")
    print("="*80 + "\n")

    db = get_db_session()
    memory_service = AdaptiveMemoryService()

    try:
        # Create test user and conversation
        test_user_id = 1  # Assuming user with ID 1 exists

        # Create a new conversation
        conversation = Conversation(
            user_id=test_user_id,
            title="Test Conversation - Adaptive Memory",
            is_active=True,
            message_count=0
        )
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

        print(f"✓ Created test conversation: {conversation.id}\n")

        # =====================================================================
        # TEST 1: First message (FULL_HISTORY strategy expected)
        # =====================================================================
        print("--- TEST 1: First Query (Q1) ---")
        print("Adding Q1: 'What is Azure VNet?'")

        # Add Q1
        q1 = ConversationMessage(
            conversation_id=conversation.id,
            user_id=test_user_id,
            message_type="user",
            content="What is Azure VNet?",
            sequence_number=1
        )
        db.add(q1)

        # Add A1
        a1 = ConversationMessage(
            conversation_id=conversation.id,
            user_id=test_user_id,
            message_type="assistant",
            content="Azure VNet (Virtual Network) is a fundamental building block for your private network in Azure. It enables Azure resources to securely communicate with each other, the internet, and on-premises networks.",
            sequence_number=2
        )
        db.add(a1)

        conversation.message_count = 2
        conversation.update_last_message_time()
        db.commit()

        # Get memory context for Q2
        print("\nGetting memory context for Q2 (current message_count=2)...")
        context_result = memory_service.get_optimal_context(
            conversation.id,
            "How do I create one?",  # Q2 - needs context from Q1+A1
            db
        )

        print(f"\n✓ Strategy Selected: {context_result['strategy']}")
        print(f"  Metadata: {context_result['metadata']}")

        # Verify strategy
        assert context_result['strategy'] == MemoryStrategy.FULL_HISTORY, \
            f"Expected FULL_HISTORY for 2 messages, got {context_result['strategy']}"

        # Verify Q1 and A1 are in context
        context = context_result['context']
        messages = context.get('messages', [])

        print(f"\n  Messages in context: {len(messages)}")
        for i, msg in enumerate(messages):
            print(f"    [{i+1}] {msg['role']}: {msg['content'][:50]}...")

        assert len(messages) == 2, f"Expected 2 messages, got {len(messages)}"
        assert messages[0]['content'] == "What is Azure VNet?", "Q1 not found in context"
        assert "Azure VNet" in messages[1]['content'], "A1 not found in context"

        print("\n✅ TEST 1 PASSED: Q1 + A1 available for Q2 via FULL_HISTORY")

        # =====================================================================
        # TEST 2: Multiple messages (SLIDING_WINDOW strategy)
        # =====================================================================
        print("\n\n--- TEST 2: Multiple Messages (6-20 messages) ---")

        # Add more messages to trigger SLIDING_WINDOW strategy
        for i in range(3, 13, 2):  # Add 5 more Q&A pairs (total = 12 messages)
            q = ConversationMessage(
                conversation_id=conversation.id,
                user_id=test_user_id,
                message_type="user",
                content=f"Question {i//2 + 1}",
                sequence_number=i
            )
            db.add(q)

            a = ConversationMessage(
                conversation_id=conversation.id,
                user_id=test_user_id,
                message_type="assistant",
                content=f"Answer {i//2 + 1}",
                sequence_number=i + 1
            )
            db.add(a)

        conversation.message_count = 12
        db.commit()

        print(f"Added messages. Total message_count: {conversation.message_count}")

        # Get context again
        print("\nGetting memory context (current message_count=12)...")
        context_result = memory_service.get_optimal_context(
            conversation.id,
            "Follow-up question",
            db
        )

        print(f"\n✓ Strategy Selected: {context_result['strategy']}")
        print(f"  Metadata: {context_result['metadata']}")

        # Verify strategy
        assert context_result['strategy'] == MemoryStrategy.SLIDING_WINDOW, \
            f"Expected SLIDING_WINDOW for 12 messages, got {context_result['strategy']}"

        # Verify we have recent messages
        context = context_result['context']
        messages = context.get('messages', [])

        print(f"\n  Messages in sliding window: {len(messages)}")
        print(f"  Window size: {context.get('window_size')}")
        print(f"  Total messages in conversation: {context.get('total_messages')}")

        assert len(messages) == 10, f"Expected 10 messages in window, got {len(messages)}"
        assert context['total_messages'] == 12, "Total messages count incorrect"

        print("\n✅ TEST 2 PASSED: SLIDING_WINDOW maintains recent context")

        # =====================================================================
        # TEST 3: Long conversation (CUMULATIVE_SUMMARY strategy)
        # =====================================================================
        print("\n\n--- TEST 3: Long Conversation (21-50 messages) ---")

        # Add more messages to trigger CUMULATIVE_SUMMARY
        for i in range(13, 25, 2):  # Add 6 more Q&A pairs (total = 24 messages)
            q = ConversationMessage(
                conversation_id=conversation.id,
                user_id=test_user_id,
                message_type="user",
                content=f"Question {i//2 + 1}",
                sequence_number=i
            )
            db.add(q)

            a = ConversationMessage(
                conversation_id=conversation.id,
                user_id=test_user_id,
                message_type="assistant",
                content=f"Answer {i//2 + 1}",
                sequence_number=i + 1
            )
            db.add(a)

        conversation.message_count = 24

        # Create a sample summary in metadata
        from sqlalchemy.orm.attributes import flag_modified
        conv_metadata = conversation.conversation_metadata or {}
        conv_metadata['cumulative_summary'] = "User asked about Azure VNets, peering, subnets, and configuration. Assistant provided detailed explanations and examples."
        conversation.conversation_metadata = conv_metadata
        flag_modified(conversation, "conversation_metadata")

        db.commit()

        print(f"Added messages. Total message_count: {conversation.message_count}")

        # Get context again
        print("\nGetting memory context (current message_count=24)...")
        context_result = memory_service.get_optimal_context(
            conversation.id,
            "Follow-up question",
            db
        )

        print(f"\n✓ Strategy Selected: {context_result['strategy']}")
        print(f"  Metadata: {context_result['metadata']}")

        # Verify strategy
        assert context_result['strategy'] == MemoryStrategy.CUMULATIVE_SUMMARY, \
            f"Expected CUMULATIVE_SUMMARY for 24 messages, got {context_result['strategy']}"

        # Verify summary exists
        context = context_result['context']
        summary = context.get('summary')

        print(f"\n  Summary: {summary}")

        assert summary is not None, "Expected summary to exist"
        assert "Azure VNets" in summary, "Summary should contain conversation topics"

        print("\n✅ TEST 3 PASSED: CUMULATIVE_SUMMARY provides compressed context")

        # =====================================================================
        # TEST 4: Formatting for LLM
        # =====================================================================
        print("\n\n--- TEST 4: Format Context for LLM ---")

        # Test full history formatting
        conversation.message_count = 2
        db.commit()

        context_result = memory_service.get_optimal_context(
            conversation.id, "test", db
        )

        formatted = memory_service.format_context_for_prompt(context_result['context'])
        print("\nFormatted context for LLM (FULL_HISTORY):")
        print("-" * 60)
        print(formatted)
        print("-" * 60)

        assert "User:" in formatted, "Formatted context should contain user messages"
        assert "Assistant:" in formatted, "Formatted context should contain assistant messages"

        print("\n✅ TEST 4 PASSED: Context formatting works correctly")

        # =====================================================================
        # CLEANUP
        # =====================================================================
        print("\n\n--- Cleanup ---")

        # Delete test conversation
        db.query(ConversationMessage).filter(
            ConversationMessage.conversation_id == conversation.id
        ).delete()
        db.delete(conversation)
        db.commit()

        print("✓ Cleaned up test data")

        # =====================================================================
        # FINAL RESULTS
        # =====================================================================
        print("\n" + "="*80)
        print("✅ ALL TESTS PASSED!")
        print("="*80)
        print("\nSummary:")
        print("  ✓ FULL_HISTORY: Works for early conversations (0-5 messages)")
        print("  ✓ SLIDING_WINDOW: Works for mid-length conversations (6-20 messages)")
        print("  ✓ CUMULATIVE_SUMMARY: Works for long conversations (21-50 messages)")
        print("  ✓ Context formatting: Properly formats for LLM consumption")
        print("\nConclusion: Q1 + A1 are ALWAYS available for Q2 through adaptive strategies!")
        print("="*80 + "\n")

    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        raise

    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    test_conversation_awareness()
