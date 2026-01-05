"""
Configuration file for database connections and settings.
Loads environment variables and provides centralized configuration.
"""

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# --- Database Selection ---
# You can change this to switch between databases
# Options: 'pinecone', 'qdrant', 'azure'
CURRENT_DATABASE = os.getenv("CURRENT_DATABASE", "qdrant")

# --- Embedding Configuration ---
# Provider: "gemini" (recommended) or "openai"
# - gemini: Uses gemini-embedding-001 (3072D) - uses GEMINI_API_KEY
# - openai: Uses text-embedding-3-large (3072D) - uses OPENAI_API_KEY
# The other provider is used as fallback if primary fails
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "gemini")
EMBEDDING_MODEL = "text-embedding-3-large"  # OpenAI model (used when provider=openai or as fallback)
EMBEDDING_DIMENSION = 3072  # Both Gemini and OpenAI support 3072 dimensions
CHUNK_SIZE = 800  # characters per chunk
CHUNK_OVERLAP = 200  # characters of overlap between chunks (25% overlap recommended)
# --- Retrieval / RAG Defaults ---
# Global fixed top_k used for all searches (can be overridden via env var)
# Target: 10-20 chunks (if database has fewer, use what's available)
DEFAULT_TOP_K = int(os.getenv("DEFAULT_TOP_K", "15"))

# Demo mode: Skip similarity search and use all chunks when total chunks is below this threshold
# Set to 0 to disable demo mode, or set a number (e.g., 50) to enable for small knowledge bases
DEMO_MODE_THRESHOLD = int(os.getenv("DEMO_MODE_THRESHOLD", "50"))

# --- Data Configuration ---
DATA_FOLDER = "data"
INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", "lynxai-vectors")  # Default index/collection name

# --- API Keys ---
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY", None)

# Azure Data Explorer (ADX/Kusto) Configuration
AZURE_ADX_CLUSTER_URI = os.getenv("AZURE_ADX_CLUSTER_URI")
AZURE_ADX_INGEST_URI = os.getenv("AZURE_ADX_INGEST_URI")
AZURE_ADX_DATABASE = os.getenv("AZURE_ADX_DATABASE", "VectorDB")
AZURE_ADX_TABLE = os.getenv("AZURE_ADX_TABLE", "tech_corps_docs")

# Legacy Azure Search (deprecated - use ADX instead)
AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_SEARCH_ENDPOINT")
AZURE_SEARCH_API_KEY = os.getenv("AZURE_SEARCH_API_KEY")

# --- LLM Provider Configuration ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
DEFAULT_LLM_PROVIDER = os.getenv("DEFAULT_LLM_PROVIDER", "gemini")  # "openai" or "gemini"

# --- Notion Configuration ---
NOTION_API_KEY = os.getenv("NOTION_API_KEY")

# --- Azure Blob Storage Configuration ---
AZURE_STORAGE_ACCOUNT_NAME = os.getenv("AZURE_STORAGE_ACCOUNT_NAME")
AZURE_STORAGE_ACCOUNT_KEY = os.getenv("AZURE_STORAGE_ACCOUNT_KEY")
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
AZURE_STORAGE_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER_NAME", "rag-templates")

# --- Database Configurations ---
DATABASE_CONFIGS = {
    "pinecone": {
        "api_key": PINECONE_API_KEY,
        "index_name": INDEX_NAME,
        "environment": "us-east-1-aws"
    },
    "qdrant": {
        "url": QDRANT_URL,
        "api_key": QDRANT_API_KEY,
        "collection_name": INDEX_NAME
    },
    "azure": {
        "cluster_uri": AZURE_ADX_CLUSTER_URI,
        "ingest_uri": AZURE_ADX_INGEST_URI,
        "database_name": AZURE_ADX_DATABASE,
        "table_name": AZURE_ADX_TABLE
    }
}

# --- OpenAI Configuration ---
LLM_MODEL = "gpt-4o-mini"
OPENAI_CONFIG = {
    "api_key": OPENAI_API_KEY,
    "embedding_model": EMBEDDING_MODEL,
    "chat_model": LLM_MODEL,
    "temperature": 0.3,
    "max_tokens": 800
}

# --- Gemini Configuration ---
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

# --- Application Settings ---
APP_CONFIG = {
    "host": os.getenv("FLASK_HOST", "0.0.0.0"),  # Bind to all interfaces for container/cloud deployment
    "port": int(os.getenv("FLASK_PORT", "5000")),
    "debug": os.getenv("FLASK_DEBUG", "true").lower() == "true"
}

# --- CORS Configuration ---
# Configure CORS (Cross-Origin Resource Sharing) for external frontends
# In production, replace "*" with specific allowed origins
_cors_origins = os.getenv("CORS_ORIGINS", "*")
# Parse comma-separated origins into a list
if _cors_origins == "*":
    cors_origins = "*"
else:
    # Split by comma and strip whitespace
    cors_origins = [origin.strip() for origin in _cors_origins.split(",") if origin.strip()]

CORS_CONFIG = {
    "origins": cors_origins,  # Allow all origins in dev, specify in prod
    "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    "allow_headers": ["Content-Type", "Authorization"],
    "supports_credentials": False,  # Set to True if using cookies/sessions
    "max_age": 3600  # Cache preflight requests for 1 hour
}

# --- Batch Processing Settings ---
EMBEDDING_BATCH_SIZE = 100
DATABASE_BATCH_SIZE = 25  # Conservative batch size for compatibility
BATCH_CONFIG = {
    "embedding_batch_size": EMBEDDING_BATCH_SIZE,
    "database_batch_size": DATABASE_BATCH_SIZE
}

# --- Enhanced RAG Configuration ---
# Enable/disable enhanced RAG features for exact source matching
ENHANCED_RAG_ENABLED = os.getenv("ENHANCED_RAG_ENABLED", "true").lower() == "true"
HYBRID_SEARCH_ENABLED = os.getenv("HYBRID_SEARCH_ENABLED", "true").lower() == "true"
RERANKING_ENABLED = os.getenv("RERANKING_ENABLED", "true").lower() == "true"
DEDUPLICATION_ENABLED = os.getenv("DEDUPLICATION_ENABLED", "true").lower() == "true"

# --- Instruction-Following RAG Configuration ---
# Enable instruction mode where RAG provides guidelines/style rather than direct answers
INSTRUCTION_MODE_ENABLED = os.getenv("INSTRUCTION_MODE_ENABLED", "true").lower() == "true"
# Lower similarity threshold for instruction retrieval (retrieving style guides, not exact answers)
INSTRUCTION_SIMILARITY_THRESHOLD = float(os.getenv("INSTRUCTION_SIMILARITY_THRESHOLD", "0.45"))
# Force LynxAI style formatting when combining RAG instructions with web results
FORCE_LYNXAI_STYLE_IN_WEB_RESULTS = os.getenv("FORCE_LYNXAI_STYLE_IN_WEB_RESULTS", "true").lower() == "true"

# Thresholds for exact source preservation
EXACT_SOURCE_THRESHOLD = float(os.getenv("EXACT_SOURCE_THRESHOLD", "0.9"))
DEDUPLICATION_THRESHOLD = float(os.getenv("DEDUPLICATION_THRESHOLD", "0.85"))
# Dynamic chunk budgeting per source
BASE_CHUNKS_PER_SOURCE = int(os.getenv("BASE_CHUNKS_PER_SOURCE", "3"))
MAX_DYNAMIC_CHUNKS_PER_SOURCE = int(os.getenv("MAX_DYNAMIC_CHUNKS_PER_SOURCE", "15"))
CHUNK_SCORE_WINDOW = float(os.getenv("CHUNK_SCORE_WINDOW", "0.05"))
CHUNK_DISTANCE_WINDOW = float(os.getenv("CHUNK_DISTANCE_WINDOW", "0.4"))

# Reranking configuration
RERANKER_MODEL = os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-12-v2")
RERANKER_TOP_K = int(os.getenv("RERANKER_TOP_K", "5"))

ENHANCED_RAG_CONFIG = {
    "enabled": ENHANCED_RAG_ENABLED,
    "hybrid_search": HYBRID_SEARCH_ENABLED,
    "reranking": RERANKING_ENABLED,
    "deduplication": DEDUPLICATION_ENABLED,
    "exact_source_threshold": EXACT_SOURCE_THRESHOLD,
    "deduplication_threshold": DEDUPLICATION_THRESHOLD,
    "reranker_model": RERANKER_MODEL,
    "reranker_top_k": RERANKER_TOP_K,
    "base_chunks_per_source": BASE_CHUNKS_PER_SOURCE,
    "max_dynamic_chunks_per_source": MAX_DYNAMIC_CHUNKS_PER_SOURCE,
    "chunk_score_window": CHUNK_SCORE_WINDOW,
    "chunk_distance_window": CHUNK_DISTANCE_WINDOW
}

# --- Reasoning Agent Configuration ---
# Enable/disable intelligent query routing and web search
REASONING_AGENT_ENABLED = os.getenv("REASONING_AGENT_ENABLED", "true").lower() == "true"
WEB_SEARCH_ENABLED = os.getenv("WEB_SEARCH_ENABLED", "true").lower() == "true"

# Web Search API Keys (configure at least one)
BRAVE_API_KEY = os.getenv("BRAVE_API_KEY")  # Recommended: https://brave.com/search/api/
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")  # Google Custom Search
GOOGLE_SEARCH_ENGINE_ID = os.getenv("GOOGLE_SEARCH_ENGINE_ID")
SERPAPI_KEY = os.getenv("SERPAPI_KEY")  # https://serpapi.com/

REASONING_AGENT_CONFIG = {
    "enabled": REASONING_AGENT_ENABLED,
    "web_search_enabled": WEB_SEARCH_ENABLED,
    "brave_api_key": BRAVE_API_KEY,
    "google_api_key": GOOGLE_API_KEY,
    "google_search_engine_id": GOOGLE_SEARCH_ENGINE_ID,
    "serpapi_key": SERPAPI_KEY,
    "classification_temperature": 0.1,  # Low temperature for consistent classification
    "synthesis_temperature": 0.3,  # Moderate temperature for answer synthesis
    "web_results_count": 5  # Number of web results to fetch
}

# --- GPT-5 Mini Reasoning Configuration ---
# Enable/disable GPT-5 mini for post-RAG reasoning
GPT5_MINI_ENABLED = os.getenv("GPT5_MINI_ENABLED", "true").lower() == "true"
GPT5_MINI_REASONING_EFFORT = os.getenv("GPT5_MINI_REASONING_EFFORT", "low")  # minimal, low, medium, high

# Reasoning effort levels explained:
# - minimal: Fastest, lowest cost, good for speed-critical applications
# - low: Balanced speed/quality (RECOMMENDED DEFAULT)
# - medium: More thorough reasoning, moderate cost
# - high: Deep reasoning, slower, higher cost

GPT5_MINI_CONFIG = {
    "enabled": GPT5_MINI_ENABLED,
    "model": "gpt-5-mini-2025-08-07",
    "reasoning_effort": GPT5_MINI_REASONING_EFFORT,
    "verbosity": "low",  # Keep responses concise
    "description": "GPT-5 mini reasoning model for intelligent post-RAG decision making"
}

# --- WhatsApp Business Configuration ---
# WhatsApp Cloud API credentials and settings
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN")
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN")
WHATSAPP_API_BASE_URL = os.getenv("WHATSAPP_API_BASE_URL", "https://graph.facebook.com/v20.0")
# WhatsApp Flow Mode: "traditional" (menu-based navigation) or "llm" (LLM-based free-form ordering)
WHATSAPP_LLM_MODE = os.getenv("WHATSAPP_LLM_MODE", "traditional").lower()  # "traditional" or "llm"
# WhatsApp Message Handling Mode: "direct" (pass to AI service) or "flow" (use node-based flows)
WHATSAPP_MESSAGE_MODE = os.getenv("WHATSAPP_MESSAGE_MODE", "flow").lower()  # "direct" or "flow"

WHATSAPP_CONFIG = {
    "phone_number_id": WHATSAPP_PHONE_NUMBER_ID,
    "verify_token": WHATSAPP_VERIFY_TOKEN,
    "access_token": WHATSAPP_ACCESS_TOKEN,
    "api_base_url": WHATSAPP_API_BASE_URL,
    "llm_mode": WHATSAPP_LLM_MODE,
    "message_mode": WHATSAPP_MESSAGE_MODE  # "direct" or "flow"
}

# --- Dynamic top_k initialization ---
# Note: Dynamic top_k initialization disabled to avoid circular imports
# The DEFAULT_TOP_K value is set via environment variable or defaults to a reasonable value
# If you need dynamic adjustment, call this logic after application startup
def initialize_dynamic_top_k():
    """
    Initialize DEFAULT_TOP_K based on database content.
    Call this after application startup to avoid circular imports.
    """
    global DEFAULT_TOP_K
    try:
        from src.rag_knowledge_base.data_access.database_vector_store import DatabaseVectorStore
        vector_store = DatabaseVectorStore()
        stats = vector_store.get_stats()
        if stats:
            total_chunks = stats.get('total_vector_count', DEFAULT_TOP_K)
            # Cap between 10-20, or use available chunks if fewer than 10
            if total_chunks < 10:
                DEFAULT_TOP_K = total_chunks
                print(f"[CONFIG] Set DEFAULT_TOP_K to {DEFAULT_TOP_K} (using all available chunks)")
            elif total_chunks > 20:
                DEFAULT_TOP_K = 20
                print(f"[CONFIG] Set DEFAULT_TOP_K to {DEFAULT_TOP_K} (capped at max, total chunks: {total_chunks})")
            else:
                DEFAULT_TOP_K = total_chunks
                print(f"[CONFIG] Set DEFAULT_TOP_K to {DEFAULT_TOP_K} (total chunks in range)")
        else:
            print(f"[CONFIG] Could not retrieve chunk count, using default top_k={DEFAULT_TOP_K}")
    except Exception as e:
        print(f"[CONFIG] Error setting dynamic top_k: {e}, using default={DEFAULT_TOP_K}")

def get_database_config(db_type: str = None):
    """
    Get configuration for specified database type.
    
    Args:
        db_type: Database type. If None, uses CURRENT_DATABASE
        
    Returns:
        dict: Database configuration
    """
    if db_type is None:
        db_type = CURRENT_DATABASE
    
    config = DATABASE_CONFIGS.get(db_type)
    if not config:
        raise ValueError(f"No configuration found for database: {db_type}")
    
    return config

def validate_config():
    """Validate that all required configuration is present."""
    errors = []
    
    # Check OpenAI API key
    if not OPENAI_CONFIG.get("api_key"):
        errors.append("OPENAI_API_KEY not set in environment")
    
    # Check current database configuration
    current_db_config = DATABASE_CONFIGS.get(CURRENT_DATABASE)
    if not current_db_config:
        errors.append(f"No configuration for current database: {CURRENT_DATABASE}")
    else:
        # Check database-specific requirements
        if CURRENT_DATABASE == "pinecone" and not current_db_config.get("api_key"):
            errors.append("PINECONE_API_KEY not set in environment")
        elif CURRENT_DATABASE == "qdrant":
            # Qdrant can work without API key for local instances
            pass
        elif CURRENT_DATABASE == "azure":
            # Azure ADX uses Azure CLI credentials, no API key needed
            if not current_db_config.get("cluster_uri"):
                errors.append("AZURE_ADX_CLUSTER_URI not set in environment")
            # Note: Azure CLI validation disabled - only needed when actively using Azure
            # Uncomment below if you need to use Azure
            # import subprocess
            # try:
            #     result = subprocess.run(['az', 'account', 'show'],
            #                           capture_output=True, text=True, timeout=5)
            #     if result.returncode != 0:
            #         errors.append("Not logged in to Azure CLI. Run 'az login' first.")
            # except:
            #     errors.append("Azure CLI not available or not logged in. Run 'az login' first.")
    
    if errors:
        print("Configuration errors:")
        for error in errors:
            print(f"  - {error}")
        return False
    
    print(f"[OK] Configuration valid for {CURRENT_DATABASE}")
    return True
