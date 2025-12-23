"""
Service for converting Notion pages to HTML templates.
Traverses Notion page hierarchy and converts leaf pages to HTML templates.
"""

import os
import logging
from typing import List, Dict, Any, Optional, BinaryIO
from io import BytesIO
from notion_client import Client
from notion_client.errors import APIResponseError

logger = logging.getLogger(__name__)


class NotionToTemplateService:
    """Service for converting Notion pages to HTML templates"""

    def __init__(self, notion_token: str = None):
        """
        Initialize Notion to Template service

        Args:
            notion_token: Notion integration token. If None, reads from env NOTION_API_KEY
        """
        self.token = notion_token or os.getenv("NOTION_API_KEY")
        if not self.token:
            raise ValueError("NOTION_API_KEY not found in environment variables")

        self.client = Client(auth=self.token)
        self.processed_pages = set()  # Track processed pages to avoid duplicates
        self.templates_created = []  # List of created templates

    def convert_page_to_templates(self, page_id: str) -> Dict[str, Any]:
        """
        Convert a Notion page/database and all its sub-pages to HTML templates.
        Only leaf pages (pages without children) are converted.

        Args:
            page_id: The root Notion page/database ID to start from

        Returns:
            Dict with stats about the conversion process
        """
        logger.info(f"Starting Notion conversion for ID: {page_id}")

        self.processed_pages.clear()
        self.templates_created.clear()

        stats = {
            "pages_scanned": 0,
            "templates_created": 0,
            "templates_skipped": 0,
            "errors": []
        }

        try:
            # Check if this is a database or a page
            if self._is_database(page_id):
                logger.info(f"Detected database ID: {page_id}. Querying database pages...")
                self._process_database(page_id, stats)
            else:
                logger.info(f"Detected page ID: {page_id}. Starting page traversal...")
                # Start recursive traversal
                self._traverse_page_tree(page_id, stats)

            stats["templates_created"] = len(self.templates_created)
            stats["templates"] = self.templates_created

            logger.info(f"Conversion complete. Stats: {stats}")
            return stats

        except Exception as e:
            error_msg = f"Error during Notion conversion: {str(e)}"
            logger.error(error_msg, exc_info=True)
            stats["errors"].append({"type": "conversion_error", "message": str(e)})
            raise

    def _is_database(self, notion_id: str) -> bool:
        """
        Check if the given ID is a database or a page

        Args:
            notion_id: Notion page or database ID

        Returns:
            True if it's a database, False if it's a page
        """
        try:
            # Try to retrieve as a database
            self.client.databases.retrieve(database_id=notion_id)
            return True
        except APIResponseError as e:
            # If it fails, it's likely a page
            if "not a database" in str(e).lower() or "object_not_found" in str(e).lower():
                return False
            # Re-raise other errors
            raise
        except Exception:
            # Default to page if unsure
            return False

    def _process_database(self, database_id: str, stats: Dict[str, Any]):
        """
        Query a Notion database and process all pages within it

        Args:
            database_id: Notion database ID
            stats: Stats dictionary to update
        """
        logger.info(f"Querying database: {database_id}")

        try:
            # Query the database to get all pages
            has_more = True
            next_cursor = None
            page_count = 0

            while has_more:
                query_params = {"database_id": database_id, "page_size": 100}
                if next_cursor:
                    query_params["start_cursor"] = next_cursor

                response = self.client.databases.query(**query_params)
                results = response.get("results", [])

                logger.info(f"Retrieved {len(results)} pages from database")

                # Process each page in the database
                for page in results:
                    page_id = page.get("id")
                    if page_id:
                        page_count += 1
                        logger.info(f"Processing database page {page_count}: {page_id}")
                        self._traverse_page_tree(page_id, stats)

                has_more = response.get("has_more", False)
                next_cursor = response.get("next_cursor")

            logger.info(f"Completed processing {page_count} pages from database")

        except APIResponseError as e:
            error_msg = f"API error querying database {database_id}: {e}"
            logger.error(error_msg)
            stats["errors"].append({
                "type": "database_query_error",
                "database_id": database_id,
                "message": str(e)
            })
        except Exception as e:
            error_msg = f"Error processing database {database_id}: {e}"
            logger.error(error_msg, exc_info=True)
            stats["errors"].append({
                "type": "database_processing_error",
                "database_id": database_id,
                "message": str(e)
            })

    def _traverse_page_tree(self, page_id: str, stats: Dict[str, Any], depth: int = 0):
        """
        Recursively traverse the Notion page tree

        Args:
            page_id: Current page ID
            stats: Stats dictionary to update
            depth: Current depth in the tree (for logging)
        """
        # Avoid processing the same page twice
        if page_id in self.processed_pages:
            logger.debug(f"Skipping already processed page: {page_id}")
            return

        self.processed_pages.add(page_id)
        stats["pages_scanned"] += 1

        try:
            # Get page metadata
            page = self.client.pages.retrieve(page_id=page_id)
            page_title = self._extract_page_title(page)

            logger.info(f"{'  ' * depth}Processing page: {page_title} (ID: {page_id})")

            # Get all blocks in the page
            blocks = self._get_all_blocks(page_id)

            # Find child pages
            child_page_ids = self._find_child_pages(blocks)

            # Convert ALL pages to templates (both leaf and non-leaf pages)
            logger.info(f"{'  ' * depth}  → Converting page to template: {page_title}")

            # Try to convert to HTML
            try:
                template_data = self._convert_page_to_html(page_id, page_title, page, blocks)
                if template_data:
                    self.templates_created.append(template_data)
                    logger.info(f"{'  ' * depth}  ✓ Template created: {page_title}")
                else:
                    stats["templates_skipped"] += 1
                    logger.warning(f"{'  ' * depth}  ✗ Could not convert page: {page_title}")
            except Exception as e:
                stats["templates_skipped"] += 1
                stats["errors"].append({
                    "type": "conversion_error",
                    "page_id": page_id,
                    "page_title": page_title,
                    "message": str(e)
                })
                logger.error(f"{'  ' * depth}  ✗ Error converting page {page_title}: {e}")

            # Also traverse children if they exist
            if child_page_ids:
                logger.info(f"{'  ' * depth}  → Found {len(child_page_ids)} child pages, processing them too")
                for child_page_id in child_page_ids:
                    self._traverse_page_tree(child_page_id, stats, depth + 1)

        except APIResponseError as e:
            error_msg = f"API error processing page {page_id}: {e}"
            logger.error(error_msg)
            stats["errors"].append({
                "type": "api_error",
                "page_id": page_id,
                "message": str(e)
            })
        except Exception as e:
            error_msg = f"Error processing page {page_id}: {e}"
            logger.error(error_msg, exc_info=True)
            stats["errors"].append({
                "type": "processing_error",
                "page_id": page_id,
                "message": str(e)
            })

    def _get_all_blocks(self, block_id: str) -> List[Dict[str, Any]]:
        """Get all blocks from a page or block with pagination"""
        all_blocks = []
        has_more = True
        next_cursor = None

        try:
            while has_more:
                params = {"block_id": block_id, "page_size": 100}
                if next_cursor:
                    params["start_cursor"] = next_cursor

                response = self.client.blocks.children.list(**params)
                all_blocks.extend(response.get("results", []))

                has_more = response.get("has_more", False)
                next_cursor = response.get("next_cursor")

        except Exception as e:
            logger.error(f"Error fetching blocks for {block_id}: {e}")

        return all_blocks

    def _find_child_pages(self, blocks: List[Dict[str, Any]]) -> List[str]:
        """Find all child page IDs in a list of blocks"""
        child_page_ids = []

        for block in blocks:
            block_type = block.get("type")

            # Check for child_page blocks
            if block_type == "child_page":
                child_page_ids.append(block.get("id"))

            # Check for link_to_page blocks (optional)
            elif block_type == "link_to_page":
                link_data = block.get("link_to_page", {})
                if link_data.get("type") == "page_id":
                    page_id = link_data.get("page_id")
                    if page_id:
                        child_page_ids.append(page_id)

            # Recursively check nested blocks
            if block.get("has_children", False):
                nested_blocks = self._get_all_blocks(block.get("id"))
                child_page_ids.extend(self._find_child_pages(nested_blocks))

        return child_page_ids

    def _extract_page_title(self, page: Dict[str, Any]) -> str:
        """Extract title from page properties"""
        properties = page.get("properties", {})

        for prop_data in properties.values():
            if prop_data.get("type") == "title":
                title_array = prop_data.get("title", [])
                if title_array:
                    return "".join([t.get("plain_text", "") for t in title_array])

        return "Untitled"

    def _convert_page_to_html(
        self,
        page_id: str,
        page_title: str,
        page: Dict[str, Any],
        blocks: List[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """
        Convert a Notion page to HTML

        Args:
            page_id: Page ID
            page_title: Page title
            page: Page object from Notion API
            blocks: List of block objects

        Returns:
            Dict with template data (html_content, title, description) or None if conversion failed
        """
        try:
            # Convert blocks to HTML
            html_content = self._blocks_to_html(blocks, page_title)

            # Skip if content is empty or too short
            if not html_content or len(html_content) < 100:
                logger.warning(f"Page '{page_title}' has insufficient content for template")
                return None

            # Extract description from page properties or first paragraph
            description = self._extract_description(page, blocks)

            # Get page URL
            page_url = page.get("url", "")

            return {
                "page_id": page_id,
                "title": page_title,
                "html_content": html_content,
                "description": description,
                "source_url": page_url,
                "version": "1.0"
            }

        except Exception as e:
            logger.error(f"Error converting page {page_title} to HTML: {e}", exc_info=True)
            return None

    def _blocks_to_html(self, blocks: List[Dict[str, Any]], page_title: str) -> str:
        """
        Convert Notion blocks to HTML

        Args:
            blocks: List of Notion block objects
            page_title: Page title for the HTML document

        Returns:
            Complete HTML document as string
        """
        html_parts = []

        # HTML header
        html_parts.append(f"""<html>
<head>
    <meta http-equiv="Content-Type" content="text/html; charset=utf-8"/>
    <title>{self._escape_html(page_title)}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, "Apple Color Emoji", Arial, sans-serif, "Segoe UI Emoji", "Segoe UI Symbol";
            line-height: 1.6;
            max-width: 900px;
            margin: 0 auto;
            padding: 20px;
            color: #333;
        }}
        h1 {{ font-size: 2.5em; margin-bottom: 0.5em; }}
        h2 {{ font-size: 2em; margin-top: 1.5em; margin-bottom: 0.5em; }}
        h3 {{ font-size: 1.5em; margin-top: 1.2em; margin-bottom: 0.5em; }}
        p {{ margin: 1em 0; }}
        ul, ol {{ margin: 1em 0; padding-left: 2em; }}
        code {{ background-color: #f4f4f4; padding: 2px 6px; border-radius: 3px; font-family: "SF Mono", Monaco, "Cascadia Code", "Roboto Mono", Consolas, "Courier New", monospace; }}
        pre {{ background-color: #f4f4f4; padding: 16px; border-radius: 6px; overflow-x: auto; }}
        pre code {{ background-color: transparent; padding: 0; }}
        blockquote {{ border-left: 4px solid #ddd; margin: 1em 0; padding-left: 1em; color: #666; }}
        table {{ border-collapse: collapse; width: 100%; margin: 1em 0; }}
        th, td {{ border: 1px solid #ddd; padding: 8px 12px; text-align: left; }}
        th {{ background-color: #f4f4f4; font-weight: bold; }}
        .callout {{ background-color: #f9f9f9; border-left: 4px solid #007bff; padding: 12px 16px; margin: 1em 0; }}
        .toggle-heading {{ cursor: pointer; user-select: none; }}
        .toggle-content {{ margin-left: 1.5em; }}
        a {{ color: #007bff; text-decoration: none; }}
        a:hover {{ text-decoration: underline; }}
    </style>
</head>
<body>
    <h1>{self._escape_html(page_title)}</h1>
""")

        # Convert each block
        for block in blocks:
            block_html = self._block_to_html(block)
            if block_html:
                html_parts.append(block_html)

        # HTML footer
        html_parts.append("""
</body>
</html>""")

        return "\n".join(html_parts)

    def _block_to_html(self, block: Dict[str, Any], indent: int = 0) -> str:
        """Convert a single Notion block to HTML"""
        block_type = block.get("type")
        block_data = block.get(block_type, {})

        html = ""
        indent_str = "    " * indent

        # Extract text content
        text = ""
        if "rich_text" in block_data:
            text = self._rich_text_to_html(block_data.get("rich_text", []))

        # Convert based on block type
        if block_type == "paragraph":
            if text:
                html = f"{indent_str}<p>{text}</p>\n"

        elif block_type == "heading_1":
            if text:
                html = f"{indent_str}<h1>{text}</h1>\n"

        elif block_type == "heading_2":
            if text:
                html = f"{indent_str}<h2>{text}</h2>\n"

        elif block_type == "heading_3":
            if text:
                html = f"{indent_str}<h3>{text}</h3>\n"

        elif block_type == "bulleted_list_item":
            if text:
                html = f"{indent_str}<ul>\n{indent_str}    <li>{text}</li>\n{indent_str}</ul>\n"

        elif block_type == "numbered_list_item":
            if text:
                html = f"{indent_str}<ol>\n{indent_str}    <li>{text}</li>\n{indent_str}</ol>\n"

        elif block_type == "to_do":
            checked = block_data.get("checked", False)
            checkbox = "☑" if checked else "☐"
            if text:
                html = f"{indent_str}<p>{checkbox} {text}</p>\n"

        elif block_type == "toggle":
            if text:
                html = f"{indent_str}<details>\n{indent_str}    <summary class='toggle-heading'>{text}</summary>\n{indent_str}    <div class='toggle-content'>\n"

        elif block_type == "code":
            language = block_data.get("language", "")
            if text:
                html = f"{indent_str}<pre><code class='language-{language}'>{self._escape_html(text)}</code></pre>\n"

        elif block_type == "quote":
            if text:
                html = f"{indent_str}<blockquote>{text}</blockquote>\n"

        elif block_type == "callout":
            icon = ""
            icon_data = block_data.get("icon", {})
            if icon_data:
                icon = icon_data.get("emoji", "💡")
            if text:
                html = f"{indent_str}<div class='callout'>{icon} {text}</div>\n"

        elif block_type == "divider":
            html = f"{indent_str}<hr/>\n"

        elif block_type == "table":
            html = self._table_to_html(block, indent)

        elif block_type == "image":
            url = self._get_file_url(block_data)
            caption = self._rich_text_to_html(block_data.get("caption", []))
            if url:
                html = f"{indent_str}<figure>\n{indent_str}    <img src='{url}' alt='{caption}'/>\n"
                if caption:
                    html += f"{indent_str}    <figcaption>{caption}</figcaption>\n"
                html += f"{indent_str}</figure>\n"

        elif block_type == "bookmark":
            url = block_data.get("url", "")
            caption = self._rich_text_to_html(block_data.get("caption", []))
            if url:
                html = f"{indent_str}<p><a href='{url}' target='_blank'>{caption or url}</a></p>\n"

        # Handle children blocks recursively
        if block.get("has_children", False):
            try:
                children = self._get_all_blocks(block.get("id"))
                for child in children:
                    child_html = self._block_to_html(child, indent + 1)
                    if child_html:
                        html += child_html
            except Exception as e:
                logger.warning(f"Error processing child blocks: {e}")

        # Close toggle if needed
        if block_type == "toggle":
            html += f"{indent_str}    </div>\n{indent_str}</details>\n"

        return html

    def _rich_text_to_html(self, rich_text_array: List[Dict[str, Any]]) -> str:
        """Convert Notion rich text to HTML with formatting"""
        html_parts = []

        for text_obj in rich_text_array:
            text = text_obj.get("plain_text", "")
            annotations = text_obj.get("annotations", {})

            # Apply formatting
            if annotations.get("bold"):
                text = f"<strong>{text}</strong>"
            if annotations.get("italic"):
                text = f"<em>{text}</em>"
            if annotations.get("strikethrough"):
                text = f"<del>{text}</del>"
            if annotations.get("underline"):
                text = f"<u>{text}</u>"
            if annotations.get("code"):
                text = f"<code>{self._escape_html(text)}</code>"

            # Handle links
            if text_obj.get("href"):
                text = f"<a href='{text_obj.get('href')}' target='_blank'>{text}</a>"

            html_parts.append(text)

        return "".join(html_parts)

    def _table_to_html(self, table_block: Dict[str, Any], indent: int = 0) -> str:
        """Convert Notion table to HTML"""
        table_id = table_block.get("id")
        indent_str = "    " * indent

        try:
            # Get table rows
            rows = self._get_all_blocks(table_id)

            if not rows:
                return ""

            html = f"{indent_str}<table>\n"

            for i, row_block in enumerate(rows):
                if row_block.get("type") == "table_row":
                    row_data = row_block.get("table_row", {})
                    cells = row_data.get("cells", [])

                    tag = "th" if i == 0 else "td"  # First row as header
                    html += f"{indent_str}    <tr>\n"

                    for cell in cells:
                        cell_text = self._rich_text_to_html(cell)
                        html += f"{indent_str}        <{tag}>{cell_text}</{tag}>\n"

                    html += f"{indent_str}    </tr>\n"

            html += f"{indent_str}</table>\n"
            return html

        except Exception as e:
            logger.error(f"Error converting table {table_id} to HTML: {e}")
            return ""

    def _get_file_url(self, block_data: Dict[str, Any]) -> Optional[str]:
        """Extract file URL from block data"""
        file_type = block_data.get("type")

        if file_type == "file":
            return block_data.get("file", {}).get("url")
        elif file_type == "external":
            return block_data.get("external", {}).get("url")

        return None

    def _escape_html(self, text: str) -> str:
        """Escape HTML special characters"""
        return (text
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;")
                .replace("'", "&#39;"))

    def _extract_description(self, page: Dict[str, Any], blocks: List[Dict[str, Any]]) -> str:
        """Extract description from page properties or first paragraph"""
        # Try to get from page properties first
        properties = page.get("properties", {})
        for prop_name, prop_data in properties.items():
            if prop_name.lower() in ["description", "summary"] and prop_data.get("type") == "rich_text":
                rich_text = prop_data.get("rich_text", [])
                if rich_text:
                    return "".join([t.get("plain_text", "") for t in rich_text])

        # Fall back to first paragraph
        for block in blocks:
            if block.get("type") == "paragraph":
                block_data = block.get("paragraph", {})
                rich_text = block_data.get("rich_text", [])
                if rich_text:
                    text = "".join([t.get("plain_text", "") for t in rich_text])
                    # Limit to first 200 characters
                    return text[:200] + "..." if len(text) > 200 else text

        return "Imported from Notion"
