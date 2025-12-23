"""API routes for template management."""

import logging
from io import BytesIO
import os
from flask import Blueprint, request, jsonify
from werkzeug.datastructures import FileStorage

from src.rag_knowledge_base.templates.template_service import get_template_service
from src.rag_knowledge_base.templates.notion_to_template_service import NotionToTemplateService
from src.rag_knowledge_base.auth.middleware import require_auth

logger = logging.getLogger(__name__)

# Create blueprint
template_bp = Blueprint('templates', __name__, url_prefix='/api/templates')


@template_bp.route('', methods=['POST'])
@require_auth
def create_template():
    """
    Create a new template.

    Expected multipart/form-data:
        - template_name: str (required)
        - file: FileStorage (required)
        - description: str (optional)
        - version: str (optional, default: "1.0")

    Returns:
        JSON response with created template data
    """
    try:
        # Validate request
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400

        file: FileStorage = request.files['file']

        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        template_name = request.form.get('template_name')
        if not template_name:
            return jsonify({'error': 'template_name is required'}), 400

        description = request.form.get('description')
        version = request.form.get('version', '1.0')

        # Get service
        service = get_template_service()

        # Check if template already exists
        existing_template = service.get_template_by_name(template_name)
        if existing_template:
            return jsonify({
                'error': f"Template '{template_name}' already exists",
                'template_id': existing_template['template_id']
            }), 409

        # Create template
        template_data = service.create_template(
            template_name=template_name,
            file_data=file.stream,
            original_filename=file.filename,
            description=description,
            version=version
        )

        return jsonify({
            'message': 'Template created successfully',
            'template': template_data
        }), 201

    except ValueError as e:
        logger.warning(f"Validation error creating template: {e}")
        return jsonify({'error': str(e)}), 400

    except Exception as e:
        logger.error(f"Error creating template: {e}")
        return jsonify({'error': 'Failed to create template', 'details': str(e)}), 500


@template_bp.route('', methods=['GET'])
@require_auth
def list_templates():
    """
    List all templates with pagination.

    Query parameters:
        - skip: int (default: 0)
        - limit: int (default: 100)

    Returns:
        JSON response with list of templates
    """
    try:
        skip = int(request.args.get('skip', 0))
        limit = int(request.args.get('limit', 100))

        # Validate pagination
        if skip < 0:
            return jsonify({'error': 'skip must be non-negative'}), 400

        if limit < 1 or limit > 1000:
            return jsonify({'error': 'limit must be between 1 and 1000'}), 400

        # Get service
        service = get_template_service()

        # List templates
        templates = service.list_templates(skip=skip, limit=limit)

        return jsonify({
            'templates': templates,
            'count': len(templates),
            'skip': skip,
            'limit': limit
        }), 200

    except Exception as e:
        logger.error(f"Error listing templates: {e}")
        return jsonify({'error': 'Failed to list templates', 'details': str(e)}), 500


@template_bp.route('/<int:template_id>', methods=['GET'])
@require_auth
def get_template(template_id: int):
    """
    Get a specific template by ID.

    Args:
        template_id: Template ID

    Returns:
        JSON response with template data
    """
    try:
        # Get service
        service = get_template_service()

        # Get template
        template = service.get_template(template_id)

        if not template:
            return jsonify({'error': f'Template with ID {template_id} not found'}), 404

        return jsonify({'template': template}), 200

    except Exception as e:
        logger.error(f"Error retrieving template {template_id}: {e}")
        return jsonify({'error': 'Failed to retrieve template', 'details': str(e)}), 500


@template_bp.route('/by-name/<string:template_name>', methods=['GET'])
@require_auth
def get_template_by_name(template_name: str):
    """
    Get a specific template by name.

    Args:
        template_name: Template name

    Returns:
        JSON response with template data
    """
    try:
        # Get service
        service = get_template_service()

        # Get template
        template = service.get_template_by_name(template_name)

        if not template:
            return jsonify({'error': f'Template with name "{template_name}" not found'}), 404

        return jsonify({'template': template}), 200

    except Exception as e:
        logger.error(f"Error retrieving template '{template_name}': {e}")
        return jsonify({'error': 'Failed to retrieve template', 'details': str(e)}), 500


@template_bp.route('/<int:template_id>', methods=['PUT'])
@require_auth
def update_template(template_id: int):
    """
    Update an existing template.

    Expected multipart/form-data or JSON:
        - template_name: str (optional)
        - file: FileStorage (optional)
        - description: str (optional)
        - version: str (optional)

    Args:
        template_id: Template ID

    Returns:
        JSON response with updated template data
    """
    try:
        # Get service
        service = get_template_service()

        # Check if template exists
        existing_template = service.get_template(template_id)
        if not existing_template:
            return jsonify({'error': f'Template with ID {template_id} not found'}), 404

        # Extract data from request
        template_name = None
        description = None
        version = None
        file_data = None
        original_filename = None

        # Handle multipart/form-data
        if request.files:
            if 'file' in request.files:
                file: FileStorage = request.files['file']
                if file.filename != '':
                    file_data = file.stream
                    original_filename = file.filename

            template_name = request.form.get('template_name')
            description = request.form.get('description')
            version = request.form.get('version')

        # Handle JSON
        elif request.is_json:
            data = request.get_json()
            template_name = data.get('template_name')
            description = data.get('description')
            version = data.get('version')

        # Update template
        updated_template = service.update_template(
            template_id=template_id,
            template_name=template_name,
            file_data=file_data,
            original_filename=original_filename,
            description=description,
            version=version
        )

        return jsonify({
            'message': 'Template updated successfully',
            'template': updated_template
        }), 200

    except ValueError as e:
        logger.warning(f"Validation error updating template {template_id}: {e}")
        return jsonify({'error': str(e)}), 400

    except Exception as e:
        logger.error(f"Error updating template {template_id}: {e}")
        return jsonify({'error': 'Failed to update template', 'details': str(e)}), 500


@template_bp.route('/<int:template_id>', methods=['DELETE'])
@require_auth
def delete_template(template_id: int):
    """
    Delete a template from both database and blob storage.

    Args:
        template_id: Template ID

    Returns:
        JSON response confirming deletion
    """
    try:
        # Get service
        service = get_template_service()

        # Delete template
        service.delete_template(template_id)

        return jsonify({
            'message': f'Template {template_id} deleted successfully'
        }), 200

    except ValueError as e:
        logger.warning(f"Validation error deleting template {template_id}: {e}")
        return jsonify({'error': str(e)}), 404

    except Exception as e:
        logger.error(f"Error deleting template {template_id}: {e}")
        return jsonify({'error': 'Failed to delete template', 'details': str(e)}), 500


@template_bp.route('/<int:template_id>/content', methods=['GET'])
@require_auth
def get_template_content(template_id: int):
    """
    Get the actual content of a template file from blob storage.

    Args:
        template_id: Template ID

    Returns:
        JSON response with template content
    """
    try:
        # Get service
        service = get_template_service()

        # Get template content
        content = service.get_template_content(template_id)

        if content is None:
            return jsonify({'error': f'Template content for ID {template_id} not found'}), 404

        return jsonify({
            'template_id': template_id,
            'content': content
        }), 200

    except Exception as e:
        logger.error(f"Error retrieving template content for ID {template_id}: {e}")
        return jsonify({'error': 'Failed to retrieve template content', 'details': str(e)}), 500


@template_bp.route('/health', methods=['GET'])
def health_check():
    """
    Health check endpoint for template service.

    Returns:
        JSON response with service status
    """
    try:
        service = get_template_service()
        return jsonify({
            'status': 'healthy',
            'service': 'template_management',
            'blob_container': service.blob_service.container_name
        }), 200

    except Exception as e:
        logger.error(f"Template service health check failed: {e}")
        return jsonify({
            'status': 'unhealthy',
            'error': str(e)
        }), 500


@template_bp.route('/import-from-notion', methods=['POST'])
@require_auth
def import_from_notion():
    """
    Import templates from a Notion page or database.

    - If a database ID is provided, queries all pages within the database
    - If a page ID is provided, traverses the page hierarchy
    - Converts all leaf pages (pages without children) to HTML templates

    Expected JSON body:
        - notion_token: str (optional) - Notion API token (uses NOTION_API_KEY env var if not provided)

    Returns:
        JSON response with import statistics and created templates
    """
    try:
        # Hardcoded page/database ID - Update this value to change the root page or database
        NOTION_ROOT_ID = "28ae9d47-df05-816f-ba28-cb3936d366f4"

        # Validate request - use silent=True to handle empty body gracefully
        data = request.get_json(silent=True) or {}

        # Get optional Notion token
        notion_token = data.get('notion_token') if data else None
        notion_token = os.getenv('NOTION_API_KEY')

        logger.info(f"Starting Notion import for ID: {NOTION_ROOT_ID}")

        # Initialize Notion service
        try:
            notion_service = NotionToTemplateService(notion_token=notion_token)
        except ValueError as e:
            return jsonify({'error': str(e)}), 400

        # Convert Notion pages/database to HTML templates
        conversion_stats = notion_service.convert_page_to_templates(NOTION_ROOT_ID)

        # Get template service
        template_service = get_template_service()

        # Upload each template to blob storage and database
        uploaded_templates = []
        updated_templates = []
        skipped_templates = []
        deleted_templates = []
        upload_errors = []

        # Track which template names exist in Notion (for deletion detection)
        notion_template_names = set()

        for template_data in conversion_stats.get('templates', []):
            try:
                template_name = template_data['title']
                html_content = template_data['html_content']

                # Track this template name as existing in Notion
                notion_template_names.add(template_name)

                # Check if template already exists
                existing_template = template_service.get_template_by_name(template_name)
                if existing_template:
                    # Check if content has changed
                    content_changed = template_service.has_content_changed(template_name, html_content)

                    if content_changed:
                        logger.info(f"Template '{template_name}' content has changed in Notion, updating blob storage")

                        # Convert HTML content to bytes
                        html_bytes = BytesIO(html_content.encode('utf-8'))

                        # Generate filename
                        filename = f"{template_name}.html"

                        # Update template content (delete old blob and create new one)
                        updated_template = template_service.update_template_content(
                            template_name=template_name,
                            file_data=html_bytes,
                            original_filename=filename,
                            description=template_data.get('description', ''),
                            version=template_data.get('version', '1.0')
                        )

                        updated_templates.append({
                            'template_id': updated_template['template_id'],
                            'template_name': updated_template['template_name'],
                            'notion_page_id': template_data['page_id'],
                            'source_url': template_data.get('source_url', ''),
                            'content_changed': True
                        })

                        logger.info(f"Updated template: {template_name} (ID: {updated_template['template_id']})")
                    else:
                        logger.info(f"Template '{template_name}' already exists with identical content (ID: {existing_template['template_id']}), skipping")
                        skipped_templates.append({
                            'template_id': existing_template['template_id'],
                            'template_name': template_name,
                            'notion_page_id': template_data['page_id'],
                            'reason': 'Template already exists in blob storage with identical content'
                        })
                    continue

                # Convert HTML content to bytes
                html_bytes = BytesIO(html_content.encode('utf-8'))

                # Generate filename
                filename = f"{template_name}.html"

                # Upload to blob storage and save to database
                created_template = template_service.create_template(
                    template_name=template_name,
                    file_data=html_bytes,
                    original_filename=filename,
                    description=template_data.get('description', ''),
                    version=template_data.get('version', '1.0')
                )

                uploaded_templates.append({
                    'template_id': created_template['template_id'],
                    'template_name': created_template['template_name'],
                    'notion_page_id': template_data['page_id'],
                    'source_url': template_data.get('source_url', ''),
                    'content_changed': False
                })

                logger.info(f"Uploaded template: {template_name} (ID: {created_template['template_id']})")

            except Exception as e:
                error_msg = f"Error uploading template '{template_data['title']}': {str(e)}"
                logger.error(error_msg)
                upload_errors.append({
                    'template_name': template_data['title'],
                    'notion_page_id': template_data['page_id'],
                    'error': str(e)
                })

        # Detect and delete templates that exist in blob but not in Notion
        try:
            logger.info("Checking for templates deleted from Notion...")
            # Get all existing templates from database
            all_existing_templates = template_service.list_templates(skip=0, limit=1000)

            for existing_template in all_existing_templates:
                existing_name = existing_template['template_name']

                # If template exists in blob but not in Notion, delete it
                if existing_name not in notion_template_names:
                    logger.info(f"Template '{existing_name}' was deleted from Notion, removing from blob storage and database")

                    try:
                        template_service.delete_template(existing_template['template_id'])
                        deleted_templates.append({
                            'template_id': existing_template['template_id'],
                            'template_name': existing_name,
                            'reason': 'Template no longer exists in Notion'
                        })
                        logger.info(f"Successfully deleted template '{existing_name}' (ID: {existing_template['template_id']})")
                    except Exception as delete_error:
                        error_msg = f"Error deleting template '{existing_name}': {str(delete_error)}"
                        logger.error(error_msg)
                        upload_errors.append({
                            'template_name': existing_name,
                            'error': str(delete_error),
                            'operation': 'delete'
                        })
        except Exception as e:
            logger.error(f"Error during deletion detection: {e}")
            upload_errors.append({
                'error': f"Failed to check for deleted templates: {str(e)}",
                'operation': 'deletion_detection'
            })

        # Prepare response
        response_data = {
            'message': 'Notion import completed',
            'statistics': {
                'pages_scanned': conversion_stats['pages_scanned'],
                'templates_created': len(uploaded_templates),
                'templates_updated': len(updated_templates),
                'templates_deleted': len(deleted_templates),
                'templates_skipped_duplicate': len(skipped_templates),
                'templates_skipped_other': conversion_stats.get('templates_skipped', 0),
                'upload_errors': len(upload_errors)
            },
            'templates': uploaded_templates
        }

        # Add updated templates if any
        if updated_templates:
            response_data['updated_templates'] = updated_templates

        # Add deleted templates if any
        if deleted_templates:
            response_data['deleted_templates'] = deleted_templates

        # Add skipped templates if any
        if skipped_templates:
            response_data['skipped_templates'] = skipped_templates

        # Add errors if any
        if upload_errors:
            response_data['upload_errors'] = upload_errors

        if conversion_stats.get('errors'):
            response_data['conversion_errors'] = conversion_stats['errors']

        # Determine status code
        if uploaded_templates or updated_templates:
            status_code = 201 if uploaded_templates else 200  # Created if new templates, OK if only updates
        elif upload_errors or conversion_stats.get('errors'):
            status_code = 207  # Multi-Status (partial success)
        else:
            status_code = 200  # OK (no templates created but no errors)

        return jsonify(response_data), status_code

    except ValueError as e:
        logger.warning(f"Validation error in Notion import: {e}")
        return jsonify({'error': str(e)}), 400

    except Exception as e:
        logger.error(f"Error importing from Notion: {e}", exc_info=True)
        return jsonify({
            'error': 'Failed to import from Notion',
            'details': str(e)
        }), 500
