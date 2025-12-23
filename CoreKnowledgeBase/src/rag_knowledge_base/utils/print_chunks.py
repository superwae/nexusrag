def save_chunks_to_file(file_name, chunks):
    """
    Save a list of chunks to a text file.

    Parameters:
    - file_name: str, the path to the file where chunks will be saved.
    - chunks: list of dicts, each dict should have keys "text", "metadata", and optionally "score".
    """
    with open(file_name, 'w', encoding='utf-8') as f:
        for i, chunk in enumerate(chunks, 1):
            text = chunk.get("text", "")
            metadata = chunk.get("metadata", {})
            source = metadata.get("source", "Unknown")
            score = chunk.get("score", 0)
            
            f.write(f"--- Chunk {i} (Source: {source}, Score: {score:.3f}) ---\n")
            f.write(text + "\n\n")
            # print(text + "\n\n")
