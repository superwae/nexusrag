"""
Database adapters for multiple vector databases.
Provides a unified interface for Pinecone, Azure, and Qdrant.
"""

from .factory import DatabaseFactory
from .base import VectorDatabaseAdapter

__all__ = ['DatabaseFactory', 'VectorDatabaseAdapter']
