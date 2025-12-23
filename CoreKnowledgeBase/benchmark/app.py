"""
Enhanced Benchmark Web Application
Supports batch testing with multiple questions and comprehensive reporting.
"""

import sys
from pathlib import Path
from flask import Flask, render_template_string, request, jsonify

# Add current directory to path for imports
sys.path.append('.')

from benchmark_system import benchmark_system

# Flask app for web interface
app = Flask(__name__)

# Enhanced HTML template for batch benchmarking
BATCH_BENCHMARK_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Enhanced Database Benchmarking System</title>
    <style>
        body { font-family: 'Segoe UI', Arial, sans-serif; max-width: 1400px; margin: 0 auto; padding: 20px; background: #f5f5f5; }
        .container { background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); margin-bottom: 20px; }
        h1 { color: #2c3e50; margin-bottom: 10px; }
        .subtitle { color: #7f8c8d; margin-bottom: 30px; }
        .form-group { margin: 20px 0; }
        label { display: block; margin-bottom: 5px; font-weight: bold; color: #34495e; }
        input[type="text"], textarea { width: 100%; padding: 12px; font-size: 16px; border: 2px solid #ddd; border-radius: 5px; box-sizing: border-box; }
        input[type="text"]:focus, textarea:focus { border-color: #3498db; outline: none; }
        .checkbox-group { display: flex; flex-wrap: wrap; gap: 15px; margin: 10px 0; }
        .checkbox-item { display: flex; align-items: center; gap: 5px; }
        button { padding: 12px 30px; font-size: 16px; background: #3498db; color: white; border: none; border-radius: 5px; cursor: pointer; transition: background 0.3s; margin: 5px; }
        button:hover { background: #2980b9; }
        button:disabled { background: #bdc3c7; cursor: not-allowed; }
        button.secondary { background: #95a5a6; }
        button.secondary:hover { background: #7f8c8d; }
        button.success { background: #27ae60; }
        button.success:hover { background: #229954; }
        #results { margin-top: 30px; padding: 20px; background: #ecf0f1; border-radius: 5px; display: none; }
        .summary-card { background: white; padding: 20px; margin: 15px 0; border-radius: 5px; border-left: 4px solid #3498db; }
        .database-summary { background: #f8f9fa; padding: 15px; margin: 10px 0; border-radius: 5px; border: 1px solid #dee2e6; }
        .metric { display: inline-block; margin: 5px 15px 5px 0; padding: 8px 12px; background: #e9ecef; border-radius: 3px; font-weight: bold; }
        .metric.primary { background: #3498db; color: white; }
        .metric.success { background: #27ae60; color: white; }
        .metric.warning { background: #f39c12; color: white; }
        .question-result { background: white; padding: 15px; margin: 10px 0; border-radius: 5px; border-left: 4px solid #27ae60; }
        .question-result.error { border-left-color: #e74c3c; }
        .loading { color: #7f8c8d; font-style: italic; }
        .error { color: #e74c3c; }
        .success { color: #27ae60; }
        .history { margin-top: 30px; }
        .history-item { background: white; padding: 15px; margin: 10px 0; border-radius: 5px; border: 1px solid #ddd; cursor: pointer; }
        .history-item:hover { background: #f8f9fa; }
        .history-time { color: #7f8c8d; font-size: 12px; }
        .progress-bar { width: 100%; height: 20px; background: #ecf0f1; border-radius: 10px; overflow: hidden; margin: 10px 0; }
        .progress-fill { height: 100%; background: #3498db; transition: width 0.3s; }
        .tabs { display: flex; border-bottom: 2px solid #ecf0f1; margin-bottom: 20px; }
        .tab { padding: 10px 20px; cursor: pointer; border-bottom: 2px solid transparent; }
        .tab.active { border-bottom-color: #3498db; color: #3498db; font-weight: bold; }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
    </style>
</head>
<body>
    <div class="container">
        <h1>🔬 Enhanced Database Benchmarking System</h1>
        <p class="subtitle">Batch testing with multiple questions and comprehensive reporting</p>

        <div class="tabs">
            <div class="tab active" onclick="switchTab('single')">Single Question</div>
            <div class="tab" onclick="switchTab('batch')">Batch Testing</div>
            <div class="tab" onclick="switchTab('history')">Results History</div>
        </div>

        <!-- Single Question Tab -->
        <div id="single-tab" class="tab-content active">
            <form id="singleForm">
                <div class="form-group">
                    <label for="singleQuestion">Question to benchmark:</label>
                    <input type="text" id="singleQuestion" placeholder="e.g., What is the vacation policy?" required />
                </div>

                <div class="form-group">
                    <label>Select databases to test:</label>
                    <div class="checkbox-group" id="singleDatabaseCheckboxes">
                        <!-- Will be populated by JavaScript -->
                    </div>
                </div>

                <button type="submit" id="singleBtn">Run Single Benchmark</button>
            </form>
        </div>

        <!-- Batch Testing Tab -->
        <div id="batch-tab" class="tab-content">
            <form id="batchForm">
                <div class="form-group">
                    <label for="batchQuestions">Questions to benchmark (one per line):</label>
                    <textarea id="batchQuestions" rows="8" placeholder="Enter questions, one per line...">What is the vacation policy?
Show me SQL scripts for table deletion
What are the PMA cleanup procedures?
What are the Meritain database scripts?
Show me the PDN schema structure</textarea>
                </div>

                <div class="form-group">
                    <label>Select databases to test:</label>
                    <div class="checkbox-group" id="batchDatabaseCheckboxes">
                        <!-- Will be populated by JavaScript -->
                    </div>
                </div>

                <button type="submit" id="batchBtn">Run Batch Benchmark</button>
                <button type="button" onclick="loadPresetQuestions()" class="secondary">Load Preset Questions</button>
            </form>
        </div>

        <!-- History Tab -->
        <div id="history-tab" class="tab-content">
            <h3>Recent Benchmark Results</h3>
            <div id="historyList">
                <!-- Will be populated by JavaScript -->
            </div>
        </div>

        <div id="results"></div>
    </div>

    <script>
        // Tab switching
        function switchTab(tabName) {
            // Hide all tabs
            document.querySelectorAll('.tab-content').forEach(content => {
                content.classList.remove('active');
            });
            document.querySelectorAll('.tab').forEach(tab => {
                tab.classList.remove('active');
            });
            
            // Show selected tab
            document.getElementById(tabName + '-tab').classList.add('active');
            event.target.classList.add('active');
            
            if (tabName === 'history') {
                loadHistory();
            }
        }

        // Load available databases
        async function loadDatabases() {
            try {
                const response = await fetch('/api/databases');
                const databases = await response.json();
                
                const singleContainer = document.getElementById('singleDatabaseCheckboxes');
                const batchContainer = document.getElementById('batchDatabaseCheckboxes');
                
                singleContainer.innerHTML = '';
                batchContainer.innerHTML = '';
                
                databases.forEach(db => {
                    const singleDiv = document.createElement('div');
                    singleDiv.className = 'checkbox-item';
                    singleDiv.innerHTML = `
                        <input type="checkbox" id="single_db_${db}" name="databases" value="${db}" checked>
                        <label for="single_db_${db}">${db.toUpperCase()}</label>
                    `;
                    singleContainer.appendChild(singleDiv);

                    const batchDiv = document.createElement('div');
                    batchDiv.className = 'checkbox-item';
                    batchDiv.innerHTML = `
                        <input type="checkbox" id="batch_db_${db}" name="databases" value="${db}" checked>
                        <label for="batch_db_${db}">${db.toUpperCase()}</label>
                    `;
                    batchContainer.appendChild(batchDiv);
                });
            } catch (error) {
                console.error('Error loading databases:', error);
            }
        }

        // Load preset questions
        function loadPresetQuestions() {
            const presetQuestions = [
                "What is the vacation policy?",
                "How many vacation days do employees get?",
                "What are the core working hours?",
                "Show me SQL scripts for table deletion",
                "What are the PMA cleanup procedures?",
                "How do I handle physical deletion in the database?",
                "What are the Meritain database scripts?",
                "Show me the PDN schema structure",
                "What SQL scripts handle TIN exclusions?",
                "What are the perspectal master table schemas?"
            ];

            document.getElementById('batchQuestions').value = presetQuestions.join('\\n');
        }

        // Run single benchmark
        document.getElementById('singleForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const question = document.getElementById('singleQuestion').value;
            const selectedDatabases = Array.from(document.querySelectorAll('#singleDatabaseCheckboxes input:checked'))
                .map(cb => cb.value);
            
            if (selectedDatabases.length === 0) {
                alert('Please select at least one database to test.');
                return;
            }
            
            await runBenchmark([question], selectedDatabases, 'single');
        });

        // Run batch benchmark
        document.getElementById('batchForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const questionsText = document.getElementById('batchQuestions').value;
            const questions = questionsText.split('\\n').map(q => q.trim()).filter(q => q.length > 0);
            
            if (questions.length === 0) {
                alert('Please enter at least one question.');
                return;
            }
            
            const selectedDatabases = Array.from(document.querySelectorAll('#batchDatabaseCheckboxes input:checked'))
                .map(cb => cb.value);
            
            if (selectedDatabases.length === 0) {
                alert('Please select at least one database to test.');
                return;
            }
            
            await runBenchmark(questions, selectedDatabases, 'batch');
        });

        // Run benchmark
        async function runBenchmark(questions, selectedDatabases, type) {
            const buttonId = type === 'single' ? 'singleBtn' : 'batchBtn';
            const button = document.getElementById(buttonId);
            const resultsDiv = document.getElementById('results');
            
            button.disabled = true;
            button.textContent = 'Running Benchmark...';
            resultsDiv.style.display = 'block';
            
            if (type === 'batch') {
                resultsDiv.innerHTML = `
                    <div class="progress-bar">
                        <div class="progress-fill" style="width: 0%"></div>
                    </div>
                    <p class="loading">Running batch benchmark with ${questions.length} questions...</p>
                `;
            } else {
                resultsDiv.innerHTML = '<p class="loading">Running benchmark test...</p>';
            }
            
            try {
                const endpoint = type === 'batch' ? '/api/batch-benchmark' : '/api/single-benchmark';
                const response = await fetch(endpoint, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ questions, databases: selectedDatabases })
                });
                
                const result = await response.json();
                displayResults(result, type);
                loadHistory(); // Refresh history
                
            } catch (error) {
                resultsDiv.innerHTML = '<p class="error">Error running benchmark: ' + error + '</p>';
            } finally {
                button.disabled = false;
                button.textContent = type === 'single' ? 'Run Single Benchmark' : 'Run Batch Benchmark';
            }
        }

        // Display results
        function displayResults(result, type) {
            const resultsDiv = document.getElementById('results');
            
            let html = '<h3>Benchmark Results</h3>';
            
            if (type === 'batch') {
                html += `<div class="summary-card">`;
                html += `<h4>Batch Summary</h4>`;
                html += `<p><strong>Questions:</strong> ${result.total_questions} | <strong>Total Time:</strong> ${result.total_batch_time}ms</p>`;
                
                // Database summary
                for (const [dbType, stats] of Object.entries(result.summary)) {
                    html += `<div class="database-summary">`;
                    html += `<strong>${dbType.toUpperCase()} Summary:</strong><br>`;
                    html += `<span class="metric primary">Avg Query Time: ${stats.avg_query_time}ms</span>`;
                    html += `<span class="metric success">Avg Top Score: ${stats.avg_top_score}</span>`;
                    html += `<span class="metric warning">Total Results: ${stats.total_results}</span>`;
                    html += `<span class="metric">Questions: ${stats.questions_tested}/${result.total_questions}</span>`;
                    html += `</div>`;
                }
                html += `</div>`;
                
                // Individual question results
                result.question_results.forEach((qResult, index) => {
                    html += `<div class="question-result">`;
                    html += `<h5>Question ${index + 1}: ${qResult.question}</h5>`;
                    html += `<p>Time: ${qResult.total_benchmark_time}ms</p>`;
                    
                    qResult.results.forEach(dbResult => {
                        if (dbResult.status === 'success') {
                            html += `<div style="margin: 5px 0;">`;
                            html += `<strong>${dbResult.database.toUpperCase()}:</strong> `;
                            html += `${dbResult.query_time}ms | Score: ${dbResult.top_score} | Results: ${dbResult.results_count}`;
                            html += `</div>`;
                        } else {
                            html += `<div style="margin: 5px 0; color: #e74c3c;">`;
                            html += `<strong>${dbResult.database.toUpperCase()}:</strong> Error - ${dbResult.error}`;
                            html += `</div>`;
                        }
                    });
                    html += `</div>`;
                });
            } else {
                // Single question results
                html += `<p><strong>Question:</strong> ${result.question}</p>`;
                html += `<p><strong>Total Time:</strong> ${result.total_benchmark_time}ms | <strong>Embedding Time:</strong> ${result.embedding_time}ms</p>`;
                
                result.results.forEach(dbResult => {
                    const statusClass = dbResult.status === 'success' ? 'success' : 'error';
                    html += `<div class="summary-card">`;
                    html += `<h4>${dbResult.database.toUpperCase()}</h4>`;
                    
                    if (dbResult.status === 'success') {
                        html += `<span class="metric primary">Query Time: ${dbResult.query_time}ms</span>`;
                        html += `<span class="metric success">Results: ${dbResult.results_count}</span>`;
                        html += `<span class="metric warning">Top Score: ${dbResult.top_score}</span>`;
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
                    
                    html += `</div>`;
                });
            }
            
            resultsDiv.innerHTML = html;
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
                    
                    let type = 'Single Question';
                    let details = result.question || 'Multiple questions';
                    
                    if (result.batch_type === 'multiple_questions') {
                        type = `Batch (${result.total_questions} questions)`;
                        details = `${result.total_questions} questions tested`;
                    }
                    
                    div.innerHTML = `
                        <div class="history-time">${new Date(result.timestamp).toLocaleString()}</div>
                        <strong>${type}:</strong> ${details}<br>
                        <strong>Databases:</strong> ${result.databases_tested.join(', ').toUpperCase()}<br>
                        <strong>Total Time:</strong> ${result.total_batch_time || result.total_benchmark_time}ms
                    `;
                    container.appendChild(div);
                });
            } catch (error) {
                console.error('Error loading history:', error);
            }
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
    return render_template_string(BATCH_BENCHMARK_HTML)

@app.route('/api/databases')
def api_databases():
    """Get available databases."""
    databases = benchmark_system.get_available_databases()
    return jsonify(databases)

@app.route('/api/history')
def api_history():
    """Get recent benchmark results."""
    results = benchmark_system.load_recent_results(10)
    return jsonify(results)

@app.route('/api/single-benchmark', methods=['POST'])
def api_single_benchmark():
    """Run single question benchmark."""
    data = request.json
    questions = data.get('questions', [])
    databases = data.get('databases', [])
    
    if not questions or len(questions) != 1:
        return jsonify({"error": "Exactly one question required"}), 400
    
    if not databases:
        return jsonify({"error": "No databases selected"}), 400
    
    try:
        result = benchmark_system.run_single_benchmark(questions[0], databases)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/batch-benchmark', methods=['POST'])
def api_batch_benchmark():
    """Run batch benchmark."""
    data = request.json
    questions = data.get('questions', [])
    databases = data.get('databases', [])
    
    if not questions:
        return jsonify({"error": "No questions provided"}), 400
    
    if not databases:
        return jsonify({"error": "No databases selected"}), 400
    
    try:
        result = benchmark_system.run_batch_benchmark(questions, databases)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    print("\n" + "="*60)
    print("🔬 Enhanced Database Benchmarking System")
    print("="*60)
    print("\n📍 Web Interface: http://127.0.0.1:5001")
    print("\nFeatures:")
    print("  ✓ Single question testing")
    print("  ✓ Batch testing with multiple questions")
    print("  ✓ Comprehensive summary statistics")
    print("  ✓ Results history and storage")
    print("  ✓ Fair comparison (sequential testing)")
    print("\n💡 Tip: Open http://127.0.0.1:5001 in your browser!")
    print("="*60 + "\n")

    app.run(debug=True, port=5001, use_reloader=False, host='127.0.0.1')
