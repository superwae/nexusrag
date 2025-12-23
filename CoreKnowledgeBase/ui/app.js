// Question asking functionality
async function askQuestion() {
  const question = document.getElementById("question").value;
  if (!question) return;

  const resultDiv = document.getElementById("result");
  resultDiv.style.display = "block";
  resultDiv.innerHTML =
    '<p class="loading">Searching and generating answer...</p>';

  try {
    const response = await fetch("/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });

    const data = await response.json();

    let html = '<div class="answer-section">';
    html += '<div class="answer-label">Answer:</div>';
    html += "<div>" + data.answer + "</div>";
    html += "</div>";

    if (data.sources && data.sources.length > 0) {
      html += '<div class="sources">';
      html +=
        '<div class="sources-title">📎 Sources (' +
        data.sources.length +
        " chunks):</div>";
      data.sources.forEach((source, i) => {
        html += '<div class="source-item">';
        html += "<strong>[" + (i + 1) + "]</strong> " + source.file;
        html +=
          ' <span style="color: #7f8c8d;">(similarity: ' +
          source.similarity +
          ")</span>";
        html += "</div>";
      });
      html += "</div>";
    }

    resultDiv.innerHTML = html;
  } catch (error) {
    resultDiv.innerHTML = '<p class="error">Error: ' + error + "</p>";
  }
}

// File upload functionality
async function uploadFiles() {
  const fileInput = document.getElementById("fileInput");
  const uploadBtn = document.getElementById("uploadBtn");
  const uploadResult = document.getElementById("uploadResult");

  if (!fileInput.files || fileInput.files.length === 0) {
    uploadResult.innerHTML =
      '<div class="upload-error">Please select files to upload.</div>';
    return;
  }

  const formData = new FormData();
  for (let i = 0; i < fileInput.files.length; i++) {
    formData.append("files", fileInput.files[i]);
  }

  uploadBtn.disabled = true;
  uploadBtn.textContent = "Uploading...";
  uploadResult.innerHTML =
    '<div class="loading">Uploading and processing files...</div>';

  try {
    const response = await fetch("/upload", {
      method: "POST",
      body: formData,
    });

    const data = await response.json();

    if (response.ok) {
      let html = '<div class="upload-success" id="uploadSuccessMsg">';
      html +=
        '<button class="close-btn" onclick="closeUploadMessage()" title="Close">&times;</button>';
      html += "<strong>✅ Upload Successful!</strong><br>";
      html += `Processed ${data.total_files} files, created ${data.total_chunks} chunks<br>`;
      if (data.processed_files && data.processed_files.length > 0) {
        html += '<div class="file-list">';
        html += "<strong>Processed Files:</strong><br>";
        data.processed_files.forEach((file) => {
          html += `<div class="file-item">📄 ${file.name} (${file.chunks} chunks)</div>`;
        });
        html += "</div>";
      }
      html += "</div>";
      uploadResult.innerHTML = html;

      // Clear the file input
      fileInput.value = "";
    } else {
      uploadResult.innerHTML = `<div class="upload-error">❌ Error: ${data.error}</div>`;
    }
  } catch (error) {
    uploadResult.innerHTML = `<div class="upload-error">❌ Error uploading files: ${error}</div>`;
  } finally {
    uploadBtn.disabled = false;
    uploadBtn.textContent = "Upload Files";
  }
}

// Close upload message functionality
function closeUploadMessage() {
  const uploadResult = document.getElementById("uploadResult");
  uploadResult.innerHTML = "";
}

// Database switching functionality
async function loadDatabaseStatus() {
  try {
    const response = await fetch("/database/status");
    const data = await response.json();

    const select = document.getElementById("databaseSelect");
    const statusSpan = document.getElementById("dbStatus");

    // Populate dropdown with available databases
    select.innerHTML = "";
    const availableDbs = data.available_databases || [
      "pinecone",
      "qdrant",
      "azure",
    ];
    availableDbs.forEach((db) => {
      const option = document.createElement("option");
      option.value = db;
      option.textContent = db.charAt(0).toUpperCase() + db.slice(1);
      if (db === data.current_database) {
        option.selected = true;
      }
      select.appendChild(option);
    });

    // Show status
    if (data.error) {
      statusSpan.textContent = "⚠️ " + data.error.substring(0, 30);
      statusSpan.className = "db-status warning";
      console.error("Database status error:", data.error);
    } else if (data.stats && data.stats.total_vector_count !== undefined) {
      statusSpan.textContent = `✅ ${data.stats.total_vector_count} vectors`;
      statusSpan.className = "db-status active";
    } else {
      statusSpan.textContent = "⚠️ No data";
      statusSpan.className = "db-status warning";
    }
  } catch (error) {
    console.error("Error loading database status:", error);
    const statusSpan = document.getElementById("dbStatus");
    const select = document.getElementById("databaseSelect");

    statusSpan.textContent = "❌ Connection error";
    statusSpan.className = "db-status error";

    // Still populate dropdown with default options
    select.innerHTML = "";
    ["pinecone", "qdrant", "azure"].forEach((db) => {
      const option = document.createElement("option");
      option.value = db;
      option.textContent = db.charAt(0).toUpperCase() + db.slice(1);
      select.appendChild(option);
    });
  }
}

async function switchDatabase() {
  const select = document.getElementById("databaseSelect");
  const newDatabase = select.value;
  const statusSpan = document.getElementById("dbStatus");

  if (!newDatabase) return;

  // Show loading
  statusSpan.textContent = "🔄 Switching...";
  statusSpan.className = "db-status loading";
  select.disabled = true;

  try {
    const response = await fetch("/switch-database", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ database: newDatabase }),
    });

    const data = await response.json();

    if (response.ok) {
      // Success
      if (data.stats && data.stats.total_vector_count !== undefined) {
        statusSpan.textContent = `✅ ${data.stats.total_vector_count} vectors`;
        statusSpan.className = "db-status active";
      } else {
        statusSpan.textContent = "✅ Switched";
        statusSpan.className = "db-status active";
      }

      // Show success message briefly
      const originalText = statusSpan.textContent;
      statusSpan.textContent = "✅ Switched!";
      setTimeout(() => {
        statusSpan.textContent = originalText;
      }, 2000);
    } else {
      // Error
      statusSpan.textContent = "❌ Failed";
      statusSpan.className = "db-status error";
      alert("Error switching database: " + data.error);
      // Reload to reset to actual current database
      loadDatabaseStatus();
    }
  } catch (error) {
    statusSpan.textContent = "❌ Error";
    statusSpan.className = "db-status error";
    alert("Error switching database: " + error);
    // Reload to reset to actual current database
    loadDatabaseStatus();
  } finally {
    select.disabled = false;
  }
}

// Event listeners
document.addEventListener("DOMContentLoaded", function () {
  // Enter key support for question input
  document
    .getElementById("question")
    .addEventListener("keypress", function (e) {
      if (e.key === "Enter") askQuestion();
    });

  // Load database status on page load
  loadDatabaseStatus();
});
