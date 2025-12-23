"""
Factory pattern for creating database adapters.
Provides a simple interface to switch between different vector databases.
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from typing import Dict, Any, Optional
from .base import VectorDatabaseAdapter
from .pinecone_adapter import PineconeAdapter
from .qdrant_adapter import QdrantAdapter
from .azure_adapter import AzureAdapter


class DatabaseFactory:
    """Factory class for creating vector database adapters."""
    
    # Map database types to their adapter classes
    _adapters = {
        "pinecone": PineconeAdapter,
        "qdrant": QdrantAdapter,
        "azure": AzureAdapter
    }
    
    @classmethod
    def create_database(cls, 
                       db_type: str, 
                       config: Optional[Dict[str, Any]] = None) -> VectorDatabaseAdapter:
        """
        Create a database adapter based on the specified type.
        
        Args:
            db_type: Type of database ('pinecone', 'qdrant', 'azure')
            config: Optional configuration dictionary. If not provided,
                   will use default configuration from config.py
        
        Returns:
            VectorDatabaseAdapter: Instance of the appropriate adapter
            
        Raises:
            ValueError: If database type is not supported
        """
        # Normalize database type to lowercase
        db_type = db_type.lower()
        
        # Check if database type is supported
        if db_type not in cls._adapters:
            supported = ", ".join(cls._adapters.keys())
            raise ValueError(
                f"Unsupported database type: '{db_type}'. "
                f"Supported types are: {supported}"
            )
        
        # If no config provided, load from config.py
        if config is None:
            from config.config import DATABASE_CONFIGS
            config = DATABASE_CONFIGS.get(db_type, {})
            
            if not config:
                raise ValueError(
                    f"No configuration found for database type: '{db_type}'. "
                    f"Please check your config.py file."
                )
        
        # Create and return the adapter
        adapter_class = cls._adapters[db_type]
        return adapter_class(config)
    
    @classmethod
    def get_supported_databases(cls) -> list:
        """Get list of supported database types."""
        return list(cls._adapters.keys())
    
    @classmethod
    def register_adapter(cls, db_type: str, adapter_class: type):
        """
        Register a new database adapter (for extensibility).
        
        Args:
            db_type: Type identifier for the database
            adapter_class: Class that implements VectorDatabaseAdapter
        """
        cls._adapters[db_type] = adapter_class
