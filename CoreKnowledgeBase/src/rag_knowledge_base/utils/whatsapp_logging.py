"""
Utilities for logging WhatsApp-specific LLM payloads.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

# Determine project root (CoreKnowledgeBase directory)
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
LOG_DIR = PROJECT_ROOT / "logs" / "whatsapp_llm_requests"


def _json_default(obj: Any) -> str:
    """Fallback serializer for non-JSON types."""
    try:
        return str(obj)
    except Exception:
        return "<non-serializable>"


def log_whatsapp_llm_request(payload: Dict[str, Any]) -> Path:
    """
    Persist the payload sent to the LLM during a WhatsApp request.

    Args:
        payload: Dictionary describing the request (prompts, chunks, metadata, etc.)

    Returns:
        Path to the JSON log file.
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    file_path = LOG_DIR / f"{timestamp}.json"

    with file_path.open("w", encoding="utf-8") as log_file:
        json.dump(payload, log_file, ensure_ascii=False, indent=2, default=_json_default)

    return file_path


