"""
Specialized chunking for EA training documents and reports
Preserves semantic structure and context
"""
import re
from typing import List, Dict

def chunk_ea_document(text: str, source_name: str = "") -> List[Dict[str, str]]:
    """
    Chunk EA training documents by semantic sections
    Preserves task structures, workflows, and examples together
    """
    chunks = []

    # Strategy 1: Split by major sections (=== headers ===)
    major_sections = re.split(r'\n===\s*(.+?)\s*===\n', text)

    current_section = ""
    for i, section in enumerate(major_sections):
        if i % 2 == 0:  # Content
            if section.strip():
                content = section.strip()
                # Strategy 2: Within sections, split by "Task:" markers
                if "Task:" in content:
                    tasks = re.split(r'\n(Task:)', content)
                    task_text = ""
                    for j, task_part in enumerate(tasks):
                        if task_part.strip() == "Task:":
                            if task_text:
                                chunks.append({
                                    "text": f"{current_section}\n\n{task_text}".strip(),
                                    "type": "task_workflow",
                                    "section": current_section
                                })
                            task_text = "Task:"
                        else:
                            task_text += task_part

                    if task_text and task_text != "Task:":
                        chunks.append({
                            "text": f"{current_section}\n\n{task_text}".strip(),
                            "type": "task_workflow",
                            "section": current_section
                        })
                else:
                    # No tasks, chunk by reasonable size while preserving structure
                    chunks.extend(chunk_by_structure(content, current_section))
        else:  # Header
            current_section = section.strip()

    return chunks


def chunk_by_structure(text: str, section: str = "") -> List[Dict[str, str]]:
    """
    Chunk text while preserving structural elements
    Used for sections without clear task markers
    """
    chunks = []
    max_chunk_size = 1200  # Larger for EA workflows
    max_embedding_chars = 6000  # Stay under embedding model token limit (~8000 tokens)

    # Split by double newlines (paragraphs/blocks)
    blocks = [b.strip() for b in text.split('\n\n') if b.strip()]

    current_chunk = ""
    for block in blocks:
        # Check if adding block exceeds size
        potential_chunk = (current_chunk + "\n\n" + block) if current_chunk else block

        # Add section header for length check
        if section:
            potential_full = f"{section}\n\n{potential_chunk}"
        else:
            potential_full = potential_chunk

        if len(potential_full) <= max_chunk_size and len(potential_full) <= max_embedding_chars:
            current_chunk = potential_chunk
        else:
            # Save current chunk if not empty
            if current_chunk:
                final_text = f"{section}\n\n{current_chunk}".strip() if section else current_chunk
                # Double-check size limit
                if len(final_text) > max_embedding_chars:
                    # Split oversized chunk further
                    chunks.extend(split_large_chunk(final_text, section, max_embedding_chars))
                else:
                    chunks.append({
                        "text": final_text,
                        "type": "content_block",
                        "section": section
                    })
            current_chunk = block

    # Add remaining chunk
    if current_chunk:
        final_text = f"{section}\n\n{current_chunk}".strip() if section else current_chunk
        if len(final_text) > max_embedding_chars:
            chunks.extend(split_large_chunk(final_text, section, max_embedding_chars))
        else:
            chunks.append({
                "text": final_text,
                "type": "content_block",
                "section": section
            })

    return chunks


def split_large_chunk(text: str, section: str, max_size: int = 6000) -> List[Dict[str, str]]:
    """Split oversized chunks into smaller pieces"""
    chunks = []
    # Simple sentence-based splitting for oversized chunks
    sentences = re.split(r'(?<=[.!?])\s+', text)
    current = ""

    for sentence in sentences:
        if len(current) + len(sentence) + 1 <= max_size:
            current += " " + sentence if current else sentence
        else:
            if current:
                chunks.append({
                    "text": current,
                    "type": "content_block",
                    "section": section
                })
            current = sentence

    if current:
        chunks.append({
            "text": current,
            "type": "content_block",
            "section": section
        })

    return chunks


def chunk_ea_report(text: str, report_type: str = "general") -> List[Dict[str, str]]:
    """
    Specialized chunking for different EA report types

    Report types:
    - sod: Start of Day
    - mod: Middle of Day
    - eod: End of Day
    - mom: Minutes of Meeting
    - investor_brief: Investor meeting briefs
    - general: General reports
    """
    chunks = []

    if report_type == "mom":
        # Minutes of Meeting - chunk by agenda items
        chunks = chunk_mom(text)
    elif report_type in ["sod", "mod", "eod"]:
        # Daily reports - chunk by task/priority sections
        chunks = chunk_daily_report(text)
    elif report_type == "investor_brief":
        # Investor briefs - chunk by brief sections
        chunks = chunk_investor_brief(text)
    else:
        # General EA documents
        chunks = chunk_ea_document(text)

    return chunks


def chunk_mom(text: str) -> List[Dict[str, str]]:
    """
    Chunk Minutes of Meeting by agenda items
    Keeps action items with their context
    """
    chunks = []

    # Extract header info (title, date, attendees)
    lines = text.split('\n')
    header = []
    content_start = 0

    for i, line in enumerate(lines):
        if any(keyword in line.lower() for keyword in ['agenda', 'discussion', 'action items']):
            content_start = i
            break
        header.append(line)

    header_text = '\n'.join(header).strip()

    # Split by agenda items or numbered sections
    content = '\n'.join(lines[content_start:])
    sections = re.split(r'\n\d+\.\s+', content)

    for i, section in enumerate(sections):
        if section.strip():
            chunk_text = f"{header_text}\n\n{i}. {section}".strip() if i > 0 else f"{header_text}\n\n{section}".strip()
            chunks.append({
                "text": chunk_text,
                "type": "mom_item",
                "section": "Minutes of Meeting"
            })

    return chunks


def chunk_daily_report(text: str) -> List[Dict[str, str]]:
    """
    Chunk daily reports (SOD/MOD/EOD) by priority/task sections
    """
    chunks = []

    # Common patterns in daily reports
    patterns = [
        r'\n(🔴|Urgent|HIGH PRIORITY):',
        r'\n(⚠️|MEDIUM PRIORITY):',
        r'\n(✅|Completed):',
        r'\n(📋|Pending):',
        r'\n\d+\.\s+'  # Numbered items
    ]

    # Split by patterns while preserving them
    current_chunk = ""
    for line in text.split('\n'):
        if any(re.match(pattern, '\n' + line) for pattern in patterns):
            if current_chunk:
                chunks.append({
                    "text": current_chunk.strip(),
                    "type": "daily_report_item",
                    "section": "Daily Report"
                })
            current_chunk = line
        else:
            current_chunk += '\n' + line if current_chunk else line

    if current_chunk:
        chunks.append({
            "text": current_chunk.strip(),
            "type": "daily_report_item",
            "section": "Daily Report"
        })

    return chunks


def chunk_investor_brief(text: str) -> List[Dict[str, str]]:
    """
    Chunk investor briefs by brief sections
    Preserves investor profile, talking points, etc.
    """
    chunks = []

    # Common sections in investor briefs
    section_markers = [
        'Meeting Overview',
        'Investor Profile',
        'Firm Overview',
        'Notable Investments',
        'Investment Philosophy',
        'Meeting Purpose',
        'CEO Talking Points',
        'Potential Concerns',
        'Recommended Next Steps',
        'Supporting Attachments'
    ]

    # Build regex pattern
    pattern = '|'.join([re.escape(marker) for marker in section_markers])
    sections = re.split(f'({pattern})', text)

    current_section = ""
    current_content = ""

    for part in sections:
        if part.strip() in section_markers:
            if current_content:
                chunks.append({
                    "text": f"{current_section}\n{current_content}".strip(),
                    "type": "investor_brief_section",
                    "section": current_section
                })
            current_section = part.strip()
            current_content = ""
        else:
            current_content += part

    if current_content:
        chunks.append({
            "text": f"{current_section}\n{current_content}".strip(),
            "type": "investor_brief_section",
            "section": current_section
        })

    return chunks


# Helper function to detect report type
def detect_report_type(text: str, filename: str = "") -> str:
    """Auto-detect report type from content or filename"""
    text_lower = text.lower()
    filename_lower = filename.lower()

    # Check for EA training/guideline documents
    if 'task:' in text_lower or 'executive assistant' in text_lower or 'ea coach' in text_lower:
        return 'ea_training'
    elif 'guideline' in filename_lower or 'training' in filename_lower:
        return 'ea_training'
    # Check for specific report types
    elif 'minutes of meeting' in text_lower or 'mom' in filename_lower:
        return 'mom'
    elif any(x in filename_lower for x in ['sod', 'start of day']):
        return 'sod'
    elif any(x in filename_lower for x in ['eod', 'end of day']):
        return 'eod'
    elif any(x in filename_lower for x in ['mod', 'mid day', 'middle of day']):
        return 'mod'
    elif 'investor brief' in text_lower or 'investor_brief' in filename_lower:
        return 'investor_brief'
    # Check for structured content with sections
    elif '===' in text or re.search(r'\n#{1,3}\s+[A-Z]', text):
        return 'ea_training'
    else:
        return 'general'
