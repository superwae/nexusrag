"""
Template Processing Service

Intelligently processes template requests based on user intent:
1. file_download: Return raw template file
2. fill_template: Use LLM to fill template with user data
3. template_info: Use LLM to answer questions about template
4. template_question: Use LLM to provide usage guidance
5. template_edit: Use LLM to refine/modify existing content using template

Uses GPT-4.1 with deep thinking for accurate template processing.
"""

import logging
from typing import Dict, Any, Optional
from urllib.parse import unquote

from src.rag_knowledge_base.services.llm_service import LLMService
from src.rag_knowledge_base.services.openai_provider import OpenAIProvider
from src.rag_knowledge_base.services.blob_storage_service import BlobStorageService
from src.rag_knowledge_base.utils.template_prompts import (
    get_prompt_for_intent,
    TEMPLATE_FILL_SYSTEM_PROMPT,
    TEMPLATE_INFO_SYSTEM_PROMPT,
    TEMPLATE_QUESTION_SYSTEM_PROMPT,
    TEMPLATE_EDIT_SYSTEM_PROMPT
)
from config.config import OPENAI_API_KEY

logger = logging.getLogger(__name__)


class TemplateProcessingService:
    """
    Service for intelligent template processing based on user intent

    Supports 5 processing types:
    1. file_download: Return raw template file (no LLM processing)
    2. fill_template: Use GPT-4.1 to fill template with user-provided data
    3. template_info: Use GPT-4.1 to answer questions about template structure
    4. template_question: Use GPT-4.1 to provide guidance on template usage
    5. template_edit: Use GPT-4.1 to refine/modify existing content using template
    """

    def __init__(self, blob_storage_service: Optional[BlobStorageService] = None):
        """
        Initialize template processing service

        Args:
            blob_storage_service: Optional blob storage service (will create if not provided)
        """
        # Initialize blob storage service
        if blob_storage_service:
            self.blob_storage = blob_storage_service
        else:
            try:
                self.blob_storage = BlobStorageService()
                logger.info("✓ Blob Storage Service initialized for template processing")
            except Exception as e:
                logger.error(f"Failed to initialize Blob Storage Service: {e}")
                self.blob_storage = None

        # Initialize GPT-4.1 for template processing (deep thinking model)
        try:
            gpt41_provider = OpenAIProvider(api_key=OPENAI_API_KEY, model="gpt-4.1-2025-04-14")
            self.llm_service = LLMService(gpt41_provider)
            logger.info("✓ GPT-4.1 (gpt-4.1-2025-04-14) initialized for template processing")
        except Exception as e:
            logger.error(f"Failed to initialize GPT-4.1 service: {e}")
            self.llm_service = None

    def process_template_request(self,
                                 template_name: str,
                                 template_url: str,
                                 template_intent: str,
                                 user_query: str,
                                 user_data: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Main entry point for template processing

        Args:
            template_name: Name of the template
            template_url: URL to template in blob storage
            template_intent: User intent (file_download|fill_template|template_info|template_question|template_edit)
            user_query: Original user query
            user_data: User-provided data for filling (if intent is fill_template)

        Returns:
            Dict with:
                - answer: Processed result (raw file or LLM response)
                - is_raw_file: True if returning raw template file
                - processing_type: Type of processing performed
                - template_name: Template name
                - template_url: Template URL
                - success: Boolean indicating success
                - error: Error message if failed
        """
        logger.info(f"Processing template request: {template_name}, intent: {template_intent}")

        # Validate blob storage is available
        if not self.blob_storage:
            return self._error_response("Blob storage service not available")

        # Fetch template content from Azure Blob Storage
        template_content = self._fetch_template(template_url)
        if not template_content:
            return self._error_response(f"Template '{template_name}' not found in blob storage")

        # Route based on intent
        if template_intent == "file_download":
            return self._return_raw_file(template_content, template_name, template_url)

        elif template_intent == "fill_template":
            return self._fill_template_with_llm(template_content, template_name, template_url, user_query, user_data)

        elif template_intent == "template_info":
            return self._answer_template_question(template_content, template_name, template_url, user_query, intent_type="info")

        elif template_intent == "template_question":
            return self._answer_template_question(template_content, template_name, template_url, user_query, intent_type="question")

        elif template_intent == "template_edit":
            return self._edit_content_with_template(template_content, template_name, template_url, user_query, user_data)

        else:
            logger.warning(f"Unknown template intent: {template_intent}, defaulting to file_download")
            return self._return_raw_file(template_content, template_name, template_url)

    def _fetch_template(self, template_url: str) -> Optional[str]:
        """
        Fetch template content from Azure Blob Storage

        Args:
            template_url: URL to the template

        Returns:
            Template content as string, or None if not found
        """
        try:
            # Extract blob name from URL
            if template_url.startswith("http://") or template_url.startswith("https://"):
                blob_name = template_url.split('/')[-1]
                blob_name = unquote(blob_name)
            else:
                blob_name = template_url

            logger.info(f"Fetching template blob: {blob_name}")

            # Get content from blob storage
            content = self.blob_storage.get_template_content(blob_name)

            if content:
                logger.info(f"✓ Template fetched successfully ({len(content)} characters)")
                return content
            else:
                logger.warning(f"Template content empty or not found: {blob_name}")
                return None

        except Exception as e:
            logger.error(f"Error fetching template: {e}")
            import traceback
            traceback.print_exc()
            return None

    def _return_raw_file(self, template_content: str, template_name: str, template_url: str) -> Dict[str, Any]:
        """
        Return raw template file without LLM processing

        Args:
            template_content: Template HTML content
            template_name: Template name
            template_url: Template URL

        Returns:
            Response dict with raw file
        """
        logger.info(f"Returning raw template file: {template_name}")

        return {
            'answer': template_content,
            'is_raw_file': True,
            'processing_type': 'file_download',
            'template_name': template_name,
            'template_url': template_url,
            'success': True
        }

    def _fill_template_with_llm(self,
                                template_content: str,
                                template_name: str,
                                template_url: str,
                                user_query: str,
                                user_data: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Use GPT-4.1 to fill template with user-provided data

        Args:
            template_content: Template HTML content
            template_name: Template name
            template_url: Template URL
            user_query: Original user query
            user_data: User-provided data for filling

        Returns:
            Response dict with filled template
        """
        logger.info(f"Filling template with LLM: {template_name}")

        # Validate LLM service is available
        if not self.llm_service:
            return self._error_response("LLM service not available for template filling")

        try:
            # Get prompts for fill_template intent
            system_prompt, user_prompt = get_prompt_for_intent(
                intent="fill_template",
                template_html=template_content,
                user_query=user_query,
                user_data=user_data
            )

            logger.info(f"  Calling GPT-4.1 to fill template...")
            logger.info(f"  User data provided: {list(user_data.keys()) if user_data else 'None'}")

            # Call LLM to fill template
            filled_template = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.2,  # Low temperature for accurate filling
                max_tokens=16000  # High limit for complete templates
            )

            logger.info(f"✓ Template filled successfully ({len(filled_template)} characters)")

            # Check if output contains HTML (expanded detection)
            is_html = ('<html' in filled_template.lower() or
                      '<!doctype' in filled_template.lower() or
                      '<body' in filled_template.lower() or
                      '<head' in filled_template.lower() or
                      '<div' in filled_template.lower() or
                      '<span' in filled_template.lower() or
                      '<h1>' in filled_template.lower() or
                      '<h2>' in filled_template.lower() or
                      '<h3>' in filled_template.lower() or
                      '<h4>' in filled_template.lower() or
                      '<p>' in filled_template.lower() or
                      '<ul>' in filled_template.lower() or
                      '<ol>' in filled_template.lower() or
                      '<li>' in filled_template.lower() or
                      '<table' in filled_template.lower() or
                      '<tr>' in filled_template.lower() or
                      '<td>' in filled_template.lower() or
                      '<br>' in filled_template.lower() or
                      '<br/>' in filled_template.lower() or
                      '<strong>' in filled_template.lower() or
                      '<em>' in filled_template.lower() or
                      '<a href' in filled_template.lower() or
                      '<img' in filled_template.lower())

            return {
                'answer': filled_template,
                'is_raw_file': False,
                'is_html': is_html,
                'processing_type': 'fill_template',
                'template_name': template_name,
                'template_url': template_url,
                'user_data_used': user_data,
                'success': True
            }

        except Exception as e:
            logger.error(f"Error filling template with LLM: {e}")
            import traceback
            traceback.print_exc()
            return self._error_response(f"Failed to fill template: {str(e)}")

    def _answer_template_question(self,
                                  template_content: str,
                                  template_name: str,
                                  template_url: str,
                                  user_query: str,
                                  intent_type: str = "info") -> Dict[str, Any]:
        """
        Use GPT-4.1 to answer questions about template or provide usage guidance

        Args:
            template_content: Template HTML content
            template_name: Template name
            template_url: Template URL
            user_query: User's question
            intent_type: "info" for template_info, "question" for template_question

        Returns:
            Response dict with LLM answer
        """
        intent_label = "template_info" if intent_type == "info" else "template_question"
        logger.info(f"Answering template question ({intent_label}): {template_name}")

        # Validate LLM service is available
        if not self.llm_service:
            return self._error_response("LLM service not available for answering questions")

        try:
            # Get prompts for the specific intent
            system_prompt, user_prompt = get_prompt_for_intent(
                intent=intent_label,
                template_html=template_content,
                user_query=user_query,
                user_data=None
            )

            logger.info(f"  Calling GPT-4.1 to answer question...")

            # Call LLM to answer question
            answer = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.5,  # Moderate temperature for helpful responses
                max_tokens=4000   # Sufficient for detailed explanations
            )

            logger.info(f"✓ Question answered successfully ({len(answer)} characters)")

            return {
                'answer': answer,
                'is_raw_file': False,
                'processing_type': intent_label,
                'template_name': template_name,
                'template_url': template_url,
                'success': True
            }

        except Exception as e:
            logger.error(f"Error answering template question with LLM: {e}")
            import traceback
            traceback.print_exc()
            return self._error_response(f"Failed to answer question: {str(e)}")

    def _edit_content_with_template(self,
                                     template_content: str,
                                     template_name: str,
                                     template_url: str,
                                     user_query: str,
                                     user_data: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Use GPT-4.1 to refine/modify existing content using template as reference

        Args:
            template_content: Template HTML content
            template_name: Template name
            template_url: Template URL
            user_query: Original user query with content to edit
            user_data: User-provided data (existing content to refine)

        Returns:
            Response dict with refined content
        """
        logger.info(f"Editing content with template: {template_name}")

        # Validate LLM service is available
        if not self.llm_service:
            return self._error_response("LLM service not available for template editing")

        try:
            # Get prompts for template_edit intent
            system_prompt, user_prompt = get_prompt_for_intent(
                intent="template_edit",
                template_html=template_content,
                user_query=user_query,
                user_data=user_data
            )

            logger.info(f"  Calling GPT-4.1 to refine content...")
            logger.info(f"  User data provided: {list(user_data.keys()) if user_data else 'None'}")

            # Call LLM to refine content
            refined_content = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.2,  # Low temperature for accurate refinement
                max_tokens=16000  # High limit for complete refined content
            )

            logger.info(f"✓ Content refined successfully ({len(refined_content)} characters)")

            # Check if output contains HTML (expanded detection)
            is_html = ('<html' in refined_content.lower() or
                      '<!doctype' in refined_content.lower() or
                      '<body' in refined_content.lower() or
                      '<head' in refined_content.lower() or
                      '<div' in refined_content.lower() or
                      '<span' in refined_content.lower() or
                      '<h1>' in refined_content.lower() or
                      '<h2>' in refined_content.lower() or
                      '<h3>' in refined_content.lower() or
                      '<h4>' in refined_content.lower() or
                      '<p>' in refined_content.lower() or
                      '<ul>' in refined_content.lower() or
                      '<ol>' in refined_content.lower() or
                      '<li>' in refined_content.lower() or
                      '<table' in refined_content.lower() or
                      '<tr>' in refined_content.lower() or
                      '<td>' in refined_content.lower() or
                      '<br>' in refined_content.lower() or
                      '<br/>' in refined_content.lower() or
                      '<strong>' in refined_content.lower() or
                      '<em>' in refined_content.lower() or
                      '<a href' in refined_content.lower() or
                      '<img' in refined_content.lower())

            return {
                'answer': refined_content,
                'is_raw_file': False,
                'is_html': is_html,
                'processing_type': 'template_edit',
                'template_name': template_name,
                'template_url': template_url,
                'user_data_used': user_data,
                'success': True
            }

        except Exception as e:
            logger.error(f"Error refining content with template: {e}")
            import traceback
            traceback.print_exc()
            return self._error_response(f"Failed to refine content: {str(e)}")

    def _error_response(self, error_message: str) -> Dict[str, Any]:
        """
        Create standardized error response

        Args:
            error_message: Error message

        Returns:
            Error response dict
        """
        logger.error(f"Template processing error: {error_message}")

        return {
            'answer': f"Error processing template: {error_message}",
            'is_raw_file': False,
            'processing_type': 'error',
            'template_name': None,
            'template_url': None,
            'success': False,
            'error': error_message
        }


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_template_processor = None


def get_template_processing_service(blob_storage_service: Optional[BlobStorageService] = None) -> TemplateProcessingService:
    """
    Get or create the template processing service singleton instance.

    Args:
        blob_storage_service: Optional blob storage service

    Returns:
        TemplateProcessingService instance
    """
    global _template_processor
    if _template_processor is None:
        _template_processor = TemplateProcessingService(blob_storage_service)
    return _template_processor
