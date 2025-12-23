"""
Embedding service for generating text embeddings using OpenAI
"""
import time
import sys
import re
from pathlib import Path
from typing import List
from openai import OpenAI

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from config.config import OPENAI_API_KEY, EMBEDDING_MODEL, EMBEDDING_BATCH_SIZE, EMBEDDING_DIMENSION


def sanitize_error_message(error_msg: str) -> str:
    """
    Remove sensitive information (API keys, tokens) from error messages

    Args:
        error_msg: Original error message

    Returns:
        Sanitized error message with API keys masked
    """
    # Pattern to match API keys (sk-proj-... or sk-...)
    api_key_pattern = r'sk-proj-[A-Za-z0-9_-]{100,}|sk-[A-Za-z0-9]{48}'
    sanitized = re.sub(api_key_pattern, 'sk-***REDACTED***', str(error_msg))

    # Also remove any Bearer tokens
    bearer_pattern = r'Bearer [A-Za-z0-9_-]+'
    sanitized = re.sub(bearer_pattern, 'Bearer ***REDACTED***', sanitized)

    return sanitized


class EmbeddingService:
    """Handles text embedding generation using OpenAI"""

    def __init__(self):
        self.client = OpenAI(api_key=OPENAI_API_KEY)
        self.model = EMBEDDING_MODEL

    # this method is for embedding a single text, like the question itself
    def generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for a single text"""
        try:
            response = self.client.embeddings.create(
                input=[text],
                model=self.model
            )
            return response.data[0].embedding
        except Exception as e:
            sanitized_error = sanitize_error_message(str(e))
            print(f"Error generating embedding: {sanitized_error}")
            raise Exception(sanitized_error) from e
    
     # this method is for embedding a list of texts, like the chunks
    def generate_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for a batch of texts"""
        embeddings = []

        for i in range(0, len(texts), EMBEDDING_BATCH_SIZE):
            batch_texts = texts[i:i+EMBEDDING_BATCH_SIZE]

            try:
                response = self.client.embeddings.create(
                    input=batch_texts,
                    model=self.model
                )
                batch_embeddings = [item.embedding for item in response.data]
                embeddings.extend(batch_embeddings)

                print(f"  Generated embeddings for batch {i//EMBEDDING_BATCH_SIZE + 1}/{(len(texts)-1)//EMBEDDING_BATCH_SIZE + 1}")

                # Rate limiting
                time.sleep(1)

            except Exception as e:
                sanitized_error = sanitize_error_message(str(e))
                print(f"Error generating embeddings for batch {i//EMBEDDING_BATCH_SIZE + 1}: {sanitized_error}")
                # Create zero embeddings as fallback
                batch_embeddings = [[0.0] * EMBEDDING_DIMENSION] * len(batch_texts)
                embeddings.extend(batch_embeddings)

        return embeddings