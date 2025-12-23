"""Template management service for CRUD operations with Azure Blob Storage and PostgreSQL."""

import os
import logging
import hashlib
from typing import Optional, List, Dict, Any, BinaryIO
from datetime import datetime
from urllib.parse import unquote
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from src.rag_knowledge_base.templates.template_model import Template
from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.services.blob_storage_service import get_blob_storage_service
from azure.storage.blob import BlobServiceClient, ContentSettings

logger = logging.getLogger(__name__)


class TemplateService:
    """Service for managing templates in both PostgreSQL and Azure Blob Storage."""

    def __init__(self):
        """Initialize the template service."""
        self.blob_service = get_blob_storage_service()

    def _get_content_type(self, file_extension: str) -> str:
        """
        Get content type based on file extension.

        Args:
            file_extension: File extension (e.g., '.html', '.docx')

        Returns:
            Content type string
        """
        content_types = {
            '.html': 'text/html',
            '.htm': 'text/html',
            '.pdf': 'application/pdf',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.doc': 'application/msword',
            '.txt': 'text/plain',
            '.xml': 'application/xml',
            '.json': 'application/json'
        }
        return content_types.get(file_extension.lower(), 'application/octet-stream')

    def _upload_to_blob(self, file_data: BinaryIO, blob_name: str, content_type: str) -> str:
        """
        Upload file to Azure Blob Storage.

        Args:
            file_data: File binary data
            blob_name: Name for the blob
            content_type: MIME type of the file

        Returns:
            URL of the uploaded blob

        Raises:
            Exception: If upload fails
        """
        try:
            logger.info(f"Uploading blob '{blob_name}' to container '{self.blob_service.container_name}'")

            # Get blob client
            blob_client = self.blob_service.blob_service_client.get_blob_client(
                container=self.blob_service.container_name,
                blob=blob_name
            )

            # Set content settings
            content_settings = ContentSettings(content_type=content_type)

            # Upload the file
            blob_client.upload_blob(
                file_data,
                overwrite=True,
                content_settings=content_settings
            )

            # Get the URL
            url = blob_client.url
            logger.info(f"Successfully uploaded blob '{blob_name}' to {url}")

            return url

        except Exception as e:
            logger.error(f"Failed to upload blob '{blob_name}': {e}")
            raise Exception(f"Failed to upload file to Azure Blob Storage: {str(e)}")

    def _delete_from_blob(self, blob_name: str) -> bool:
        """
        Delete file from Azure Blob Storage.

        Args:
            blob_name: Name of the blob to delete

        Returns:
            True if deleted successfully, False otherwise
        """
        try:
            logger.info(f"Deleting blob '{blob_name}' from container '{self.blob_service.container_name}'")

            # Get blob client
            blob_client = self.blob_service.blob_service_client.get_blob_client(
                container=self.blob_service.container_name,
                blob=blob_name
            )

            # Delete the blob
            blob_client.delete_blob()
            logger.info(f"Successfully deleted blob '{blob_name}'")

            return True

        except Exception as e:
            logger.error(f"Failed to delete blob '{blob_name}': {e}")
            return False

    def create_template(
        self,
        template_name: str,
        file_data: BinaryIO,
        original_filename: str,
        description: Optional[str] = None,
        version: str = "1.0"
    ) -> Dict[str, Any]:
        """
        Create a new template by uploading to Azure Blob Storage and storing metadata in PostgreSQL.

        Args:
            template_name: Unique name for the template
            file_data: File binary data
            original_filename: Original filename
            description: Optional description
            version: Template version (default: "1.0")

        Returns:
            Dictionary with template data

        Raises:
            ValueError: If template name already exists or validation fails
            Exception: If creation fails
        """
        db: Session = get_db_session()

        try:
            # Validate template name
            if not template_name or not template_name.strip():
                raise ValueError("Template name cannot be empty")

            # Check if template name already exists
            existing = db.query(Template).filter(Template.template_name == template_name).first()
            if existing:
                raise ValueError(f"Template with name '{template_name}' already exists")

            # Secure the filename
            secure_name = secure_filename(original_filename)
            file_extension = os.path.splitext(secure_name)[1]

            # Generate blob name (using template_name to avoid conflicts)
            blob_name = f"{secure_filename(template_name)}{file_extension}"

            # Get content type
            content_type = self._get_content_type(file_extension)

            # Upload to Azure Blob Storage
            blob_url = self._upload_to_blob(file_data, blob_name, content_type)

            # Create database record
            template = Template(
                template_name=template_name,
                version=version,
                url=blob_url,
                description=description
            )

            db.add(template)
            db.commit()
            db.refresh(template)

            logger.info(f"Successfully created template '{template_name}' with ID {template.template_id}")

            return template.to_dict()

        except IntegrityError as e:
            db.rollback()
            logger.error(f"Database integrity error creating template: {e}")
            raise ValueError(f"Template with name '{template_name}' already exists")

        except Exception as e:
            db.rollback()
            logger.error(f"Error creating template: {e}")
            raise

        finally:
            db.close()

    def get_template(self, template_id: int) -> Optional[Dict[str, Any]]:
        """
        Get a template by ID.

        Args:
            template_id: Template ID

        Returns:
            Template dictionary or None if not found
        """
        db: Session = get_db_session()

        try:
            template = db.query(Template).filter(Template.template_id == template_id).first()

            if template:
                return template.to_dict()

            return None

        except Exception as e:
            logger.error(f"Error retrieving template {template_id}: {e}")
            return None

        finally:
            db.close()

    def get_template_by_name(self, template_name: str) -> Optional[Dict[str, Any]]:
        """
        Get a template by name.

        Args:
            template_name: Template name

        Returns:
            Template dictionary or None if not found
        """
        db: Session = get_db_session()

        try:
            template = db.query(Template).filter(Template.template_name == template_name).first()

            if template:
                return template.to_dict()

            return None

        except Exception as e:
            logger.error(f"Error retrieving template '{template_name}': {e}")
            return None

        finally:
            db.close()

    def list_templates(self, skip: int = 0, limit: int = 100) -> List[Dict[str, Any]]:
        """
        List all templates with pagination.

        Args:
            skip: Number of records to skip
            limit: Maximum number of records to return

        Returns:
            List of template dictionaries
        """
        db: Session = get_db_session()

        try:
            templates = db.query(Template).order_by(Template.created_at.desc()).offset(skip).limit(limit).all()

            return [template.to_dict() for template in templates]

        except Exception as e:
            logger.error(f"Error listing templates: {e}")
            return []

        finally:
            db.close()

    def update_template(
        self,
        template_id: int,
        template_name: Optional[str] = None,
        file_data: Optional[BinaryIO] = None,
        original_filename: Optional[str] = None,
        description: Optional[str] = None,
        version: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Update an existing template. If file_data is provided, updates the blob storage file.

        Args:
            template_id: Template ID
            template_name: New template name (optional)
            file_data: New file binary data (optional)
            original_filename: New filename if file_data provided
            description: New description (optional)
            version: New version (optional)

        Returns:
            Updated template dictionary

        Raises:
            ValueError: If template not found or validation fails
            Exception: If update fails
        """
        db: Session = get_db_session()

        try:
            # Get existing template
            template = db.query(Template).filter(Template.template_id == template_id).first()

            if not template:
                raise ValueError(f"Template with ID {template_id} not found")

            # Extract blob name from current URL and URL-decode it
            current_blob_name_encoded = template.url.split('/')[-1]
            current_blob_name = unquote(current_blob_name_encoded)

            # Update template name if provided
            if template_name and template_name != template.template_name:
                # Check if new name already exists
                existing = db.query(Template).filter(
                    Template.template_name == template_name,
                    Template.template_id != template_id
                ).first()

                if existing:
                    raise ValueError(f"Template with name '{template_name}' already exists")

                template.template_name = template_name

            # Update file in blob storage if provided
            if file_data and original_filename:
                # Secure the filename
                secure_name = secure_filename(original_filename)
                file_extension = os.path.splitext(secure_name)[1]

                # Generate new blob name
                new_blob_name = f"{secure_filename(template_name or template.template_name)}{file_extension}"

                # Get content type
                content_type = self._get_content_type(file_extension)

                # Upload new file
                new_blob_url = self._upload_to_blob(file_data, new_blob_name, content_type)

                # Delete old blob if name changed
                if new_blob_name != current_blob_name:
                    self._delete_from_blob(current_blob_name)

                # Update URL
                template.url = new_blob_url

            # Update other fields
            if description is not None:
                template.description = description

            if version is not None:
                template.version = version

            # Update timestamp
            template.updated_at = datetime.utcnow()

            db.commit()
            db.refresh(template)

            logger.info(f"Successfully updated template ID {template_id}")

            return template.to_dict()

        except IntegrityError as e:
            db.rollback()
            logger.error(f"Database integrity error updating template: {e}")
            raise ValueError(f"Template with name '{template_name}' already exists")

        except Exception as e:
            db.rollback()
            logger.error(f"Error updating template {template_id}: {e}")
            raise

        finally:
            db.close()

    def delete_template(self, template_id: int) -> bool:
        """
        Delete a template from both PostgreSQL and Azure Blob Storage.

        Args:
            template_id: Template ID

        Returns:
            True if deleted successfully

        Raises:
            ValueError: If template not found
            Exception: If deletion fails
        """
        db: Session = get_db_session()

        try:
            # Get template
            template = db.query(Template).filter(Template.template_id == template_id).first()

            if not template:
                raise ValueError(f"Template with ID {template_id} not found")

            # Extract blob name from URL and URL-decode it
            blob_name_encoded = template.url.split('/')[-1]
            blob_name = unquote(blob_name_encoded)

            # Delete from blob storage
            blob_deleted = self._delete_from_blob(blob_name)

            if not blob_deleted:
                logger.warning(f"Failed to delete blob '{blob_name}', but continuing with database deletion")

            # Delete from database
            db.delete(template)
            db.commit()

            logger.info(f"Successfully deleted template ID {template_id}")

            return True

        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting template {template_id}: {e}")
            raise

        finally:
            db.close()

    def get_template_content(self, template_id: int) -> Optional[str]:
        """
        Get the content of a template file from Azure Blob Storage.

        Args:
            template_id: Template ID

        Returns:
            Template file content or None if not found
        """
        db: Session = get_db_session()

        try:
            # Get template
            template = db.query(Template).filter(Template.template_id == template_id).first()

            if not template:
                logger.warning(f"Template with ID {template_id} not found")
                return None

            # Extract blob name from URL and URL-decode it
            blob_name_encoded = template.url.split('/')[-1]
            blob_name = unquote(blob_name_encoded)

            # Get content from blob storage
            content = self.blob_service.get_template_content(blob_name)

            return content

        except Exception as e:
            logger.error(f"Error retrieving template content for ID {template_id}: {e}")
            return None

        finally:
            db.close()

    def _calculate_content_hash(self, content: str) -> str:
        """
        Calculate SHA-256 hash of content.

        Args:
            content: Content string to hash

        Returns:
            Hexadecimal hash string
        """
        return hashlib.sha256(content.encode('utf-8')).hexdigest()

    def has_content_changed(self, template_name: str, new_content: str) -> bool:
        """
        Check if the content of a template has changed compared to what's in blob storage.

        Args:
            template_name: Template name
            new_content: New content to compare

        Returns:
            True if content has changed, False if identical or template doesn't exist
        """
        try:
            # Get existing template
            existing_template = self.get_template_by_name(template_name)
            if not existing_template:
                return False

            # Get current content from blob storage
            current_content = self.get_template_content(existing_template['template_id'])
            if current_content is None:
                logger.warning(f"Could not retrieve current content for template '{template_name}'")
                return True  # Assume changed if we can't get current content

            # Compare content hashes
            current_hash = self._calculate_content_hash(current_content)
            new_hash = self._calculate_content_hash(new_content)

            has_changed = current_hash != new_hash
            if has_changed:
                logger.info(f"Content has changed for template '{template_name}'")
            else:
                logger.info(f"Content is identical for template '{template_name}'")

            return has_changed

        except Exception as e:
            logger.error(f"Error checking content change for template '{template_name}': {e}")
            return True  # Assume changed on error to be safe

    def update_template_content(
        self,
        template_name: str,
        file_data: BinaryIO,
        original_filename: str,
        description: Optional[str] = None,
        version: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Update an existing template's content by deleting old blob and creating new one.

        Args:
            template_name: Template name
            file_data: New file binary data
            original_filename: New filename
            description: Optional new description
            version: Optional new version

        Returns:
            Updated template dictionary

        Raises:
            ValueError: If template not found
        """
        db: Session = get_db_session()

        try:
            # Get existing template
            template = db.query(Template).filter(Template.template_name == template_name).first()

            if not template:
                raise ValueError(f"Template with name '{template_name}' not found")

            template_id = template.template_id

            # Extract blob name from current URL and URL-decode it
            current_blob_name_encoded = template.url.split('/')[-1]
            current_blob_name = unquote(current_blob_name_encoded)

            # Secure the filename
            secure_name = secure_filename(original_filename)
            file_extension = os.path.splitext(secure_name)[1]

            # Generate new blob name
            new_blob_name = f"{secure_filename(template_name)}{file_extension}"

            # Get content type
            content_type = self._get_content_type(file_extension)

            # Delete old blob
            logger.info(f"Deleting old blob '{current_blob_name}' for template '{template_name}'")
            self._delete_from_blob(current_blob_name)

            # Upload new file
            logger.info(f"Uploading new blob '{new_blob_name}' for template '{template_name}'")
            new_blob_url = self._upload_to_blob(file_data, new_blob_name, content_type)

            # Update database record
            template.url = new_blob_url
            if description is not None:
                template.description = description
            if version is not None:
                template.version = version
            template.updated_at = datetime.utcnow()

            db.commit()
            db.refresh(template)

            logger.info(f"Successfully updated content for template '{template_name}' (ID: {template_id})")

            return template.to_dict()

        except Exception as e:
            db.rollback()
            logger.error(f"Error updating template content for '{template_name}': {e}")
            raise

        finally:
            db.close()


# Create a singleton instance
_template_service = None


def get_template_service() -> TemplateService:
    """
    Get or create the template service singleton instance.

    Returns:
        TemplateService instance
    """
    global _template_service
    if _template_service is None:
        _template_service = TemplateService()
    return _template_service
