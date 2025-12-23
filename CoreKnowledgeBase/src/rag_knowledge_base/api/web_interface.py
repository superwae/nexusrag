"""
Web interface utilities - simplified after moving to separate UI files
"""
from pathlib import Path

def get_home_page_html() -> str:
    """Return the HTML for the home page by reading from the UI folder"""
    # Navigate from src/rag_knowledge_base/api/ up to project root, then to ui/
    ui_path = Path(__file__).parent.parent.parent.parent / "ui" / "index.html"

    try:
        with open(ui_path, 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return f"<h1>⚠️ UI Files Not Found</h1><p>Please ensure the ui/index.html file exists at: {ui_path}</p>"

def get_ui_folder_path() -> str:
    """Get the absolute path to the UI folder for Flask static files"""
    # Navigate from src/rag_knowledge_base/api/ up to project root, then to ui/
    return str(Path(__file__).parent.parent.parent.parent / "ui")