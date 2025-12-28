"""
Enhanced Question Classifier with GPT-4o and Caching

Improvements:
- Uses GPT-4o (best model for classification tasks)
- Memory caching for template database queries (5-minute TTL)
- Few-shot examples with realistic template data
- Structured JSON output with validation
- Uses existing OpenAI service infrastructure
- Faster and more accurate classification
"""

import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import os
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dotenv import load_dotenv
import psycopg2
from azure.storage.blob import BlobServiceClient

# Use existing LLM service
from src.rag_knowledge_base.services.llm_service import create_openai_service

load_dotenv()

# PostgreSQL connection parameters
DB_HOST = os.getenv("DB_HOST", "lynxai-rag-auth-db.postgres.database.azure.com")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "rag_auth_db")
DB_USER = os.getenv("DB_USER", "ragadmin")
DB_PASSWORD = os.getenv("DB_PASSWORD", "RagDb2025!Secure")

# Azure Blob Storage connection parameters
AZURE_STORAGE_ACCOUNT_NAME = os.getenv("AZURE_STORAGE_ACCOUNT_NAME")
AZURE_STORAGE_ACCOUNT_KEY = os.getenv("AZURE_STORAGE_ACCOUNT_KEY")
AZURE_STORAGE_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER_NAME", "rag-templates")

# Cache for template data - Persistent cache with on-demand refresh
_templates_cache: Optional[List[Dict]] = None


def get_templates_cached(force_refresh: bool = False) -> List[Dict]:
    """
    Fetch templates from database with persistent memory caching.
    Cache remains in memory until explicitly refreshed.

    Args:
        force_refresh: If True, force refresh from database regardless of cache

    Returns:
        List of template dictionaries with template_name, description, and url
    """
    global _templates_cache

    # Check if cache exists and not forcing refresh
    if _templates_cache is not None and not force_refresh:
        print(f"✓ Using cached templates ({len(_templates_cache)} templates)")
        return _templates_cache

    # Cache miss or forced refresh - fetch from database
    if force_refresh:
        print("⟳ Force refreshing templates from database...")
    else:
        print("⟳ Fetching templates from database (first load)...")
    templates_data = []

    try:
        connection = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            database=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD
        )

        cursor = connection.cursor()
        query = "SELECT template_name, description, url FROM templates ORDER BY template_id;"
        cursor.execute(query)
        results = cursor.fetchall()

        for template_name, description, url in results:
            templates_data.append({
                "template_name": template_name,
                "description": description,
                "url": url
            })

        cursor.close()
        connection.close()

        # Update cache (persistent - no TTL)
        _templates_cache = templates_data
        print(f"✓ Cached {len(templates_data)} templates (persistent cache)")

    except (Exception, psycopg2.Error) as error:
        print(f"⚠️  Could not fetch templates from database: {error}")
        templates_data = []
        # If fetch failed but cache exists, return cached data
        if _templates_cache is not None:
            print(f"  → Returning existing cache ({len(_templates_cache)} templates)")
            return _templates_cache

    return templates_data


def create_enhanced_prompt(user_question: str, templates_data: List[Dict]) -> str:
    """
    Create an enhanced classification prompt with few-shot examples.

    Args:
        user_question: The user's query
        templates_data: List of available templates

    Returns:
        Formatted prompt string
    """
    # Format templates for the prompt
    templates_text = ""
    if templates_data:
        templates_text = "\n\nAVAILABLE TEMPLATES:\n"
        for idx, template in enumerate(templates_data, 1):
            templates_text += f"{idx}. Template Name: {template['template_name']}\n"
            templates_text += f"   Description: {template['description']}\n"
            templates_text += f"   URL: {template['url']}\n\n"

    prompt = f"""ROLE: You are an expert intent classifier for a RAG system routing user queries.

TASK: Classify the user's intent AND identify specific templates if applicable.

USER QUERY: "{user_question}"
{templates_text}

CLASSIFICATION CATEGORIES:

1. template_request - User wants to DOWNLOAD/USE the complete template file
   IMPORTANT: Detect template requests even WITHOUT the word "template"

   ✓ "give me the SOP" (implicit - wants the SOP file)
   ✓ "I need the EOD report" (implicit - wants the report file)
   ✓ "send me the bio" (implicit - wants the bio file)
   ✓ "give me the SOP template" (explicit)
   ✓ "I need an EOD" (implicit - wants the EOD file)
   ✓ "can I get the briefing note" (implicit)

   ✗ "explain the SOP" (info_request - wants explanation)
   ✗ "what should be in the EOD report" (info_request - wants guidance)
   ✗ "how to write an SOP" (info_request - wants instructions)

2. info_request - User wants INFORMATION, EXPLANATION, GUIDANCE, or LINKS
   ✓ "how to write an SOP"
   ✓ "what goes in the self-check section"
   ✓ "explain EOD report structure"
   ✓ "what should be included in a bio"
   ✓ "tell me about briefing notes"

3. template_edit - User wants to MODIFY an existing template they have
   ✓ "update this template"
   ✓ "change the SOP format"
   ✓ "modify the bio section"

4. ambiguous - Intent is unclear or confidence < 0.65
   ✓ vague requests
   ✓ multiple mixed intents

5. none - Unrelated to templates or knowledge base
   ✓ "what's the weather"
   ✓ "hello"
   ✓ "tell me a joke"

CRITICAL RULES:
1. Analyze the query SEMANTICALLY, not just keywords
2. **DETECT IMPLICIT REQUESTS:** "give me EOD" = template_request (even without "template" word)
3. **ACTION VERBS indicate template_request:** "give me", "send me", "I need", "can I get"
4. **EXPLANATION VERBS indicate info_request:** "explain", "how to", "what should be in", "tell me about"
5. If asking about template SECTIONS/PARTS/CONTENT → classify as "info_request"
6. For template matching: confidence threshold = 0.5
7. Conservative classification: if confidence < 0.65 → "ambiguous"
8. Match template names EXACTLY as they appear in the list

FEW-SHOT EXAMPLES (based on actual templates):

Example 1 (Implicit Template Request - NO "template" word):
Query: "give me the EOD report"
Output: {{"intent": "template_request", "target": "templates_db", "confidence": 0.95, "rationale": "User requests the EOD report file using action verb 'give me', indicating they want the actual file/template.", "template_name": "EOD Report", "template_url": "SOP Sending End-of-Day (EOD) Reports .html", "match_confidence": 0.98, "match_reasoning": "Exact match for EOD Report template"}}

Example 2 (Info Request - Explanation verb):
Query: "explain what should be in an EOD report"
Output: {{"intent": "info_request", "target": "knowledge_db", "confidence": 0.92, "rationale": "User wants guidance on EOD report content using explanation verb 'explain', not requesting the file.", "template_name": null, "template_url": null}}

Example 3 (Implicit Template Request - "I need"):
Query: "I need a bio"
Output: {{"intent": "template_request", "target": "templates_db", "confidence": 0.96, "rationale": "User requests the bio file using action phrase 'I need', indicating they want the actual template.", "template_name": "Bio Template", "template_url": "Bio_template.html", "match_confidence": 0.95, "match_reasoning": "Match for Bio Template based on 'bio' keyword"}}

Example 4 (Info Request - "how to"):
Query: "how to book a flight for my executive"
Output: {{"intent": "info_request", "target": "knowledge_db", "confidence": 0.88, "rationale": "User wants information about procedures using 'how to', not requesting a file.", "template_name": null, "template_url": null}}

Example 5 (Implicit Template Request - "send me"):
Query: "send me the SOP"
Output: {{"intent": "template_request", "target": "templates_db", "confidence": 0.97, "rationale": "User requests the SOP file using action verb 'send me', indicating they want the actual file/template.", "template_name": "SOP Template", "template_url": "SOP_Template.html", "match_confidence": 0.99, "match_reasoning": "Direct match for SOP Template"}}

Example 6 (Info Request - "what goes in"):
Query: "what goes in the briefing note"
Output: {{"intent": "info_request", "target": "knowledge_db", "confidence": 0.90, "rationale": "User asks about content/structure using 'what goes in', not requesting the template file.", "template_name": null, "template_url": null}}

Example 7 (Implicit Template Request - "can I get"):
Query: "can I get the briefing note"
Output: {{"intent": "template_request", "target": "templates_db", "confidence": 0.94, "rationale": "User requests the briefing note file using action phrase 'can I get', indicating they want the actual file.", "template_name": "Pre-Meeting Briefing Note Template", "template_url": "Pre-Meeting Briefing_Note_Template.html", "match_confidence": 0.96, "match_reasoning": "Match for Pre-Meeting Briefing Note Template"}}

OUTPUT FORMAT (strict JSON):
{{
  "intent": "template_request" | "info_request" | "template_edit" | "ambiguous" | "none",
  "target": "templates_db" | "knowledge_db" | "both" | "none",
  "confidence": 0.0 to 1.0,
  "rationale": "Brief explanation (1-2 sentences)",
  "template_name": "exact name from list" | "No match" | null,
  "template_url": "exact URL from list" | null,
  "match_confidence": 0.0 to 1.0 (only if template_request, otherwise omit),
  "match_reasoning": "why this template matches" (only if template_request, otherwise omit)
}}

IMPORTANT: Return ONLY the JSON object. No markdown code blocks, no additional text."""

    return prompt


def classify_and_identify_template(user_question: str) -> Dict:
    """
    Enhanced LLM call to classify intent AND identify specific template if needed.

    Uses:
    - GPT-4o model (best for classification)
    - Structured JSON output
    - Memory caching for templates
    - Realistic few-shot examples

    Args:
        user_question: The user's question

    Returns:
        Dictionary with intent classification and template identification
    """
    try:
        # Step 1: Get cached templates
        templates_data = get_templates_cached()

        # Step 2: Create enhanced prompt
        prompt = create_enhanced_prompt(user_question, templates_data)

        # Step 3: Call GPT-4o using existing service
        print("\n🤖 Calling GPT-4o for classification...")

        # Create OpenAI service with GPT-4o
        llm_service = create_openai_service(model="gpt-4o")

        # Generate JSON response
        result = llm_service.generate_json_response(
            system_prompt="You are an expert intent classifier. Return only valid JSON matching the requested format.",
            user_prompt=prompt,
            temperature=0.3,
            max_tokens=600
        )

        print(f"✓ Classification complete: {result.get('intent', 'unknown')}")

        return result

    except Exception as e:
        print(f"⚠️  Error calling LLM: {e}")
        import traceback
        traceback.print_exc()
        return {
            "intent": "ambiguous",
            "target": "both",
            "confidence": 0.0,
            "rationale": f"Error occurred during classification: {str(e)}",
            "template_name": None,
            "template_url": None
        }


def load_template_content(template_url: str) -> Optional[str]:
    """
    Loads template content from Azure Blob Storage.

    Args:
        template_url: The URL/path to the template file

    Returns:
        The content of the template as a string, or None if file not found
    """
    try:
        print(f"\n📥 Fetching template from Azure Blob Storage...")
        print(f"   Path: {template_url}")

        # Extract filename from URL
        if template_url.startswith("http://") or template_url.startswith("https://"):
            blob_name = template_url.split('/')[-1]
        else:
            blob_name = template_url
            # Remove any 'templates/' prefix if present
            blob_name = blob_name.replace("templates/", "").replace("templates\\", "")

        # Create blob client
        if AZURE_STORAGE_ACCOUNT_KEY:
            account_url = f"https://{AZURE_STORAGE_ACCOUNT_NAME}.blob.core.windows.net"
            blob_service_client = BlobServiceClient(
                account_url=account_url,
                credential=AZURE_STORAGE_ACCOUNT_KEY
            )
        else:
            print("✗ Azure Storage credentials not configured")
            return None

        # Get blob client for the specific file
        blob_client = blob_service_client.get_blob_client(
            container=AZURE_STORAGE_CONTAINER_NAME,
            blob=blob_name
        )

        # Check if blob exists
        if not blob_client.exists():
            print(f"✗ Template '{blob_name}' not found in container '{AZURE_STORAGE_CONTAINER_NAME}'")
            return None

        # Download blob content
        blob_data = blob_client.download_blob()
        content = blob_data.readall()

        # Try to decode as UTF-8 text
        try:
            text_content = content.decode('utf-8')
            print(f"✓ Successfully retrieved template ({len(text_content)} characters)")
            return text_content
        except UnicodeDecodeError:
            try:
                text_content = content.decode('latin-1')
                print(f"✓ Successfully retrieved template using latin-1 encoding")
                return text_content
            except Exception as e:
                print(f"✗ Failed to decode template content: {e}")
                return None

    except Exception as e:
        print(f"\n✗ Error loading template from blob storage: {e}")
        import traceback
        traceback.print_exc()
        return None


def process_user_query(user_question: str) -> str:
    """
    Main API function to process user query.

    Args:
        user_question: The user's question

    Returns:
        - Template content (str) if it's a template request
        - "Not a template request, Heading to the knowledge base" otherwise
    """
    try:
        # Classify and identify template
        result = classify_and_identify_template(user_question)

        # Check if it's a template request
        if result.get('intent') == 'template_request':
            # Check if template was identified
            if result.get('template_name') != 'No match' and result.get('template_url'):
                # Load template content
                template_content = load_template_content(result.get('template_url'))

                if template_content:
                    return template_content
                else:
                    return f"Template '{result.get('template_name')}' identified but file not found."
            else:
                return "No matching template found for your request."
        else:
            # Not a template request - heading to knowledge base
            return "Not a template request, Heading to the knowledge base"

    except Exception as e:
        print(f"⚠️  Error processing query: {e}")
        import traceback
        traceback.print_exc()
        return "Error processing your request."


def clear_cache():
    """Clear the templates cache (useful for testing or after database updates)"""
    global _templates_cache
    _templates_cache = None
    print("✓ Cache cleared")


def refresh_cache():
    """Refresh the cache by forcing a database fetch"""
    return get_templates_cached(force_refresh=True)


# Example usage for testing
if __name__ == "__main__":
    print("\n" + "="*80)
    print("ENHANCED QUESTION CLASSIFIER TEST")
    print("Using GPT-4o with Memory Caching")
    print("="*80)

    # Test cases with realistic queries
    test_queries = [
        "give me the EOD report template",
        "explain what should be in an EOD report",
        "I need the bio template",
        "how to book a flight",
        "send me the SOP template",
        "what goes in a briefing note",
        "give me the Pre-Meeting Briefing Note template"
    ]

    for i, query in enumerate(test_queries, 1):
        print(f"\n{'='*80}")
        print(f"TEST {i}: {query}")
        print('='*80)

        response = process_user_query(query)

        if "Not a template request" in response:
            print(f"✓ Result: Routing to knowledge base")
        elif "not found" in response.lower() or "error" in response.lower():
            print(f"⚠️  Result: {response}")
        else:
            print(f"✓ Result: Template content retrieved ({len(response)} characters)")

        print()

    print("\n" + "="*80)
    print("TESTING COMPLETE")
    print("="*80)
    print("\nTo use in your code:")
    print("  from scripts.questionClassifier_enhanced import process_user_query")
    print("  response = process_user_query(user_question)")
    print("="*80)
