"""
Enhanced Database Benchmarking System
Supports batch testing with multiple questions and comprehensive reporting.
"""

import os
import sys
import time
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any
from dotenv import load_dotenv
from flask import Flask, render_template_string, request, jsonify

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from data_access.adapters.factory import DatabaseFactory
from config import DATABASE_CONFIGS, EMBEDDING_MODEL
from openai import OpenAI

# Load environment variables
load_dotenv()

class EnhancedBenchmark:
    """Enhanced benchmarking system for batch testing multiple questions."""
    
    def __init__(self):
        self.openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        # Save results in benchmark/benchmark_results/ folder
        self.results_folder = Path(__file__).parent / "benchmark_results"
        self.results_folder.mkdir(exist_ok=True)
        
        # Available databases (including Azure ADX)
        self.available_databases = ["pinecone", "qdrant", "azure"]

        # Predefined test questions for batch testing (including SQL-related questions)
        self.test_questions = [
            # General questions
            "What is the vacation policy?",
            "How many vacation days do employees get?",
            "What are the core working hours?",
            "What kind of pets are allowed in the office?",
            "What is the parental leave policy?",
            "Is there a professional development budget?",
            "What are the company benefits?",
            "How does the remote work policy work?",
            "What is the dress code policy?",
            "How does the performance review process work?",
            # SQL-related questions
            "Show me SQL scripts for table deletion",
            "What are the PMA cleanup procedures?",
            "How do I handle physical deletion in the database?",
            "What are the Meritain database scripts?",
            "Show me the PDN schema structure",
            "What SQL scripts handle TIN exclusions?",
            "How to analyze cleanup without deleting data?",
            "What are the perspectal master table schemas?",
            "Show me database footer update procedures",
            "What are the UHHS exclusion scripts?"
        ]
    
    def generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for text using OpenAI."""
        try:
            response = self.openai_client.embeddings.create(
                input=[text],
                model=EMBEDDING_MODEL
            )
            return response.data[0].embedding
        except Exception as e:
            print(f"Error generating embedding: {e}")
            return [0.0] * 3072  # Fallback
    
    def benchmark_database(self, db_type: str, question: str, embedding: List[float]) -> Dict[str, Any]:
        """Benchmark a single database with a query."""
        print(f"  [BENCHMARK] Testing {db_type.upper()}...")
        
        # Initialize database adapter
        try:
            db = DatabaseFactory.create_database(db_type)
        except Exception as e:
            return {
                "database": db_type,
                "status": "error",
                "error": str(e),
                "query_time": 0,
                "results_count": 0,
                "similarity_scores": [],
                "sources": []
            }
        
        # Measure query time
        start_time = time.time()
        
        try:
            # Query the database
            results = db.query(
                vector=embedding,
                top_k=10,
                include_metadata=True
            )
            
            query_time = (time.time() - start_time) * 1000  # Convert to milliseconds
            
            # Extract results
            matches = results.get("matches", [])
            similarity_scores = [match.get("score", 0) for match in matches]
            sources = [match.get("metadata", {}).get("source", "Unknown") for match in matches]
            
            return {
                "database": db_type,
                "status": "success",
                "query_time": round(query_time, 2),
                "results_count": len(matches),
                "similarity_scores": [round(score, 3) for score in similarity_scores],
                "sources": sources,
                "top_score": round(similarity_scores[0], 3) if similarity_scores else 0,
                "avg_score": round(sum(similarity_scores) / len(similarity_scores), 3) if similarity_scores else 0
            }
            
        except Exception as e:
            query_time = (time.time() - start_time) * 1000
            return {
                "database": db_type,
                "status": "error",
                "error": str(e),
                "query_time": round(query_time, 2),
                "results_count": 0,
                "similarity_scores": [],
                "sources": []
            }
    
    def run_single_benchmark(self, question: str, selected_databases: List[str]) -> Dict[str, Any]:
        """Run benchmark on selected databases for a single question."""
        print(f"[BENCHMARK] Testing question: '{question}'")
        
        # Generate embedding once (fair comparison)
        embedding_start = time.time()
        embedding = self.generate_embedding(question)
        embedding_time = (time.time() - embedding_start) * 1000
        
        # Test each database sequentially (fair comparison)
        results = []
        total_start_time = time.time()
        
        for db_type in selected_databases:
            if db_type in self.available_databases:
                result = self.benchmark_database(db_type, question, embedding)
                results.append(result)
                
                # Add small delay between databases to avoid rate limiting
                time.sleep(0.5)
            else:
                results.append({
                    "database": db_type,
                    "status": "skipped",
                    "error": "Database not available",
                    "query_time": 0,
                    "results_count": 0,
                    "similarity_scores": [],
                    "sources": []
                })
        
        total_time = (time.time() - total_start_time) * 1000
        
        return {
            "question": question,
            "embedding_time": round(embedding_time, 2),
            "total_benchmark_time": round(total_time, 2),
            "results": results
        }
    
    def run_batch_benchmark(self, questions: List[str], selected_databases: List[str]) -> Dict[str, Any]:
        """Run benchmark on multiple questions."""
        print(f"[BENCHMARK] Starting batch benchmark with {len(questions)} questions")
        print(f"[BENCHMARK] Testing databases: {', '.join(selected_databases)}")
        
        batch_start_time = time.time()
        question_results = []
        
        for i, question in enumerate(questions, 1):
            print(f"\n[BENCHMARK] Question {i}/{len(questions)}: '{question}'")
            result = self.run_single_benchmark(question, selected_databases)
            question_results.append(result)
            
            # Small delay between questions
            if i < len(questions):
                time.sleep(1)
        
        batch_total_time = (time.time() - batch_start_time) * 1000
        
        # Calculate summary statistics
        summary = self.calculate_summary_stats(question_results, selected_databases)
        
        # Create batch result
        batch_result = {
            "timestamp": datetime.now().isoformat(),
            "batch_type": "multiple_questions",
            "total_questions": len(questions),
            "databases_tested": selected_databases,
            "total_batch_time": round(batch_total_time, 2),
            "summary": summary,
            "question_results": question_results
        }
        
        # Save results to file
        self.save_results(batch_result)
        
        return batch_result
    
    def calculate_summary_stats(self, question_results: List[Dict], databases: List[str]) -> Dict[str, Any]:
        """Calculate summary statistics across all questions."""
        summary = {}
        
        for db_type in databases:
            db_results = []
            for q_result in question_results:
                for db_result in q_result["results"]:
                    if db_result["database"] == db_type and db_result["status"] == "success":
                        db_results.append(db_result)
            
            if db_results:
                query_times = [r["query_time"] for r in db_results]
                top_scores = [r["top_score"] for r in db_results]
                avg_scores = [r["avg_score"] for r in db_results]
                result_counts = [r["results_count"] for r in db_results]
                
                summary[db_type] = {
                    "questions_tested": len(db_results),
                    "avg_query_time": round(sum(query_times) / len(query_times), 2),
                    "min_query_time": min(query_times),
                    "max_query_time": max(query_times),
                    "avg_top_score": round(sum(top_scores) / len(top_scores), 3),
                    "avg_avg_score": round(sum(avg_scores) / len(avg_scores), 3),
                    "avg_results_count": round(sum(result_counts) / len(result_counts), 1),
                    "total_results": sum(result_counts)
                }
            else:
                summary[db_type] = {
                    "questions_tested": 0,
                    "avg_query_time": 0,
                    "min_query_time": 0,
                    "max_query_time": 0,
                    "avg_top_score": 0,
                    "avg_avg_score": 0,
                    "avg_results_count": 0,
                    "total_results": 0
                }
        
        return summary
    
    def save_results(self, result: Dict[str, Any]):
        """Save benchmark results to file."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if result.get("batch_type") == "multiple_questions":
            filename = f"batch_benchmark_{timestamp}.json"
        else:
            filename = f"benchmark_{timestamp}.json"
        filepath = self.results_folder / filename
        
        with open(filepath, 'w') as f:
            json.dump(result, f, indent=2)
        
        print(f"[BENCHMARK] Results saved to {filepath}")
    
    def get_available_databases(self) -> List[str]:
        """Get list of available databases."""
        available = []
        for db_type in self.available_databases:
            try:
                config = DATABASE_CONFIGS.get(db_type)
                if config:
                    # Check if we have the required keys
                    if db_type == "pinecone" and config.get("api_key"):
                        available.append(db_type)
                    elif db_type == "qdrant" and config.get("url"):
                        available.append(db_type)
                    elif db_type == "azure" and config.get("cluster_uri"):
                        available.append(db_type)
            except:
                pass
        return available
    
    def load_recent_results(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Load recent benchmark results."""
        results = []
        if self.results_folder.exists():
            json_files = sorted(self.results_folder.glob("*.json"), 
                              key=lambda x: x.stat().st_mtime, reverse=True)
            
            for file in json_files[:limit]:
                try:
                    with open(file, 'r') as f:
                        result = json.load(f)
                        results.append(result)
                except:
                    pass
        
        return results

# Initialize enhanced benchmark system
benchmark_system = EnhancedBenchmark()
