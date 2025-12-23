"""
Document loaders for different file formats
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import json
from typing import Optional

import pandas as pd
from docx import Document
from pypdf import PdfReader

from src.rag_knowledge_base.utils.text_utils import clean_text
from src.rag_knowledge_base.utils.clean_rtf_files import clean_rtf_text


class DocumentLoader:
    """Handles loading documents of various formats"""

    @staticmethod
    def load_pdf(file_path: str) -> str:
        """Extract text from PDF file"""
        reader = PdfReader(file_path)
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
        return text

    @staticmethod
    def load_docx(file_path: str) -> str:
        """Extract text from DOCX file"""
        doc = Document(file_path)
        text = "\n".join([para.text for para in doc.paragraphs])
        return text

    @staticmethod
    def load_txt(file_path: str) -> str:
        """Load text file"""
        with open(file_path, 'r', encoding='utf-8') as f:
            text = f.read()
        return text

    @staticmethod
    def load_json(file_path: str) -> str:
        """Load JSON file and convert to text"""
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return json.dumps(data, indent=2)

    @staticmethod
    def load_csv(file_path: str) -> str:
        """Load CSV file with balanced chunking for RAG"""
        try:
            # Read CSV with reasonable limit
            df = pd.read_csv(file_path, nrows=1000, low_memory=False)

            chunks_list = []

            # Chunk 1: Metadata
            metadata = f"CSV File: {Path(file_path).name}\n"
            metadata += f"Columns ({len(df.columns)}): {', '.join(df.columns.tolist())}\n"
            chunks_list.append(metadata)

            # Chunk 2: Sample data (more rows for searchability)
            sample_chunk = f"Sample Data from {Path(file_path).name}:\n\n"
            sample_chunk += df.head(200).to_string(index=False, max_colwidth=40)
            chunks_list.append(sample_chunk)

            # Chunk 3-N: Additional batches (100 rows each, up to 800 more rows)
            batch_size = 100
            for i in range(200, min(len(df), 1000), batch_size):
                batch = df.iloc[i:i+batch_size]
                batch_chunk = f"Data from {Path(file_path).name} (rows {i}-{i+len(batch)}): \n\n"
                batch_chunk += batch.to_string(index=False, max_colwidth=40)
                chunks_list.append(batch_chunk)

            # Join all chunks
            return "\n\n=== NEXT SECTION ===\n\n".join(chunks_list)

        except Exception as e:
            print(f"   Warning: Could not fully parse CSV: {str(e)}")
            df = pd.read_csv(file_path, nrows=300, low_memory=False)
            return df.to_string()

    @staticmethod
    def load_sql(file_path: str) -> str:
        """Load SQL file"""
        with open(file_path, 'r', encoding='utf-8') as f:
            text = f.read()
        return text

    @staticmethod
    def load_html(file_path: str) -> str:
        """Load HTML file as raw HTML code (preserving all tags and structure)"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                html_content = f.read()
            
            # Return the raw HTML code as-is
            return html_content
            
        except Exception as e:
            print(f"⚠️  Error reading HTML file: {e}")
            raise

    def load_document(self, file_path: str) -> Optional[str]:
        """Load document based on file extension and apply RTF cleaning"""
        ext = Path(file_path).suffix.lower()

        try:
            text = None
            if ext == '.pdf':
                text = self.load_pdf(file_path)
            elif ext in ['.docx', '.doc']:
                text = self.load_docx(file_path)
            elif ext == '.txt':
                text = self.load_txt(file_path)
            elif ext == '.json':
                text = self.load_json(file_path)
            elif ext == '.csv':
                text = self.load_csv(file_path)
            elif ext == '.sql':
                text = self.load_sql(file_path)
            elif ext in ['.html', '.htm']:
                text = self.load_html(file_path)
            else:
                print(f"⚠️  Skipping unsupported file type: {file_path}")
                return None

            # Apply RTF cleaning to all loaded text
            if text:
                text = clean_rtf_text(text)

            return text
        except Exception as e:
            print(f"❌ Error loading {file_path}: {str(e)}")
            return None