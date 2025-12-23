"""
Export All Chunks to Text File
================================
This script retrieves all chunks/documents from the vector database
and saves them to a text file with metadata.

Supports: Qdrant, Pinecone, Azure
"""

import sys
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any
import os
from dotenv import load_dotenv

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from qdrant_client import QdrantClient
from config.config import INDEX_NAME, CURRENT_DATABASE

# Load environment variables
load_dotenv()

def export_chunks_from_qdrant(output_file: str):
    """
    Export all chunks from Qdrant database to a text file.
    
    Args:
        output_file: Path to the output text file
    """
    print("\n" + "="*70)
    print("EXPORTING ALL CHUNKS FROM QDRANT DATABASE")
    print("="*70 + "\n")
    
    # Get Qdrant connection details
    qdrant_url = os.getenv("QDRANT_URL", "http://localhost:6333")
    collection_name = INDEX_NAME
    
    print(f"📍 Qdrant URL: {qdrant_url}")
    print(f"📦 Collection: {collection_name}")
    print(f"📄 Output file: {output_file}\n")
    
    try:
        # Connect to Qdrant
        client = QdrantClient(url=qdrant_url)
        print("✓ Connected to Qdrant\n")
        
        # Get collection info
        collection_info = client.get_collection(collection_name)
        total_points = collection_info.points_count
        
        print(f"📊 Total points in collection: {total_points}")
        
        if total_points == 0:
            print("\n⚠️  No chunks found in the database!")
            return
        
        # Scroll through all points (Qdrant's way of getting all data)
        all_chunks = []
        offset = None
        batch_size = 100
        
        print(f"\n🔄 Retrieving chunks in batches of {batch_size}...")
        
        while True:
            # Scroll through points
            points, next_offset = client.scroll(
                collection_name=collection_name,
                limit=batch_size,
                offset=offset,
                with_payload=True,
                with_vectors=False  # We don't need the vectors, just metadata
            )
            
            if not points:
                break
            
            # Extract chunks from points
            for point in points:
                payload = point.payload or {}
                chunk_data = {
                    'id': payload.get('original_id', str(point.id)),
                    'text': payload.get('text', ''),
                    'source': payload.get('source', 'Unknown'),
                    'chunk_id': payload.get('chunk_id', 'N/A'),
                    'file_type': payload.get('file_type', ''),
                    'page_id': payload.get('page_id', ''),
                    'page_title': payload.get('page_title', '')
                }
                all_chunks.append(chunk_data)
            
            print(f"  Retrieved {len(all_chunks)}/{total_points} chunks...", end='\r')
            
            # Check if we've retrieved all points
            if next_offset is None:
                break
            
            offset = next_offset
        
        print(f"\n✓ Retrieved all {len(all_chunks)} chunks\n")
        
        # Write to file
        print(f"💾 Writing chunks to file...")
        with open(output_file, 'w', encoding='utf-8') as f:
            # Write header
            f.write("="*70 + "\n")
            f.write(f"VECTOR DATABASE CHUNKS EXPORT\n")
            f.write(f"Database: Qdrant\n")
            f.write(f"Collection: {collection_name}\n")
            f.write(f"Export Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Total Chunks: {len(all_chunks)}\n")
            f.write("="*70 + "\n\n")
            
            # Write each chunk
            for i, chunk in enumerate(all_chunks, 1):
                chunk_length = len(chunk['text'])
                f.write(f"\n{'─'*70}\n")
                f.write(f"CHUNK {i} of {len(all_chunks)}\n")
                f.write(f"{'─'*70}\n")
                f.write(f"ID: {chunk['id']}\n")
                f.write(f"Source: {chunk['source']}\n")
                f.write(f"Chunk ID: {chunk['chunk_id']}\n")
                f.write(f"Length: {chunk_length} characters\n")
                
                if chunk['file_type']:
                    f.write(f"File Type: {chunk['file_type']}\n")
                if chunk['page_id']:
                    f.write(f"Page ID: {chunk['page_id']}\n")
                if chunk['page_title']:
                    f.write(f"Page Title: {chunk['page_title']}\n")
                
                f.write(f"\n📝 CONTENT:\n")
                f.write(f"{'-'*70}\n")
                f.write(chunk['text'])
                f.write(f"\n{'-'*70}\n")
            
            # Write footer
            f.write(f"\n\n{'='*70}\n")
            f.write(f"END OF EXPORT - {len(all_chunks)} chunks total\n")
            f.write(f"{'='*70}\n")
        
        print(f"✓ Successfully exported {len(all_chunks)} chunks to: {output_file}\n")
        
        # Print summary statistics
        print("📊 EXPORT SUMMARY:")
        print(f"   Total chunks: {len(all_chunks)}")
        
        # Count chunks by source
        sources = {}
        for chunk in all_chunks:
            source = chunk['source']
            sources[source] = sources.get(source, 0) + 1
        
        print(f"\n   Chunks by source:")
        for source, count in sorted(sources.items(), key=lambda x: x[1], reverse=True):
            print(f"     • {source}: {count} chunks")
        
        print("\n" + "="*70 + "\n")
        
    except Exception as e:
        print(f"\n❌ Error exporting chunks: {e}")
        import traceback
        traceback.print_exc()


def main():
    """Main function to export all chunks"""
    
    # Generate output filename with timestamp
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    output_file = project_root / f'all_chunks_export_{timestamp}.txt'
    
    print(f"\n🚀 Starting chunk export...")
    print(f"📂 Database: {CURRENT_DATABASE}")
    
    if CURRENT_DATABASE.lower() == 'qdrant':
        export_chunks_from_qdrant(str(output_file))
    else:
        print(f"\n⚠️  Database '{CURRENT_DATABASE}' not yet supported in this script.")
        print(f"    Currently only Qdrant is supported.")
        print(f"    Please update CURRENT_DATABASE in .env to 'qdrant' or extend this script.\n")


if __name__ == "__main__":
    main()
