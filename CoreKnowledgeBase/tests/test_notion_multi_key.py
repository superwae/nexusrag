#!/usr/bin/env python3
"""
Simple test script for multi-key Notion ingestion

This script tests both single-key and multi-key modes and saves results to JSON files.
"""
import sys
import os
import json
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.ingestion_layer.notion_ingestion_service import NotionIngestionService


def test_notion_ingestion(api_key: str, key_name: str) -> dict:
    """Test ingestion with a single API key"""
    print(f"\n{'='*60}")
    print(f"Testing {key_name}")
    print(f"{'='*60}")
    
    try:
        # Initialize service
        notion_service = NotionIngestionService(notion_token=api_key)
        
        if not notion_service.is_configured():
            print(f"ERROR: {key_name} not configured")
            return {"error": "Service not configured", "key_name": key_name}
        
        print(f"OK: {key_name} service initialized")
        
        # Get documents
        print("Fetching documents...")
        documents = notion_service.fetch_documents()
        
        print(f"OK: Retrieved {len(documents)} documents")
        
        # Get stats
        stats = notion_service.get_stats()
        
        # Prepare results
        results = {
            "key_name": key_name,
            "api_key": api_key[:10] + "..." if api_key else "None",
            "timestamp": datetime.now().isoformat(),
            "success": True,
            "document_count": len(documents),
            "stats": stats,
            "documents": []
        }
        
        # Add full documents (all content)
        for doc in documents:
            doc_full = {
                "id": doc.get("id"),
                "title": doc.get("title", "Untitled"),
                "content": doc.get("content", ""),
                "metadata": doc.get("metadata", {}),
                "source": doc.get("source")
            }
            results["documents"].append(doc_full)
        
        print(f"OK: {key_name} test completed successfully")
        return results
        
    except Exception as e:
        print(f"ERROR: Error testing {key_name}: {e}")
        return {
            "key_name": key_name,
            "api_key": api_key[:10] + "..." if api_key else "None",
            "timestamp": datetime.now().isoformat(),
            "success": False,
            "error": str(e),
            "document_count": 0,
            "stats": {},
            "documents": []
        }


def test_multi_key_ingestion() -> dict:
    """Test ingestion with multiple API keys"""
    print(f"\n{'='*60}")
    print("Testing Multi-Key Notion Service")
    print(f"{'='*60}")
    
    try:
        # Get both keys
        notion_key_1 = os.getenv("NOTION_API_KEY")
        notion_key_2 = os.getenv("NOTION_API_KEY2")
        
        if not notion_key_1 or not notion_key_2:
            print("ERROR: Both NOTION_API_KEY and NOTION_API_KEY2 must be set for multi-key test")
            return {"error": "Missing API keys", "key_name": "multi_key"}
        
        # Initialize multi-key service
        notion_tokens = [notion_key_1, notion_key_2]
        notion_service = NotionIngestionService(notion_tokens=notion_tokens)
        
        if not notion_service.is_configured():
            print("ERROR: Multi-key service not configured")
            return {"error": "Service not configured", "key_name": "multi_key"}
        
        print(f"OK: Multi-key service initialized with {len(notion_tokens)} keys")
        
        # Get documents
        print("Fetching documents...")
        documents = notion_service.fetch_documents()
        
        print(f"OK: Retrieved {len(documents)} documents")
        
        # Get stats
        stats = notion_service.get_stats()
        
        # Prepare results
        results = {
            "key_name": "multi_key",
            "api_keys": [key[:10] + "..." for key in notion_tokens],
            "timestamp": datetime.now().isoformat(),
            "success": True,
            "document_count": len(documents),
            "stats": stats,
            "documents": []
        }
        
        # Add full documents (all content)
        for doc in documents:
            doc_full = {
                "id": doc.get("id"),
                "title": doc.get("title", "Untitled"),
                "content": doc.get("content", ""),
                "metadata": doc.get("metadata", {}),
                "source": doc.get("source")
            }
            results["documents"].append(doc_full)
        
        print(f"OK: Multi-key test completed successfully")
        return results
        
    except Exception as e:
        print(f"ERROR: Error testing multi-key service: {e}")
        return {
            "key_name": "multi_key",
            "api_keys": [],
            "timestamp": datetime.now().isoformat(),
            "success": False,
            "error": str(e),
            "document_count": 0,
            "stats": {},
            "documents": []
        }


def main():
    """Main test function"""
    print("Notion Multi-Key Ingestion Test")
    print("=" * 60)
    
    # Get API keys from environment
    notion_key_1 = os.getenv("NOTION_API_KEY")
    notion_key_2 = os.getenv("NOTION_API_KEY2")
    
    if not notion_key_1 and not notion_key_2:
        print("ERROR: No Notion API keys found in environment variables")
        print("   Please set NOTION_API_KEY and/or NOTION_API_KEY2")
        return
    
    print(f"Found keys: NOTION_API_KEY={'OK' if notion_key_1 else 'MISSING'}, NOTION_API_KEY2={'OK' if notion_key_2 else 'MISSING'}")
    
    # Test results storage
    all_results = {
        "test_timestamp": datetime.now().isoformat(),
        "environment": {
            "NOTION_API_KEY_set": bool(notion_key_1),
            "NOTION_API_KEY2_set": bool(notion_key_2)
        },
        "results": []
    }
    
    # Test single keys
    if notion_key_1:
        result_1 = test_notion_ingestion(notion_key_1, "NOTION_API_KEY")
        all_results["results"].append(result_1)
    
    if notion_key_2:
        result_2 = test_notion_ingestion(notion_key_2, "NOTION_API_KEY2")
        all_results["results"].append(result_2)
    
    # Test multi-key service
    if notion_key_1 and notion_key_2:
        result_multi = test_multi_key_ingestion()
        all_results["results"].append(result_multi)
    
    # Save comprehensive results
    with open("tests/notion_test_summary.json", "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)
    print(f"Saved comprehensive results to tests/notion_test_summary.json")
    
    # Print summary
    print(f"\n{'='*60}")
    print("Test Summary")
    print(f"{'='*60}")
    
    for result in all_results["results"]:
        status = "OK" if result.get("success", False) else "ERROR"
        key_name = result.get("key_name", "Unknown")
        doc_count = result.get("document_count", 0)
        print(f"{status} {key_name}: {doc_count} documents")
        
        if not result.get("success", False):
            print(f"   Error: {result.get('error', 'Unknown error')}")
    
    print(f"\nTest completed! Check tests/notion_test_summary.json for detailed results.")


if __name__ == "__main__":
    main()
