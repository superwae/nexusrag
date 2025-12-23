"""
Test script to verify database setup and switching functionality.
Run this to ensure all databases are properly configured.
"""

import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import os
from dotenv import load_dotenv

from src.rag_knowledge_base.data_access.adapters.factory import DatabaseFactory
from config.config import DATABASE_CONFIGS, validate_config

# Load environment variables
load_dotenv()

def test_database_connection(db_type: str):
    """Test connection to a specific database."""
    print(f"\n{'='*50}")
    print(f"Testing {db_type.upper()} Database")
    print(f"{'='*50}")
    
    try:
        # Check if configuration exists
        config = DATABASE_CONFIGS.get(db_type)
        if not config:
            print(f"[ERROR] No configuration found for {db_type}")
            return False
        
        # Create database adapter
        print(f"Creating {db_type} adapter...")
        db = DatabaseFactory.create_database(db_type)
        print(f"[OK] {db_type.capitalize()} adapter created successfully")
        
        # Try to get stats (won't fail if index doesn't exist)
        print(f"Getting database stats...")
        stats = db.get_stats()
        print(f"[OK] Stats retrieved: {stats}")
        
        # Test vector operations (optional - only if you want to test full functionality)
        test_vector = [0.1] * 3072  # Example vector with correct dimension
        print(f"Testing query operation...")
        results = db.query(vector=test_vector, top_k=1)
        print(f"[OK] Query successful (returned {len(results.get('matches', []))} results)")
        
        return True
        
    except Exception as e:
        print(f"[ERROR] Error testing {db_type}: {e}")
        return False

def main():
    """Main test function."""
    print("\n" + "="*60)
    print("DATABASE SETUP VERIFICATION")
    print("="*60)
    
    # Validate overall configuration
    print("\nValidating configuration...")
    if not validate_config():
        print("\n[WARNING] Please fix configuration issues before proceeding.")
        return
    
    # Test each database
    databases_to_test = ["pinecone", "qdrant"]  # Add "azure" when ready
    results = {}
    
    for db_type in databases_to_test:
        # Check if we have credentials for this database
        config = DATABASE_CONFIGS.get(db_type)
        
        if db_type == "pinecone" and not config.get("api_key"):
            print(f"\n[WARNING] Skipping {db_type}: No API key configured")
            results[db_type] = "Skipped - No API key"
            continue
            
        if db_type == "qdrant" and not config.get("url"):
            print(f"\n[WARNING] Skipping {db_type}: No URL configured")
            results[db_type] = "Skipped - No URL"
            continue
            
        if db_type == "azure" and (not config.get("endpoint") or not config.get("api_key")):
            print(f"\n[WARNING] Skipping {db_type}: Missing endpoint or API key")
            results[db_type] = "Skipped - Missing credentials"
            continue
        
        # Test the database
        success = test_database_connection(db_type)
        results[db_type] = "[OK] Working" if success else "[ERROR] Failed"
    
    # Print summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    for db_type, status in results.items():
        print(f"  {db_type.capitalize():12} : {status}")
    
    # Show current database setting
    current_db = os.getenv("CURRENT_DATABASE", "pinecone")
    print(f"\n[CURRENT] Database setting: {current_db.upper()}")
    print("\nTo switch databases, set CURRENT_DATABASE in your .env file")
    print("Options: pinecone, qdrant, azure")

if __name__ == "__main__":
    main()
