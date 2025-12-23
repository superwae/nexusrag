"""
Utility script to easily switch between databases.
Usage: python switch_database.py [pinecone|qdrant|azure]
"""

import sys
import os
from pathlib import Path

def switch_database(db_type: str):
    """Switch the current database in .env file."""
    
    # Validate database type
    valid_databases = ["pinecone", "qdrant", "azure"]
    if db_type.lower() not in valid_databases:
        print(f"[ERROR] Invalid database type: {db_type}")
        print(f"Valid options: {', '.join(valid_databases)}")
        return False
    
    db_type = db_type.lower()
    
    # Read .env file
    env_file = Path(".env")
    if not env_file.exists():
        print("[ERROR] .env file not found. Please create one first.")
        print("You can copy .env.example as a template.")
        return False
    
    # Read current content
    with open(env_file, 'r') as f:
        lines = f.readlines()
    
    # Update CURRENT_DATABASE line
    updated = False
    new_lines = []
    for line in lines:
        if line.strip().startswith("CURRENT_DATABASE="):
            new_lines.append(f"CURRENT_DATABASE={db_type}\n")
            updated = True
        else:
            new_lines.append(line)
    
    # If CURRENT_DATABASE wasn't found, add it
    if not updated:
        new_lines.insert(0, f"CURRENT_DATABASE={db_type}\n")
    
    # Write back to .env
    with open(env_file, 'w') as f:
        f.writelines(new_lines)
    
    print(f"[OK] Switched to {db_type.upper()} database")
    print(f"\nNext steps:")
    print(f"1. Run 'python ingest.py' to ingest data into {db_type}")
    print(f"2. Run 'python rag_app.py' to start the RAG system with {db_type}")
    
    return True

def main():
    """Main function."""
    if len(sys.argv) != 2:
        print("Usage: python switch_database.py [pinecone|qdrant|azure]")
        print("\nExample:")
        print("  python switch_database.py qdrant")
        sys.exit(1)
    
    db_type = sys.argv[1]
    success = switch_database(db_type)
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
