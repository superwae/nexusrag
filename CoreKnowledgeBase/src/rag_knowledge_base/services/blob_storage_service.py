"""
Azure Blob Storage Service for reading templates from blob storage.
"""

import os
import logging
from typing import Optional
from azure.storage.blob import BlobServiceClient, BlobClient, ContentSettings
from config.config import (
    AZURE_STORAGE_ACCOUNT_NAME,
    AZURE_STORAGE_ACCOUNT_KEY,
    AZURE_STORAGE_CONNECTION_STRING,
    AZURE_STORAGE_CONTAINER_NAME
)

logger = logging.getLogger(__name__)


class BlobStorageService:
    """Service for interacting with Azure Blob Storage to retrieve templates."""

    def __init__(self):
        """Initialize blob storage service with credentials from config."""
        self.account_name = AZURE_STORAGE_ACCOUNT_NAME
        self.account_key = AZURE_STORAGE_ACCOUNT_KEY
        self.connection_string = AZURE_STORAGE_CONNECTION_STRING
        self.container_name = AZURE_STORAGE_CONTAINER_NAME

        # Initialize blob service client
        self.blob_service_client = self._create_blob_service_client()

    def _create_blob_service_client(self) -> BlobServiceClient:
        """
        Create and return a BlobServiceClient.

        Returns:
            BlobServiceClient instance
        """
        try:
            # Try connection string first (if provided)
            if self.connection_string:
                logger.info("Connecting to Azure Blob Storage using connection string")
                return BlobServiceClient.from_connection_string(self.connection_string)

            # Otherwise use account name and key
            elif self.account_name and self.account_key:
                logger.info(f"Connecting to Azure Blob Storage account: {self.account_name}")
                account_url = f"https://{self.account_name}.blob.core.windows.net"
                return BlobServiceClient(account_url=account_url, credential=self.account_key)

            else:
                raise ValueError(
                    "Azure Blob Storage credentials not configured. "
                    "Please set either AZURE_STORAGE_CONNECTION_STRING or "
                    "both AZURE_STORAGE_ACCOUNT_NAME and AZURE_STORAGE_ACCOUNT_KEY"
                )

        except Exception as e:
            logger.error(f"Failed to create BlobServiceClient: {e}")
            raise

    def get_template_content(self, blob_name: str) -> Optional[str]:
        """
        Retrieve template content from Azure Blob Storage.

        Args:
            blob_name: Name of the blob/file to retrieve (e.g., 'Bio_template.html')

        Returns:
            String content of the template, or None if not found
        """
        try:
            logger.info(f"Fetching template '{blob_name}' from container '{self.container_name}'")

            # Get blob client
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name,
                blob=blob_name
            )

            # Check if blob exists
            if not blob_client.exists():
                logger.warning(f"Blob '{blob_name}' not found in container '{self.container_name}'")
                return None

            # Download blob content
            blob_data = blob_client.download_blob()
            content = blob_data.readall()

            # Try to decode as UTF-8 text
            try:
                text_content = content.decode('utf-8')
                logger.info(f"Successfully retrieved template '{blob_name}' ({len(text_content)} characters)")
                return text_content
            except UnicodeDecodeError:
                # If it's a binary file, try latin-1 or return as is
                logger.warning(f"Failed to decode '{blob_name}' as UTF-8, trying latin-1")
                try:
                    text_content = content.decode('latin-1')
                    logger.info(f"Successfully retrieved template '{blob_name}' using latin-1 encoding")
                    return text_content
                except:
                    # Return binary content as base64 or indicate it's binary
                    logger.warning(f"Template '{blob_name}' appears to be a binary file")
                    return content.hex()  # Return hex representation for binary files

        except Exception as e:
            logger.error(f"Error retrieving template '{blob_name}': {e}")
            return None

    def list_templates(self) -> list:
        """
        List all templates in the blob storage container.

        Returns:
            List of blob names in the container
        """
        try:
            logger.info(f"Listing templates in container '{self.container_name}'")

            container_client = self.blob_service_client.get_container_client(self.container_name)
            blobs = container_client.list_blobs()

            blob_names = [blob.name for blob in blobs]
            logger.info(f"Found {len(blob_names)} templates: {blob_names}")

            return blob_names

        except Exception as e:
            logger.error(f"Error listing templates: {e}")
            return []

    def get_template_url(self, blob_name: str) -> str:
        """
        Get the full URL for a template blob.

        Args:
            blob_name: Name of the blob

        Returns:
            Full URL to the blob
        """
        return f"https://{self.account_name}.blob.core.windows.net/{self.container_name}/{blob_name}"
    
    def upload_template(self, blob_name: str, content: str, content_type: str = "text/html") -> bool:
        """
        Upload or update a template to Azure Blob Storage.

        Args:
            blob_name: Name of the blob (e.g., 'template_name.html')
            content: Content to upload (HTML string)
            content_type: MIME type of the content (default: 'text/html')

        Returns:
            True if successful, False otherwise
        """
        try:
            logger.info(f"Uploading template '{blob_name}' to container '{self.container_name}'")
            
            # Get blob client
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name,
                blob=blob_name
            )
            
            # Create ContentSettings object (not a dict)
            content_settings = ContentSettings(content_type=content_type)
            
            # Upload content
            blob_client.upload_blob(
                data=content.encode('utf-8'),
                overwrite=True,  # Overwrite if exists (update)
                content_settings=content_settings
            )
            
            logger.info(f"Successfully uploaded template '{blob_name}' ({len(content)} characters)")
            return True
            
        except Exception as e:
            logger.error(f"Error uploading template '{blob_name}': {e}")
            return False
    
    def delete_template(self, blob_name: str) -> bool:
        """
        Delete a template from Azure Blob Storage.

        Args:
            blob_name: Name of the blob to delete

        Returns:
            True if successful or blob doesn't exist, False on error
        """
        try:
            logger.info(f"Deleting template '{blob_name}' from container '{self.container_name}'")
            
            # Get blob client
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name,
                blob=blob_name
            )
            
            # Check if blob exists
            if not blob_client.exists():
                logger.info(f"Template '{blob_name}' does not exist, nothing to delete")
                return True  # Success - already deleted
            
            # Delete blob
            blob_client.delete_blob()
            
            logger.info(f"Successfully deleted template '{blob_name}'")
            return True
            
        except Exception as e:
            logger.error(f"Error deleting template '{blob_name}': {e}")
            return False
    
    def template_exists(self, blob_name: str) -> bool:
        """
        Check if a template exists in Azure Blob Storage.

        Args:
            blob_name: Name of the blob to check

        Returns:
            True if blob exists, False otherwise
        """
        try:
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name,
                blob=blob_name
            )
            return blob_client.exists()
        except Exception as e:
            logger.error(f"Error checking if template '{blob_name}' exists: {e}")
            return False


# Create a singleton instance
_blob_storage_service = None


def get_blob_storage_service() -> BlobStorageService:
    """
    Get or create the blob storage service singleton instance.

    Returns:
        BlobStorageService instance
    """
    global _blob_storage_service
    if _blob_storage_service is None:
        _blob_storage_service = BlobStorageService()
    return _blob_storage_service
