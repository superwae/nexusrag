"""
Embedding service for generating text embeddings.
Supports both Gemini (primary) and OpenAI (fallback) embedding models.
"""
import time
import sys
import re
from pathlib import Path
from typing import List, Optional

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from config.config import (
    OPENAI_API_KEY,
    GEMINI_API_KEY,
    EMBEDDING_MODEL,
    EMBEDDING_BATCH_SIZE,
    EMBEDDING_DIMENSION,
    EMBEDDING_PROVIDER
)


def sanitize_error_message(error_msg: str) -> str:
    """
    Remove sensitive information (API keys, tokens) from error messages

    Args:
        error_msg: Original error message

    Returns:
        Sanitized error message with API keys masked
    """
    # Pattern to match OpenAI API keys (sk-proj-... or sk-...)
    api_key_pattern = r'sk-proj-[A-Za-z0-9_-]{100,}|sk-[A-Za-z0-9]{48}'
    sanitized = re.sub(api_key_pattern, 'sk-***REDACTED***', str(error_msg))

    # Also remove any Bearer tokens
    bearer_pattern = r'Bearer [A-Za-z0-9_-]+'
    sanitized = re.sub(bearer_pattern, 'Bearer ***REDACTED***', sanitized)

    # Remove Gemini API keys (AIza...)
    gemini_key_pattern = r'AIza[A-Za-z0-9_-]{35}'
    sanitized = re.sub(gemini_key_pattern, 'AIza***REDACTED***', sanitized)

    return sanitized


class EmbeddingService:
    """
    Handles text embedding generation.

    Uses Gemini gemini-embedding-001 by default (3072 dimensions).
    Falls back to OpenAI text-embedding-3-large if Gemini fails.
    """

    def __init__(self, provider: Optional[str] = None):
        """
        Initialize the embedding service.

        Args:
            provider: "gemini" or "openai". If None, uses config default.
        """
        self.provider = provider or EMBEDDING_PROVIDER
        self.model = EMBEDDING_MODEL
        self.dimension = EMBEDDING_DIMENSION

        # Initialize clients based on provider
        self._openai_client = None
        self._gemini_model = None

        if self.provider == "gemini":
            self._init_gemini()
        else:
            self._init_openai()

    def _init_gemini(self):
        """Initialize Gemini client."""
        try:
            import google.generativeai as genai
            genai.configure(api_key=GEMINI_API_KEY)
            self._gemini_model = "models/gemini-embedding-001"
            print(f"[EmbeddingService] Initialized with Gemini ({self._gemini_model}, {self.dimension}D)")
        except Exception as e:
            print(f"[EmbeddingService] Failed to init Gemini: {e}, falling back to OpenAI")
            self.provider = "openai"
            self._init_openai()

    def _init_openai(self):
        """Initialize OpenAI client."""
        from openai import OpenAI
        self._openai_client = OpenAI(api_key=OPENAI_API_KEY)
        print(f"[EmbeddingService] Initialized with OpenAI ({self.model}, {self.dimension}D)")

    def generate_embedding(self, text: str) -> List[float]:
        """
        Generate embedding for a single text.

        Args:
            text: The text to embed

        Returns:
            List of floats representing the embedding vector
        """
        if self.provider == "gemini":
            return self._generate_gemini_embedding(text)
        else:
            return self._generate_openai_embedding(text)

    def _generate_gemini_embedding(self, text: str) -> List[float]:
        """Generate embedding using Gemini."""
        try:
            import google.generativeai as genai

            result = genai.embed_content(
                model=self._gemini_model,
                content=text,
                task_type="RETRIEVAL_QUERY",
                output_dimensionality=self.dimension
            )
            return result['embedding']
        except Exception as e:
            sanitized_error = sanitize_error_message(str(e))
            print(f"[EmbeddingService] Gemini error: {sanitized_error}, trying OpenAI fallback")
            # Try OpenAI as fallback
            if OPENAI_API_KEY:
                try:
                    return self._generate_openai_embedding(text)
                except Exception as fallback_error:
                    sanitized_fallback = sanitize_error_message(str(fallback_error))
                    print(f"[EmbeddingService] OpenAI fallback also failed: {sanitized_fallback}")
            raise Exception(f"Embedding generation failed: {sanitized_error}")

    def _generate_openai_embedding(self, text: str) -> List[float]:
        """Generate embedding using OpenAI."""
        try:
            if not self._openai_client:
                from openai import OpenAI
                self._openai_client = OpenAI(api_key=OPENAI_API_KEY)

            response = self._openai_client.embeddings.create(
                input=[text],
                model=self.model
            )
            return response.data[0].embedding
        except Exception as e:
            sanitized_error = sanitize_error_message(str(e))
            print(f"[EmbeddingService] OpenAI error: {sanitized_error}")
            raise Exception(sanitized_error) from e

    def generate_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for a batch of texts.

        Args:
            texts: List of texts to embed

        Returns:
            List of embedding vectors
        """
        if self.provider == "gemini":
            return self._generate_gemini_embeddings_batch(texts)
        else:
            return self._generate_openai_embeddings_batch(texts)

    def _generate_gemini_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using Gemini in batches."""
        import google.generativeai as genai

        embeddings = []
        # Gemini supports up to 100 texts per batch
        batch_size = min(EMBEDDING_BATCH_SIZE, 100)

        for i in range(0, len(texts), batch_size):
            batch_texts = texts[i:i+batch_size]

            try:
                result = genai.embed_content(
                    model=self._gemini_model,
                    content=batch_texts,
                    task_type="RETRIEVAL_DOCUMENT",
                    output_dimensionality=self.dimension
                )

                # Handle both single and batch responses
                if isinstance(result['embedding'][0], list):
                    batch_embeddings = result['embedding']
                else:
                    batch_embeddings = [result['embedding']]

                embeddings.extend(batch_embeddings)
                print(f"  [Gemini] Generated embeddings for batch {i//batch_size + 1}/{(len(texts)-1)//batch_size + 1}")

                # Rate limiting (Gemini has generous limits but still good practice)
                time.sleep(0.5)

            except Exception as e:
                sanitized_error = sanitize_error_message(str(e))
                print(f"[EmbeddingService] Gemini batch error: {sanitized_error}")

                # Try OpenAI fallback for this batch
                if OPENAI_API_KEY:
                    try:
                        print(f"  [Fallback] Trying OpenAI for batch {i//batch_size + 1}")
                        batch_embeddings = self._generate_openai_embeddings_batch_internal(batch_texts)
                        embeddings.extend(batch_embeddings)
                        continue
                    except Exception as fallback_error:
                        sanitized_fallback = sanitize_error_message(str(fallback_error))
                        print(f"  [Fallback] OpenAI also failed: {sanitized_fallback}")

                # Create zero embeddings as last resort
                print(f"  [Warning] Using zero embeddings for batch {i//batch_size + 1}")
                batch_embeddings = [[0.0] * self.dimension] * len(batch_texts)
                embeddings.extend(batch_embeddings)

        return embeddings

    def _generate_openai_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using OpenAI in batches (original implementation)."""
        return self._generate_openai_embeddings_batch_internal(texts)

    def _generate_openai_embeddings_batch_internal(self, texts: List[str]) -> List[List[float]]:
        """Internal OpenAI batch embedding generation."""
        if not self._openai_client:
            from openai import OpenAI
            self._openai_client = OpenAI(api_key=OPENAI_API_KEY)

        embeddings = []

        for i in range(0, len(texts), EMBEDDING_BATCH_SIZE):
            batch_texts = texts[i:i+EMBEDDING_BATCH_SIZE]

            try:
                response = self._openai_client.embeddings.create(
                    input=batch_texts,
                    model=self.model
                )
                batch_embeddings = [item.embedding for item in response.data]
                embeddings.extend(batch_embeddings)

                print(f"  [OpenAI] Generated embeddings for batch {i//EMBEDDING_BATCH_SIZE + 1}/{(len(texts)-1)//EMBEDDING_BATCH_SIZE + 1}")

                # Rate limiting
                time.sleep(1)

            except Exception as e:
                sanitized_error = sanitize_error_message(str(e))
                print(f"[EmbeddingService] OpenAI batch {i//EMBEDDING_BATCH_SIZE + 1} error: {sanitized_error}")
                # Create zero embeddings as fallback
                batch_embeddings = [[0.0] * self.dimension] * len(batch_texts)
                embeddings.extend(batch_embeddings)

        return embeddings
