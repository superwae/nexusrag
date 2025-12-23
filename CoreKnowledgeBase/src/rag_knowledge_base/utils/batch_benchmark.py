"""
Batch Benchmark Command Line Tool
Run multiple questions through the benchmark system.
Usage: python utils/batch_benchmark.py
"""

import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from benchmark.benchmark_system import EnhancedBenchmark

def main():
    print("[BENCHMARK] Batch Benchmark Tool")
    print("="*60)
    
    # Initialize benchmark system
    benchmark = EnhancedBenchmark()
    
    # Get available databases
    available_dbs = benchmark.get_available_databases()
    print(f"Available databases: {', '.join(available_dbs).upper()}")
    
    if not available_dbs:
        print("[ERROR] No databases available. Check your configuration.")
        sys.exit(1)
    
    # Get questions from user
    print(f"\n[QUESTIONS] Enter questions to test (one per line, empty line to finish):")
    questions = []
    
    while True:
        question = input("> ").strip()
        if not question:
            break
        questions.append(question)
    
    if not questions:
        print("[ERROR] No questions entered.")
        sys.exit(1)
    
    print(f"\n[QUESTIONS] Testing {len(questions)} questions:")
    for i, q in enumerate(questions, 1):
        print(f"  {i}. {q}")
    
    # Confirm before running
    confirm = input(f"\n[CONFIRM] Run benchmark on {len(questions)} questions? (y/N): ").strip().lower()
    if confirm != 'y':
        print("[CANCELLED] Benchmark cancelled.")
        sys.exit(0)
    
    # Run batch benchmark
    print(f"\n[BENCHMARK] Starting batch benchmark...")
    result = benchmark.run_batch_benchmark(questions, available_dbs)
    
    # Display summary results
    print(f"\n[SUMMARY] Batch Results:")
    print(f"Total questions: {result['total_questions']}")
    print(f"Total time: {result['total_batch_time']}ms")
    print(f"Databases tested: {', '.join(result['databases_tested']).upper()}")
    
    print(f"\n[PERFORMANCE] Database Summary:")
    for db_type, stats in result['summary'].items():
        print(f"\n{db_type.upper()}:")
        print(f"  [TESTS] Questions: {stats['questions_tested']}/{result['total_questions']}")
        print(f"  [TIME] Avg query: {stats['avg_query_time']}ms (min: {stats['min_query_time']}ms, max: {stats['max_query_time']}ms)")
        print(f"  [SCORE] Avg top score: {stats['avg_top_score']}")
        print(f"  [RESULTS] Total results: {stats['total_results']} (avg: {stats['avg_results_count']} per query)")
    
    print(f"\n[DETAILS] Individual Question Results:")
    for i, q_result in enumerate(result['question_results'], 1):
        print(f"\n{i}. {q_result['question']}")
        print(f"   Time: {q_result['total_benchmark_time']}ms")
        
        for db_result in q_result['results']:
            if db_result['status'] == 'success':
                print(f"   {db_result['database'].upper()}: {db_result['query_time']}ms | Score: {db_result['top_score']} | Results: {db_result['results_count']}")
            else:
                print(f"   {db_result['database'].upper()}: ERROR - {db_result['error']}")
    
    print(f"\n[SAVED] Results saved to benchmark/benchmark_results/")
    print("[WEB] For interactive testing, run: python benchmark/app.py")

if __name__ == "__main__":
    main()
