"""
Utility functions for text processing and chunking
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import re
from typing import List, Dict
from src.rag_knowledge_base.utils.ea_chunking import chunk_ea_document, chunk_ea_report, detect_report_type
from src.rag_knowledge_base.utils.chunking_with_overlap import smart_overlap_for_ea_chunks
from config.config import CHUNK_OVERLAP

def chunk_text(text: str, source_name: str, chunk_size: int = 500) -> List[str]:
    """
    Smart semantic chunking with overlap for all document types
    Uses structure-aware chunking that preserves paragraphs and sections
    """
    # Detect if this is EA content (special handling for task-based documents)
    report_type = detect_report_type(text, source_name)

    # Use specialized semantic chunking for EA content
    if report_type in ['ea_training', 'mom', 'sod', 'eod', 'mod', 'investor_brief']:
        if report_type == 'ea_training':
            chunk_dicts = chunk_ea_document(text, source_name)
        else:
            chunk_dicts = chunk_ea_report(text, report_type)

        # Apply smart overlap for EA chunks
        if CHUNK_OVERLAP > 0:
            chunk_dicts = smart_overlap_for_ea_chunks(chunk_dicts)

        # Extract just the text for compatibility
        return [chunk['text'] for chunk in chunk_dicts]

    # Use semantic chunking for all other content types
    chunk_dicts = chunk_by_semantic_structure(text, chunk_size)

    # Apply overlap
    if CHUNK_OVERLAP > 0:
        from src.rag_knowledge_base.utils.chunking_with_overlap import add_overlap_to_chunks
        chunk_dicts = add_overlap_to_chunks(chunk_dicts, CHUNK_OVERLAP)

    # Extract just the text for compatibility
    return [chunk['text'] for chunk in chunk_dicts]


def chunk_by_semantic_structure(text: str, chunk_size: int = 500) -> List[Dict]:
    """
    Semantic chunking that preserves document structure
    Splits by paragraphs/sections while respecting chunk size limits
    Returns list of chunk dictionaries for overlap processing
    """
    chunks = []
    max_embedding_chars = 5000  # Stay under embedding model token limit

    # Split by double newlines (paragraphs)
    paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]

    # If no double newlines, split by single newlines
    if len(paragraphs) == 1:
        paragraphs = [p.strip() for p in text.split('\n') if p.strip()]

    current_chunk = ""

    for para in paragraphs:
        # Check if adding this paragraph would exceed chunk_size
        would_exceed = len(current_chunk) + len(para) + 2 > chunk_size

        if would_exceed and current_chunk:
            # Save current chunk before adding new paragraph
            if len(current_chunk) > max_embedding_chars:
                # Split large chunks further
                split_chunks = force_split_large_chunk(current_chunk, max_embedding_chars)
                for sc in split_chunks:
                    chunks.append({"text": sc, "type": "semantic_chunk"})
            else:
                chunks.append({"text": current_chunk, "type": "semantic_chunk"})
            current_chunk = ""

        # Add paragraph to chunk
        if len(para) <= chunk_size:
            current_chunk += "\n\n" + para if current_chunk else para
        else:
            # Paragraph is too large, split by sentences
            sentences = re.split(r'(?<=[.!?])\s+', para)
            for sentence in sentences:
                if len(current_chunk) + len(sentence) + 1 <= chunk_size:
                    current_chunk += " " + sentence if current_chunk else sentence
                else:
                    if current_chunk:
                        if len(current_chunk) > max_embedding_chars:
                            split_chunks = force_split_large_chunk(current_chunk, max_embedding_chars)
                            for sc in split_chunks:
                                chunks.append({"text": sc, "type": "semantic_chunk"})
                        else:
                            chunks.append({"text": current_chunk, "type": "semantic_chunk"})
                    current_chunk = sentence

    # Add remaining chunk
    if current_chunk:
        if len(current_chunk) > max_embedding_chars:
            split_chunks = force_split_large_chunk(current_chunk, max_embedding_chars)
            for sc in split_chunks:
                chunks.append({"text": sc, "type": "semantic_chunk"})
        else:
            chunks.append({"text": current_chunk, "type": "semantic_chunk"})

    return chunks


def chunk_text_standard(text: str, chunk_size: int = 500, overlap: int = 0) -> List[str]:
    """Standard chunking: combine lines/paragraphs into chunks of ~chunk_size"""
    # Try double newlines first, fall back to single newlines
    paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
    if len(paragraphs) == 1:
        # No double newlines, try single newlines
        paragraphs = [p.strip() for p in text.split('\n') if p.strip()]

    chunks = []
    max_embedding_chars = 5000  # Stay under embedding model token limit (~8000 tokens)
    current_chunk = ""

    for para in paragraphs:
        # Check if adding this para would exceed chunk_size
        would_exceed = len(current_chunk) + len(para) + 2 > chunk_size

        if would_exceed and current_chunk:
            # Save current chunk before adding new paragraph
            if len(current_chunk) > max_embedding_chars:
                chunks.extend(force_split_large_chunk(current_chunk, max_embedding_chars))
            else:
                chunks.append(current_chunk)
            current_chunk = ""

        # Add paragraph to chunk
        if len(para) <= chunk_size:
            current_chunk += "\n" + para if current_chunk else para
        else:
            # Paragraph is too large, split by sentences
            sentences = re.split(r'(?<=[.!?])\s+', para)
            for sentence in sentences:
                if len(current_chunk) + len(sentence) + 1 <= chunk_size:
                    current_chunk += " " + sentence if current_chunk else sentence
                else:
                    if current_chunk:
                        if len(current_chunk) > max_embedding_chars:
                            chunks.extend(force_split_large_chunk(current_chunk, max_embedding_chars))
                        else:
                            chunks.append(current_chunk)
                    current_chunk = sentence

    # Add remaining chunk
    if current_chunk:
        if len(current_chunk) > max_embedding_chars:
            chunks.extend(force_split_large_chunk(current_chunk, max_embedding_chars))
        else:
            chunks.append(current_chunk)

    # Add overlap between chunks if requested
    if overlap > 0 and len(chunks) > 1:
        chunks = add_standard_overlap(chunks, overlap)

    return chunks


def force_split_large_chunk(text: str, max_size: int) -> List[str]:
    """Force split a chunk that's too large by character count"""
    chunks = []
    while len(text) > max_size:
        # Find the last space before max_size
        split_point = text.rfind(' ', 0, max_size)
        if split_point == -1:
            split_point = max_size
        chunks.append(text[:split_point].strip())
        text = text[split_point:].strip()
    if text:
        chunks.append(text)
    return chunks


def add_standard_overlap(chunks: List[str], overlap_size: int) -> List[str]:
    """Add simple overlap between standard chunks"""
    overlapped = []

    for i, chunk in enumerate(chunks):
        text = chunk

        # Add suffix from previous chunk
        if i > 0:
            prev = chunks[i-1]
            # Get last sentence(s) from previous
            prev_sentences = re.split(r'(?<=[.!?])\s+', prev)
            overlap_text = ""
            for sent in reversed(prev_sentences):
                if len(overlap_text) + len(sent) <= overlap_size:
                    overlap_text = sent + " " + overlap_text if overlap_text else sent
                else:
                    break
            if overlap_text:
                text = f"{overlap_text.strip()}\n\n{text}"

        overlapped.append(text)

    return overlapped

def add_topic_tags_to_chunks(chunks: List[str], topics: List[str]) -> List[str]:
    """
    Prepend topic tags to chunks
    
    Args:
        chunks: List of text chunks
        topics: List of topics corresponding to each chunk (same length as chunks)
        
    Returns:
        List of chunks with topic tags prepended in format "[Topic] chunk_text"
    """
    if len(chunks) != len(topics):
        raise ValueError(f"Chunks and topics lists must have same length (got {len(chunks)} chunks and {len(topics)} topics)")
    
    tagged_chunks = []
    for chunk, topic in zip(chunks, topics):
        if topic and topic.strip():
            # Prepend topic in brackets
            tagged_chunk = f"[{topic}] {chunk}"
            tagged_chunks.append(tagged_chunk)
        else:
            # No topic assigned, keep chunk as-is
            tagged_chunks.append(chunk)
    
    return tagged_chunks


def clean_text(text: str) -> str:
    """Clean and normalize text content"""
    # Remove excessive whitespace
    text = re.sub(r'\s+', ' ', text)
    # Remove special characters that might interfere with processing
    text = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', text)
    return text.strip()

def get_file_extension(file_path: str) -> str:
    """Get file extension in lowercase"""
    return Path(file_path).suffix.lower()

def is_supported_file(file_path: str) -> bool:
    """Check if file type is supported for ingestion"""
    supported_extensions = {'.pdf', '.docx', '.doc', '.txt', '.json', '.csv', '.sql', '.html', '.htm', '.png', '.jpg', '.jpeg', '.bmp', '.webp', '.tiff', '.tif'}
    return get_file_extension(file_path) in supported_extensions


def is_image_file(file_path: str) -> bool:
    """Check if file is an image that requires AI text extraction"""
    image_extensions = {'.png', '.jpg', '.jpeg', '.bmp', '.webp', '.tiff', '.tif'}
    return get_file_extension(file_path) in image_extensions