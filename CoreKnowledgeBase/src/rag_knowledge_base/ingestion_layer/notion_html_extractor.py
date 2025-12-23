"""
Notion HTML Extractor - Converts Notion pages to HTML with styles preserved
Used for template pages to maintain visual formatting
"""
import os
import logging
from typing import Dict, Any, List
from notion_client import Client

logger = logging.getLogger(__name__)


def convert_rich_text_to_html(rich_text_array: List[Dict[str, Any]]) -> str:
    """Convert Notion rich_text array to HTML with links and formatting preserved"""
    html_parts = []
    for rt in rich_text_array:
        # Handle case where rt might be a string representation of a dict
        if isinstance(rt, str):
            # Try to parse if it's a string representation
            try:
                import json
                rt = json.loads(rt.replace("'", '"'))
            except:
                # If it's just a plain string, use it as-is
                html_parts.append(rt)
                continue
        
        # Handle emoji blocks - check both direct type and nested structure
        if isinstance(rt, dict):
            if rt.get("type") == "emoji":
                emoji = rt.get("emoji", "")
                html_parts.append(emoji)
                continue
            
            # Handle text blocks
            text = rt.get("plain_text", "")
            if not text and rt.get("type") == "text":
                # Fallback: try to get text from text field
                text_obj = rt.get("text", {})
                if isinstance(text_obj, dict):
                    text = text_obj.get("content", "")
            
            href = rt.get("href")
            annotations = rt.get("annotations", {})
            
            # Apply formatting (order matters for nested tags)
            if annotations.get("code"):
                text = f"<code>{text}</code>"
            if annotations.get("bold"):
                text = f"<strong>{text}</strong>"
            if annotations.get("italic"):
                text = f"<em>{text}</em>"
            if annotations.get("strikethrough"):
                text = f"<s>{text}</s>"
            if annotations.get("underline"):
                text = f"<u>{text}</u>"
            
            # Apply link if present
            if href:
                text = f'<a href="{href}">{text}</a>'
            
            # Apply color if present (skip default)
            color = annotations.get("color", "default")
            if color != "default":
                text = f'<span class="color-{color}">{text}</span>'
            
            html_parts.append(text)
        else:
            # If it's not a dict, just append as string
            html_parts.append(str(rt))
    
    return "".join(html_parts)


def block_to_html(block: Dict[str, Any], notion_client: Client) -> str:
    """Convert a Notion block to HTML with styles"""
    block_type = block.get("type")
    block_id = block.get("id")
    block_data = block.get(block_type, {})
    
    html = ""
    
    # Get rich text content
    rich_text = block_data.get("rich_text", [])
    text_html = convert_rich_text_to_html(rich_text) if rich_text else ""
    
    if block_type == "paragraph":
        html = f"<p>{text_html}</p>\n"
    
    elif block_type == "heading_1":
        html = f"<h1>{text_html}</h1>\n"
    
    elif block_type == "heading_2":
        html = f"<h2>{text_html}</h2>\n"
    
    elif block_type == "heading_3":
        html = f"<h3>{text_html}</h3>\n"
    
    elif block_type == "bulleted_list_item":
        html = f"<li>{text_html}</li>\n"
    
    elif block_type == "numbered_list_item":
        html = f"<li>{text_html}</li>\n"
    
    elif block_type == "to_do":
        checked = block_data.get("checked", False)
        checkbox = "checked" if checked else ""
        html = f"<input type='checkbox' {checkbox} disabled> {text_html}<br>\n"
    
    elif block_type == "toggle":
        html = f"<details open><summary>{text_html}</summary>\n"
        # Note: Children will be added, then we need to close with </details>
        # This is handled in extract_children_recursive
    
    elif block_type == "quote":
        html = f"<blockquote>{text_html}</blockquote>\n"
    
    elif block_type == "callout":
        icon_data = block_data.get("icon", {})
        icon = "💡"  # Default icon
        if isinstance(icon_data, dict):
            if icon_data.get("type") == "emoji":
                icon = icon_data.get("emoji", "💡")
            elif icon_data.get("type") == "external":
                icon_url = icon_data.get("external", {}).get("url", "")
                if icon_url:
                    icon = f'<img src="{icon_url}" alt="icon" style="width: 1.2em; height: 1.2em; vertical-align: middle;">'
            elif icon_data.get("type") == "file":
                icon_url = icon_data.get("file", {}).get("url", "")
                if icon_url:
                    icon = f'<img src="{icon_url}" alt="icon" style="width: 1.2em; height: 1.2em; vertical-align: middle;">'
        elif isinstance(icon_data, str):
            icon = icon_data
        html = f'<div class="callout">{icon} {text_html}</div>\n'
    
    elif block_type == "code":
        language = block_data.get("language", "")
        code_text = block_data.get("rich_text", [])
        code_content = "".join([rt.get("plain_text", "") for rt in code_text])
        html = f"<pre><code class='language-{language}'>{code_content}</code></pre>\n"
    
    elif block_type == "divider":
        html = "<hr>\n"
    
    elif block_type == "table":
        # Fetch table rows
        try:
            table_rows = []
            has_more = True
            next_cursor = None
            
            while has_more:
                params = {"block_id": block_id, "page_size": 100}
                if next_cursor:
                    params["start_cursor"] = next_cursor
                
                response = notion_client.blocks.children.list(**params)
                
                for row_block in response.get("results", []):
                    if row_block.get("type") == "table_row":
                        row_data = row_block.get("table_row", {})
                        cells = row_data.get("cells", [])
                        row_html = []
                        for cell in cells:
                            cell_html = convert_rich_text_to_html(cell)
                            row_html.append(f"<td>{cell_html}</td>")
                        table_rows.append(f"<tr>{''.join(row_html)}</tr>")
                
                has_more = response.get("has_more", False)
                next_cursor = response.get("next_cursor")
            
            if table_rows:
                html = f"<table border='1' style='border-collapse: collapse; width: 100%;'>\n{''.join(table_rows)}\n</table>\n"
        except Exception as e:
            html = f"<p>Error loading table: {e}</p>\n"
    
    elif block_type == "bookmark":
        url = block_data.get("url", "")
        caption = block_data.get("caption", [])
        caption_html = convert_rich_text_to_html(caption) if caption else url
        html = f'<div class="bookmark"><a href="{url}">{caption_html}</a></div>\n'
    
    elif block_type == "image":
        url = block_data.get("external", {}).get("url") or block_data.get("file", {}).get("url", "")
        caption = block_data.get("caption", [])
        caption_html = convert_rich_text_to_html(caption) if caption else ""
        html = f'<figure><img src="{url}" alt="{caption_html}" style="max-width: 100%;"><figcaption>{caption_html}</figcaption></figure>\n'
    
    elif block_type == "link_to_page":
        page_id = block_data.get("page_id")
        if page_id:
            html = f'<p><a href="https://notion.so/{page_id.replace("-", "")}">Link to page</a></p>\n'
    
    elif block_type == "child_database":
        # Render child database as a link to Notion instead of trying to query
        # This avoids API limitations with inline databases in Notion API 2025-09-03+
        try:
            database_id = block_id
            database = notion_client.databases.retrieve(database_id=database_id)
            database_title = ""
            
            # Extract database title from title property (if it exists)
            title_prop = database.get("title", [])
            if title_prop and isinstance(title_prop, list):
                database_title = "".join([rt.get("plain_text", "") for rt in title_prop])
            elif not database_title:
                # Try to get title from the first title property in properties
                properties = database.get("properties", {})
                for prop_name, prop_data in properties.items():
                    if prop_data.get("type") == "title":
                        database_title = prop_name
                        break
            
            # Get database URL (format for Notion links)
            database_url = f"https://notion.so/{database_id.replace('-', '')}"
            
            # Render as a styled link to the database in Notion
            if database_title:
                html = f'<div class="database-link" style="padding: 15px; margin: 10px 0; border: 2px solid #e0e0e0; border-radius: 8px; background-color: #f9f9f9;">\n'
                html += f'<h3 style="margin-top: 0;">📊 {database_title}</h3>\n'
                html += f'<p><a href="{database_url}" target="_blank" style="color: #0066cc; font-weight: bold;">→ Open database in Notion</a></p>\n'
                html += f'<p style="font-size: 0.9em; color: #666;"><em>Live database - view and edit in Notion</em></p>\n'
                html += '</div>\n'
            else:
                html = f'<div class="database-link" style="padding: 15px; margin: 10px 0; border: 2px solid #e0e0e0; border-radius: 8px; background-color: #f9f9f9;">\n'
                html += f'<h3 style="margin-top: 0;">📊 Database</h3>\n'
                html += f'<p><a href="{database_url}" target="_blank" style="color: #0066cc; font-weight: bold;">→ Open in Notion</a></p>\n'
                html += '</div>\n'
            
        except Exception as e:
            logger.error(f"Error loading database {block_id}: {e}")
            # Fallback: show a generic database link
            database_url = f"https://notion.so/{block_id.replace('-', '')}"
            html = f'<div class="database-link" style="padding: 15px; margin: 10px 0; border: 2px solid #e0e0e0; border-radius: 8px; background-color: #f9f9f9;">\n'
            html += f'<h3 style="margin-top: 0;">📊 Database</h3>\n'
            html += f'<p><a href="{database_url}" target="_blank" style="color: #0066cc; font-weight: bold;">→ Open in Notion</a></p>\n'
            html += '</div>\n'
    
    else:
        html = f"<p>{text_html}</p>\n"
    
    return html


def extract_children_recursive(block_id: str, notion_client: Client, parent_block_type: str = None) -> str:
    """Recursively extract child blocks as HTML"""
    html_parts = []
    
    try:
        has_more = True
        next_cursor = None
        
        while has_more:
            params = {"block_id": block_id, "page_size": 100}
            if next_cursor:
                params["start_cursor"] = next_cursor
            
            response = notion_client.blocks.children.list(**params)
            
            for block in response.get("results", []):
                html_parts.append(block_to_html(block, notion_client))
                
                # Recursively process children
                if block.get("has_children", False):
                    child_block_type = block.get("type")
                    html_parts.append(extract_children_recursive(block.get("id"), notion_client, child_block_type))
            
            has_more = response.get("has_more", False)
            next_cursor = response.get("next_cursor")
        
        # Close toggle blocks
        if parent_block_type == "toggle":
            html_parts.append("</details>\n")
            
    except Exception as e:
        logger.warning(f"Error extracting children for block {block_id}: {e}")
    
    return "".join(html_parts)


def extract_page_to_html_chunks(page_id: str, notion_client: Client) -> tuple[str, List[Dict[str, Any]]]:
    """
    Extract a Notion page and convert to HTML chunks
    
    Returns:
        tuple: (page_title, list of chunk dicts with HTML content)
    """
    # Fetch page info
    page = notion_client.pages.retrieve(page_id=page_id)
    page_title = ""
    
    # Extract title from page properties
    properties = page.get("properties", {})
    for prop_name, prop_data in properties.items():
        if prop_data.get("type") == "title":
            title_array = prop_data.get("title", [])
            if title_array:
                page_title = title_array[0].get("plain_text", "Untitled")
                break
    
    if not page_title:
        page_title = "Untitled"
    
    # Fetch all blocks
    html_chunks = []
    has_more = True
    next_cursor = None
    blocks = []
    
    while has_more:
        params = {"block_id": page_id, "page_size": 100}
        if next_cursor:
            params["start_cursor"] = next_cursor
        
        response = notion_client.blocks.children.list(**params)
        blocks.extend(response.get("results", []))
        
        has_more = response.get("has_more", False)
        next_cursor = response.get("next_cursor")
    
    # Process blocks into chunks
    current_chunk_html = []
    in_list = False
    list_type = None
    
    for block in blocks:
        block_type = block.get("type")
        block_html = block_to_html(block, notion_client)
        
        # Handle list items
        if block_type in ["bulleted_list_item", "numbered_list_item"]:
            if not in_list:
                tag = "ul" if block_type == "bulleted_list_item" else "ol"
                current_chunk_html.append(f"<{tag}>")
                in_list = True
                list_type = block_type
            current_chunk_html.append(block_html)
        else:
            if in_list:
                tag = "ul" if list_type == "bulleted_list_item" else "ol"
                current_chunk_html.append(f"</{tag}>")
                in_list = False
                list_type = None
            
            # If we have accumulated content, create a chunk
            if current_chunk_html and len(''.join(current_chunk_html)) > 500:
                chunk_content = ''.join(current_chunk_html)
                html_chunks.append({
                    "content": chunk_content,
                    "metadata": {
                        "page_id": page_id,
                        "page_title": page_title,
                        "content_format": "html"
                    }
                })
                current_chunk_html = []
            
            current_chunk_html.append(block_html)
        
        # Recursively process children
        if block.get("has_children", False):
            block_type_for_children = block.get("type")
            child_html = extract_children_recursive(block.get("id"), notion_client, block_type_for_children)
            current_chunk_html.append(child_html)
    
    # Close any open list
    if in_list:
        tag = "ul" if list_type == "bulleted_list_item" else "ol"
        current_chunk_html.append(f"</{tag}>")
    
    # Add final chunk
    if current_chunk_html:
        chunk_content = ''.join(current_chunk_html)
        html_chunks.append({
            "content": chunk_content,
            "metadata": {
                "page_id": page_id,
                "page_title": page_title,
                "content_format": "html"
            }
        })
    
    # If no chunks were created (e.g., page with only title), create at least one chunk
    if not html_chunks:
        html_chunks.append({
            "content": f"<h1>{page_title}</h1>",
            "metadata": {
                "page_id": page_id,
                "page_title": page_title,
                "content_format": "html"
            }
        })
    
    return page_title, html_chunks


def extract_page_to_full_html(page_id: str, notion_client: Client) -> tuple[str, str]:
    """
    Extract a Notion page and convert to full HTML document with styles
    
    Returns:
        tuple: (page_title, full_html_document)
    """
    # Fetch page info
    page = notion_client.pages.retrieve(page_id=page_id)
    page_title = ""
    
    # Extract title from page properties
    properties = page.get("properties", {})
    for prop_name, prop_data in properties.items():
        if prop_data.get("type") == "title":
            title_array = prop_data.get("title", [])
            if title_array:
                page_title = title_array[0].get("plain_text", "Untitled")
                break
    
    if not page_title:
        page_title = "Untitled"
    
    # Build HTML document
    html_parts = []
    html_parts.append("<!DOCTYPE html>")
    html_parts.append("<html><head>")
    html_parts.append("<meta charset='UTF-8'>")
    html_parts.append(f"<title>{page_title}</title>")
    html_parts.append("<style>")
    html_parts.append("""
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 900px; margin: 0 auto; padding: 20px; }
        h1, h2, h3 { margin-top: 1em; margin-bottom: 0.5em; }
        p { margin: 0.5em 0; line-height: 1.6; }
        ul, ol { margin: 1em 0; padding-left: 2em; }
        blockquote { border-left: 3px solid #ccc; padding-left: 1em; margin: 1em 0; color: #666; }
        code { background-color: #f4f4f4; padding: 2px 4px; border-radius: 3px; font-family: monospace; }
        pre { background-color: #f4f4f4; padding: 1em; border-radius: 5px; overflow-x: auto; }
        table { border-collapse: collapse; width: 100%; margin: 1em 0; }
        td, th { border: 1px solid #ddd; padding: 8px; text-align: left; }
        th { background-color: #f2f2f2; font-weight: bold; }
        img { max-width: 100%; height: auto; }
        .callout { padding: 1em; border-radius: 5px; margin: 1em 0; }
        a { color: #0066cc; text-decoration: none; }
        a:hover { text-decoration: underline; }
    """)
    html_parts.append("</style>")
    html_parts.append("</head><body>")
    html_parts.append(f"<h1>{page_title}</h1>")
    
    # Fetch all blocks
    has_more = True
    next_cursor = None
    blocks = []
    
    while has_more:
        params = {"block_id": page_id, "page_size": 100}
        if next_cursor:
            params["start_cursor"] = next_cursor
        
        response = notion_client.blocks.children.list(**params)
        blocks.extend(response.get("results", []))
        
        has_more = response.get("has_more", False)
        next_cursor = response.get("next_cursor")
    
    # Process blocks into HTML
    in_list = False
    list_type = None
    
    for block in blocks:
        block_type = block.get("type")
        block_html = block_to_html(block, notion_client)
        
        # Handle list items
        if block_type in ["bulleted_list_item", "numbered_list_item"]:
            if not in_list:
                tag = "ul" if block_type == "bulleted_list_item" else "ol"
                html_parts.append(f"<{tag}>")
                in_list = True
                list_type = block_type
            html_parts.append(block_html)
        else:
            if in_list:
                tag = "ul" if list_type == "bulleted_list_item" else "ol"
                html_parts.append(f"</{tag}>")
                in_list = False
                list_type = None
            html_parts.append(block_html)
        
        # Recursively process children
        if block.get("has_children", False):
            block_type_for_children = block.get("type")
            child_html = extract_children_recursive(block.get("id"), notion_client, block_type_for_children)
            html_parts.append(child_html)
    
    # Close any open list
    if in_list:
        tag = "ul" if list_type == "bulleted_list_item" else "ol"
        html_parts.append(f"</{tag}>")
    
    html_parts.append("</body></html>")
    
    full_html = "\n".join(html_parts)
    return page_title, full_html

