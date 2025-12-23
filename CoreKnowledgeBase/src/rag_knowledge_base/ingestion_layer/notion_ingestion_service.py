"""
Notion Ingestion Service Implementation (Production Quality)

Implements the DocumentSource interface for Notion integration with:
- Full pagination support for all API calls
- Deep recursive block traversal
- Proper table extraction
- Child database handling
- Rich property preservation
- Rate limiting & exponential backoff
- Incremental sync support
- Smart chunking by sections/tables
- Safe re-ingestion with targeted deletion
"""
from src.rag_knowledge_base.ingestion_layer.ingestion_service_interface import DocumentSource
from notion_client.errors import APIResponseError
from notion_client import Client
from datetime import datetime
from typing import List, Dict, Any, Optional
import logging
import hashlib
import json
import time
import os
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# Configure logging
logger = logging.getLogger(__name__)


# ----------------------------
# Rate-limited Notion client
# ----------------------------
class RateLimitedNotionClient:
    """Wrapper around Notion client with rate limiting and retry logic"""

    def __init__(self, auth_token: str, rate_limit_rps: float = 3.0):
        """
        Initialize rate-limited Notion client

        Args:
            auth_token: Notion integration token
            rate_limit_rps: Requests per second limit (Notion's limit is ~3/sec)
        """
        self.client = Client(auth=auth_token)
        self.rate_limit_rps = rate_limit_rps
        self.min_interval = 1.0 / rate_limit_rps
        self.last_request_time = 0.0
        self.retry_attempts = 5
        self.base_backoff = 1.0

    def _wait_for_rate_limit(self):
        """Ensure we don't exceed rate limit"""
        now = time.time()
        elapsed = now - self.last_request_time
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self.last_request_time = time.time()

    def _make_request(self, func, *args, **kwargs):
        """Make a request with exponential backoff retry logic"""
        retry_callback = kwargs.pop('_retry_callback', None)

        for attempt in range(self.retry_attempts):
            try:
                self._wait_for_rate_limit()
                return func(*args, **kwargs)

            except APIResponseError as e:
                is_rate = (getattr(e, "code", None) in {"rate_limited", "conflict_error"}) or (
                    hasattr(e, "status") and e.status in (429, 409)
                )
                is_server = hasattr(e, "status") and int(e.status) >= 500
                if is_rate or is_server:
                    if attempt < self.retry_attempts - 1:
                        backoff = self.base_backoff * (2 ** attempt) + (time.time() % 1)
                        kind = "rate limit" if is_rate else f"server error ({getattr(e, 'status', '?')})"
                        logger.warning(
                            f"{kind}, retrying in {backoff:.2f}s (attempt {attempt + 1}/{self.retry_attempts})"
                        )
                        if retry_callback:
                            retry_callback()
                        time.sleep(backoff)
                        continue
                    logger.error(f"Giving up after {self.retry_attempts} attempts")
                    raise
                # Other API errors: do not retry
                raise

            except Exception as ex:
                # Handle timeouts and transient errors heuristically
                if "timeout" in str(ex).lower() and attempt < self.retry_attempts - 1:
                    backoff = self.base_backoff * (2 ** attempt)
                    logger.warning(
                        f"Request timeout, retrying in {backoff:.2f}s (attempt {attempt + 1}/{self.retry_attempts})"
                    )
                    if retry_callback:
                        retry_callback()
                    time.sleep(backoff)
                    continue
                # Not a timeout or out of attempts
                raise

        raise RuntimeError(f"Failed after {self.retry_attempts} attempts")

    # Wrapped Notion API methods
    def pages_retrieve(self, **kwargs):
        return self._make_request(self.client.pages.retrieve, **kwargs)

    def databases_query(self, **kwargs):
        # In notion-client 2.7.0+, databases.query() was removed
        # But the REST API endpoint still exists: POST /databases/{database_id}/query
        # Make a raw request to this endpoint
        database_id = kwargs.pop('database_id', None) or kwargs.pop('data_source_id', None)
        if not database_id:
            raise ValueError("database_id or data_source_id required for databases_query")
        
        # Build the request body (filter, sorts, start_cursor, page_size)
        body = {}
        if 'filter' in kwargs:
            body['filter'] = kwargs.pop('filter')
        if 'sorts' in kwargs:
            body['sorts'] = kwargs.pop('sorts')
        if 'start_cursor' in kwargs:
            body['start_cursor'] = kwargs.pop('start_cursor')
        if 'page_size' in kwargs:
            body['page_size'] = kwargs.pop('page_size')
        
        # Make raw POST request to /databases/{id}/query
        # If body is empty, pass None instead of {} to avoid 400 errors
        request_body = body if body else None
        
        def _query_database():
            return self.client.request(
                path=f"databases/{database_id}/query",
                method="POST",
                body=request_body
            )
        
        return self._make_request(_query_database)

    def databases_retrieve(self, **kwargs):
        return self._make_request(self.client.databases.retrieve, **kwargs)

    def blocks_children_list(self, **kwargs):
        return self._make_request(self.client.blocks.children.list, **kwargs)

    def search(self, **kwargs):
        return self._make_request(self.client.search, **kwargs)


class _NotionClientWrapper:
    """
    Wrapper to track retries for a specific NotionIngestionService instance.
    Simply forwards calls to RateLimitedNotionClient with a retry callback hook.
    """

    def __init__(self, client: 'RateLimitedNotionClient', retry_callback):
        self.client = client
        self.retry_callback = retry_callback

    def pages_retrieve(self, **kwargs):
        return self.client._make_request(
            self.client.client.pages.retrieve,
            _retry_callback=self.retry_callback,
            **kwargs
        )

    def databases_query(self, **kwargs):
        # In notion-client 2.7.0+, databases.query() was removed
        # But the REST API endpoint still exists: POST /databases/{database_id}/query
        # Make a raw request to this endpoint
        database_id = kwargs.pop('database_id', None) or kwargs.pop('data_source_id', None)
        if not database_id:
            raise ValueError("database_id or data_source_id required for databases_query")
        
        # Build the request body (filter, sorts, start_cursor, page_size)
        body = {}
        if 'filter' in kwargs:
            body['filter'] = kwargs.pop('filter')
        if 'sorts' in kwargs:
            body['sorts'] = kwargs.pop('sorts')
        if 'start_cursor' in kwargs:
            body['start_cursor'] = kwargs.pop('start_cursor')
        if 'page_size' in kwargs:
            body['page_size'] = kwargs.pop('page_size')
        
        # Make raw POST request to /databases/{id}/query
        # If body is empty, pass None instead of {} to avoid 400 errors
        request_body = body if body else None
        
        def _query_database():
            return self.client.client.request(
                path=f"databases/{database_id}/query",
                method="POST",
                body=request_body
            )
        
        return self.client._make_request(
            _query_database,
            _retry_callback=self.retry_callback
        )

    def databases_retrieve(self, **kwargs):
        return self.client._make_request(
            self.client.client.databases.retrieve,
            _retry_callback=self.retry_callback,
            **kwargs
        )

    def blocks_children_list(self, **kwargs):
        return self.client._make_request(
            self.client.client.blocks.children.list,
            _retry_callback=self.retry_callback,
            **kwargs
        )

    def search(self, **kwargs):
        return self.client._make_request(
            self.client.client.search,
            _retry_callback=self.retry_callback,
            **kwargs
        )


# ----------------------------
# Enhanced Notion ingestion service (supports both single and multi-key)
# ----------------------------
class NotionIngestionService(DocumentSource):
    """Notion implementation of DocumentSource interface (production quality)"""

    def __init__(self, notion_token: str = None, notion_tokens: List[str] = None):
        """
        Initialize Notion document source

        Args:
            notion_token: Notion integration token. If None, reads from env NOTION_API_KEY
            notion_tokens: List of Notion integration tokens. If provided, uses multiple keys
        """
        if notion_tokens:
            # Multi-key mode
            self._tokens = notion_tokens
            self._token = notion_tokens[0]  # Keep first token for compatibility
            self._is_multi_key = True
        else:
            # Single-key mode (original behavior)
            self._token = notion_token or os.getenv("NOTION_API_KEY")
            self._tokens = [self._token] if self._token else []
            self._is_multi_key = False
        
        self._client: Optional[_NotionClientWrapper] = None
        self._clients: List[_NotionClientWrapper] = []
        self._current_client_index = 0
        self._relation_cache: Dict[str, Dict[str, Optional[str]]] = {}  # page_id -> {title, url}
        self._processed_pages: set[str] = set()  # avoid duplicate processing
        self._synced_block_cache: Dict[str, str] = {}  # synced block content cache
        self._stats: Dict[str, Any] = {
            "pages_discovered": 0,
            "pages_processed": 0,
            "blocks_crawled": 0,
            "tables_parsed": 0,
            "child_databases_expanded": 0,
            "chunks_created": 0,
            "chunks_updated": 0,
            "chunks_skipped": 0,
            "api_retries": 0,
            "errors": []
        }

        # Configuration flags
        self._resolve_relations = os.getenv("NOTION_RESOLVE_RELATIONS", "false").lower() == "true"
        self._follow_child_pages = os.getenv("NOTION_FOLLOW_CHILD_PAGES", "true").lower() == "true"
        self._follow_link_to_page = os.getenv("NOTION_FOLLOW_LINK_TO_PAGE", "false").lower() == "true"
        self._expand_synced_blocks = os.getenv("NOTION_EXPAND_SYNCED_BLOCKS", "false").lower() == "true"
        self._max_depth = int(os.getenv("NOTION_MAX_DEPTH", "50"))
        self._checkpoint_path = os.getenv("NOTION_CHECKPOINT_PATH")

        # Initialize clients
        for i, token in enumerate(self._tokens):
            if token:
                try:
                    rate_limit = float(os.getenv("NOTION_RATE_LIMIT_RPS", "3.0"))
                    raw_client = RateLimitedNotionClient(token, rate_limit_rps=rate_limit)
                    client = _NotionClientWrapper(raw_client, self._increment_retry_counter)
                    self._clients.append(client)
                    
                    # Set first client as primary for compatibility
                    if i == 0:
                        self._client = client
                    
                    logger.info(f"Initialized Notion client {i+1} with rate limit: {rate_limit} RPS")
                except Exception as e:
                    logger.error(f"Failed to initialize Notion client {i+1}: {e}")
                    if i == 0:
                        self._client = None

    def get_source_name(self) -> str:
        return "notion"

    def is_configured(self) -> bool:
        return len(self._clients) > 0

    def _increment_retry_counter(self):
        self._stats["api_retries"] += 1

    def _get_client(self) -> Optional[_NotionClientWrapper]:
        """Get the next available client using round-robin (only for multi-key mode)"""
        if not self._is_multi_key or not self._clients:
            return self._client
        
        client = self._clients[self._current_client_index]
        self._current_client_index = (self._current_client_index + 1) % len(self._clients)
        return client

    # ----------------------------
    # Checkpoint helpers
    # ----------------------------
    def _load_checkpoint(self) -> Optional[str]:
        """Load checkpoint timestamp from file"""
        if not self._checkpoint_path or not os.path.exists(self._checkpoint_path):
            return None
        try:
            with open(self._checkpoint_path, 'r', encoding="utf-8") as f:
                data = json.load(f)
                return data.get("last_sync_time")
        except Exception as e:
            logger.warning(f"Failed to load checkpoint from {self._checkpoint_path}: {e}")
            return None

    def _save_checkpoint(self, timestamp: str):
        """Save checkpoint timestamp to file"""
        if not self._checkpoint_path:
            return
        try:
            os.makedirs(os.path.dirname(self._checkpoint_path), exist_ok=True)
            with open(self._checkpoint_path, 'w', encoding="utf-8") as f:
                json.dump({"last_sync_time": timestamp}, f)
            logger.info(f"Saved checkpoint: {timestamp}")
        except Exception as e:
            logger.warning(f"Failed to save checkpoint to {self._checkpoint_path}: {e}")

    # ----------------------------
    # Utilities
    # ----------------------------
    def _compute_chunk_id(self, page_id: str, block_path: List[str], content: str) -> str:
        """Compute stable chunk ID from page, block path, and content"""
        path_str = '/'.join(block_path) if block_path else ''
        combined = f"{page_id}|{path_str}|{content}"
        content_hash = hashlib.md5(combined.encode()).hexdigest()[:12]
        return f"notion_{page_id}_{content_hash}"

    # ----------------------------
    # Public API
    # ----------------------------
    def fetch_documents(self, **kwargs) -> List[Dict[str, Any]]:
        """
        Fetch documents from Notion with full pagination and deep traversal

        Supported kwargs:
            - page_ids: List[str] - Specific page IDs to fetch
            - database_id: str - Database ID to fetch all pages from
            - search_query: str - Search query (empty for all accessible pages)
            - limit: int - Maximum number of pages to fetch (default: 50, None for unlimited)
            - since: str - ISO timestamp for incremental sync (last_edited_time filter)
        """
        if not self.is_configured():
            raise RuntimeError("Notion source is not properly configured")

        # Reset stats and caches
        self._stats = {
            "pages_discovered": 0,
            "pages_processed": 0,
            "blocks_crawled": 0,
            "tables_parsed": 0,
            "child_databases_expanded": 0,
            "chunks_created": 0,
            "chunks_updated": 0,
            "chunks_skipped": 0,
            "api_retries": 0,
            "errors": []
        }
        self._relation_cache.clear()
        self._processed_pages.clear()

        # Parameters
        page_ids = kwargs.get("page_ids")
        database_id = kwargs.get("database_id")
        search_query = kwargs.get("search_query", "")
        limit = kwargs.get("limit", 50)
        since = kwargs.get("since") or self._load_checkpoint()

        logger.info(
            f"Fetching documents from Notion (page_ids={page_ids}, database_id={database_id}, "
            f"search_query='{search_query}', limit={limit}, since={since})"
        )

        documents: List[Dict[str, Any]] = []

        try:
            if page_ids:
                documents = self._fetch_pages_by_ids(page_ids)
            elif database_id:
                documents = self._fetch_database_pages(database_id, limit, since)
            else:
                documents = self._fetch_search_results(search_query, limit)

            logger.info(f"Notion ingestion complete: {self._stats}")

            # Save checkpoint after a successful run with processed pages
            if self._stats.get("pages_processed", 0) > 0:
                checkpoint_time = datetime.utcnow().isoformat() + "Z"
                self._save_checkpoint(checkpoint_time)

        except Exception as e:
            logger.error(f"Error fetching documents from Notion: {e}", exc_info=True)
            self._stats["errors"].append({"type": "fetch_error", "message": str(e)})
            raise

        return documents

    # ----------------------------
    # Fetch helpers
    # ----------------------------
    def _fetch_pages_by_ids(self, page_ids: List[str]) -> List[Dict[str, Any]]:
        documents: List[Dict[str, Any]] = []
        for page_id in page_ids:
            if page_id in self._processed_pages:
                logger.debug(f"Skipping already processed page: {page_id}")
                continue
            try:
                self._stats["pages_discovered"] += 1
                chunks = self._get_page_content(page_id)
                if chunks:
                    documents.extend(chunks)
                    self._processed_pages.add(page_id)
                    self._stats["pages_processed"] += 1
            except Exception as e:
                error_msg = f"Error fetching page {page_id}: {e}"
                logger.error(error_msg, exc_info=True)
                self._stats["errors"].append(
                    {"type": "page_fetch_error", "page_id": page_id, "message": str(e)}
                )
                continue
        return documents

    def _fetch_database_pages(self, database_id: str, limit: Optional[int], since: Optional[str]) -> List[Dict[str, Any]]:
        """Fetch all pages from a database with full pagination"""
        try:
            database = self._client.databases_retrieve(database_id=database_id)
            database_title = self._extract_database_title(database)
            database_properties = database.get("properties", {})

            logger.info(f"Fetching database: {database_title} (ID: {database_id})")

            documents: List[Dict[str, Any]] = []
            has_more = True
            next_cursor = None
            page_count = 0

            # Incremental sync filter
            filter_dict = None
            if since:
                filter_dict = {
                    "timestamp": "last_edited_time",
                    "last_edited_time": {"on_or_after": since}
                }

            while has_more:
                if limit and page_count >= limit:
                    logger.info(f"Reached limit of {limit} pages")
                    break

                page_size = min(100, (limit - page_count)) if limit else 100
                query_params = {
                    "database_id": database_id,
                    "page_size": page_size
                }
                if next_cursor:
                    query_params["start_cursor"] = next_cursor
                if filter_dict:
                    query_params["filter"] = filter_dict

                results = self._client.databases_query(**query_params)

                for page in results.get("results", []):
                    if limit and page_count >= limit:
                        break

                    page_id = page["id"]
                    if page_id in self._processed_pages:
                        continue

                    try:
                        self._stats["pages_discovered"] += 1
                        chunks = self._get_page_content(
                            page_id,
                            database_id=database_id,
                            database_title=database_title,
                            database_properties=database_properties
                        )
                        if chunks:
                            documents.extend(chunks)
                            self._processed_pages.add(page_id)
                            self._stats["pages_processed"] += 1
                            page_count += 1
                    except Exception as e:
                        error_msg = f"Error processing page {page_id} from database: {e}"
                        logger.error(error_msg)
                        self._stats["errors"].append(
                            {"type": "page_process_error", "page_id": page_id, "message": str(e)}
                        )
                        # continue to next page

                has_more = results.get("has_more", False)
                next_cursor = results.get("next_cursor")
                logger.debug(
                    f"Database query: fetched {len(results.get('results', []))} pages, has_more={has_more}"
                )

            logger.info(f"Fetched {page_count} pages from database {database_title}")
            return documents

        except APIResponseError as e:
            error_msg = f"Error querying Notion database {database_id}: {e}"
            logger.error(error_msg)
            self._stats["errors"].append(
                {"type": "database_query_error", "database_id": database_id, "message": str(e)}
            )
            raise

    def _fetch_search_results(self, search_query: str, limit: Optional[int]) -> List[Dict[str, Any]]:
        """Search for pages and fetch their content with full pagination"""
        try:
            documents: List[Dict[str, Any]] = []
            has_more = True
            next_cursor = None
            page_count = 0

            logger.info(f"Searching Notion workspace: query='{search_query}', limit={limit}")

            while has_more:
                if limit and page_count >= limit:
                    logger.info(f"Reached limit of {limit} pages")
                    break

                page_size = min(100, (limit - page_count)) if limit else 100
                search_params = {
                    "query": search_query,
                    "filter": {"property": "object", "value": "page"},
                    "page_size": page_size
                }
                if next_cursor:
                    search_params["start_cursor"] = next_cursor

                search_results = self._client.search(**search_params)

                for page in search_results.get("results", []):
                    if limit and page_count >= limit:
                        break

                    page_id = page["id"]
                    if page_id in self._processed_pages:
                        continue

                    try:
                        self._stats["pages_discovered"] += 1
                        chunks = self._get_page_content(page_id)
                        if chunks:
                            documents.extend(chunks)
                            self._processed_pages.add(page_id)
                            self._stats["pages_processed"] += 1
                            page_count += 1
                    except Exception as e:
                        error_msg = f"Error processing search result page {page_id}: {e}"
                        logger.error(error_msg)
                        self._stats["errors"].append(
                            {"type": "search_result_error", "page_id": page_id, "message": str(e)}
                        )
                        # continue to next result

                has_more = search_results.get("has_more", False)
                next_cursor = search_results.get("next_cursor")
                logger.debug(f"Search: fetched {len(search_results.get('results', []))} pages, has_more={has_more}")

            logger.info(f"Search complete: {page_count} pages found")
            return documents

        except APIResponseError as e:
            error_msg = f"Error searching Notion pages: {e}"
            logger.error(error_msg)
            self._stats["errors"].append({"type": "search_error", "message": str(e)})
            raise

    # ----------------------------
    # Page extraction
    # ----------------------------
    def _get_page_content(
        self,
        page_id: str,
        database_id: Optional[str] = None,
        database_title: Optional[str] = None,
        database_properties: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract content from a single Notion page and return list of chunked documents
        """
        try:
            canonical_id = page_id

            # Page metadata
            page = self._client.pages_retrieve(page_id=canonical_id)
            properties = self._extract_page_properties(page)
            title = properties.get("title", "Untitled")
            page_url = page.get("url", "")
            created_time = page.get("created_time", "")
            last_edited_time = page.get("last_edited_time", "")

            logger.debug(f"Processing page: {title} (ID: {canonical_id})")

            # Blocks (deep traversal)
            blocks_data = self._extract_all_blocks_recursive(canonical_id)

            # Markdown (full render, not used for chunking directly)
            markdown_content = self._blocks_to_markdown(blocks_data["blocks"])

            # Structured representation (kept if needed by callers)
            structured_json = {
                "page_id": canonical_id,
                "title": title,
                "properties": properties,
                "blocks": blocks_data["blocks"],
                "url": page_url,
                "created_time": created_time,
                "last_edited_time": last_edited_time
            }
            if database_id:
                structured_json["database_id"] = database_id
                structured_json["database_title"] = database_title
                structured_json["database_properties"] = database_properties or {}

            # Expand child databases
            child_db_chunks: List[Dict[str, Any]] = []
            for child_db_id in blocks_data["child_databases"]:
                try:
                    logger.info(f"Processing child database: {child_db_id}")
                    self._stats["child_databases_expanded"] += 1
                    child_chunks = self._fetch_database_pages(child_db_id, limit=None, since=None)
                    child_db_chunks.extend(child_chunks)
                except Exception as e:
                    error_msg = f"Error processing child database {child_db_id}: {e}"
                    logger.error(error_msg)
                    self._stats["errors"].append(
                        {"type": "child_database_error", "database_id": child_db_id, "message": str(e)}
                    )

            # Expand child pages (guard cycles)
            child_page_chunks: List[Dict[str, Any]] = []
            for child_page_id in blocks_data["child_pages"]:
                if child_page_id not in self._processed_pages:
                    try:
                        logger.info(f"Processing child page: {child_page_id}")
                        page_chunks = self._get_page_content(child_page_id)
                        child_page_chunks.extend(page_chunks)
                        self._processed_pages.add(child_page_id)
                    except Exception as e:
                        error_msg = f"Error processing child page {child_page_id}: {e}"
                        logger.error(error_msg)
                        self._stats["errors"].append(
                            {"type": "child_page_error", "page_id": child_page_id, "message": str(e)}
                        )

            # Expand linked pages (optional, guard cycles)
            linked_page_chunks: List[Dict[str, Any]] = []
            for linked_page_id in blocks_data["linked_pages"]:
                if linked_page_id not in self._processed_pages and self._follow_link_to_page:
                    try:
                        logger.info(f"Processing linked page: {linked_page_id}")
                        page_chunks = self._get_page_content(linked_page_id)
                        linked_page_chunks.extend(page_chunks)
                        self._processed_pages.add(linked_page_id)
                    except Exception as e:
                        error_msg = f"Error processing linked page {linked_page_id}: {e}"
                        logger.error(error_msg)
                        self._stats["errors"].append(
                            {"type": "linked_page_error", "page_id": linked_page_id, "message": str(e)}
                        )

            # Chunk the page
            chunks = self._chunk_page_content(
                page_id=canonical_id,
                title=title,
                markdown_content=markdown_content,
                blocks_data=blocks_data,
                properties=properties,
                page_url=page_url,
                last_edited_time=last_edited_time,
                database_id=database_id,
                database_title=database_title
            )

            all_chunks = chunks + child_db_chunks + child_page_chunks + linked_page_chunks
            self._stats["chunks_created"] += len(chunks)
            return all_chunks

        except APIResponseError as e:
            error_msg = f"Error fetching Notion page {page_id}: {e}"
            logger.error(error_msg)
            self._stats["errors"].append(
                {"type": "page_fetch_error", "page_id": page_id, "message": str(e)}
            )
            return []

    # ----------------------------
    # Property / Block extraction
    # ----------------------------
    def _extract_page_properties(self, page: Dict[str, Any]) -> Dict[str, Any]:
        """Extract and preserve all page properties with their types"""
        properties: Dict[str, Any] = {}
        raw_properties = page.get("properties", {})

        for prop_name, prop_data in raw_properties.items():
            prop_type = prop_data.get("type")

            if prop_type == "title":
                title_array = prop_data.get("title", [])
                properties["title"] = "".join([t.get("plain_text", "") for t in title_array]) or "Untitled"

            elif prop_type == "rich_text":
                text_array = prop_data.get("rich_text", [])
                properties[prop_name] = "".join([t.get("plain_text", "") for t in text_array])

            elif prop_type == "select":
                select_data = prop_data.get("select")
                properties[prop_name] = select_data.get("name") if select_data else None

            elif prop_type == "multi_select":
                multi_select_data = prop_data.get("multi_select", [])
                properties[prop_name] = [item.get("name") for item in multi_select_data]

            elif prop_type == "date":
                date_data = prop_data.get("date")
                if date_data:
                    properties[prop_name] = {"start": date_data.get("start"), "end": date_data.get("end")}

            elif prop_type == "number":
                properties[prop_name] = prop_data.get("number")

            elif prop_type == "checkbox":
                properties[prop_name] = prop_data.get("checkbox", False)

            elif prop_type == "url":
                properties[prop_name] = prop_data.get("url")

            elif prop_type == "email":
                properties[prop_name] = prop_data.get("email")

            elif prop_type == "phone_number":
                properties[prop_name] = prop_data.get("phone_number")

            elif prop_type == "people":
                people_data = prop_data.get("people", [])
                properties[prop_name] = [
                    {
                        "id": person.get("id"),
                        "object": person.get("object"),
                        "name": person.get("name")  # may be None
                    }
                    for person in people_data
                ]

            elif prop_type == "files":
                files_data = prop_data.get("files", [])
                properties[prop_name] = [
                    {
                        "name": file.get("name"),
                        "url": file.get("file", {}).get("url")
                        if file.get("type") == "file"
                        else file.get("external", {}).get("url"),
                        "type": file.get("type"),
                        "ephemeral": file.get("type") == "file"  # Notion-hosted files expire
                    }
                    for file in files_data
                ]

            elif prop_type == "relation":
                relation_data = prop_data.get("relation", [])
                relation_ids = [rel.get("id") for rel in relation_data]
                properties[prop_name] = {"ids": relation_ids, "type": "relation"}

            elif prop_type == "rollup":
                rollup_data = prop_data.get("rollup", {})
                rollup_type = rollup_data.get("type")
                if rollup_type == "number":
                    properties[prop_name] = rollup_data.get("number")
                elif rollup_type == "date":
                    properties[prop_name] = rollup_data.get("date")
                elif rollup_type == "array":
                    properties[prop_name] = rollup_data.get("array", [])
                else:
                    properties[prop_name] = rollup_data

            elif prop_type == "formula":
                formula_data = prop_data.get("formula", {})
                formula_type = formula_data.get("type")
                properties[prop_name] = formula_data.get(formula_type) if formula_type else None

            elif prop_type == "status":
                status_data = prop_data.get("status")
                properties[prop_name] = status_data.get("name") if status_data else None

            elif prop_type == "created_time":
                properties[prop_name] = prop_data.get("created_time")

            elif prop_type == "last_edited_time":
                properties[prop_name] = prop_data.get("last_edited_time")

            elif prop_type == "created_by":
                created_by = prop_data.get("created_by", {})
                properties[prop_name] = {"id": created_by.get("id"), "name": created_by.get("name")}

            elif prop_type == "last_edited_by":
                edited_by = prop_data.get("last_edited_by", {})
                properties[prop_name] = {"id": edited_by.get("id"), "name": edited_by.get("name")}

        return properties

    def _extract_database_title(self, database: Dict[str, Any]) -> str:
        """Extract title from database object"""
        title_array = database.get("title", [])
        if title_array:
            return "".join([t.get("plain_text", "") for t in title_array])
        return "Untitled Database"

    def _extract_all_blocks_recursive(
        self,
        block_id: str,
        depth: int = 0,
        max_depth: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Recursively extract all blocks with pagination at every level

        Returns:
            Dict with keys:
                - blocks: List of block dicts with nested children
                - child_databases: Set of child database IDs found
                - child_pages: Set of child page IDs found
                - linked_pages: Set of linked page IDs found
        """
        if max_depth is None:
            max_depth = self._max_depth

        if depth > max_depth:
            logger.warning(f"Max recursion depth {max_depth} reached for block {block_id}")
            return {
                "blocks": [],
                "child_databases": set(),
                "child_pages": set(),
                "linked_pages": set()
            }

        all_blocks: List[Dict[str, Any]] = []
        child_databases = set()
        child_pages = set()
        linked_pages = set()
        has_more = True
        next_cursor = None

        try:
            while has_more:
                params = {"block_id": block_id, "page_size": 100}
                if next_cursor:
                    params["start_cursor"] = next_cursor

                response = self._client.blocks_children_list(**params)
                blocks = response.get("results", [])

                for block in blocks:
                    self._stats["blocks_crawled"] += 1
                    block_type = block.get("type")
                    block_dict: Dict[str, Any] = {
                        "id": block.get("id"),
                        "type": block_type,
                        "has_children": block.get("has_children", False)
                    }

                    # Extract block content
                    if block_type and block_type in block:
                        block_dict["content"] = self._extract_block_content(block, block_type)

                    # child_database
                    if block_type == "child_database":
                        child_db_id = block.get("id")
                        child_databases.add(child_db_id)
                        logger.debug(f"Found child database: {child_db_id}")

                    # child_page
                    if block_type == "child_page" and self._follow_child_pages:
                        child_page_id = block.get("id")
                        child_pages.add(child_page_id)
                        logger.debug(f"Found child page: {child_page_id}")

                    # link_to_page
                    if block_type == "link_to_page" and self._follow_link_to_page:
                        link_data = block.get("link_to_page", {})
                        if link_data.get("type") == "page_id":
                            linked_page_id = link_data.get("page_id")
                            if linked_page_id:
                                linked_pages.add(linked_page_id)
                                logger.debug(f"Found linked page: {linked_page_id}")

                    # table rows
                    if block_type == "table":
                        table_data = self._extract_table(block)
                        block_dict["table_data"] = table_data
                        self._stats["tables_parsed"] += 1

                    # Recursively fetch children if present (avoid expanding databases/pages here)
                    if block.get("has_children", False) and block_type not in {"child_database", "child_page"}:
                        children_data = self._extract_all_blocks_recursive(block["id"], depth + 1, max_depth)
                        block_dict["children"] = children_data["blocks"]
                        child_databases.update(children_data["child_databases"])
                        child_pages.update(children_data["child_pages"])
                        linked_pages.update(children_data["linked_pages"])

                    all_blocks.append(block_dict)

                has_more = response.get("has_more", False)
                next_cursor = response.get("next_cursor")

        except Exception as e:
            error_msg = f"Error fetching blocks for {block_id}: {e}"
            logger.error(error_msg)
            self._stats["errors"].append(
                {"type": "block_fetch_error", "block_id": block_id, "message": str(e)}
            )

        return {
            "blocks": all_blocks,
            "child_databases": child_databases,
            "child_pages": child_pages,
            "linked_pages": linked_pages
        }

    def _extract_block_content(self, block: Dict[str, Any], block_type: str) -> Dict[str, Any]:
        """Extract content from a block based on its type"""
        block_data = block.get(block_type, {})
        content: Dict[str, Any] = {}

        # Extract rich_text if present
        if "rich_text" in block_data:
            rich_text = block_data.get("rich_text", [])
            content["text"] = "".join([rt.get("plain_text", "") for rt in rich_text])
            content["annotations"] = [rt.get("annotations", {}) for rt in rich_text]

        # Type-specific fields
        if block_type == "code":
            content["language"] = block_data.get("language", "")
            content["caption"] = self._extract_rich_text(block_data.get("caption", []))

        elif block_type == "equation":
            content["expression"] = block_data.get("expression", "")

        elif block_type == "to_do":
            content["checked"] = block_data.get("checked", False)

        elif block_type in ["heading_1", "heading_2", "heading_3"]:
            content["is_toggleable"] = block_data.get("is_toggleable", False)

        elif block_type == "callout":
            icon = block_data.get("icon", {})
            if icon:
                content["icon"] = icon.get("emoji") or icon.get("external", {}).get("url")
            content["color"] = block_data.get("color")

        elif block_type == "quote":
            content["color"] = block_data.get("color")

        elif block_type == "bookmark":
            content["url"] = block_data.get("url")
            content["caption"] = self._extract_rich_text(block_data.get("caption", []))

        elif block_type in ["image", "video", "file", "pdf", "audio"]:
            file_type = block_data.get("type")  # "external" or "file"
            if file_type == "file":
                content["url"] = block_data.get("file", {}).get("url")
                content["ephemeral"] = True  # Notion-hosted files expire
                content["expiry_time"] = block_data.get("file", {}).get("expiry_time")
            elif file_type == "external":
                content["url"] = block_data.get("external", {}).get("url")
                content["ephemeral"] = False
            content["caption"] = self._extract_rich_text(block_data.get("caption", []))

        elif block_type == "link_to_page":
            link_type = block_data.get("type")  # "page_id", "database_id", etc.
            if link_type == "page_id":
                content["page_id"] = block_data.get("page_id")
            elif link_type == "database_id":
                content["database_id"] = block_data.get("database_id")

        elif block_type == "child_page":
            content["title"] = block_data.get("title", "")

        elif block_type == "synced_block":
            synced_from = block_data.get("synced_from")
            if synced_from:
                synced_block_id = synced_from.get("block_id")
                content["synced_from"] = synced_block_id
                if self._expand_synced_blocks and synced_block_id:
                    if synced_block_id in self._synced_block_cache:
                        content["synced_content"] = self._synced_block_cache[synced_block_id]
                    else:
                        try:
                            synced_data = self._extract_all_blocks_recursive(synced_block_id, depth=0, max_depth=10)
                            synced_md = self._blocks_to_markdown(synced_data["blocks"])
                            content["synced_content"] = synced_md
                            self._synced_block_cache[synced_block_id] = synced_md
                        except Exception as e:
                            logger.warning(f"Failed to expand synced block {synced_block_id}: {e}")
            else:
                content["is_original"] = True

        # Other block types: table_of_contents, breadcrumb, column_list, column, divider
        return content

    def _extract_rich_text(self, rich_text_array: List[Dict[str, Any]]) -> str:
        return "".join([rt.get("plain_text", "") for rt in rich_text_array])

    def _extract_table(self, table_block: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract table content by fetching all table_row children
        """
        table_id = table_block.get("id")
        table_data = table_block.get("table", {})
        table_width = table_data.get("table_width", 0)
        has_column_header = table_data.get("has_column_header", False)
        has_row_header = table_data.get("has_row_header", False)

        rows: List[List[str]] = []

        try:
            has_more = True
            next_cursor = None

            while has_more:
                params = {"block_id": table_id, "page_size": 100}
                if next_cursor:
                    params["start_cursor"] = next_cursor

                response = self._client.blocks_children_list(**params)

                for row_block in response.get("results", []):
                    if row_block.get("type") == "table_row":
                        row_data = row_block.get("table_row", {})
                        cells = row_data.get("cells", [])
                        row_cells = []
                        for cell in cells:
                            cell_text = "".join([rt.get("plain_text", "") for rt in cell])
                            row_cells.append(cell_text)
                        rows.append(row_cells)

                has_more = response.get("has_more", False)
                next_cursor = response.get("next_cursor")

        except Exception as e:
            logger.error(f"Error extracting table {table_id}: {e}")
            self._stats["errors"].append(
                {"type": "table_extract_error", "table_id": table_id, "message": str(e)}
            )

        return {
            "width": table_width,
            "has_column_header": has_column_header,
            "has_row_header": has_row_header,
            "rows": rows
        }

    # ----------------------------
    # Rendering / Chunking
    # ----------------------------
    def _blocks_to_markdown(self, blocks: List[Dict[str, Any]], indent: int = 0, recurse_children: bool = True) -> str:
        """
        Convert blocks to markdown format

        Args:
            blocks: List of block dictionaries
            indent: Current indentation level
            recurse_children: If True, recursively render children. Set to False to prevent duplicate rendering
        """
        markdown_lines: List[str] = []
        indent_str = "  " * indent

        for block in blocks:
            block_type = block.get("type")
            content = block.get("content", {}) or {}
            text = (content.get("text") or "").strip()

            if block_type == "paragraph":
                if text:
                    markdown_lines.append(f"{indent_str}{text}")
                    markdown_lines.append("")

            elif block_type == "heading_1":
                if text:
                    markdown_lines.append(f"{indent_str}# {text}")
                    markdown_lines.append("")

            elif block_type == "heading_2":
                if text:
                    markdown_lines.append(f"{indent_str}## {text}")
                    markdown_lines.append("")

            elif block_type == "heading_3":
                if text:
                    markdown_lines.append(f"{indent_str}### {text}")
                    markdown_lines.append("")

            elif block_type == "bulleted_list_item":
                if text:
                    markdown_lines.append(f"{indent_str}- {text}")

            elif block_type == "numbered_list_item":
                if text:
                    markdown_lines.append(f"{indent_str}1. {text}")  # valid MD; keeps implementation simple

            elif block_type == "to_do":
                checked = content.get("checked", False)
                checkbox = "[x]" if checked else "[ ]"
                if text:
                    markdown_lines.append(f"{indent_str}- {checkbox} {text}")

            elif block_type == "toggle":
                if text:
                    markdown_lines.append(f"{indent_str}<details><summary>{text}</summary>")

            elif block_type == "quote":
                if text:
                    for line in text.split("\n"):
                        markdown_lines.append(f"{indent_str}> {line}")
                    markdown_lines.append("")

            elif block_type == "callout":
                icon = content.get("icon", "💡")
                if text:
                    markdown_lines.append(f"{indent_str}> {icon} **Callout:** {text}")
                    markdown_lines.append("")

            elif block_type == "code":
                language = content.get("language", "")
                if text:
                    markdown_lines.append(f"{indent_str}```{language}")
                    markdown_lines.append(text)
                    markdown_lines.append(f"{indent_str}```")
                    markdown_lines.append("")

            elif block_type == "equation":
                expression = content.get("expression", "")
                if expression:
                    markdown_lines.append(f"{indent_str}$$")
                    markdown_lines.append(f"{indent_str}{expression}")
                    markdown_lines.append(f"{indent_str}$$")
                    markdown_lines.append("")

            elif block_type == "divider":
                markdown_lines.append(f"{indent_str}---")
                markdown_lines.append("")

            elif block_type == "table":
                table_md = self._table_to_markdown(block.get("table_data", {}))
                if table_md:
                    for line in table_md.split("\n"):
                        markdown_lines.append(f"{indent_str}{line}")
                    markdown_lines.append("")

            elif block_type == "bookmark":
                url = content.get("url", "")
                caption = content.get("caption", "")
                if url:
                    markdown_lines.append(f"{indent_str}[{caption or url}]({url})")
                    markdown_lines.append("")

            elif block_type in ["image", "video", "file", "pdf", "audio"]:
                url = content.get("url", "")
                caption = content.get("caption", "")
                ephemeral = content.get("ephemeral", False)
                if url:
                    if block_type == "image":
                        markdown_lines.append(f"{indent_str}![{caption}]({url})")
                    else:
                        markdown_lines.append(f"{indent_str}[{block_type.title()}: {caption or url}]({url})")
                    if ephemeral:
                        markdown_lines.append(f"{indent_str}*Note: Notion-hosted file URL expires*")
                    markdown_lines.append("")

            elif block_type == "link_to_page":
                page_id = content.get("page_id")
                if page_id:
                    markdown_lines.append(f"{indent_str}→ [Link to page: {page_id}]")
                    markdown_lines.append("")

            elif block_type == "child_page":
                title = content.get("title", "Untitled")
                markdown_lines.append(f"{indent_str}📄 **Child Page:** {title}")
                markdown_lines.append("")

            # Recursively render children only if enabled (prevents duplication with chunker)
            if recurse_children:
                children = block.get("children", [])
                if children:
                    child_md = self._blocks_to_markdown(children, indent + 1, recurse_children=True)
                    if child_md.strip():
                        markdown_lines.append(child_md)

            # Close toggle if needed
            if block_type == "toggle":
                markdown_lines.append(f"{indent_str}</details>")
                markdown_lines.append("")

        return "\n".join(markdown_lines)

    def _table_to_markdown(self, table_data: Dict[str, Any]) -> str:
        """Convert table data to markdown table format"""
        rows = table_data.get("rows", [])
        if not rows:
            return "[Empty Table]"

        has_column_header = table_data.get("has_column_header", False)
        has_row_header = table_data.get("has_row_header", False)

        lines: List[str] = []
        for i, row in enumerate(rows):
            formatted_cells: List[str] = []
            for j, cell in enumerate(row):
                if has_row_header and j == 0:
                    formatted_cells.append(f"**{cell}**")
                else:
                    formatted_cells.append(str(cell))
            row_text = "| " + " | ".join(formatted_cells) + " |"
            lines.append(row_text)
            if i == 0 and has_column_header:
                separator = "| " + " | ".join(["---"] * len(row)) + " |"
                lines.append(separator)

        return "\n".join(lines)

    def _chunk_page_content(
        self,
        page_id: str,
        title: str,
        markdown_content: str,
        blocks_data: Dict[str, Any],
        properties: Dict[str, Any],
        page_url: str,
        last_edited_time: str,
        database_id: Optional[str] = None,
        database_title: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Chunk page content intelligently by sections, headings, and tables
        """
        chunks: List[Dict[str, Any]] = []

        # Optionally resolve relations
        resolved_relations = {}
        if self._resolve_relations:
            for prop_name, prop_value in properties.items():
                if isinstance(prop_value, dict) and prop_value.get("type") == "relation":
                    relation_ids = prop_value.get("ids", [])
                    if relation_ids:
                        resolved_relations[prop_name] = self._resolve_relations_list(relation_ids)

        # Chunk by sections/tables/paragraphs
        section_chunks = self._chunk_by_sections(blocks_data["blocks"], page_id)

        for chunk_data in section_chunks:
            chunk_text = chunk_data["text"]
            block_path = chunk_data["block_path"]
            chunk_type = chunk_data["type"]

            chunk_id = self._compute_chunk_id(page_id, block_path, chunk_text)

            metadata = {
                "source": "notion",
                "page_id": page_id,
                "page_url": page_url,
                "page_title": title,
                "block_path": block_path,
                "chunk_id": chunk_id,
                "chunk_type": chunk_type,
                "last_edited_time": last_edited_time,
                "properties": properties,
                "file_type": "notion_page"
            }

            if resolved_relations:
                metadata["resolved_relations"] = resolved_relations

            if database_id:
                metadata["database_id"] = database_id
                metadata["database_title"] = database_title

            chunks.append({
                "id": chunk_id,
                "title": title,
                "content": chunk_text,
                "metadata": metadata,
                "source": f"notion:{page_id}"
            })

        return chunks

    def _chunk_by_sections(
        self,
        blocks: List[Dict[str, Any]],
        page_id: str,
        parent_path: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Chunk blocks by sections (heading boundaries), tables, and paragraphs
        """
        if parent_path is None:
            parent_path = []

        chunks: List[Dict[str, Any]] = []
        current_section: List[str] = []
        current_path: List[str] = []
        current_heading: Optional[str] = None

        for block in blocks:
            block_type = block.get("type")
            block_id = block.get("id")
            content = block.get("content", {}) or {}
            text = (content.get("text") or "").strip()

            block_path = parent_path + [block_id]

            if block_type in ["heading_1", "heading_2", "heading_3"]:
                # Flush previous section
                if current_section:
                    section_text = "\n\n".join(current_section)
                    if section_text.strip():
                        chunks.append({
                            "text": section_text,
                            "block_path": current_path.copy(),
                            "type": "section"
                        })
                # New section
                heading_level = 1 if block_type == "heading_1" else 2 if block_type == "heading_2" else 3
                current_section = [f"{'#' * heading_level} {text}"] if text else []
                current_path = [block_id]
                current_heading = text or None

            elif block_type == "table":
                # Flush current section
                if current_section:
                    section_text = "\n\n".join(current_section)
                    if section_text.strip():
                        chunks.append({
                            "text": section_text,
                            "block_path": current_path.copy(),
                            "type": "section"
                        })
                    current_section = []
                # Emit table chunk
                table_md = self._table_to_markdown(block.get("table_data", {}))
                if table_md.strip():
                    table_text = f"**{current_heading}**\n\n{table_md}" if current_heading else table_md
                    chunks.append({
                        "text": table_text,
                        "block_path": block_path,
                        "type": "table"
                    })

            elif text:
                # Render only this block (no children) to avoid duplication
                block_md = self._blocks_to_markdown([block], indent=0, recurse_children=False).strip()
                if block_md:
                    current_section.append(block_md)
                    if not current_path:
                        current_path = [block_id]

            # Recurse children for chunking (not for rendering)
            children = block.get("children", [])
            if children:
                child_chunks = self._chunk_by_sections(children, page_id, block_path)
                for child_chunk in child_chunks:
                    if child_chunk["type"] == "table":
                        # Flush current section before adding table
                        if current_section:
                            section_text = "\n\n".join(current_section)
                            if section_text.strip():
                                chunks.append({
                                    "text": section_text,
                                    "block_path": current_path.copy(),
                                    "type": "section"
                                })
                            current_section = []
                        chunks.append(child_chunk)
                    else:
                        current_section.append(child_chunk["text"])

        # Flush trailing section
        if current_section:
            section_text = "\n\n".join(current_section)
            if section_text.strip():
                chunks.append({
                    "text": section_text,
                    "block_path": current_path.copy(),
                    "type": "section"
                })

        # Size guard (split if needed)
        final_chunks: List[Dict[str, Any]] = []
        max_chunk_size = 5000  # characters

        for chunk in chunks:
            if len(chunk["text"]) > max_chunk_size:
                paragraphs = chunk["text"].split("\n\n")
                sub: List[str] = []
                for para in paragraphs:
                    next_join = "\n\n".join(sub + [para])
                    if len(next_join) > max_chunk_size and sub:
                        final_chunks.append({
                            "text": "\n\n".join(sub),
                            "block_path": chunk["block_path"],
                            "type": chunk["type"]
                        })
                        sub = [para]
                    else:
                        sub.append(para)
                if sub:
                    final_chunks.append({
                        "text": "\n\n".join(sub),
                        "block_path": chunk["block_path"],
                        "type": chunk["type"]
                    })
            else:
                final_chunks.append(chunk)

        return final_chunks

    def _resolve_relations_list(self, relation_ids: List[str]) -> List[Dict[str, Any]]:
        """
        Resolve relation IDs to page titles and URLs (with caching)
        """
        resolved: List[Dict[str, Any]] = []
        for rel_id in relation_ids:
            if rel_id in self._relation_cache:
                resolved.append(self._relation_cache[rel_id])
                continue
            try:
                page = self._client.pages_retrieve(page_id=rel_id)
                props = self._extract_page_properties(page)
                title = props.get("title", "Untitled")
                url = page.get("url", "")
                data = {"id": rel_id, "title": title, "url": url}
                self._relation_cache[rel_id] = data
                resolved.append(data)
            except Exception as e:
                logger.warning(f"Could not resolve relation {rel_id}: {e}")
                resolved.append({"id": rel_id, "title": None, "url": None})
        return resolved

    # ----------------------------
    # Re-ingestion path
    # ----------------------------
    def reingest(
        self,
        embedding_service,
        vector_store,
        limit: Optional[int] = None,
        search_query: Optional[str] = None,
        page_ids: Optional[List[str]] = None,
        database_id: Optional[str] = None
    ):
        """
        Delete existing Notion-origin chunks from the provided vector store and re-ingest
        content from Notion with targeted, safe deletion.

        Returns a tuple: (result_dict, http_status_code)
        """
        result = {
            "status": "error",
            "message": "",
            "deleted_chunks": 0,
            "reingested_chunks": 0,
            "documents_processed": 0,
            "ingestion_stats": {}
        }

        try:
            if not self.is_configured():
                result["message"] = "Notion service is not properly configured. Please check your NOTION_API_KEY."
                return result, 400

            # Resolve ingestion params
            limit = int(limit) if limit is not None else int(os.getenv("NOTION_STARTUP_LIMIT", "50"))
            search_query = search_query if search_query is not None else os.getenv("NOTION_STARTUP_QUERY", "")

            if not page_ids:
                page_ids_env = os.getenv("NOTION_PAGE_IDS", "")
                if page_ids_env:
                    page_ids = [pid.strip() for pid in page_ids_env.split(",") if pid.strip()]

            if not database_id:
                database_id = os.getenv("NOTION_DATABASE_ID", "") or None

            # Incremental sync support
            since = os.getenv("NOTION_INCREMENTAL_SINCE")

            # Step 1: Safe targeted deletion (scope-limited, Notion-only)
            deleted_count: Optional[int] = None
            try:
                # Prefer a precise filter if supported
                if hasattr(vector_store, "delete_by_filter"):
                    if page_ids:
                        logger.info(f"Deleting chunks for specific pages: {page_ids}")
                        count_total = 0
                        for pid in page_ids:
                            try:
                                count = vector_store.delete_by_filter({"source": "notion", "page_id": pid})
                                count_total += int(count or 0)
                            except Exception as e:
                                logger.warning(f"Could not delete chunks for page {pid}: {e}")
                        deleted_count = count_total
                    elif database_id:
                        logger.info(f"Deleting chunks for database: {database_id}")
                        try:
                            deleted_count = vector_store.delete_by_filter(
                                {"source": "notion", "database_id": database_id}
                            )
                        except Exception as e:
                            logger.warning(f"Could not delete chunks for database {database_id}: {e}")
                            deleted_count = None
                    else:
                        logger.info("Deleting all Notion chunks (no specific scope provided)")
                        try:
                            deleted_count = vector_store.delete_by_filter({"source": "notion"})
                        except Exception:
                            deleted_count = None

                # Fallbacks
                if deleted_count is None and hasattr(vector_store, "delete_by_source"):
                    deleted_count = vector_store.delete_by_source("notion")

                if deleted_count is None:
                    logger.warning("Vector store does not support targeted deletion; skipping deletion step")

            except Exception as e:
                logger.warning(f"Failed to delete existing Notion chunks: {e}")
                deleted_count = None

            result["deleted_chunks"] = int(deleted_count or 0)

            # Step 2: Fetch documents
            logger.info("Fetching documents from Notion...")
            fetch_params = {"limit": limit, "search_query": search_query}
            if page_ids:
                fetch_params["page_ids"] = page_ids
            if database_id:
                fetch_params["database_id"] = database_id
            if since:
                fetch_params["since"] = since

            documents = self.fetch_documents(**fetch_params)
            if not documents:
                result.update({
                    "status": "success",
                    "message": "No documents found to ingest from Notion",
                    "documents_processed": 0,
                    "reingested_chunks": 0,
                    "ingestion_stats": self._stats
                })
                return result, 200

            logger.info(f"Fetched {len(documents)} document chunks from Notion")

            # Step 3: Generate embeddings & upsert
            all_chunks: List[str] = []
            all_metadata: List[Dict[str, Any]] = []

            for doc in documents:
                content = (doc.get("content") or "").strip()
                if not content:
                    continue
                all_chunks.append(content)
                metadata = doc.get("metadata", {}).copy()
                metadata["text"] = content
                metadata["document_id"] = doc.get("id")
                metadata["source"] = doc.get("source", f"notion:{doc.get('id')}")
                all_metadata.append(metadata)

            if not all_chunks:
                result.update({
                    "status": "success",
                    "message": "No valid content to ingest",
                    "documents_processed": 0,
                    "reingested_chunks": 0,
                    "ingestion_stats": self._stats
                })
                return result, 200

            logger.info(f"Generating embeddings for {len(all_chunks)} chunks...")
            embeddings = embedding_service.generate_embeddings_batch(all_chunks)

            logger.info(f"Storing {len(all_chunks)} chunks in vector store...")
            if hasattr(vector_store, "upsert_documents"):
                chunk_ids = [meta["chunk_id"] for meta in all_metadata]
                vector_store.upsert_documents(chunk_ids, all_chunks, embeddings, all_metadata)
            else:
                vector_store.add_documents(all_chunks, embeddings, all_metadata)

            result.update({
                "status": "success",
                "message": "Successfully re-ingested Notion content",
                "reingested_chunks": len(all_chunks),
                "documents_processed": self._stats.get("pages_processed", 0),
                "ingestion_stats": self._stats
            })

            # Optional: checkpoint already persisted within fetch_documents()
            return result, 200

        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            logger.error(f"Error in NotionIngestionService.reingest: {error_details}")
            result["message"] = f"Error during Notion re-ingestion: {str(e)}"
            result["error_details"] = error_details
            result["ingestion_stats"] = self._stats
            return result, 500

    # ----------------------------
    # Legacy helpers (kept for compat)
    # ----------------------------
    def _extract_page_title(self, page: Dict[str, Any]) -> str:
        """
        Extract title from page properties (kept for backward compatibility)
        Prefer _extract_page_properties
        """
        properties = page.get("properties", {})
        for _, prop_data in properties.items():
            if prop_data.get("type") == "title":
                title_array = prop_data.get("title", [])
                if title_array:
                    return "".join([t.get("plain_text", "") for t in title_array])
        return "Untitled"

    def _extract_text_from_blocks(self, blocks: List[Dict[str, Any]]) -> str:
        """
        Extract plain text content from Notion blocks
        (kept for backward compatibility; prefers _blocks_to_markdown)
        """
        blocks_with_type = [{"type": b.get("type"), "content": b, "children": []} for b in blocks]
        return self._blocks_to_markdown(blocks_with_type)

    def get_stats(self) -> Dict[str, Any]:
        """Get comprehensive stats including multi-key info"""
        stats = self._stats.copy()
        if self._is_multi_key:
            stats["total_keys"] = len(self._tokens)
            stats["active_clients"] = len(self._clients)
            stats["current_client"] = self._current_client_index
        return stats
