"""
Notion Webhook Routes for Real-time Updates

Handles incoming webhook events from Notion to trigger incremental sync
and real-time updates to the knowledge base.
"""
import os
import json
import hmac
import hashlib
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
from flask import request, jsonify, Response
from src.rag_knowledge_base.auth.middleware import require_auth
from src.rag_knowledge_base.ingestion_layer.notion_ingestion_service import NotionIngestionService
from src.rag_knowledge_base.ingestion_layer.notion_html_extractor import extract_page_to_html_chunks, extract_page_to_full_html
from src.rag_knowledge_base.services.blob_storage_service import BlobStorageService
from notion_client import Client
from io import BytesIO

logger = logging.getLogger(__name__)

# Try to import template service (may not exist yet)
try:
    from src.rag_knowledge_base.templates.template_service import get_template_service
    TEMPLATE_SERVICE_AVAILABLE = True
except ImportError:
    TEMPLATE_SERVICE_AVAILABLE = False
    logger.warning("Template service not available - will use direct blob storage upload")

# Configure logging to show INFO level and above
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Webhook debug directory removed - no longer saving debug JSON files


class NotionWebhookHandler:
    """Handles Notion webhook events for real-time updates"""
    
    def __init__(self, notion_service: NotionIngestionService, vector_store, embedding_service):
        self.notion_service = notion_service
        self.vector_store = vector_store
        self.embedding_service = embedding_service
        self.webhook_secret = os.getenv("NOTION_WEBHOOK_SECRET")
        
        # Template detection: pages with title starting with "[template]" are templates
        # No environment variable needed - detection is based on page title
        
        # Initialize Notion client for HTML extraction
        notion_api_key = os.getenv("NOTION_API_KEY")
        self.notion_client = Client(auth=notion_api_key) if notion_api_key else None
        
        # Initialize Azure Blob Storage service for template uploads
        try:
            self.blob_storage_service = BlobStorageService()
            logger.info("Azure Blob Storage service initialized for template uploads")
        except Exception as e:
            logger.warning(f"Could not initialize Azure Blob Storage service: {e}")
            self.blob_storage_service = None
        
    def verify_signature(self, payload: bytes, signature: str) -> bool:
        """
        Verify webhook signature using HMAC-SHA256
        
        Args:
            payload: Raw request body
            signature: X-Notion-Signature header value
            
        Returns:
            True if signature is valid
        """
        if not self.webhook_secret:
            logger.warning("No webhook secret configured - skipping signature verification")
            return True
            
        try:
            # Notion uses HMAC-SHA256 with the webhook secret
            expected_signature = hmac.new(
                self.webhook_secret.encode('utf-8'),
                payload,
                hashlib.sha256
            ).hexdigest()
            
            # Compare signatures securely
            return hmac.compare_digest(signature, expected_signature)
        except Exception as e:
            logger.error(f"Error verifying webhook signature: {e}")
            return False
    
    def process_webhook_event(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a Notion webhook event and trigger appropriate actions
        
        Args:
            event_data: Parsed webhook payload
            
        Returns:
            Processing result
        """
        try:
            event_type = event_data.get("type")
            object_type = event_data.get("object")
            
            logger.info(f"Processing Notion webhook: {event_type} for {object_type}")
            
            # Handle different event types correctly
            if event_type == "page.content_updated":
                return self._handle_page_event(event_data, event_type)
            elif event_type == "page.created":
                return self._handle_page_event(event_data, event_type)
            elif event_type == "page.properties_updated":
                # When a page property is updated (e.g., database row), sync the page
                # This is important for template pages with databases
                return self._handle_page_event(event_data, event_type)
            elif event_type == "database.schema_updated":
                return self._handle_database_event(event_data, event_type)
            elif event_type == "database.created":
                return self._handle_database_event(event_data, event_type)
            else:
                logger.warning(f"Unhandled event type: {event_type}")
                return {"status": "ignored", "reason": f"Unhandled event type: {event_type}"}
                
        except Exception as e:
            logger.error(f"Error processing webhook event: {e}")
            return {"status": "error", "message": str(e)}
    
    def _handle_page_event(self, event_data: Dict[str, Any], event_type: str) -> Dict[str, Any]:
        """Handle page-related webhook events"""
        # Notion webhook structure: entity.id is the actual page ID, not event_data.id
        entity = event_data.get("entity", {})
        page_id = None
        if entity and isinstance(entity, dict):
            page_id = entity.get("id")
        
        if not page_id:
            error_msg = f"No page ID found in entity: {entity}"
            logger.error(error_msg)
            return {"status": "error", "message": "No page ID in entity - webhook structure may have changed"}
        
        # Verify we're not using the wrong ID (webhook event ID)
        webhook_event_id = event_data.get("id")
        if page_id == webhook_event_id:
            error_msg = f"Page ID equals webhook event ID - using wrong ID! page_id={page_id}"
            logger.error(error_msg)
            return {"status": "error", "message": "Page ID extraction failed - using webhook event ID instead of page ID"}
        
        logger.info(f"Handling page event: {event_type} for page_id: {page_id}")
        
        # Check parent from webhook data first (faster than API call)
        webhook_data = event_data.get("data", {})
        parent_info = webhook_data.get("parent", {})
        
        if event_type in ["page.content_updated", "page.created", "page.properties_updated"]:
            # For database row updates, we need to pass the database info to help with template detection
            # The parent_info from webhook contains the database ID which we'll use
            logger.debug(f"Processing {event_type} for page {page_id}, parent_info: {parent_info}")
            
            # _sync_page_smart will automatically:
            # 1. Check if this page or any parent is part of a template
            # 2. If so, sync the template root (which updates blob with all children)
            # 3. This works for: template pages, child pages, database rows, nested pages, etc.
            return self._sync_page_smart(page_id, parent_info=parent_info)
        else:
            logger.warning(f"Unhandled page event type: {event_type}")
            return {"status": "ignored", "reason": f"Unhandled page event: {event_type}"}
    
    def _handle_database_event(self, event_data: Dict[str, Any], event_type: str) -> Dict[str, Any]:
        """Handle database-related webhook events"""
        # Notion webhook structure: entity.id is the actual database ID, not event_data.id
        entity = event_data.get("entity", {})
        database_id = entity.get("id") if entity else None
        
        # Fallback to top-level id if entity structure is different (old format)
        if not database_id:
            database_id = event_data.get("id")
        
        if not database_id:
            error_msg = f"No database ID found in event data. Entity: {entity}, Full data: {event_data}"
            print(f"❌ {error_msg}")
            logger.error(error_msg)
            return {"status": "error", "message": "No database ID in event"}
        
        print(f"🗄️  Extracted database_id: {database_id} from entity: {entity}")
        logger.info(f"Handling database event: {event_type} for database_id: {database_id}")
        
        if event_type in ["database.schema_updated", "database.created"]:
            return self._sync_database_smart(database_id)
        else:
            return {"status": "ignored", "reason": f"Unhandled database event: {event_type}"}
    
    def _sync_page_smart(self, page_id: str, parent_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Smart sync a specific page with content hashing and incremental updates
        
        This approach:
        1. Checks if page is a template (uses HTML extraction if so)
        2. Fetches current page content
        3. Computes content hash
        4. Compares with existing content hash
        5. Only updates if content actually changed
        6. Performs incremental chunk updates (deletes old, adds new)
        
        Args:
            page_id: The Notion page ID to sync
            parent_info: Optional parent info from webhook (for faster template detection)
        """
        try:
            logger.info(f"Smart syncing page: {page_id}")
            
            # Check if Notion service is configured
            if not self.notion_service.is_configured():
                error_msg = "Notion service not configured - check NOTION_API_KEY"
                logger.error(error_msg)
                return {"status": "error", "message": error_msg}
            
            # Simple template detection: Check if THIS page's title starts with "[template]"
            # No parent chain traversal - only the page itself
            logger.info(f"Checking if page {page_id} is a template (title check only)")
            is_template = self._is_page_itself_template(page_id)
            
            if is_template:
                logger.info(f"✅ Page {page_id} is a template - syncing as template")
                # This page IS the template - sync it and update blob
                return self._sync_template_page_normal(page_id)
            else:
                logger.info(f"❌ Page {page_id} is NOT a template - using regular markdown extraction")
                # Regular page - sync to Qdrant only (no blob)
                return self._sync_page_to_qdrant(page_id)
            
        except Exception as e:
            error_msg = f"❌ Error smart syncing page {page_id}: {e}"
            print(f"\n{error_msg}")
            logger.error(error_msg, exc_info=True)
            import traceback
            traceback.print_exc()
            return {"status": "error", "message": str(e)}
    
    def _sync_page_to_qdrant(self, page_id: str) -> Dict[str, Any]:
        """
        Sync a page to Qdrant only (no template blob handling)
        This is the regular sync logic for individual pages
        
        Args:
            page_id: The Notion page ID to sync
            
        Returns:
            Sync result with chunks_created, chunks_deleted, etc.
        """
        try:
            # 1. Fetch current page content
            logger.info(f"Fetching documents for page {page_id}...")
            documents = self.notion_service.fetch_documents(page_ids=[page_id])
            if not documents:
                logger.warning(f"No content found for page {page_id}")
                return {"status": "success", "message": f"No content found for page {page_id}", "chunks_created": 0, "chunks_deleted": 0}
            
            logger.info(f"Fetched {len(documents)} document chunks for page {page_id}")
            
            # 2. Compute content hash from all chunks
            all_content = "\n".join([doc.get("content", "") for doc in documents])
            content_hash = hashlib.sha256(all_content.encode('utf-8')).hexdigest()
            
            # 3. Check if content actually changed
            existing_metadata = self._get_existing_metadata(page_id)
            if existing_metadata and existing_metadata.get('content_hash') == content_hash:
                logger.info(f"Page {page_id} unchanged, skipping update")
                return {"status": "success", "message": "No changes detected", "chunks_created": 0, "chunks_deleted": 0}
            
            logger.info(f"Content changed, proceeding with update...")
            
            # 4. Smart chunk comparison and update
            return self._perform_incremental_update(page_id, documents, content_hash)
            
        except Exception as e:
            error_msg = f"❌ Error syncing page {page_id} to Qdrant: {e}"
            logger.error(error_msg, exc_info=True)
            return {"status": "error", "message": str(e), "chunks_created": 0, "chunks_deleted": 0}
    
    def _sync_database_smart(self, database_id: str) -> Dict[str, Any]:
        """
        Smart sync a database with content hashing and incremental updates
        """
        try:
            logger.info(f"Smart syncing database: {database_id}")
            
            # 1. Fetch current database content
            documents = self.notion_service.fetch_documents(database_id=database_id)
            if not documents:
                return {"status": "success", "message": f"No content found for database {database_id}"}
            
            # 2. Compute content hash from all chunks
            all_content = "\n".join([doc.get("content", "") for doc in documents])
            content_hash = hashlib.sha256(all_content.encode('utf-8')).hexdigest()
            
            # 3. Check if content actually changed
            existing_metadata = self._get_existing_metadata_by_database(database_id)
            if existing_metadata and existing_metadata.get('content_hash') == content_hash:
                logger.info(f"Database {database_id} unchanged (hash: {content_hash[:8]}...), skipping")
                return {"status": "success", "message": "No changes detected", "chunks_updated": 0}
            
            # 4. Smart chunk comparison and update
            return self._perform_incremental_database_update(database_id, documents, content_hash)
            
        except Exception as e:
            logger.error(f"Error smart syncing database {database_id}: {e}")
            return {"status": "error", "message": str(e)}
    
    def _is_page_itself_template(self, page_id: str) -> bool:
        """
        Check if THIS page (not parents) has title starting with "[template]"
        Simple check - no parent traversal
        """
        if not self.notion_client:
            return False
        
        try:
            page = self.notion_client.pages.retrieve(page_id=page_id)
            properties = page.get("properties", {})
            
            # Extract title
            page_title = ""
            for prop_name, prop_data in properties.items():
                if prop_data.get("type") == "title":
                    title_array = prop_data.get("title", [])
                    if title_array:
                        page_title = title_array[0].get("plain_text", "")
                        break
            
            # Check if title starts with "[template]"
            if page_title.lower().startswith("[template]"):
                logger.info(f"Page {page_id} is a template (title: '{page_title}')")
                return True
            
            return False
        except Exception as e:
            logger.warning(f"Error checking if page {page_id} is template: {e}")
            return False
    
    def _is_template_page_OLD(self, page_id: str, parent_info: Optional[Dict[str, Any]] = None) -> bool:
        """
        Check if a page is a template by checking if its title starts with "[template]"
        Also checks if the page is a child of a template page
        
        Args:
            page_id: The page ID to check
            parent_info: Optional parent info from webhook (not used in new implementation)
        
        Returns:
            True if page title starts with "[template]" or if it's a child of a template page
        """
        if not self.notion_client:
            logger.warning("Notion client not available - cannot check page title")
            return False
        
        try:
            # Fetch page to get its title
            page = self.notion_client.pages.retrieve(page_id=page_id)
            properties = page.get("properties", {})
            
            # Extract title from page properties
            page_title = ""
            for prop_name, prop_data in properties.items():
                if prop_data.get("type") == "title":
                    title_array = prop_data.get("title", [])
                    if title_array:
                        page_title = title_array[0].get("plain_text", "")
                        break
            
            # Check if title starts with "[template]"
            if page_title.lower().startswith("[template]"):
                logger.info(f"Page {page_id} is a template (title: '{page_title}')")
                return True
            
            # Check if this page is a child of a template page
            parent = page.get("parent", {})
            parent_type = parent.get("type")
            
            if parent_type == "page_id":
                parent_id = parent.get("page_id")
                # Recursively check if parent is a template
                if self._is_template_page(parent_id):
                    logger.info(f"Page {page_id} is a child of template page {parent_id}")
                    return True
            
            return False
            
        except Exception as e:
            logger.warning(f"Error checking if page {page_id} is template: {e}")
            return False
    
    def _get_template_root_page_id(self, page_id: str, parent_info: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """
        Get the root template page ID (the page with [template] in title)
        that this page belongs to.
        
        Traverses up the parent chain (handles pages, databases, etc.) to find
        the template root. This works for:
        - Template pages themselves
        - Child pages of templates
        - Database rows in templates (finds containing page, then checks template)
        - Nested pages at any depth
        
        Args:
            page_id: The page ID to check
            
        Returns:
            The root template page ID if found, None otherwise
        """
        if not self.notion_client:
            return None
        
        try:
            page = self.notion_client.pages.retrieve(page_id=page_id)
            properties = page.get("properties", {})
            
            # Extract title
            page_title = ""
            for prop_name, prop_data in properties.items():
                if prop_data.get("type") == "title":
                    title_array = prop_data.get("title", [])
                    if title_array:
                        page_title = title_array[0].get("plain_text", "")
                        break
            
            # If this page itself is the template root
            if page_title.lower().startswith("[template]"):
                logger.info(f"Found template root: {page_id} (title: '{page_title}')")
                return page_id
            
            # Check parent - handle different parent types
            parent = page.get("parent", {})
            parent_type = parent.get("type")
            
            logger.info(f"📋 Page {page_id} parent type: {parent_type}, parent data: {parent}")
            
            if parent_type == "page_id":
                # Parent is a page - recursively check it
                parent_id = parent.get("page_id")
                logger.info(f"Page {page_id} has page parent {parent_id}, checking for template...")
                return self._get_template_root_page_id(parent_id)
            elif parent_type == "database_id" or parent_type == "database":
                # Parent is a database - find the page containing this database
                # Try all possible key names for database ID
                database_id = parent.get("database_id") or parent.get("id")
                if not database_id:
                    logger.warning(f"Page {page_id} has database parent (type={parent_type}) but no database ID found in {parent}")
                    return None
                
                logger.info(f"🔍 Page {page_id} is a database row in database {database_id}, finding containing page...")
                containing_page_id = self._find_page_containing_database(database_id)
                if containing_page_id:
                    logger.info(f"✅ Found containing page {containing_page_id} for database {database_id}, checking for template...")
                    return self._get_template_root_page_id(containing_page_id)
                else:
                    logger.warning(f"⚠️ Could not find page containing database {database_id} - database may be standalone or parent structure different")
                    return None
            elif parent_type == "block_id":
                # Parent is a block - get the block's parent page
                block_id = parent.get("block_id")
                logger.info(f"Page {page_id} has block parent {block_id}, finding block's page...")
                # Get block to find its page parent
                try:
                    block = self.notion_client.blocks.retrieve(block_id=block_id)
                    block_parent = block.get("parent", {})
                    if block_parent.get("type") == "page_id":
                        block_page_id = block_parent.get("page_id")
                        return self._get_template_root_page_id(block_page_id)
                except Exception as e:
                    logger.warning(f"Error retrieving block {block_id}: {e}")
                    return None
            
            # No parent or unknown parent type - not part of a template
            logger.warning(f"⚠️ Page {page_id} has unknown/unhandled parent type '{parent_type}', parent data: {parent}. Not part of template.")
            return None
            
        except Exception as e:
            logger.warning(f"Error getting template root for page {page_id}: {e}")
            return None
    
    def _find_page_containing_database(self, database_id: str) -> Optional[str]:
        """
        Find the page that contains a given database (as a child_database block)
        
        This method tries multiple strategies:
        1. Check if the database has a direct page parent
        2. Search for pages that contain this database as a child_database block
        
        Args:
            database_id: The database ID to find
            
        Returns:
            The page ID that contains this database, or None if not found
        """
        if not self.notion_client:
            return None
        
        try:
            # Strategy 1: Check if database has a direct page parent
            database = self.notion_client.databases.retrieve(database_id=database_id)
            parent = database.get("parent", {})
            parent_type = parent.get("type")
            
            logger.debug(f"Database {database_id} parent type: {parent_type}, parent data: {parent}")
            
            # If parent is a page, that's our answer
            if parent_type == "page_id":
                parent_page_id = parent.get("page_id")
                logger.info(f"Database {database_id} has direct parent page: {parent_page_id}")
                return parent_page_id
            
            # Strategy 2: If parent is a block, get the block's parent page
            if parent_type == "block_id":
                block_id = parent.get("block_id")
                logger.info(f"Database {database_id} has block parent {block_id}, finding block's page...")
                try:
                    block = self.notion_client.blocks.retrieve(block_id=block_id)
                    block_parent = block.get("parent", {})
                    if block_parent.get("type") == "page_id":
                        block_page_id = block_parent.get("page_id")
                        logger.info(f"Found page {block_page_id} containing database {database_id} via block")
                        return block_page_id
                except Exception as e:
                    logger.warning(f"Error retrieving block {block_id}: {e}")
            
            # Strategy 3: Search for pages containing this database
            # This is expensive, so we'll skip it for now and log a warning
            logger.warning(f"Database {database_id} parent type is '{parent_type}' - cannot directly find containing page. Database may be standalone or embedded differently.")
            return None
            
        except Exception as e:
            logger.error(f"Error finding page containing database {database_id}: {e}", exc_info=True)
            return None
    
    def _get_all_template_children_pages(self, template_root_id: str) -> List[str]:
        """
        Get all child page IDs that belong to a template
        
        Args:
            template_root_id: The root template page ID
            
        Returns:
            List of all child page IDs (including the root)
        """
        if not self.notion_client:
            return []
        
        page_ids = [template_root_id]
        visited = set([template_root_id])
        
        def collect_children(page_id: str):
            try:
                # Get all blocks/children of this page
                has_more = True
                next_cursor = None
                
                while has_more:
                    params = {"block_id": page_id, "page_size": 100}
                    if next_cursor:
                        params["start_cursor"] = next_cursor
                    
                    response = self.notion_client.blocks.children.list(**params)
                    blocks = response.get("results", [])
                    
                    for block in blocks:
                        block_type = block.get("type")
                        
                        # Check for child pages
                        if block_type == "child_page":
                            child_page_id = block.get("id")
                            if child_page_id and child_page_id not in visited:
                                visited.add(child_page_id)
                                page_ids.append(child_page_id)
                                # Recursively collect children of this child page
                                collect_children(child_page_id)
                        
                        # Check for link_to_page
                        elif block_type == "link_to_page":
                            link_data = block.get("link_to_page", {})
                            if link_data.get("type") == "page_id":
                                linked_page_id = link_data.get("page_id")
                                if linked_page_id and linked_page_id not in visited:
                                    visited.add(linked_page_id)
                                    page_ids.append(linked_page_id)
                                    collect_children(linked_page_id)
                    
                    has_more = response.get("has_more", False)
                    next_cursor = response.get("next_cursor")
                    
            except Exception as e:
                logger.warning(f"Error collecting children for page {page_id}: {e}")
        
        collect_children(template_root_id)
        return page_ids
    
    def _sync_template_page_normal(self, page_id: str) -> Dict[str, Any]:
        """
        Sync a template page normally for Qdrant (each page separately, like regular pages)
        Then handle blob upload separately (combining all children)
        
        This method:
        1. Syncs this page to Qdrant normally (markdown extraction, embeddings, etc.)
        2. Handles blob upload separately (combines all template children into one HTML)
        """
        try:
            # First, sync to Qdrant normally (like any other page)
            logger.info(f"Syncing template page {page_id} to Qdrant (normal processing)...")
            
            # Use regular page sync logic
            documents = self.notion_service.fetch_documents(page_ids=[page_id])
            if not documents:
                logger.warning(f"No content found for template page {page_id}")
                return {"status": "success", "message": f"No content found for template page {page_id}"}
            
            logger.info(f"Fetched {len(documents)} document chunks for template page {page_id}")
            
            # Compute content hash
            all_content = "\n".join([doc.get("content", "") for doc in documents])
            content_hash = hashlib.sha256(all_content.encode('utf-8')).hexdigest()
            
            # Check if content changed
            existing_metadata = self._get_existing_metadata(page_id)
            if existing_metadata and existing_metadata.get('content_hash') == content_hash:
                logger.info(f"Template page {page_id} unchanged, skipping Qdrant update")
            else:
                # Perform incremental update to Qdrant
                result = self._perform_incremental_update(page_id, documents, content_hash)
                logger.info(f"✅ Synced template page {page_id} to Qdrant: {result.get('chunks_created', 0)} chunks created")
            
            # Now handle blob upload (combine all template children)
            # Simple check: is THIS page a template?
            if self._is_page_itself_template(page_id):
                logger.info(f"Template root found: {page_id}, handling blob upload...")
                self._upload_template_to_blob(page_id)
            else:
                logger.warning(f"Page {page_id} is not a template - skipping blob upload")
            
            return {
                "status": "success",
                "message": f"Synced template page {page_id} to Qdrant",
                "page_id": page_id,
                "is_template": True
            }
            
        except Exception as e:
            error_msg = f"Error syncing template page {page_id}: {e}"
            logger.error(error_msg, exc_info=True)
            return {"status": "error", "message": str(e)}
    
    def _upload_template_to_blob(self, template_root_id: str) -> bool:
        """
        Upload template to blob storage by combining all children pages into one HTML file.
        Replaces links to child pages with their actual content inline.
        
        Args:
            template_root_id: The root template page ID (with [template] in title)
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if not self.notion_client:
                logger.error("Notion client not available for template blob upload")
                return False
            
            if not self.blob_storage_service:
                logger.error("Blob storage service not available for template upload")
                return False
            
            logger.info(f"Preparing to upload template {template_root_id} to blob storage...")
            
            # Get root page info
            root_page = self.notion_client.pages.retrieve(page_id=template_root_id)
            root_title = self._extract_page_title(root_page)
            
            # Remove [template] prefix from title for blob name
            template_name = root_title.replace("[template]", "").strip()
            if not template_name:
                template_name = "template"
            
            logger.info(f"Template name: {template_name}")
            
            # Build combined HTML document (body content only)
            body_content = self._build_combined_template_html(template_root_id, root_title, visited_pages=set())
            
            if not body_content:
                logger.error(f"Failed to build combined HTML for template {template_root_id}")
                return False
            
            # Wrap in full HTML document with styles
            combined_html = self._wrap_html_document(root_title, body_content)
            
            # Generate blob name
            blob_name = f"{template_name}.html"
            
            # Use template service to upload (this handles both blob storage AND database)
            if TEMPLATE_SERVICE_AVAILABLE:
                logger.info(f"Template service is available, using it for '{template_name}'...")
                try:
                    template_service = get_template_service()
                    logger.info(f"Got template service instance for '{template_name}'")
                    
                    # Convert HTML to bytes for template service
                    html_bytes = BytesIO(combined_html.encode('utf-8'))
                    html_bytes.seek(0)  # Reset to beginning
                    
                    # Check if template already exists
                    logger.info(f"Checking if template '{template_name}' exists in database...")
                    existing_template = template_service.get_template_by_name(template_name)
                    
                    if existing_template:
                        # Update existing template
                        logger.info(f"Template '{template_name}' exists, updating...")
                        updated_template = template_service.update_template_content(
                            template_name=template_name,
                            file_data=html_bytes,
                            original_filename=blob_name,
                            description=f"Auto-synced from Notion template page",
                            version=None  # Keep existing version
                        )
                        logger.info(f"✅ Successfully updated template '{template_name}' in blob storage and database (ID: {updated_template['template_id']})")
                        return True
                    else:
                        # Create new template
                        logger.info(f"Creating new template '{template_name}'...")
                        created_template = template_service.create_template(
                            template_name=template_name,
                            file_data=html_bytes,
                            original_filename=blob_name,
                            description=f"Auto-synced from Notion template page",
                            version="1.0"
                        )
                        logger.info(f"✅ Successfully created template '{template_name}' in blob storage and database (ID: {created_template['template_id']})")
                        return True
                        
                except Exception as e:
                    logger.error(f"Error using template service for '{template_name}': {e}", exc_info=True)
                    # Fallback to direct blob upload
                    logger.warning(f"Falling back to direct blob upload for '{template_name}'")
            else:
                logger.warning(f"Template service not available - using direct blob upload for '{template_name}' (database record will not be created)")
            
            # Fallback: Direct blob upload (if template service not available)
            logger.info(f"Uploading combined template HTML to blob storage: {blob_name}")
            success = self.blob_storage_service.upload_template(
                blob_name=blob_name,
                content=combined_html,
                content_type="text/html"
            )
            
            if success:
                logger.info(f"✅ Successfully uploaded template '{template_name}' to blob storage (database record not created)")
            else:
                logger.error(f"Failed to upload template '{template_name}' to blob storage")
            
            return success
            
        except Exception as e:
            logger.error(f"Error uploading template {template_root_id} to blob storage: {e}", exc_info=True)
            return False
    
    def _extract_page_title(self, page: Dict[str, Any]) -> str:
        """Extract title from Notion page"""
        properties = page.get("properties", {})
        for prop_name, prop_data in properties.items():
            if prop_data.get("type") == "title":
                title_array = prop_data.get("title", [])
                if title_array:
                    return "".join([t.get("plain_text", "") for t in title_array])
        return "Untitled"
    
    def _build_combined_template_html(self, page_id: str, page_title: str, visited_pages: set, depth: int = 0) -> str:
        """
        Build combined HTML by replacing child page links with their actual content.
        
        Args:
            page_id: Current page ID to process
            page_title: Title of the current page
            visited_pages: Set of already visited page IDs (to avoid infinite loops)
            depth: Current depth in the tree (for logging)
            
        Returns:
            Combined HTML string
        """
        if page_id in visited_pages:
            logger.warning(f"{'  ' * depth}Skipping already visited page: {page_id} (title: {page_title})")
            return ""
        
        visited_pages.add(page_id)
        logger.info(f"{'  ' * depth}Building HTML for page '{page_title}' ({page_id}) at depth {depth}")
        
        try:
            # Get all blocks from this page
            blocks = []
            has_more = True
            next_cursor = None
            
            while has_more:
                params = {"block_id": page_id, "page_size": 100}
                if next_cursor:
                    params["start_cursor"] = next_cursor
                
                response = self.notion_client.blocks.children.list(**params)
                page_blocks = response.get("results", [])
                blocks.extend(page_blocks)
                logger.debug(f"{'  ' * depth}Fetched {len(page_blocks)} blocks from page {page_id} (total so far: {len(blocks)})")
                
                has_more = response.get("has_more", False)
                next_cursor = response.get("next_cursor")
            
            logger.info(f"{'  ' * depth}Total blocks fetched for page '{page_title}': {len(blocks)}")
            
            # Build HTML from blocks, replacing child page links with content
            html_parts = []
            
            # Add page title as heading (only for child pages, not root)
            # Root title is added in _wrap_html_document
            if depth > 0:
                html_parts.append(f"<h2>{self._escape_html(page_title)}</h2>\n")
            
            # Process each block
            in_list = False
            list_type = None
            
            for block in blocks:
                block_type = block.get("type")
                
                # Handle child_page blocks - replace with child content
                if block_type == "child_page":
                    child_page_id = block.get("id")
                    if child_page_id:
                        logger.info(f"{'  ' * depth}Replacing child_page link with content: {child_page_id}")
                        # Check if already visited (to avoid infinite loops)
                        if child_page_id in visited_pages:
                            logger.warning(f"{'  ' * depth}Child page {child_page_id} already visited, skipping to avoid loop")
                            # Still show the link text
                            try:
                                child_page = self.notion_client.pages.retrieve(page_id=child_page_id)
                                child_title = self._extract_page_title(child_page)
                                html_parts.append(f"<p><strong>Link to page:</strong> {self._escape_html(child_title)} (already included above)</p>\n")
                            except:
                                html_parts.append(f"<p>Link to page: {child_page_id} (already included)</p>\n")
                        else:
                            # Get child page title
                            try:
                                child_page = self.notion_client.pages.retrieve(page_id=child_page_id)
                                child_title = self._extract_page_title(child_page)
                                logger.info(f"{'  ' * depth}Fetching content for child page '{child_title}' ({child_page_id})")
                                # Recursively get child page content
                                child_html = self._build_combined_template_html(
                                    child_page_id, 
                                    child_title, 
                                    visited_pages, 
                                    depth + 1
                                )
                                if child_html:
                                    logger.info(f"{'  ' * depth}Successfully included {len(child_html)} characters from child page '{child_title}'")
                                    html_parts.append(child_html)
                                else:
                                    logger.warning(f"{'  ' * depth}Child page '{child_title}' returned empty HTML")
                                    html_parts.append(f"<p><strong>Link to page:</strong> {self._escape_html(child_title)} (no content)</p>\n")
                            except Exception as e:
                                logger.error(f"{'  ' * depth}Error processing child page {child_page_id}: {e}", exc_info=True)
                                # Fallback: show link text
                                html_parts.append(f"<p>Link to page: {child_page_id} (error: {str(e)})</p>\n")
                
                # Handle link_to_page blocks - replace with linked page content
                elif block_type == "link_to_page":
                    link_data = block.get("link_to_page", {})
                    if link_data.get("type") == "page_id":
                        linked_page_id = link_data.get("page_id")
                        if linked_page_id:
                            logger.info(f"{'  ' * depth}Replacing link_to_page with content: {linked_page_id}")
                            # Check if already visited
                            if linked_page_id in visited_pages:
                                logger.warning(f"{'  ' * depth}Linked page {linked_page_id} already visited, skipping to avoid loop")
                                try:
                                    linked_page = self.notion_client.pages.retrieve(page_id=linked_page_id)
                                    linked_title = self._extract_page_title(linked_page)
                                    html_parts.append(f"<p><strong>Link to page:</strong> {self._escape_html(linked_title)} (already included above)</p>\n")
                                except:
                                    html_parts.append(f"<p>Link to page: {linked_page_id} (already included)</p>\n")
                            else:
                                # Get linked page title
                                try:
                                    linked_page = self.notion_client.pages.retrieve(page_id=linked_page_id)
                                    linked_title = self._extract_page_title(linked_page)
                                    logger.info(f"{'  ' * depth}Fetching content for linked page '{linked_title}' ({linked_page_id})")
                                    # Recursively get linked page content
                                    linked_html = self._build_combined_template_html(
                                        linked_page_id,
                                        linked_title,
                                        visited_pages,
                                        depth + 1
                                    )
                                    if linked_html:
                                        logger.info(f"{'  ' * depth}Successfully included {len(linked_html)} characters from linked page '{linked_title}'")
                                        html_parts.append(linked_html)
                                    else:
                                        logger.warning(f"{'  ' * depth}Linked page '{linked_title}' returned empty HTML")
                                        html_parts.append(f"<p><strong>Link to page:</strong> {self._escape_html(linked_title)} (no content)</p>\n")
                                except Exception as e:
                                    logger.error(f"{'  ' * depth}Error processing linked page {linked_page_id}: {e}", exc_info=True)
                                    # Fallback: show link
                                    html_parts.append(f"<p>Link to page: {linked_page_id} (error: {str(e)})</p>\n")
                
                # Handle child_database blocks - these should be converted to HTML tables
                elif block_type == "child_database":
                    logger.info(f"{'  ' * depth}Processing child_database block: {block.get('id')}")
                    block_html = self._block_to_html_inline(block, depth)
                    if block_html:
                        html_parts.append(block_html)
                    else:
                        logger.warning(f"{'  ' * depth}child_database block {block.get('id')} returned empty HTML")
                
                # Handle regular blocks - convert to HTML
                else:
                    block_html = self._block_to_html_inline(block, depth)
                    
                    # Handle list items
                    if block_type in ["bulleted_list_item", "numbered_list_item"]:
                        if not in_list:
                            tag = "ul" if block_type == "bulleted_list_item" else "ol"
                            html_parts.append(f"<{tag}>\n")
                            in_list = True
                            list_type = block_type
                        html_parts.append(block_html)
                    else:
                        if in_list:
                            tag = "ul" if list_type == "bulleted_list_item" else "ol"
                            html_parts.append(f"</{tag}>\n")
                            in_list = False
                            list_type = None
                        html_parts.append(block_html)
            
            # Close any open list
            if in_list:
                tag = "ul" if list_type == "bulleted_list_item" else "ol"
                html_parts.append(f"</{tag}>\n")
            
            result_html = "".join(html_parts)
            logger.info(f"{'  ' * depth}Completed building HTML for page '{page_title}': {len(result_html)} characters, {len(html_parts)} HTML parts")
            return result_html
            
        except Exception as e:
            logger.error(f"{'  ' * depth}Error building combined HTML for page {page_id} ('{page_title}'): {e}", exc_info=True)
            return f"<p>Error loading page content: {str(e)}</p>\n"
    
    def _block_to_html_inline(self, block: Dict[str, Any], depth: int = 0) -> str:
        """Convert a Notion block to HTML (inline version, no full document structure)"""
        from src.rag_knowledge_base.ingestion_layer.notion_html_extractor import block_to_html, extract_children_recursive
        
        try:
            block_html = block_to_html(block, self.notion_client)
            
            # Recursively process children (for nested blocks like toggles, etc.)
            if block.get("has_children", False):
                child_html = extract_children_recursive(block.get("id"), self.notion_client)
                block_html += child_html
            
            return block_html
        except Exception as e:
            logger.warning(f"Error converting block to HTML: {e}")
            return ""
    
    def _escape_html(self, text: str) -> str:
        """Escape HTML special characters"""
        return (text
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;")
                .replace("'", "&#39;"))
    
    def _wrap_html_document(self, title: str, body_content: str) -> str:
        """Wrap body content in a complete HTML document with styles"""
        html_parts = []
        html_parts.append("<!DOCTYPE html>")
        html_parts.append("<html><head>")
        html_parts.append("<meta charset='UTF-8'>")
        html_parts.append(f"<title>{self._escape_html(title)}</title>")
        html_parts.append("<style>")
        html_parts.append("""
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            max-width: 900px;
            margin: 0 auto;
            padding: 20px;
            line-height: 1.6;
            color: #333;
        }
        h1 {
            font-size: 2.5em;
            margin-bottom: 0.5em;
            border-bottom: 2px solid #ddd;
            padding-bottom: 0.3em;
        }
        h2 {
            font-size: 2em;
            margin-top: 1.5em;
            margin-bottom: 0.5em;
            border-bottom: 1px solid #eee;
            padding-bottom: 0.2em;
        }
        h3 {
            font-size: 1.5em;
            margin-top: 1.2em;
            margin-bottom: 0.5em;
        }
        p {
            margin: 1em 0;
        }
        ul, ol {
            margin: 1em 0;
            padding-left: 2em;
        }
        li {
            margin: 0.5em 0;
        }
        blockquote {
            border-left: 4px solid #ddd;
            margin: 1em 0;
            padding-left: 1em;
            color: #666;
        }
        code {
            background-color: #f4f4f4;
            padding: 2px 6px;
            border-radius: 3px;
            font-family: "SF Mono", Monaco, "Cascadia Code", "Roboto Mono", Consolas, "Courier New", monospace;
        }
        pre {
            background-color: #f4f4f4;
            padding: 16px;
            border-radius: 6px;
            overflow-x: auto;
        }
        pre code {
            background-color: transparent;
            padding: 0;
        }
        table {
            border-collapse: collapse;
            width: 100%;
            margin: 1em 0;
        }
        th, td {
            border: 1px solid #ddd;
            padding: 8px 12px;
            text-align: left;
        }
        th {
            background-color: #f4f4f4;
            font-weight: bold;
        }
        img {
            max-width: 100%;
            height: auto;
        }
        .callout {
            background-color: #f9f9f9;
            border-left: 4px solid #007bff;
            padding: 12px 16px;
            margin: 1em 0;
        }
        a {
            color: #007bff;
            text-decoration: none;
        }
        a:hover {
            text-decoration: underline;
        }
        """)
        html_parts.append("</style>")
        html_parts.append("</head><body>")
        html_parts.append(f"<h1>{self._escape_html(title)}</h1>")
        html_parts.append(body_content)
        html_parts.append("</body></html>")
        
        return "\n".join(html_parts)
    
    def _get_existing_metadata(self, page_id: str) -> Optional[Dict[str, Any]]:
        """Get existing metadata for a page to check content hash"""
        try:
            if hasattr(self.vector_store, "get_metadata_by_filter"):
                results = self.vector_store.get_metadata_by_filter({
                    "page_id": page_id
                })
                if results:
                    # Return the first result's metadata
                    return results[0] if isinstance(results, list) else results
            return None
        except Exception as e:
            logger.warning(f"Could not get existing metadata for page {page_id}: {e}")
            return None
    
    def _get_existing_metadata_by_database(self, database_id: str) -> Optional[Dict[str, Any]]:
        """Get existing metadata for a database to check content hash"""
        try:
            if hasattr(self.vector_store, "get_metadata_by_filter"):
                results = self.vector_store.get_metadata_by_filter({
                    "source": "notion",
                    "database_id": database_id
                })
                if results:
                    # Return the first result's metadata
                    return results[0] if isinstance(results, list) else results
            return None
        except Exception as e:
            logger.warning(f"Could not get existing metadata for database {database_id}: {e}")
            return None
    
    def _perform_incremental_update(self, page_id: str, documents: List[Dict[str, Any]], content_hash: str) -> Dict[str, Any]:
        """Perform incremental update for a page - deletes old chunks and adds new ones"""
        try:
            logger.info(f"Performing incremental update for page {page_id}")
            
            # Delete existing chunks for this page
            deleted_count = 0
            if hasattr(self.vector_store, "delete_by_filter"):
                logger.info(f"Deleting existing chunks for page {page_id}...")
                # Use only page_id filter since source is stored as "notion:{id}" not just "notion"
                filter_dict = {"page_id": page_id}
                deleted_count = self.vector_store.delete_by_filter(filter_dict)
                logger.info(f"Deleted {deleted_count} existing chunks for page {page_id}")
            else:
                warning_msg = "Vector store does not support delete_by_filter - old chunks may remain"
                print(f"⚠️  {warning_msg}")
                logger.warning(warning_msg)
            
            # Process new content
            chunks = []
            embeddings = []
            metadata_list = []
            
            for doc in documents:
                content = doc.get("content", "").strip()
                if not content:
                    continue
                    
                chunks.append(content)
                metadata = doc.get("metadata", {}).copy()
                metadata["text"] = content
                metadata["document_id"] = doc.get("id")
                metadata["source"] = doc.get("source", f"notion:{doc.get('id')}")
                metadata["content_hash"] = content_hash  # Store hash for future comparison
                
                # CRITICAL: Ensure page_id is set in metadata for proper deletion/filtering
                if "page_id" not in metadata:
                    metadata["page_id"] = page_id
                    logger.warning(f"page_id missing in metadata for doc {doc.get('id')}, setting to {page_id}")
                else:
                    # Ensure it matches the page_id we're syncing
                    if metadata.get("page_id") != page_id:
                        logger.warning(f"page_id mismatch in metadata: {metadata.get('page_id')} != {page_id}, correcting")
                        metadata["page_id"] = page_id
                
                # Log metadata for debugging
                logger.debug(f"Processing chunk for page {page_id}: metadata keys={list(metadata.keys())}")
                metadata_list.append(metadata)
            
            if chunks:
                # Generate embeddings
                logger.info(f"Generating embeddings for {len(chunks)} chunks...")
                chunk_embeddings = self.embedding_service.generate_embeddings_batch(chunks)
                logger.info(f"Generated {len(chunk_embeddings)} embeddings")
                
                # Store in vector database
                logger.info(f"Storing {len(chunks)} chunks in vector database...")
                if hasattr(self.vector_store, "upsert_documents"):
                    chunk_ids = [meta.get("chunk_id", f"chunk_{i}") for i, meta in enumerate(metadata_list)]
                    self.vector_store.upsert_documents(chunk_ids, chunks, chunk_embeddings, metadata_list)
                else:
                    self.vector_store.add_documents(chunks, chunk_embeddings, metadata_list)
                
                logger.info(f"Successfully synced {len(chunks)} chunks for page {page_id} (deleted: {deleted_count}, created: {len(chunks)})")
                
                return {
                    "status": "success", 
                    "message": f"Synced {len(chunks)} chunks for page {page_id}",
                    "chunks_created": len(chunks),
                    "chunks_deleted": deleted_count,
                    "content_hash": content_hash,
                    "page_id": page_id
                }
            else:
                return {"status": "success", "message": f"No valid content found for page {page_id}"}
                
        except Exception as e:
            logger.error(f"Error performing incremental update for page {page_id}: {e}")
            return {"status": "error", "message": str(e)}
    
    def _perform_incremental_database_update(self, database_id: str, documents: List[Dict[str, Any]], content_hash: str) -> Dict[str, Any]:
        """Perform incremental update for a database"""
        try:
            # Delete existing chunks for this database
            deleted_count = 0
            if hasattr(self.vector_store, "delete_by_filter"):
                deleted_count = self.vector_store.delete_by_filter({
                    "source": "notion", 
                    "database_id": database_id
                })
                logger.info(f"Deleted {deleted_count} existing chunks for database {database_id}")
            
            # Process new content
            chunks = []
            embeddings = []
            metadata_list = []
            
            for doc in documents:
                content = doc.get("content", "").strip()
                if not content:
                    continue
                    
                chunks.append(content)
                metadata = doc.get("metadata", {}).copy()
                metadata["text"] = content
                metadata["document_id"] = doc.get("id")
                metadata["source"] = doc.get("source", f"notion:{doc.get('id')}")
                metadata["content_hash"] = content_hash  # Store hash for future comparison
                metadata_list.append(metadata)
            
            if chunks:
                # Generate embeddings
                chunk_embeddings = self.embedding_service.generate_embeddings_batch(chunks)
                
                # Store in vector database
                if hasattr(self.vector_store, "upsert_documents"):
                    chunk_ids = [meta["chunk_id"] for meta in metadata_list]
                    self.vector_store.upsert_documents(chunk_ids, chunks, chunk_embeddings, metadata_list)
                else:
                    self.vector_store.add_documents(chunks, chunk_embeddings, metadata_list)
                
                logger.info(f"Successfully synced {len(chunks)} chunks for database {database_id}")
                return {
                    "status": "success", 
                    "message": f"Synced {len(chunks)} chunks for database {database_id}",
                    "chunks_created": len(chunks),
                    "chunks_deleted": deleted_count,
                    "content_hash": content_hash
                }
            else:
                return {"status": "success", "message": f"No valid content found for database {database_id}"}
                
        except Exception as e:
            logger.error(f"Error performing incremental database update for {database_id}: {e}")
            return {"status": "error", "message": str(e)}
    
    def _sync_page(self, page_id: str) -> Dict[str, Any]:
        """Sync a specific page from Notion"""
        try:
            logger.info(f"Syncing page: {page_id}")
            
            # Delete existing chunks for this page
            if hasattr(self.vector_store, "delete_by_filter"):
                deleted_count = self.vector_store.delete_by_filter({
                    "source": "notion", 
                    "page_id": page_id
                })
                logger.info(f"Deleted {deleted_count} existing chunks for page {page_id}")
            
            # Fetch and process the page
            documents = self.notion_service.fetch_documents(page_ids=[page_id])
            
            if not documents:
                return {"status": "success", "message": f"No content found for page {page_id}"}
            
            # Generate embeddings and store
            chunks = []
            embeddings = []
            metadata_list = []
            
            for doc in documents:
                content = doc.get("content", "").strip()
                if not content:
                    continue
                    
                chunks.append(content)
                metadata = doc.get("metadata", {}).copy()
                metadata["text"] = content
                metadata["document_id"] = doc.get("id")
                metadata["source"] = doc.get("source", f"notion:{doc.get('id')}")
                metadata_list.append(metadata)
            
            if chunks:
                # Generate embeddings
                chunk_embeddings = self.embedding_service.generate_embeddings_batch(chunks)
                
                # Store in vector database
                if hasattr(self.vector_store, "upsert_documents"):
                    chunk_ids = [meta["chunk_id"] for meta in metadata_list]
                    self.vector_store.upsert_documents(chunk_ids, chunks, chunk_embeddings, metadata_list)
                else:
                    self.vector_store.add_documents(chunks, chunk_embeddings, metadata_list)
                
                logger.info(f"Successfully synced {len(chunks)} chunks for page {page_id}")
                return {
                    "status": "success", 
                    "message": f"Synced {len(chunks)} chunks for page {page_id}",
                    "chunks_created": len(chunks)
                }
            else:
                return {"status": "success", "message": f"No valid content found for page {page_id}"}
                
        except Exception as e:
            logger.error(f"Error syncing page {page_id}: {e}")
            return {"status": "error", "message": str(e)}
    
    def _sync_database(self, database_id: str) -> Dict[str, Any]:
        """Sync all pages from a database"""
        try:
            logger.info(f"Syncing database: {database_id}")
            
            # Delete existing chunks for this database
            if hasattr(self.vector_store, "delete_by_filter"):
                deleted_count = self.vector_store.delete_by_filter({
                    "source": "notion", 
                    "database_id": database_id
                })
                logger.info(f"Deleted {deleted_count} existing chunks for database {database_id}")
            
            # Fetch and process all pages in the database
            documents = self.notion_service.fetch_documents(database_id=database_id)
            
            if not documents:
                return {"status": "success", "message": f"No content found for database {database_id}"}
            
            # Generate embeddings and store
            chunks = []
            embeddings = []
            metadata_list = []
            
            for doc in documents:
                content = doc.get("content", "").strip()
                if not content:
                    continue
                    
                chunks.append(content)
                metadata = doc.get("metadata", {}).copy()
                metadata["text"] = content
                metadata["document_id"] = doc.get("id")
                metadata["source"] = doc.get("source", f"notion:{doc.get('id')}")
                metadata_list.append(metadata)
            
            if chunks:
                # Generate embeddings
                chunk_embeddings = self.embedding_service.generate_embeddings_batch(chunks)
                
                # Store in vector database
                if hasattr(self.vector_store, "upsert_documents"):
                    chunk_ids = [meta["chunk_id"] for meta in metadata_list]
                    self.vector_store.upsert_documents(chunk_ids, chunks, chunk_embeddings, metadata_list)
                else:
                    self.vector_store.add_documents(chunks, chunk_embeddings, metadata_list)
                
                logger.info(f"Successfully synced {len(chunks)} chunks for database {database_id}")
                return {
                    "status": "success", 
                    "message": f"Synced {len(chunks)} chunks for database {database_id}",
                    "chunks_created": len(chunks)
                }
            else:
                return {"status": "success", "message": f"No valid content found for database {database_id}"}
                
        except Exception as e:
            logger.error(f"Error syncing database {database_id}: {e}")
            return {"status": "error", "message": str(e)}


def register_webhook_routes(app, rag_processor):
    """Register webhook routes with the Flask app"""
    
    print("\n" + "="*80)
    print("🔧 REGISTERING WEBHOOK ROUTES")
    print("="*80)
    
    # Initialize webhook handler
    notion_service = NotionIngestionService()
    webhook_handler = NotionWebhookHandler(
        notion_service=notion_service,
        vector_store=rag_processor.vector_store,
        embedding_service=rag_processor.embedding_service
    )
    
    print("✅ Webhook handler initialized")
    print("✅ Registering /webhook/notion route...")
    
    @app.route('/webhook/notion', methods=['GET', 'POST'])
    def handle_notion_webhook():
        """
        Handle incoming Notion webhook events AND verification

        This is the SINGLE endpoint that Notion expects for:
        1. Initial verification (receives verification_token)
        2. Real-time webhook events (receives page/database updates)

        Notion sends both types of requests to the SAME URL.
        """
        logger.info(f"Webhook route called: {request.method} {request.path}")
        
        try:
            # Handle GET requests (health check or browser access)
            if request.method == 'GET':
                logger.info("GET request to /webhook/notion - returning status")
                result = jsonify({
                    "status": "ok",
                    "message": "Webhook endpoint is active",
                    "methods": ["POST"],
                    "endpoint": "/webhook/notion"
                })
                print("✅ Returning GET response")
                return result, 200
            
            # Get raw payload
            payload = request.get_data()
            logger.info(f"📥 WEBHOOK REQUEST RECEIVED: Method={request.method}, URL={request.url}, Remote={request.remote_addr}, Payload size={len(payload)} bytes")

            # Parse JSON payload first to check if it's verification
            try:
                event_data = json.loads(payload.decode('utf-8'))
                entity_id = event_data.get('entity', {}).get('id') if event_data.get('entity') else None
                logger.info(f"Received webhook event: type={event_data.get('type')}, entity_id={entity_id}")
            except json.JSONDecodeError as e:
                error_msg = f"Invalid JSON payload: {e}"
                print(f"❌ {error_msg}")
                logger.error(error_msg)
                return jsonify({"error": "Invalid JSON payload"}), 400

            # Check if this is a verification request
            verification_token = event_data.get('verification_token')
            if verification_token:
                # This is a verification request from Notion
                logger.info("=" * 60)
                logger.info("🔑 NOTION WEBHOOK VERIFICATION TOKEN RECEIVED")
                logger.info("=" * 60)
                logger.info(f"Verification Token: {verification_token}")

                # Save token to file for easy retrieval
                token_file = "notion_webhook_verification_token.txt"
                try:
                    with open(token_file, 'w') as f:
                        f.write(f"Notion Webhook Verification Token\n")
                        f.write(f"Generated: {datetime.now().isoformat()}\n")
                        f.write(f"Token: {verification_token}\n")
                        f.write(f"\nNext Steps:\n")
                        f.write(f"1. Copy the token above\n")
                        f.write(f"2. Go to your Notion integration settings\n")
                        f.write(f"3. Paste the token into the webhook verification field\n")
                        f.write(f"4. Click 'Verify' to activate the webhook\n")
                    logger.info(f"Token saved to: {token_file}")
                except Exception as e:
                    logger.error(f"Failed to save verification token to file: {e}")

                logger.info("=" * 60)
                logger.info("📋 NEXT STEPS:")
                logger.info("1. Copy the verification token above")
                logger.info("2. Go to your Notion integration settings")
                logger.info("3. Paste the token into the webhook verification field")
                logger.info("4. Click 'Verify' to activate the webhook")
                logger.info("=" * 60)

                # Return the token in response
                return jsonify({
                    "verification_token": verification_token,
                    "message": "Verification token received! Copy this token and paste it into the Notion integration UI to complete webhook setup.",
                    "token_saved_to": token_file,
                    "next_steps": [
                        "Copy the verification_token above",
                        "Go to your Notion integration settings",
                        "Paste the token into the webhook verification field",
                        "Click 'Verify' to activate the webhook"
                    ]
                }), 200

            # This is a regular webhook event, not verification
            # Verify signature if secret is configured
            signature = request.headers.get('X-Notion-Signature', '')
            if not webhook_handler.verify_signature(payload, signature):
                error_msg = "Invalid webhook signature"
                print(f"⚠️  {error_msg}")
                logger.warning(error_msg)
                return jsonify({"error": "Invalid signature"}), 401

            # Log event details
            entity_id = event_data.get('entity', {}).get('id') if event_data.get('entity') else None
            logger.info(f"Webhook event received: type={event_data.get('type')}, entity_id={entity_id}")

            # Process the webhook event
            logger.info("Processing webhook event...")
            result = webhook_handler.process_webhook_event(event_data)

            # Log the result
            logger.info(f"Webhook processing result: status={result.get('status')}, message={result.get('message')}, chunks_deleted={result.get('chunks_deleted', 0)}, chunks_created={result.get('chunks_created', 0)}")

            return jsonify(result), 200

        except Exception as e:
            error_msg = f"Error handling Notion webhook: {e}"
            logger.error(error_msg, exc_info=True)
            return jsonify({"error": "Internal server error", "details": str(e)}), 500
    
    @app.route('/webhook/test', methods=['GET', 'POST'])
    def test_webhook():
        """Simple test endpoint to verify ngrok is working"""
        print("\n" + "="*80)
        print("🧪 TEST WEBHOOK ENDPOINT CALLED!")
        print(f"Method: {request.method}")
        print(f"URL: {request.url}")
        print(f"Headers: {dict(request.headers)}")
        print("="*80)
        import sys
        sys.stdout.flush()
        return jsonify({
            "status": "ok",
            "message": "Test webhook endpoint is working!",
            "method": request.method,
            "timestamp": datetime.now().isoformat()
        }), 200
    
    @app.route('/webhook/notion/verify', methods=['POST'])
    def verify_notion_webhook():
        """
        Handle Notion webhook verification
        
        This is a SEPARATE endpoint from the main webhook endpoint.
        
        Process:
        1. Notion sends verification request to this endpoint
        2. You copy the verification_token from the response
        3. You paste it into the Notion integration UI
        4. Webhook becomes active and starts sending real events to /webhook/notion
        """
        try:
            # Notion sends verification token in POST body
            data = request.get_json() or {}
            verification_token = data.get('verification_token')
            
            if verification_token:
                # Save token to file for easy retrieval
                token_file = "notion_webhook_verification_token.txt"
                try:
                    with open(token_file, 'w') as f:
                        f.write(f"Notion Webhook Verification Token\n")
                        f.write(f"Generated: {datetime.now().isoformat()}\n")
                        f.write(f"Token: {verification_token}\n")
                        f.write(f"\nNext Steps:\n")
                        f.write(f"1. Copy the token above\n")
                        f.write(f"2. Go to your Notion integration settings\n")
                        f.write(f"3. Paste the token into the webhook verification field\n")
                        f.write(f"4. Click 'Verify' to activate the webhook\n")
                    logger.info(f"Verification token saved to: {token_file}")
                except Exception as e:
                    logger.error(f"Failed to save verification token to file: {e}")
                
                # Log the token clearly
                logger.info("=" * 60)
                logger.info("🔑 NOTION WEBHOOK VERIFICATION TOKEN RECEIVED")
                logger.info("=" * 60)
                logger.info(f"Verification Token: {verification_token}")
                logger.info(f"Token saved to: {token_file}")
                logger.info("=" * 60)
                logger.info("📋 NEXT STEPS:")
                logger.info("1. Copy the verification token above")
                logger.info("2. Go to your Notion integration settings")
                logger.info("3. Paste the token into the webhook verification field")
                logger.info("4. Click 'Verify' to activate the webhook")
                logger.info("=" * 60)
                
                return jsonify({
                    "verification_token": verification_token,
                    "message": "Verification token received! Copy this token and paste it into the Notion integration UI to complete webhook setup.",
                    "token_saved_to": token_file,
                    "next_steps": [
                        "Copy the verification_token above",
                        "Go to your Notion integration settings",
                        "Paste the token into the webhook verification field", 
                        "Click 'Verify' to activate the webhook"
                    ]
                }), 200
            else:
                logger.warning("No verification token provided in webhook verification request")
                return jsonify({"error": "No verification token provided"}), 400
                    
        except Exception as e:
            logger.error(f"Error handling webhook verification: {e}")
            return jsonify({"error": "Internal server error"}), 500
    
    @app.route('/webhook/notion/status', methods=['GET'])
    @require_auth
    def webhook_status():
        """
        Get webhook configuration status (Protected)
        
        Returns information about webhook setup and recent activity.
        """
        try:
            status = {
                "webhook_configured": bool(webhook_handler.webhook_secret),
                "notion_configured": notion_service.is_configured(),
                "webhook_secret_configured": bool(os.getenv("NOTION_WEBHOOK_SECRET")),
                "notion_token_configured": bool(os.getenv("NOTION_API_KEY")),
                "endpoints": {
                    "webhook_url": "/webhook/notion",
                    "verification_url": "/webhook/notion/verify",
                    "status_url": "/webhook/notion/status",
                    "get_token_url": "/webhook/notion/get-token"
                },
                "supported_events": [
                    "page.content_updated",
                    "page.created", 
                    "database.schema_updated",
                    "database.created"
                ]
            }
            
            return jsonify(status), 200
            
        except Exception as e:
            logger.error(f"Error getting webhook status: {e}")
            return jsonify({"error": "Internal server error"}), 500
    
    @app.route('/webhook/notion/get-token', methods=['GET'])
    @require_auth
    def get_verification_token():
        """
        Get the verification token from the saved file (Protected)
        
        This endpoint retrieves the verification token that was saved
        when Notion sent the webhook verification request.
        """
        try:
            token_file = "notion_webhook_verification_token.txt"
            
            if not os.path.exists(token_file):
                return jsonify({
                    "status": "not_found",
                    "message": "No verification token file found",
                    "instructions": [
                        "1. Create a webhook subscription in Notion",
                        "2. Notion will send a verification request",
                        "3. The token will be automatically saved",
                        "4. Then use this endpoint to retrieve it"
                    ]
                }), 404
            
            # Read the token file
            with open(token_file, 'r') as f:
                content = f.read()
            
            # Extract just the token for easy copying
            lines = content.split('\n')
            token = None
            for line in lines:
                if line.startswith('Token: '):
                    token = line.replace('Token: ', '').strip()
                    break
            
            if not token:
                return jsonify({
                    "status": "error",
                    "message": "Could not extract token from file"
                }), 500
            
            return jsonify({
                "status": "success",
                "verification_token": token,
                "message": "Verification token retrieved successfully",
                "next_steps": [
                    "1. Copy the verification_token above",
                    "2. Go to https://www.notion.so/my-integrations",
                    "3. Select your integration",
                    "4. Go to 'Webhooks' tab",
                    "5. Paste the token in the verification field",
                    "6. Click 'Verify' to activate the webhook"
                ],
                "full_content": content
            }), 200
            
        except Exception as e:
            logger.error(f"Error getting verification token: {e}")
            return jsonify({
                "status": "error",
                "message": f"Failed to retrieve verification token: {str(e)}"
            }), 500
