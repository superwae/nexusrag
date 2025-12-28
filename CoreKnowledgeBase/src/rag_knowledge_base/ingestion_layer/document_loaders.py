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

# Image processing imports
try:
    from PIL import Image
    import base64
    import io
    IMAGE_PROCESSING_AVAILABLE = True
except ImportError:
    IMAGE_PROCESSING_AVAILABLE = False
    print("⚠️  Image processing not available. Install with: pip install pillow")

# Gemini Vision API for OCR - lightweight cloud-based solution
try:
    import google.generativeai as genai
    from config.config import GEMINI_API_KEY
    if GEMINI_API_KEY:
        genai.configure(api_key=GEMINI_API_KEY)
        GEMINI_VISION_AVAILABLE = True
    else:
        GEMINI_VISION_AVAILABLE = False
        print("⚠️  Gemini Vision not available. Set GEMINI_API_KEY in environment")
except ImportError:
    GEMINI_VISION_AVAILABLE = False
    print("⚠️  Gemini not available. Install with: pip install google-generativeai")

# OpenAI Vision API - fallback for when Gemini quota is exceeded
try:
    from openai import OpenAI
    from config.config import OPENAI_API_KEY
    if OPENAI_API_KEY:
        OPENAI_VISION_AVAILABLE = True
    else:
        OPENAI_VISION_AVAILABLE = False
        print("⚠️  OpenAI Vision fallback not available. Set OPENAI_API_KEY in environment")
except ImportError:
    OPENAI_VISION_AVAILABLE = False
    print("⚠️  OpenAI not available for vision fallback")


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

    @staticmethod
    def _extract_text_with_gemini(image, file_path: str) -> str:
        """
        Extract text using Gemini Vision API

        Args:
            image: PIL Image object
            file_path: Original file path (for logging)

        Returns:
            Extracted text from the image
        """
        # Use Gemini 2.0 Flash for vision (fast and cost-effective)
        model = genai.GenerativeModel('gemini-2.0-flash')

        # Create extraction prompt - supports Arabic and English
        prompt = """Extract ALL text from this image.

Instructions:
- Extract text in both Arabic and English if present
- Preserve the original layout and structure as much as possible
- Include all visible text, numbers, and labels
- If there are tables, preserve the table structure
- If no text is found, respond with: NO_TEXT_FOUND

Return ONLY the extracted text, no explanations or commentary."""

        # Send image to Gemini Vision
        response = model.generate_content([prompt, image])

        # Get extracted text
        text = response.text.strip()

        file_name = Path(file_path).name
        print(f"✅ Gemini Vision extracted {len(text)} characters from {file_name}")
        return text

    @staticmethod
    def _extract_text_with_openai(image, file_path: str) -> str:
        """
        Extract text using OpenAI GPT-4o Vision API (fallback)

        Args:
            image: PIL Image object
            file_path: Original file path (for logging)

        Returns:
            Extracted text from the image
        """
        # Convert image to base64
        buffered = io.BytesIO()
        image.save(buffered, format="PNG")
        img_base64 = base64.b64encode(buffered.getvalue()).decode("utf-8")

        # Initialize OpenAI client
        client = OpenAI(api_key=OPENAI_API_KEY)

        # Create extraction prompt - supports Arabic and English
        prompt = """Extract ALL text from this image.

Instructions:
- Extract text in both Arabic and English if present
- Preserve the original layout and structure as much as possible
- Include all visible text, numbers, and labels
- If there are tables, preserve the table structure
- If no text is found, respond with: NO_TEXT_FOUND

Return ONLY the extracted text, no explanations or commentary."""

        # Send image to GPT-4o Vision
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{img_base64}"
                            }
                        }
                    ]
                }
            ],
            max_tokens=4096
        )

        # Get extracted text
        text = response.choices[0].message.content.strip()

        file_name = Path(file_path).name
        print(f"✅ OpenAI GPT-4o Vision extracted {len(text)} characters from {file_name}")
        return text

    @staticmethod
    def load_image_with_ocr(file_path: str) -> str:
        """
        Extract text from image files using AI Vision APIs
        Supports both Arabic and English text extraction

        Uses Gemini Vision as primary, falls back to OpenAI GPT-4o if Gemini fails.
        This is a lightweight cloud-based solution that doesn't burden the server.

        Args:
            file_path: Path to the image file

        Returns:
            Extracted text from the image
        """
        if not IMAGE_PROCESSING_AVAILABLE:
            raise ImportError(
                "Image processing dependencies not installed. "
                "Install with: pip install pillow"
            )

        if not GEMINI_VISION_AVAILABLE and not OPENAI_VISION_AVAILABLE:
            raise ImportError(
                "No Vision API available. "
                "Set GEMINI_API_KEY or OPENAI_API_KEY in your environment variables."
            )

        try:
            # Open and prepare image
            image = Image.open(file_path)

            # Convert to RGB if necessary (handles RGBA, palette images, etc.)
            if image.mode not in ('L', 'RGB'):
                image = image.convert('RGB')

            text = None
            file_name = Path(file_path).name

            # Try Gemini Vision first (if available)
            if GEMINI_VISION_AVAILABLE:
                try:
                    text = DocumentLoader._extract_text_with_gemini(image, file_path)
                except Exception as gemini_error:
                    error_str = str(gemini_error)
                    # Check for quota exceeded or rate limit errors
                    if "429" in error_str or "quota" in error_str.lower() or "rate" in error_str.lower():
                        print(f"⚠️  Gemini quota exceeded, falling back to OpenAI: {error_str}")
                    else:
                        print(f"⚠️  Gemini Vision failed, falling back to OpenAI: {error_str}")

                    # Fall back to OpenAI if available
                    if OPENAI_VISION_AVAILABLE:
                        text = DocumentLoader._extract_text_with_openai(image, file_path)
                    else:
                        raise gemini_error

            # If Gemini not available, use OpenAI directly
            elif OPENAI_VISION_AVAILABLE:
                print(f"ℹ️  Using OpenAI Vision (Gemini not configured)")
                text = DocumentLoader._extract_text_with_openai(image, file_path)

            if not text or text == "NO_TEXT_FOUND":
                print(f"⚠️  No text extracted from image: {file_path}")
                return f"[Image file: {file_name} - No text content detected]"

            # Add metadata about the source
            result = f"[Text Extracted from Image: {file_name}]\n\n{text}"
            return result

        except Exception as e:
            print(f"❌ Vision API Error for {file_path}: {str(e)}")
            raise

    def load_document(self, file_path: str) -> Optional[str]:
        """Load document based on file extension and apply RTF cleaning"""
        ext = Path(file_path).suffix.lower()

        # Image extensions that require AI text extraction
        image_extensions = {'.png', '.jpg', '.jpeg', '.bmp', '.webp', '.tiff', '.tif'}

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
            elif ext in image_extensions:
                # Use Gemini Vision API for image text extraction
                text = self.load_image_with_ocr(file_path)
            else:
                print(f"⚠️  Skipping unsupported file type: {file_path}")
                return None

            # Apply RTF cleaning to all loaded text (except OCR which is already clean)
            if text and ext not in image_extensions:
                text = clean_rtf_text(text)

            return text
        except Exception as e:
            print(f"❌ Error loading {file_path}: {str(e)}")
            return None