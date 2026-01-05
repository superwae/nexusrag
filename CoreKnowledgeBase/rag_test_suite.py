"""
RAG Test Suite - Automated testing for RAG system accuracy

This script tests the RAG system using the same flow as WhatsApp/Web UI.
Results are written to a timestamped file for review.

Usage:
    python rag_test_suite.py

Output:
    Creates a file: rag_test_results_YYYYMMDD_HHMMSS.txt
"""

import os
import sys
from pathlib import Path
from datetime import datetime
import json

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

# Import RAG components (same as WhatsApp/Web UI uses)
from src.rag_knowledge_base.services.embedding_service import EmbeddingService
from src.rag_knowledge_base.services.llm_service import create_default_service
from src.rag_knowledge_base.data_access.database_vector_store import DatabaseVectorStore
from src.rag_knowledge_base.services.optimized_reasoning_agent_service import OptimizedReasoningAgentService
from config.config import WEB_SEARCH_ENABLED, GPT5_MINI_ENABLED


# =============================================================================
# TEST QUESTIONS - Add your test questions here
# =============================================================================

TEST_QUESTIONS = [
    # ORION-SCAN tests
    {
        "question": "What input formats are accepted by ORION-SCAN?",
        "expected_keywords": ["CSV", "Parquet"],
        "expected_answer": "CSV or Parquet",
        "category": "ORION-SCAN"
    },
    {
        "question": "What is the minimum number of records required for ORION-SCAN?",
        "expected_keywords": ["50,000", "50000"],
        "expected_answer": "50,000 records",
        "category": "ORION-SCAN"
    },
    {
        "question": "Can ORION-SCAN run at any time of day?",
        "expected_keywords": ["01:00", "05:00", "UTC", "only between"],
        "expected_answer": "No, only between 01:00 and 05:00 UTC",
        "category": "ORION-SCAN"
    },
    {
        "question": "What is the average processing time for ORION-SCAN?",
        "expected_keywords": ["18", "26", "minutes"],
        "expected_answer": "18 to 26 minutes",
        "category": "ORION-SCAN"
    },

    # LUMEN-TRACE tests
    {
        "question": "What output formats does LUMEN-TRACE produce?",
        "expected_keywords": ["SVG", "JSON"],
        "expected_answer": "SVG and JSON",
        "category": "LUMEN-TRACE"
    },
    {
        "question": "Under what condition does LUMEN-TRACE fail silently?",
        "expected_keywords": ["0.55", "correlation", "confidence"],
        "expected_answer": "Correlation confidence below 0.55",
        "category": "LUMEN-TRACE"
    },
    {
        "question": "If correlation confidence is 0.54, what will LUMEN-TRACE return?",
        "expected_keywords": ["fail", "silent", "nothing", "no output"],
        "expected_answer": "Nothing - it fails silently",
        "category": "LUMEN-TRACE"
    },

    # ATLAS-FUSE tests
    {
        "question": "What happens if ATLAS-FUSE receives more than 12 input sources?",
        "expected_keywords": ["reject", "maximum", "12", "not", "exceed"],
        "expected_answer": "Request is rejected - maximum is 12 sources",
        "category": "ATLAS-FUSE"
    },
    {
        "question": "What is the null rate limit for ATLAS-FUSE fields?",
        "expected_keywords": ["40%", "40", "below"],
        "expected_answer": "Below 40%",
        "category": "ATLAS-FUSE"
    },

    # VEGA-PREDICT tests
    {
        "question": "How long does VEGA-PREDICT take to execute?",
        "expected_keywords": ["11", "minutes"],
        "expected_answer": "11 minutes",
        "category": "VEGA-PREDICT"
    },
    {
        "question": "Does VEGA-PREDICT use probabilistic models internally?",
        "expected_keywords": ["no", "deterministic", "fixed rule"],
        "expected_answer": "No - uses fixed rule sets, deterministic",
        "category": "VEGA-PREDICT"
    },
    {
        "question": "How many months of historical data does VEGA-PREDICT require?",
        "expected_keywords": ["24", "months"],
        "expected_answer": "Exactly 24 months",
        "category": "VEGA-PREDICT"
    },

    # NOX-VERIFY tests
    {
        "question": "What does NOX-VERIFY return as its final status?",
        "expected_keywords": ["PASS", "FAIL", "verification_status"],
        "expected_answer": "verification_status: PASS or FAIL",
        "category": "NOX-VERIFY"
    },
    {
        "question": "Can NOX-VERIFY regenerate original outputs?",
        "expected_keywords": ["no", "not", "does not regenerate"],
        "expected_answer": "No, it does not regenerate outputs",
        "category": "NOX-VERIFY"
    },
    {
        "question": "Can NOX-VERIFY verify an ATLAS-FUSE output created 45 days ago?",
        "expected_keywords": ["no", "30 days", "within"],
        "expected_answer": "No - only within 30 days",
        "category": "NOX-VERIFY"
    },
    {
        "question": "Can NOX-VERIFY validate the output of VEGA-PREDICT?",
        "expected_keywords": ["no", "incompatible", "cannot"],
        "expected_answer": "No - VEGA-PREDICT outputs are incompatible",
        "category": "NOX-VERIFY"
    },

    # Cross-service tests
    {
        "question": "What is the correct execution order if all services are required?",
        "expected_keywords": ["ORION-SCAN", "LUMEN-TRACE", "ATLAS-FUSE", "VEGA-PREDICT", "NOX-VERIFY"],
        "expected_answer": "ORION-SCAN → LUMEN-TRACE → ATLAS-FUSE → VEGA-PREDICT → NOX-VERIFY",
        "category": "Cross-Service"
    },
    {
        "question": "Are all services allowed to run in parallel?",
        "expected_keywords": ["ORION-SCAN", "not parallelized", "NOX-VERIFY", "concurrent"],
        "expected_answer": "No - ORION-SCAN cannot be parallelized per client",
        "category": "Cross-Service"
    },
    {
        "question": "What happens if you skip a required service in the workflow?",
        "expected_keywords": ["invalidates", "downstream", "guarantees"],
        "expected_answer": "Invalidates downstream guarantees",
        "category": "Cross-Service"
    },
]


def evaluate_answer(answer: str, test_case: dict) -> dict:
    """
    Evaluate if the answer contains expected keywords.

    Returns:
        dict with pass/fail status and details
    """
    answer_lower = answer.lower()

    # Check for expected keywords
    found_keywords = []
    missing_keywords = []

    for keyword in test_case["expected_keywords"]:
        if keyword.lower() in answer_lower:
            found_keywords.append(keyword)
        else:
            missing_keywords.append(keyword)

    # Calculate score
    total_keywords = len(test_case["expected_keywords"])
    found_count = len(found_keywords)
    score = found_count / total_keywords if total_keywords > 0 else 0

    # Determine pass/fail (need at least 50% of keywords)
    passed = score >= 0.5

    # Check for "not specified" or "not found" which indicates retrieval failure
    retrieval_failure = any(phrase in answer_lower for phrase in [
        "not specified", "not found", "no information", "not mentioned",
        "does not specify", "doesn't specify", "not in the context"
    ])

    if retrieval_failure and len(found_keywords) == 0:
        passed = False

    return {
        "passed": passed,
        "score": score,
        "found_keywords": found_keywords,
        "missing_keywords": missing_keywords,
        "retrieval_failure": retrieval_failure
    }


def run_tests():
    """Run all test questions through the RAG system."""

    print("=" * 80)
    print("RAG TEST SUITE - Initializing...")
    print("=" * 80)

    # Initialize services (same as WhatsApp/Web UI)
    print("\n[1/3] Initializing embedding service...")
    embedding_service = EmbeddingService()

    print("[2/3] Initializing LLM service...")
    llm_service = create_default_service()

    print("[3/3] Initializing vector store and reasoning agent...")
    vector_store = DatabaseVectorStore()

    reasoning_agent = OptimizedReasoningAgentService(
        llm_service=llm_service,
        embedding_service=embedding_service,
        vector_store=vector_store,
        enable_web_search=False,  # Disable web search for testing RAG only
        enable_gpt5=GPT5_MINI_ENABLED
    )

    print("\n✓ All services initialized")
    print("=" * 80)

    # Prepare results
    results = []
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = project_root / f"rag_test_results_{timestamp}.txt"

    # Run tests
    total_tests = len(TEST_QUESTIONS)
    passed_tests = 0
    failed_tests = 0

    print(f"\nRunning {total_tests} tests...\n")

    for i, test_case in enumerate(TEST_QUESTIONS, 1):
        question = test_case["question"]
        category = test_case["category"]

        print(f"[{i}/{total_tests}] {category}: {question[:50]}...")

        try:
            # Call the reasoning agent (same as WhatsApp/Web UI)
            result = reasoning_agent.process_query(
                query=question,
                user_context={"channel": "test", "test_mode": True}
            )

            answer = result.get("answer", "")
            sources = result.get("sources", [])

            # Evaluate the answer
            evaluation = evaluate_answer(answer, test_case)

            if evaluation["passed"]:
                passed_tests += 1
                status = "✓ PASS"
            else:
                failed_tests += 1
                status = "✗ FAIL"

            print(f"       {status} (score: {evaluation['score']:.0%})")

            # Store result
            results.append({
                "question": question,
                "category": category,
                "expected": test_case["expected_answer"],
                "answer": answer,
                "sources": sources,
                "evaluation": evaluation,
                "status": "PASS" if evaluation["passed"] else "FAIL"
            })

        except Exception as e:
            failed_tests += 1
            print(f"       ✗ ERROR: {str(e)[:50]}")
            results.append({
                "question": question,
                "category": category,
                "expected": test_case["expected_answer"],
                "answer": f"ERROR: {str(e)}",
                "sources": [],
                "evaluation": {"passed": False, "score": 0, "error": str(e)},
                "status": "ERROR"
            })

    # Write results to file
    print(f"\n{'=' * 80}")
    print("Writing results to file...")

    with open(output_file, "w", encoding="utf-8") as f:
        f.write("=" * 80 + "\n")
        f.write("RAG TEST SUITE RESULTS\n")
        f.write(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 80 + "\n\n")

        # Summary
        f.write("SUMMARY\n")
        f.write("-" * 40 + "\n")
        f.write(f"Total Tests: {total_tests}\n")
        f.write(f"Passed: {passed_tests} ({passed_tests/total_tests*100:.1f}%)\n")
        f.write(f"Failed: {failed_tests} ({failed_tests/total_tests*100:.1f}%)\n")
        f.write("\n")

        # Category breakdown
        categories = {}
        for r in results:
            cat = r["category"]
            if cat not in categories:
                categories[cat] = {"passed": 0, "failed": 0}
            if r["status"] == "PASS":
                categories[cat]["passed"] += 1
            else:
                categories[cat]["failed"] += 1

        f.write("BY CATEGORY\n")
        f.write("-" * 40 + "\n")
        for cat, stats in sorted(categories.items()):
            total = stats["passed"] + stats["failed"]
            pct = stats["passed"] / total * 100 if total > 0 else 0
            f.write(f"{cat}: {stats['passed']}/{total} ({pct:.0f}%)\n")
        f.write("\n")

        # Detailed results
        f.write("=" * 80 + "\n")
        f.write("DETAILED RESULTS\n")
        f.write("=" * 80 + "\n\n")

        for i, r in enumerate(results, 1):
            f.write(f"{'='*80}\n")
            f.write(f"TEST #{i}: [{r['status']}] {r['category']}\n")
            f.write(f"{'='*80}\n\n")

            f.write(f"QUESTION:\n{r['question']}\n\n")
            f.write(f"EXPECTED ANSWER:\n{r['expected']}\n\n")
            f.write(f"ACTUAL ANSWER:\n{r['answer']}\n\n")

            eval_info = r["evaluation"]
            f.write(f"EVALUATION:\n")
            f.write(f"  Score: {eval_info.get('score', 0):.0%}\n")
            f.write(f"  Found keywords: {eval_info.get('found_keywords', [])}\n")
            f.write(f"  Missing keywords: {eval_info.get('missing_keywords', [])}\n")
            f.write(f"  Retrieval failure: {eval_info.get('retrieval_failure', False)}\n")

            if r["sources"]:
                f.write(f"\nSOURCES:\n")
                for src in r["sources"][:3]:  # Top 3 sources
                    f.write(f"  - {src.get('file', 'Unknown')} ({src.get('similarity', 'N/A')})\n")

            f.write("\n")

        # Failed tests summary
        failed_results = [r for r in results if r["status"] != "PASS"]
        if failed_results:
            f.write("=" * 80 + "\n")
            f.write("FAILED TESTS SUMMARY\n")
            f.write("=" * 80 + "\n\n")

            for r in failed_results:
                f.write(f"❌ {r['category']}: {r['question']}\n")
                f.write(f"   Expected: {r['expected']}\n")
                f.write(f"   Missing: {r['evaluation'].get('missing_keywords', [])}\n\n")

    print(f"\n✓ Results written to: {output_file}")

    # Print summary
    print(f"\n{'=' * 80}")
    print("FINAL SUMMARY")
    print("=" * 80)
    print(f"Total Tests: {total_tests}")
    print(f"Passed: {passed_tests} ({passed_tests/total_tests*100:.1f}%)")
    print(f"Failed: {failed_tests} ({failed_tests/total_tests*100:.1f}%)")
    print("=" * 80)

    if failed_tests > 0:
        print("\nFailed tests:")
        for r in results:
            if r["status"] != "PASS":
                print(f"  ❌ {r['category']}: {r['question'][:50]}...")

    return results


if __name__ == "__main__":
    results = run_tests()
