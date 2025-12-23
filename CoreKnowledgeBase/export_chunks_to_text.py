"""
Export All Database Chunks to Text File

This script exports all chunks from your vector database to a text file,
with each chunk separated by a line.

Usage:
    python export_chunks_to_text.py
"""

import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from datetime import datetime
from qdrant_client import QdrantClient
from config.config import QDRANT_URL, QDRANT_API_KEY, INDEX_NAME


def export_all_chunks_to_text(output_file: str = "all_chunks_export.txt"):
    """
    Export all chunks from the vector database to a text file.
    
    Args:
        output_file: Path to the output text file
    """
    print("=" * 70)
    print("Database Chunks Export Tool")
    print("=" * 70)
    print()
    
    # Initialize Qdrant client
    print(f"Connecting to Qdrant at {QDRANT_URL}...")
    
    try:
        if QDRANT_API_KEY:
            client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
        else:
            client = QdrantClient(url=QDRANT_URL)
        
        print(f"✓ Connected to Qdrant")
    except Exception as e:
        print(f"✗ Error connecting to Qdrant: {e}")
        return
    
    # Check collection
    collection_name = INDEX_NAME
    print(f"Using collection: {collection_name}")
    
    try:
        collection_info = client.get_collection(collection_name)
        total_points = collection_info.points_count
        print(f"✓ Found {total_points} chunks in the database")
    except Exception as e:
        print(f"✗ Error accessing collection '{collection_name}': {e}")
        print("\nAvailable collections:")
        try:
            collections = client.get_collections()
            for col in collections.collections:
                print(f"  - {col.name}")
        except:
            pass
        return
    
    if total_points == 0:
        print("\n⚠ No chunks found in the database. Nothing to export.")
        return
    
    # Scroll through all points
    print(f"\nExporting chunks to '{output_file}'...")
    
    try:
        chunks_exported = 0
        
        # Open output file
        with open(output_file, 'w', encoding='utf-8') as f:
            # Write header
            f.write("=" * 70 + "\n")
            f.write(f"Database Chunks Export - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Collection: {collection_name}\n")
            f.write(f"Total Chunks: {total_points}\n")
            f.write("=" * 70 + "\n\n")
            
            # Scroll through all points in batches
            offset = None
            batch_size = 100
            
            while True:
                # Scroll through points
                records, next_offset = client.scroll(
                    collection_name=collection_name,
                    limit=batch_size,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False  # We don't need the vectors, just the text
                )
                
                if not records:
                    break
                
                # Write each chunk
                for record in records:
                    chunks_exported += 1
                    
                    # Extract metadata
                    payload = record.payload or {}
                    text = payload.get('text', '[No text content]')
                    source = payload.get('source', 'Unknown')
                    chunk_id = payload.get('chunk_id', 'N/A')
                    file_type = payload.get('file_type', 'N/A')
                    
                    # Write chunk header
                    f.write(f"--- Chunk #{chunks_exported} (ID: {record.id}) ---\n")
                    f.write(f"Source: {source}\n")
                    f.write(f"Chunk ID: {chunk_id} | File Type: {file_type}\n")
                    f.write("-" * 70 + "\n")
                    
                    # Write chunk text
                    f.write(text)
                    f.write("\n")
                    
                    # Separator line
                    f.write("\n" + "=" * 70 + "\n\n")
                    
                    # Progress indicator
                    if chunks_exported % 50 == 0:
                        print(f"  Exported {chunks_exported}/{total_points} chunks...")
                
                # Check if we're done
                if next_offset is None:
                    break
                
                offset = next_offset
            
            # Write footer
            f.write("\n" + "=" * 70 + "\n")
            f.write(f"Export Complete - {chunks_exported} chunks exported\n")
            f.write("=" * 70 + "\n")
        
        print(f"\n✓ Successfully exported {chunks_exported} chunks to '{output_file}'")
        print(f"\n{'=' * 70}")
        print("Export Summary")
        print("=" * 70)
        print(f"Total chunks exported: {chunks_exported}")
        print(f"Output file: {output_file}")
        print(f"File size: {Path(output_file).stat().st_size / 1024:.2f} KB")
        print("=" * 70)
        
    except Exception as e:
        print(f"\n✗ Error during export: {e}")
        import traceback
        traceback.print_exc()


def main():
    """Main function"""
    print()
    
    # Get optional custom output filename
    import sys
    if len(sys.argv) > 1:
        output_file = sys.argv[1]
    else:
        output_file = "all_chunks_export.txt"
    
    # Run export
    export_all_chunks_to_text(output_file)
    
    print()


if __name__ == "__main__":
    main()
