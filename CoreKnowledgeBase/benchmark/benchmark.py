"""
Database Benchmarking System
Tests multiple vector databases with the same queries and measures performance.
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

# Add current directory to path for imports
sys.path.append('.')

from data_access.adapters.factory import DatabaseFactory
from config import DATABASE_CONFIGS, EMBEDDING_MODEL
from openai import OpenAI

# Load environment variables
load_dotenv()

class DatabaseBenchmark:
    """Benchmarking system for vector databases."""
    
    def __init__(self):
        self.openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        # Save results in benchmark/benchmark_results/ folder
        self.results_folder = Path(__file__).parent / "benchmark_results"
        self.results_folder.mkdir(exist_ok=True)
        
        # Available databases (exclude Azure for now since it's placeholder)
        self.available_databases = ["pinecone", "qdrant"]
        
        # Test questions for benchmarking
        self.test_questions = [
            "What is the vacation policy?",
            "How many vacation days do employees get?",
            "What are the core working hours?",
            "What kind of pets are allowed in the office?",
            "What is the parental leave policy?",
            "Is there a professional development budget?",
            "What are the company benefits?",
            "How does the remote work policy work?"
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
    
    def run_benchmark(self, question: str, selected_databases: List[str]) -> Dict[str, Any]:
        """Run benchmark on selected databases."""
        print(f"[BENCHMARK] Starting benchmark for question: '{question}'")
        print(f"[BENCHMARK] Testing databases: {', '.join(selected_databases)}")
        
        # Generate embedding once (fair comparison)
        print("[BENCHMARK] Generating embedding...")
        embedding_start = time.time()
        embedding = self.generate_embedding(question)
        embedding_time = (time.time() - embedding_start) * 1000
        print(f"[BENCHMARK] Embedding generated in {embedding_time:.2f}ms")
        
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
        
        # Create benchmark result
        benchmark_result = {
            "timestamp": datetime.now().isoformat(),
            "question": question,
            "embedding_time": round(embedding_time, 2),
            "total_benchmark_time": round(total_time, 2),
            "databases_tested": selected_databases,
            "results": results
        }
        
        # Save results to file
        self.save_results(benchmark_result)
        
        return benchmark_result
    
    def save_results(self, result: Dict[str, Any]):
        """Save benchmark results to file."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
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
                    elif db_type == "azure" and config.get("endpoint") and config.get("api_key"):
                        available.append(db_type)
            except:
                pass
        return available
    
    def load_recent_results(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Load recent benchmark results."""
        results = []
        if self.results_folder.exists():
            json_files = sorted(self.results_folder.glob("benchmark_*.json"), 
                              key=lambda x: x.stat().st_mtime, reverse=True)
            
            for file in json_files[:limit]:
                try:
                    with open(file, 'r') as f:
                        result = json.load(f)
                        results.append(result)
                except:
                    pass
        
        return results

# Initialize benchmark system
benchmark_system = DatabaseBenchmark()

# Flask app for web interface
app = Flask(__name__)

# HTML template for the benchmark interface
BENCHMARK_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Database Benchmarking System</title>
    <style>
        body { font-family: 'Segoe UI', Arial, sans-serif; max-width: 1200px; margin: 0 auto; padding: 20px; background: #f5f5f5; }
        .container { background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); margin-bottom: 20px; }
        h1 { color: #2c3e50; margin-bottom: 10px; }
        .subtitle { color: #7f8c8d; margin-bottom: 30px; }
        .form-group { margin: 20px 0; }
        label { display: block; margin-bottom: 5px; font-weight: bold; color: #34495e; }
        input[type="text"] { width: 100%; padding: 12px; font-size: 16px; border: 2px solid #ddd; border-radius: 5px; box-sizing: border-box; }
        input[type="text"]:focus { border-color: #3498db; outline: none; }
        .checkbox-group { display: flex; flex-wrap: wrap; gap: 15px; margin: 10px 0; }
        .checkbox-item { display: flex; align-items: center; gap: 5px; }
        button { padding: 12px 30px; font-size: 16px; background: #3498db; color: white; border: none; border-radius: 5px; cursor: pointer; transition: background 0.3s; }
        button:hover { background: #2980b9; }
        button:disabled { background: #bdc3c7; cursor: not-allowed; }
        #results { margin-top: 30px; padding: 20px; background: #ecf0f1; border-radius: 5px; display: none; }
        .result-item { background: white; padding: 15px; margin: 10px 0; border-radius: 5px; border-left: 4px solid #3498db; }
        .result-item.error { border-left-color: #e74c3c; }
        .result-item.success { border-left-color: #27ae60; }
        .database-name { font-weight: bold; color: #2c3e50; font-size: 18px; }
        .metric { display: inline-block; margin: 5px 15px 5px 0; padding: 5px 10px; background: #ecf0f1; border-radius: 3px; }
        .loading { color: #7f8c8d; font-style: italic; }
        .error { color: #e74c3c; }
        .success { color: #27ae60; }
        .history { margin-top: 30px; }
        .history-item { background: white; padding: 15px; margin: 10px 0; border-radius: 5px; border: 1px solid #ddd; }
        .history-time { color: #7f8c8d; font-size: 12px; }
    </style>
</head>
<body>
    <div class="container">
        <h1>🔬 Database Benchmarking System</h1>
        <p class="subtitle">Compare performance of different vector databases</p>

        <form id="benchmarkForm">
            <div class="form-group">
                <label for="question">Question to benchmark:</label>
                <input type="text" id="question" placeholder="e.g., What is the vacation policy?" required />
            </div>

            <div class="form-group">
                <label>Select databases to test:</label>
                <div class="checkbox-group" id="databaseCheckboxes">
                    <!-- Will be populated by JavaScript -->
                </div>
            </div>

            <button type="submit" id="benchmarkBtn">Run Benchmark</button>
        </form>

        <div id="results"></div>

        <div class="history">
            <h3>Recent Benchmark Results</h3>
            <div id="historyList">
                <!-- Will be populated by JavaScript -->
            </div>
        </div>
    </div>

    <script>
        // Load available databases
        async function loadDatabases() {
            try {
                const response = await fetch('/api/databases');
                const databases = await response.json();
                
                const container = document.getElementById('databaseCheckboxes');
                container.innerHTML = '';
                
                databases.forEach(db => {
                    const div = document.createElement('div');
                    div.className = 'checkbox-item';
                    div.innerHTML = `
                        <input type="checkbox" id="db_${db}" name="databases" value="${db}" checked>
                        <label for="db_${db}">${db.toUpperCase()}</label>
                    `;
                    container.appendChild(div);
                });
            } catch (error) {
                console.error('Error loading databases:', error);
            }
        }

        // Load recent results
        async function loadHistory() {
            try {
                const response = await fetch('/api/history');
                const results = await response.json();
                
                const container = document.getElementById('historyList');
                container.innerHTML = '';
                
                if (results.length === 0) {
                    container.innerHTML = '<p>No benchmark results yet.</p>';
                    return;
                }
                
                results.forEach(result => {
                    const div = document.createElement('div');
                    div.className = 'history-item';
                    div.innerHTML = `
                        <div class="history-time">${new Date(result.timestamp).toLocaleString()}</div>
                        <strong>Question:</strong> ${result.question}<br>
                        <strong>Databases:</strong> ${result.databases_tested.join(', ').toUpperCase()}<br>
                        <strong>Total Time:</strong> ${result.total_benchmark_time}ms
                    `;
                    container.appendChild(div);
                });
            } catch (error) {
                console.error('Error loading history:', error);
            }
        }

        // Run benchmark
        document.getElementById('benchmarkForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const question = document.getElementById('question').value;
            const selectedDatabases = Array.from(document.querySelectorAll('input[name="databases"]:checked'))
                .map(cb => cb.value);
            
            if (selectedDatabases.length === 0) {
                alert('Please select at least one database to test.');
                return;
            }
            
            const benchmarkBtn = document.getElementById('benchmarkBtn');
            const resultsDiv = document.getElementById('results');
            
            benchmarkBtn.disabled = true;
            benchmarkBtn.textContent = 'Running Benchmark...';
            resultsDiv.style.display = 'block';
            resultsDiv.innerHTML = '<p class="loading">Running benchmark tests...</p>';
            
            try {
                const response = await fetch('/api/benchmark', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ question, databases: selectedDatabases })
                });
                
                const result = await response.json();
                displayResults(result);
                loadHistory(); // Refresh history
                
            } catch (error) {
                resultsDiv.innerHTML = '<p class="error">Error running benchmark: ' + error + '</p>';
            } finally {
                benchmarkBtn.disabled = false;
                benchmarkBtn.textContent = 'Run Benchmark';
            }
        });

        // Display results
        function displayResults(result) {
            const resultsDiv = document.getElementById('results');
            
            let html = '<h3>Benchmark Results</h3>';
            html += `<p><strong>Question:</strong> ${result.question}</p>`;
            html += `<p><strong>Total Time:</strong> ${result.total_benchmark_time}ms | <strong>Embedding Time:</strong> ${result.embedding_time}ms</p>`;
            
            result.results.forEach(dbResult => {
                const statusClass = dbResult.status === 'success' ? 'success' : 'error';
                html += `<div class="result-item ${statusClass}">`;
                html += `<div class="database-name">${dbResult.database.toUpperCase()}</div>`;
                
                if (dbResult.status === 'success') {
                    html += `<span class="metric">Query Time: ${dbResult.query_time}ms</span>`;
                    html += `<span class="metric">Results: ${dbResult.results_count}</span>`;
                    html += `<span class="metric">Top Score: ${dbResult.top_score}</span>`;
                    html += `<span class="metric">Avg Score: ${dbResult.avg_score}</span>`;
                    
                    if (dbResult.sources.length > 0) {
                        html += `<br><strong>Sources:</strong> ${dbResult.sources.slice(0, 3).join(', ')}`;
                        if (dbResult.sources.length > 3) {
                            html += ` (+${dbResult.sources.length - 3} more)`;
                        }
                    }
                } else {
                    html += `<span class="error">Error: ${dbResult.error}</span>`;
                }
                
                html += '</div>';
            });
            
            resultsDiv.innerHTML = html;
        }

        // Initialize page
        loadDatabases();
        loadHistory();
    </script>
</body>
</html>
"""

@app.route('/')
def home():
    return render_template_string(BENCHMARK_HTML)

@app.route('/api/databases')
def api_databases():
    """Get available databases."""
    databases = benchmark_system.get_available_databases()
    return jsonify(databases)

@app.route('/api/history')
def api_history():
    """Get recent benchmark results."""
    results = benchmark_system.load_recent_results(5)
    return jsonify(results)

@app.route('/api/benchmark', methods=['POST'])
def api_benchmark():
    """Run benchmark."""
    data = request.json
    question = data.get('question')
    databases = data.get('databases', [])
    
    if not question:
        return jsonify({"error": "No question provided"}), 400
    
    if not databases:
        return jsonify({"error": "No databases selected"}), 400
    
    try:
        result = benchmark_system.run_benchmark(question, databases)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    print("\n" + "="*60)
    print("🔬 Database Benchmarking System")
    print("="*60)
    print("\n📍 Web Interface: http://127.0.0.1:5001")
    print("📍 API Endpoints:")
    print("  - GET  /api/databases - List available databases")
    print("  - GET  /api/history   - Get recent results")
    print("  - POST /api/benchmark - Run benchmark")
    print("\nFeatures:")
    print("  ✓ Fair comparison (sequential testing)")
    print("  ✓ Detailed performance metrics")
    print("  ✓ Results saved to benchmark/benchmark_results/")
    print("  ✓ Web interface for easy testing")
    print("\n💡 Tip: Open http://127.0.0.1:5001 in your browser!")
    print("="*60 + "\n")

    app.run(debug=True, port=5001, use_reloader=False, host='127.0.0.1')
