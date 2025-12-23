"""
Chunking utilities with overlap support
Adds context bridges between chunks for better retrieval
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import re
from typing import List, Dict
from config.config import CHUNK_OVERLAP


def add_overlap_to_chunks(chunks: List[Dict[str, str]], overlap_size: int = None) -> List[Dict[str, str]]:
    """
    Add overlap between consecutive chunks for better context preservation

    Args:
        chunks: List of chunk dictionaries with 'text' key
        overlap_size: Number of characters to overlap (default from config)

    Returns:
        List of chunks with overlap added
    """
    if overlap_size is None:
        overlap_size = CHUNK_OVERLAP

    if len(chunks) <= 1 or overlap_size <= 0:
        return chunks

    overlapped_chunks = []

    for i, chunk in enumerate(chunks):
        text = chunk['text']

        # Add suffix from previous chunk (start overlap)
        if i > 0:
            prev_text = chunks[i-1]['text']
            # Get last N chars from previous chunk as prefix
            overlap_prefix = get_sentence_overlap(prev_text, overlap_size, from_end=True)
            if overlap_prefix:
                text = f"{overlap_prefix}\n\n[...continued]\n\n{text}"

        # Add prefix from next chunk (end overlap)
        if i < len(chunks) - 1:
            next_text = chunks[i+1]['text']
            # Get first N chars from next chunk as suffix
            overlap_suffix = get_sentence_overlap(next_text, overlap_size, from_end=False)
            if overlap_suffix:
                text = f"{text}\n\n[...continues]\n\n{overlap_suffix}"

        overlapped_chunk = chunk.copy()
        overlapped_chunk['text'] = text
        overlapped_chunk['has_overlap'] = True
        overlapped_chunks.append(overlapped_chunk)

    return overlapped_chunks


def get_sentence_overlap(text: str, target_size: int, from_end: bool = True) -> str:
    """
    Extract overlap text by complete sentences

    Args:
        text: Source text
        target_size: Target overlap size in characters
        from_end: If True, take from end; if False, take from beginning

    Returns:
        Overlap text with complete sentences
    """
    # Split into sentences
    sentences = re.split(r'(?<=[.!?])\s+', text)

    if from_end:
        # Take sentences from the end
        overlap = ""
        for sentence in reversed(sentences):
            if len(overlap) + len(sentence) <= target_size * 1.5:  # Allow 50% overflow for sentence completion
                overlap = sentence + " " + overlap if overlap else sentence
            else:
                break
        return overlap.strip()
    else:
        # Take sentences from the beginning
        overlap = ""
        for sentence in sentences:
            if len(overlap) + len(sentence) <= target_size * 1.5:
                overlap += " " + sentence if overlap else sentence
            else:
                break
        return overlap.strip()


def create_overlapping_windows(text: str, window_size: int = 1000, overlap: int = 200) -> List[str]:
    """
    Create sliding window chunks with overlap
    Useful for long documents without clear structure

    Args:
        text: Input text
        window_size: Size of each chunk
        overlap: Overlap between chunks

    Returns:
        List of overlapping text chunks
    """
    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = start + window_size

        # Get chunk
        chunk = text[start:end]

        # Try to end at sentence boundary
        if end < text_length:
            # Look for sentence ending within last 20% of chunk
            boundary_search_start = int(end - window_size * 0.2)
            last_sentence_end = max(
                chunk.rfind('. ', boundary_search_start - start),
                chunk.rfind('! ', boundary_search_start - start),
                chunk.rfind('? ', boundary_search_start - start)
            )

            if last_sentence_end > 0:
                chunk = chunk[:last_sentence_end + 1]
                end = start + last_sentence_end + 1

        chunks.append(chunk.strip())

        # Move start position with overlap
        start = end - overlap

        # Prevent infinite loop
        if start >= text_length or (end >= text_length and start + window_size >= text_length):
            break

    return chunks


def smart_overlap_for_ea_chunks(chunks: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """
    Smart overlap specifically for EA content
    - Minimal overlap for task workflows (they're already complete)
    - More overlap for content blocks (may span topics)
    """
    overlapped = []

    for i, chunk in enumerate(chunks):
        chunk_type = chunk.get('type', 'content_block')
        text = chunk['text']

        # Task workflows are already self-contained, minimal overlap
        if chunk_type == 'task_workflow':
            # Only add small context marker if next chunk is related
            if i < len(chunks) - 1 and chunks[i+1].get('section') == chunk.get('section'):
                text += "\n\n[More tasks in this section...]"

        # Content blocks benefit from overlap
        elif chunk_type == 'content_block':
            # Add overlap from previous
            if i > 0 and chunks[i-1].get('section') == chunk.get('section'):
                prev_text = chunks[i-1]['text']
                overlap = get_sentence_overlap(prev_text, CHUNK_OVERLAP, from_end=True)
                if overlap:
                    text = f"[...from previous]\n{overlap}\n\n{text}"

            # Add overlap to next
            if i < len(chunks) - 1 and chunks[i+1].get('section') == chunk.get('section'):
                next_text = chunks[i+1]['text']
                overlap = get_sentence_overlap(next_text, CHUNK_OVERLAP, from_end=False)
                if overlap:
                    text = f"{text}\n\n{overlap}\n[...continues]"

        overlapped_chunk = chunk.copy()
        overlapped_chunk['text'] = text
        overlapped.append(overlapped_chunk)

    return overlapped


# Overlap statistics helper
def analyze_overlap(chunks: List[Dict[str, str]]) -> Dict:
    """Analyze overlap statistics"""
    total_chars = sum(len(c['text']) for c in chunks)
    avg_chunk_size = total_chars / len(chunks) if chunks else 0

    # Estimate overlap (simplified)
    overlap_markers = sum(1 for c in chunks if '[...continues]' in c['text'] or '[...from previous]' in c['text'])

    return {
        'total_chunks': len(chunks),
        'total_characters': total_chars,
        'avg_chunk_size': int(avg_chunk_size),
        'chunks_with_overlap': overlap_markers,
        'overlap_percentage': int((overlap_markers / len(chunks) * 100)) if chunks else 0
    }
