"""
Admin Configuration Service
Handles encryption and retrieval of system configuration for debugging purposes
"""

import os
import sys
import time
import base64
import hashlib
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
from typing import Dict, Any, Optional


class AdminConfigService:
    """Service for managing admin configuration with encryption"""
    
    def __init__(self):
        # Read encryption key from environment variable, fallback to default
        self.secret_key = os.getenv("ADMIN_CONFIG_SECRET", "admin-config-secret-key-2024")
        # Use the key directly for AES (32 bytes for AES-256)
        self.key = hashlib.sha256(self.secret_key.encode()).digest()
    
    def _get_relational_db_info(self):
        """
        Collect metadata about the primary relational database (e.g., Postgres).
        Returns non-sensitive information and encrypts the connection string.
        """
        try:
            from src.rag_knowledge_base.auth.database import get_db_manager
            dbm = get_db_manager()

            info = {
                "type": None,
                "driver": None,
                "database_name": None,
                "server_version": None,
                "host": None,
                "port": None,
                "user": None,
                "connection_string": self.encrypt_sensitive_value(os.getenv('POSTGRES_CONNECTION_STRING')),
                "status": "unknown",
            }

            # Extract dialect/driver and url details safely
            try:
                engine = dbm.engine
                url = engine.url
                info["type"] = getattr(engine.dialect, "name", None)
                info["driver"] = getattr(engine.dialect, "driver", None)
                info["host"] = getattr(url, "host", None)
                info["port"] = getattr(url, "port", None)
                info["user"] = getattr(url, "username", None)
                info["database_name"] = getattr(url, "database", None)
            except Exception:
                pass

            # Try a lightweight connectivity check and fetch version
            try:
                with engine.connect() as conn:
                    info["status"] = "connected"
                    try:
                        # Works for Postgres; safely ignore for other engines
                        result = conn.exec_driver_sql("select version();")
                        row = result.fetchone()
                        if row and len(row) > 0:
                            info["server_version"] = str(row[0])[:160]
                    except Exception:
                        # Non-fatal if the driver_sql or query is unsupported
                        pass
            except Exception:
                info["status"] = "disconnected"

            return info
        except Exception:
            # Never let config endpoint break due to DB metadata
            return {
                "type": None,
                "driver": None,
                "database_name": None,
                "server_version": None,
                "host": None,
                "port": None,
                "user": None,
                "connection_string": self.encrypt_sensitive_value(os.getenv('POSTGRES_CONNECTION_STRING')),
                "status": "unknown",
            }
    
    def encrypt_sensitive_value(self, value: Optional[str]) -> Optional[str]:
        """Encrypt sensitive configuration values using AES"""
        if not value or value == 'None':
            return None
        try:
            # Convert value to bytes
            data = str(value).encode('utf-8')
            
            # Create AES cipher
            cipher = AES.new(self.key, AES.MODE_CBC)
            
            # Pad the data to be a multiple of 16 bytes
            padded_data = pad(data, AES.block_size)
            
            # Encrypt the data
            encrypted = cipher.encrypt(padded_data)
            
            # Combine IV and encrypted data, then encode to base64
            encrypted_with_iv = cipher.iv + encrypted
            encrypted_b64 = base64.b64encode(encrypted_with_iv).decode('utf-8')
            
            return f"ENCRYPTED:{encrypted_b64}"
        except Exception as e:
            return f"ENCRYPTION_ERROR:{str(value)[:10]}... ({str(e)})"
    
    def mask_sensitive_value(self, value: Optional[str]) -> Optional[str]:
        """Mask sensitive values for display"""
        if not value or value == 'None':
            return None
        if len(str(value)) <= 8:
            return "***"
        return f"{str(value)[:4]}...{str(value)[-4:]}"
    
    def get_system_configuration(self) -> Dict[str, Any]:
        """Get complete system configuration with encrypted sensitive values"""
        try:
            # Import configuration
            from config.config import (
                CURRENT_DATABASE, EMBEDDING_MODEL, EMBEDDING_DIMENSION, CHUNK_SIZE, CHUNK_OVERLAP,
                DEFAULT_TOP_K, DATA_FOLDER, INDEX_NAME, OPENAI_API_KEY, PINECONE_API_KEY,
                QDRANT_URL, QDRANT_API_KEY, AZURE_ADX_CLUSTER_URI, AZURE_ADX_INGEST_URI,
                AZURE_ADX_DATABASE, AZURE_ADX_TABLE, AZURE_SEARCH_ENDPOINT, AZURE_SEARCH_API_KEY,
                GEMINI_API_KEY, DEFAULT_LLM_PROVIDER, NOTION_API_KEY, AZURE_STORAGE_ACCOUNT_NAME,
                AZURE_STORAGE_ACCOUNT_KEY, AZURE_STORAGE_CONNECTION_STRING, AZURE_STORAGE_CONTAINER_NAME,
                LLM_MODEL, OPENAI_CONFIG, GEMINI_MODEL, APP_CONFIG, CORS_CONFIG, BATCH_CONFIG
            )
            
            # Get email service configuration
            from src.rag_knowledge_base.auth.email_service import get_email_service
            email_service = get_email_service()
            
            # Build configuration response
            config_data = {
                "timestamp": time.time(),
                "environment": {
                    "python_version": sys.version,
                    "flask_debug": APP_CONFIG.get("debug", False),
                    "current_working_directory": os.getcwd(),
                    "environment_variables_count": len(os.environ)
                },
                "database": {
                    "current_database": CURRENT_DATABASE,
                    # Relational (primary) application database details
                    "relational": self._get_relational_db_info(),
                    "database_configs": {
                        "pinecone": {
                            "api_key": self.encrypt_sensitive_value(PINECONE_API_KEY),
                            "index_name": INDEX_NAME,
                            "environment": "us-east-1-aws"
                        },
                        "qdrant": {
                            "url": QDRANT_URL,
                            "api_key": self.encrypt_sensitive_value(QDRANT_API_KEY),
                            "collection_name": INDEX_NAME
                        },
                        "azure": {
                            "cluster_uri": AZURE_ADX_CLUSTER_URI,
                            "ingest_uri": AZURE_ADX_INGEST_URI,
                            "database_name": AZURE_ADX_DATABASE,
                            "table_name": AZURE_ADX_TABLE
                        }
                    },
                    "legacy_azure_search": {
                        "endpoint": AZURE_SEARCH_ENDPOINT,
                        "api_key": self.encrypt_sensitive_value(AZURE_SEARCH_API_KEY)
                    }
                },
                "llm_providers": {
                    "openai": {
                        "api_key": self.encrypt_sensitive_value(OPENAI_API_KEY),
                        "model": LLM_MODEL,
                        "embedding_model": EMBEDDING_MODEL,
                        "temperature": OPENAI_CONFIG.get("temperature", 0.3),
                        "max_tokens": OPENAI_CONFIG.get("max_tokens", 800)
                    },
                    "gemini": {
                        "api_key": self.encrypt_sensitive_value(GEMINI_API_KEY),
                        "model": GEMINI_MODEL,
                        "default_provider": DEFAULT_LLM_PROVIDER
                    }
                },
                "email_service": {
                    "is_configured": email_service.is_configured,
                    "from_email": email_service.from_email,
                    "from_name": email_service.from_name,
                    "frontend_url": email_service.frontend_url,
                    "api_key_configured": bool(email_service.api_key),
                    "api_key": self.encrypt_sensitive_value(email_service.api_key),
                    "api_key_masked": self.mask_sensitive_value(email_service.api_key) if email_service.api_key else None
                },
                "azure_storage": {
                    "account_name": AZURE_STORAGE_ACCOUNT_NAME,
                    "account_key": self.encrypt_sensitive_value(AZURE_STORAGE_ACCOUNT_KEY),
                    "connection_string": self.encrypt_sensitive_value(AZURE_STORAGE_CONNECTION_STRING),
                    "container_name": AZURE_STORAGE_CONTAINER_NAME
                },
                "notion": {
                    "api_key": self.encrypt_sensitive_value(NOTION_API_KEY)
                },
                "application": {
                    "host": APP_CONFIG.get("host", "0.0.0.0"),
                    "port": APP_CONFIG.get("port", 5000),
                    "debug": APP_CONFIG.get("debug", False),
                    "cors_origins": CORS_CONFIG.get("origins", "*"),
                    "cors_methods": CORS_CONFIG.get("methods", []),
                    "cors_allow_headers": CORS_CONFIG.get("allow_headers", []),
                    "cors_supports_credentials": CORS_CONFIG.get("supports_credentials", False),
                    "cors_max_age": CORS_CONFIG.get("max_age", 3600)
                },
                "rag_settings": {
                    "embedding_model": EMBEDDING_MODEL,
                    "embedding_dimension": EMBEDDING_DIMENSION,
                    "chunk_size": CHUNK_SIZE,
                    "chunk_overlap": CHUNK_OVERLAP,
                    "default_top_k": DEFAULT_TOP_K,
                    "data_folder": DATA_FOLDER,
                    "index_name": INDEX_NAME
                },
                "batch_processing": {
                    "embedding_batch_size": BATCH_CONFIG.get("embedding_batch_size", 100),
                    "database_batch_size": BATCH_CONFIG.get("database_batch_size", 25)
                },
                "environment_variables": {
                    "sendgrid_api_key": self.encrypt_sensitive_value(os.getenv('SENDGRID_API_KEY')),
                    "email_service_key": self.encrypt_sensitive_value(os.getenv('EMAIL_SERVICE_KEY')),
                    "email_from_address": os.getenv('EMAIL_FROM_ADDRESS'),
                    "email_from_name": os.getenv('EMAIL_FROM_NAME'),
                    "frontend_url": os.getenv('FRONTEND_URL'),
                    "flask_host": os.getenv('FLASK_HOST'),
                    "flask_port": os.getenv('FLASK_PORT'),
                    "flask_debug": os.getenv('FLASK_DEBUG'),
                    "cors_origins": os.getenv('CORS_ORIGINS'),
                    "default_top_k": os.getenv('DEFAULT_TOP_K'),
                    "gemini_model": os.getenv('GEMINI_MODEL'),
                    "default_llm_provider": os.getenv('DEFAULT_LLM_PROVIDER')
                },
                "security": {
                    "encryption_note": "Sensitive values are encrypted using AES encryption",
                    "masked_values_note": "Some values are masked for security (showing first 4 and last 4 characters)",
                    "admin_secret_configured": bool(os.getenv("ADMIN_CONFIG_SECRET")),
                    "key_source": "environment_variable" if os.getenv("ADMIN_CONFIG_SECRET") else "default_fallback"
                }
            }
            
            return config_data
            
        except Exception as e:
            raise Exception(f"Failed to retrieve configuration: {str(e)}")


# Global service instance
_admin_config_service = None


def get_admin_config_service() -> AdminConfigService:
    """Get or create the global admin config service instance"""
    global _admin_config_service
    if _admin_config_service is None:
        _admin_config_service = AdminConfigService()
    return _admin_config_service
