# Template Classification using OpenAI GPT
# Model: gpt-4o-mini (fast and cost-effective for classification)

import os
import json
from dotenv import load_dotenv
from openai import OpenAI
import psycopg2
from psycopg2 import pool
from azure.storage.blob import BlobServiceClient
from urllib.parse import unquote

load_dotenv()

# Initialize OpenAI client
openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# PostgreSQL connection parameters
DB_HOST = os.getenv("DB_HOST", "youmna-rag-auth-db.postgres.database.azure.com")  # Changed from "postgresql" to "localhost"
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "rag_auth_db")
DB_USER = os.getenv("DB_USER", "ragadmin")
DB_PASSWORD = os.getenv("DB_PASSWORD", "RagDb2025!Secure")

# Azure Blob Storage connection parameters
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
AZURE_STORAGE_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER_NAME", "rag-templates")

# ========================================
# IN-MEMORY TEMPLATE CACHE
# ========================================
# Cache is populated at app startup and reused for all classification calls
_templates_cache = []
_cache_initialized = False

def initialize_template_cache():
    """
    Load all templates from PostgreSQL database into memory cache.
    This should be called once at application startup.

    Returns:
        int: Number of templates loaded
    """
    global _templates_cache, _cache_initialized

    if _cache_initialized:
        print("✓ Template cache already initialized")
        return len(_templates_cache)

    try:
        print("🔄 Initializing template cache from database...")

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

        _templates_cache = []
        for template_name, description, url in results:
            _templates_cache.append({
                "template_name": template_name,
                "description": description,
                "url": url
            })

        cursor.close()
        connection.close()

        _cache_initialized = True
        print(f"✓ Template cache initialized with {len(_templates_cache)} templates")

        return len(_templates_cache)

    except (Exception, psycopg2.Error) as error:
        print(f"❌ Error initializing template cache: {error}")
        _templates_cache = []
        _cache_initialized = False
        return 0

def get_templates_from_cache():
    """
    Get templates from in-memory cache.
    If cache is not initialized, initialize it first.

    Returns:
        list: List of template dictionaries
    """
    global _templates_cache, _cache_initialized

    if not _cache_initialized:
        initialize_template_cache()

    return _templates_cache

def classify_and_identify_template(user_question: str):
    """
    LLM call to classify intent AND identify specific template if needed.
    Uses in-memory cache for templates (no database call per request).

    Args:
        user_question: The user's question

    Returns:
        Dictionary with intent classification and template identification
    """

    # Step 1: Get templates from in-memory cache (fast!)
    templates_data = get_templates_from_cache()

    # Step 2: Format templates for the prompt
    templates_text = ""
    if templates_data:
        templates_text = "\n\nAvailable Templates:\n"
        for idx, template in enumerate(templates_data, 1):
            templates_text += f"{idx}. Template Name: {template['template_name']}\n"
            templates_text += f"   Description: {template['description']}\n"
            templates_text += f"   URL: {template['url']}\n\n"
    
    # Step 3: Create comprehensive prompt for LLM call
    prompt = f"""
System: You are a smart router-classifier for a RAG system. Your job is to:
1. Classify the user's intent
2. If they're asking for a template, identify which specific template they want

User Query: "{user_question}"
{templates_text}

Your task:
1. Determine the user's intent:
   - "template_request": User wants THE ENTIRE TEMPLATE FILE to download/use
     * Examples: "give me the SOP template", "I need the EOD report template", "send me the bio template"
     * NOT examples: "explain the SOP template", "what should be in the SOP", "how to fill the EOD report"
     * NOT examples: "give me the link for ..." (requests for links should be classified as info_request unless the user explicitly asks for the full template file)
   
   - "info_request": User wants INFORMATION, EXPLANATION, GUIDANCE, or a LINK to a template/page (including template sections)
     * Examples: "how to write an SOP", "what is the self-check section", "explain the EOD report structure", "give me the link for EA task tracker"
     * This includes questions about PARTS/SECTIONS of templates: "what goes in the X section", "explain the Y part"
     * Requests for links (e.g., "give me the link for ...") should be classified as info_request unless the user asks for the full template file
   
   - "template_edit": User wants to modify/adapt an existing template they have
     * Examples: "update this template", "change the SOP format", "modify the bio section"
   
   - "ambiguous": Intent is unclear or mixed
     * Examples: vague requests, multiple intents combined

CRITICAL: If user asks about a SECTION, PART, CONTENT, or LINK of a template (not the whole file), classify as "info_request"

2. If intent is "template_request" AND templates are available:
   - Match the user's query to the most relevant template from the list
   - Return the EXACT template_name and URL from the list
   - If no good match (confidence < 0.5), set template_name to "No match"

3. If intent is NOT "template_request":
   - Set template_name to null and url to null

Return ONLY valid JSON with these keys:
{{
  "intent": "template_request" | "info_request" | "template_edit" | "ambiguous",
  "target": "templates_db" | "knowledge_db" | "both",
  "confidence": 0.0 to 1.0,
  "rationale": "1-2 sentences explaining your classification",
  "template_name": "exact template name from list or 'No match' or null",
  "template_url": "exact URL from list or null",
  "match_confidence": 0.0 to 1.0 (only if template_request),
  "match_reasoning": "why this template matches" (only if template_request)
}}

Rules:
- Be conservative: if confidence < 0.65, set intent="ambiguous"
- For template matching: if match_confidence < 0.5, return "No match"
- Return template_name and template_url EXACTLY as they appear in the list
- Output strict JSON only — no additional text

"""
    
    try:
        print("\n🤖 Calling OpenAI GPT-4o-mini for classification...")

        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a classification assistant that returns only valid JSON."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,  # Lower temperature for more consistent classification
            response_format={"type": "json_object"}  # Ensure JSON response
        )

        # Parse the JSON from response
        response_text = response.choices[0].message.content.strip()

        # Additional cleanup if needed
        if response_text.startswith('```json'):
            response_text = response_text[7:]
        if response_text.startswith('```'):
            response_text = response_text[3:]
        if response_text.endswith('```'):
            response_text = response_text[:-3]
        response_text = response_text.strip()

        result = json.loads(response_text)
        print("✓ OpenAI response received and parsed")
        print(f"   Intent: {result['intent']}")

        return result

    except Exception as e:
        print(f"Error calling OpenAI: {e}")
        import traceback
        traceback.print_exc()
        return {
            "intent": "ambiguous",
            "target": "both",
            "confidence": 0.0,
            "rationale": "Error occurred during classification",
            "template_name": None,
            "template_url": None
        }

def load_template_content(template_url: str):
    """
    Loads template content from Azure Blob Storage.

    Args:
        template_url: The URL/path to the template file

    Returns:
        The content of the template as a string, or None if file not found
    """
    try:
        print(f"\nFetching template from Azure Blob Storage...")
        print(f"Path/URL from LLM: {template_url}")

        # Extract filename from URL
        if template_url.startswith("http://") or template_url.startswith("https://"):
            # Extract filename from URL
            # Example: https://youmnaragstorage.blob.core.windows.net/search-templates/Bio_template.html
            blob_name = template_url.split('/')[-1]
            # URL-decode the blob name (convert %20 to spaces, %28 to (, etc.)
            blob_name = unquote(blob_name)
            print(f"Extracted and decoded blob name from URL: {blob_name}")
        else:
            # If it's just a filename, use it directly
            blob_name = template_url
            # Remove any 'templates/' prefix if present
            blob_name = blob_name.replace("templates/", "").replace("templates\\", "")
            print(f"Using blob name: {blob_name}")

        # Create blob client
        print(f"Connecting to storage account: {AZURE_STORAGE_CONTAINER_NAME}")

        # Build connection string or use account key
        if AZURE_STORAGE_CONNECTION_STRING:
            blob_service_client = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)
        else:
            # Construct connection string from account name and key
            from os import getenv
            account_name = getenv("AZURE_STORAGE_ACCOUNT_NAME")
            account_key = getenv("AZURE_STORAGE_ACCOUNT_KEY")

            if account_key:
                account_url = f"https://{account_name}.blob.core.windows.net"
                blob_service_client = BlobServiceClient(account_url=account_url, credential=account_key)
            else:
                print("✗ Azure Storage credentials not configured")
                return None

        # Try to find the blob with multiple name variations
        blob_names_to_try = [
            blob_name,  # Exact name from URL
            blob_name.strip(),  # Remove leading/trailing spaces
            blob_name.replace(' .', '.'),  # Remove space before extension
            blob_name.strip().replace(' .', '.'),  # Both fixes
        ]

        # Remove duplicates while preserving order
        blob_names_to_try = list(dict.fromkeys(blob_names_to_try))

        blob_client = None
        actual_blob_name = None

        for name_variation in blob_names_to_try:
            try:
                test_client = blob_service_client.get_blob_client(
                    container=AZURE_STORAGE_CONTAINER_NAME,
                    blob=name_variation
                )
                if test_client.exists():
                    blob_client = test_client
                    actual_blob_name = name_variation
                    if name_variation != blob_name:
                        print(f"✓ Found blob with variation: '{name_variation}' (original: '{blob_name}')")
                    break
            except Exception as e:
                continue

        # If no variation found, return error
        if not blob_client or not actual_blob_name:
            print(f"✗ Template '{blob_name}' not found in container '{AZURE_STORAGE_CONTAINER_NAME}'")
            print(f"  Tried variations: {blob_names_to_try}")
            return None

        # Download blob content
        print(f"Downloading template from blob storage...")
        blob_data = blob_client.download_blob()
        content = blob_data.readall()

        # Try to decode as UTF-8 text
        try:
            text_content = content.decode('utf-8')
            print(f"✓ Successfully retrieved template from blob storage ({len(text_content)} characters)")
            return text_content
        except UnicodeDecodeError:
            print("  Warning: UTF-8 decoding failed, trying with latin-1 encoding...")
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

def process_user_query(user_question: str):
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
                    # Return the template content (text or binary)
                    return template_content
                else:
                    # Template not found in file system
                    return f"Template '{result.get('template_name')}' identified but file not found."
            else:
                # No matching template found
                return "No matching template found for your request."
        else:
            # Not a template request - heading to knowledge base
            return "Not a template request, Heading to the knowledge base"
    
    except Exception as e:
        print(f"Error processing query: {e}")
        import traceback
        traceback.print_exc()
        return "Error processing your request."

# Example usage for testing:
if __name__ == "__main__":
    # Example: Just call the function with your question as a parameter
    
    # Test example 1: Template request
    print("\n" + "="*70)
    print("TEST 1: Template Request")
    print("="*70)
    response1 = process_user_query("I need the EOD report")
    print(f"Response: {response1[:200] if isinstance(response1, str) and len(response1) > 200 else response1}")
    
    # Test example 2: Knowledge base request
    print("\n" + "="*70)
    print("TEST 2: Knowledge Base Request")
    print("="*70)
    response2 = process_user_query("How do I write a professional email?")
    print(f"Response: {response2}")
    
    print("\n" + "="*70)
    print("Function is ready to use!")
    print("="*70)
    print("\nTo use in your code:")
    print("  from questionClassifier import process_user_query")
    print("  response = process_user_query(user_question)")
    print("="*70)
