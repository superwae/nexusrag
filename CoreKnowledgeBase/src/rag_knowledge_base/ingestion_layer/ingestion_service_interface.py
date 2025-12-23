"""
Ingestion Service Interface following SOLID principles

This module defines the interfaces for document ingestion services.
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional


class DocumentSource(ABC):
    """Interface for document sources (e.g., Notion, Google Drive, etc.)"""
    
    @abstractmethod
    def get_source_name(self) -> str:
        """Get the name of the document source (e.g., 'notion', 'gdrive')"""
        pass
        
    @abstractmethod
    def is_configured(self) -> bool:
        """Check if the source is properly configured"""
        pass
        
    @abstractmethod
    def fetch_documents(self, **kwargs) -> List[Dict[str, Any]]:
        """
        Fetch documents from the source
        
        Returns:
            List of document dictionaries with structure:
            {
                "id": str,
                "title": str,
                "content": str,
                "metadata": Dict[str, Any],
                "source": str
            }
        """
        pass


class IngestionService(ABC):
    """Interface for document ingestion services"""
    
    @abstractmethod
    def ingest_from_source(self, source: DocumentSource, **kwargs) -> Dict[str, int]:
        """
        Ingest documents from a document source
        
        Args:
            source: Document source to ingest from
            **kwargs: Additional parameters for ingestion
            
        Returns:
            Dictionary with ingestion statistics
        """
        pass
        
    @abstractmethod
    def ingest_documents(self, documents: List[Dict[str, Any]]) -> Dict[str, int]:
        """
        Ingest a list of documents directly
        
        Args:
            documents: List of document dictionaries
            
        Returns:
            Dictionary with ingestion statistics
        """
        pass
        
    @abstractmethod
    def get_ingestion_stats(self) -> Dict[str, int]:
        """Get current ingestion statistics"""
        pass

