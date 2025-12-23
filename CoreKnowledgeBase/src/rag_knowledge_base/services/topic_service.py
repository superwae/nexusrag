"""
Topic Extraction and Classification Service

Handles extracting topics from documents and classifying chunks with relevant topics.
Uses GPT-4o (gpt-4.1) for intelligent topic detection and maintains a persistent topics database.
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import json
import os
from typing import List, Dict, Set, Tuple
from openai import OpenAI
from config.config import OPENAI_API_KEY

class TopicService:
    """Service for extracting and classifying topics using GPT-4o (gpt-4.1)"""
    
    def __init__(self, topics_file_path: str = None):
        """
        Initialize the topic service
        
        Args:
            topics_file_path: Path to the topics-chunks JSON mapping file. 
                            Defaults to 'topics_chunks_mapping.json' in project root.
        """
        if not OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY not found in configuration")
        
        self.client = OpenAI(api_key=OPENAI_API_KEY)
        self.model = "gpt-4o"  # Using GPT-4o (gpt-4.1) for topic extraction
        
        # Set up topics-to-chunks mapping file (JSON) - this is now the primary storage
        if topics_file_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            topics_file_path = project_root / "topics_chunks_mapping.json"
        
        self.topics_chunks_file = Path(topics_file_path)
        self._ensure_topics_chunks_file_exists()
        
        print(f"📚 Topic Service initialized.")
        print(f"   Topics-Chunks mapping: {self.topics_chunks_file}")
    
    def _ensure_topics_chunks_file_exists(self):
        """Create topics-chunks mapping file if it doesn't exist"""
        if not self.topics_chunks_file.exists():
            self.topics_chunks_file.parent.mkdir(parents=True, exist_ok=True)
            self.topics_chunks_file.write_text("{}", encoding="utf-8")
            print(f"✓ Created new topics-chunks mapping: {self.topics_chunks_file}")
    
    def _load_existing_topics(self) -> Set[str]:
        """Load existing topics from the JSON mapping file"""
        mapping = self._load_topics_chunks_mapping()
        return set(mapping.keys())
    
    def _save_topics(self, topics: Set[str]):
        """
        Ensure topics exist in the JSON mapping file
        This adds topics with empty chunk lists if they don't exist
        """
        mapping = self._load_topics_chunks_mapping()
        
        for topic in topics:
            if topic not in mapping:
                mapping[topic] = []
        
        self._save_topics_chunks_mapping(mapping)
    
    def extract_topics_from_document(self, text: str, document_title: str = "") -> List[str]:
        """
        Extract main topics and subtopics from a document using GPT-4
        
        Args:
            text: The document text
            document_title: Optional document title for context
            
        Returns:
            List of topics in format ["Main Topic", "Main Topic > Subtopic", ...]
        """
        print(f"   🤖 Extracting topics from document: {document_title or 'Untitled'}...")
        
        # Truncate very long documents to stay within token limits
        max_chars = 12000  # ~3000 tokens for GPT-4
        truncated_text = text[:max_chars]
        if len(text) > max_chars:
            truncated_text += "\n\n[... document truncated for topic extraction ...]"
        
        prompt = f"""Analyze the following document and extract ONLY the high-level conceptual topics.

Document Title: {document_title or 'N/A'}

Document Content:
{truncated_text}

Instructions:
1. Extract BROAD, CONCEPTUAL topics 
2. Keep topics at 1-2 levels deep maximum: "Main Topic" or "Main Topic > Subtopic"
3. Subtopics should be CATEGORIES, not specific tasks or procedures
4. Limit to 3-8 main topics maximum - be selective and general
5. Format as a JSON array of strings
6. Focus on the subject matter domains, not specific actions


Return ONLY the JSON array, no other text."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a topic extraction expert. Extract topics in the exact JSON format requested."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=1000
            )
            
            result = response.choices[0].message.content.strip()
            
            # Parse JSON response
            topics = json.loads(result)
            
            if not isinstance(topics, list):
                print(f"   ⚠️  Unexpected response format, using fallback")
                return []
            
            # Update topics database with new unique topics
            existing_topics = self._load_existing_topics()
            new_topics = set(topics) - existing_topics
            
            if new_topics:
                all_topics = existing_topics.union(new_topics)
                self._save_topics(all_topics)
                print(f"   ✓ Extracted {len(topics)} topics ({len(new_topics)} new)")
            else:
                print(f"   ✓ Extracted {len(topics)} topics (all existing)")
            
            return topics
            
        except json.JSONDecodeError as e:
            print(f"   ⚠️  Failed to parse topics JSON: {e}")
            return []
        except Exception as e:
            print(f"   ⚠️  Error extracting topics: {e}")
            return []
    
    def classify_chunk_topic(self, chunk_text: str, available_topics: List[str] = None) -> str:
        """
        Classify a chunk with the most relevant topic from the database
        
        Args:
            chunk_text: The text chunk to classify
            available_topics: Optional list of candidate topics. If None, loads from database.
            
        Returns:
            The most relevant topic, or empty string if no match
        """
        # Load topics from database if not provided
        if available_topics is None:
            topics_set = self._load_existing_topics()
            if not topics_set:
                return ""
            available_topics = list(topics_set)
        
        if not available_topics:
            return ""
        
        # Truncate chunk if too long
        max_chars = 2000
        truncated_chunk = chunk_text[:max_chars]
        if len(chunk_text) > max_chars:
            truncated_chunk += "..."
        
        # Create a concise topics list for the prompt
        topics_str = "\n".join([f"- {topic}" for topic in available_topics])
        
        prompt = f"""Classify the following text chunk with the MOST relevant topic from the list.

Available Topics:
{topics_str}

Text Chunk:
{truncated_chunk}

Instructions:
1. Choose the ONE most relevant BROAD topic from the list
2. Prefer more general/parent topics over specific subtopics when applicable
3. If the chunk discusses multiple aspects, choose the primary focus
4. Return ONLY the exact topic name as it appears in the list above
5. If NO topic is even remotely relevant, return exactly: NONE

Return only the topic name or NONE, nothing else."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a text classification expert. Return only the topic name or NONE."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=100
            )
            
            result = response.choices[0].message.content.strip()
            
            # Validate that the result is in our topics list
            if result in available_topics:
                return result
            elif result == "NONE":
                return ""
            else:
                # Try to find a close match (in case of minor formatting differences)
                for topic in available_topics:
                    if topic.lower() == result.lower():
                        return topic
                return ""
                
        except Exception as e:
            print(f"   ⚠️  Error classifying chunk: {e}")
            return ""
    
    def classify_chunks_batch(self, chunks: List[str], batch_size: int = 5) -> List[str]:
        """
        Classify multiple chunks with their relevant topics
        
        Args:
            chunks: List of text chunks to classify
            batch_size: Number of chunks to process in parallel (be mindful of API limits)
            
        Returns:
            List of topics corresponding to each chunk (same order)
        """
        if not chunks:
            return []
        
        # Load available topics once
        available_topics = list(self._load_existing_topics())
        if not available_topics:
            print("   ⚠️  No topics in database, skipping classification")
            return [""] * len(chunks)
        
        print(f"   🏷️  Classifying {len(chunks)} chunks against {len(available_topics)} topics...")
        
        results = []
        for i, chunk in enumerate(chunks):
            topic = self.classify_chunk_topic(chunk, available_topics)
            results.append(topic)
            
            if (i + 1) % 10 == 0:
                print(f"      Progress: {i + 1}/{len(chunks)} chunks classified")
        
        # Count how many chunks got topics
        assigned = sum(1 for t in results if t)
        print(f"   ✓ Classification complete: {assigned}/{len(chunks)} chunks assigned topics")
        
        return results
    
    def get_all_topics(self) -> List[str]:
        """Get all topics from the database"""
        return sorted(list(self._load_existing_topics()))
    
    def get_topics_count(self) -> int:
        """Get the count of topics in the database"""
        return len(self._load_existing_topics())
    
    def _load_topics_chunks_mapping(self) -> Dict[str, List[str]]:
        """Load the topics-to-chunks mapping from JSON file"""
        if not self.topics_chunks_file.exists():
            return {}
        
        try:
            content = self.topics_chunks_file.read_text(encoding="utf-8")
            return json.loads(content)
        except json.JSONDecodeError:
            print(f"   ⚠️  Error loading topics-chunks mapping, returning empty dict")
            return {}
    
    def _save_topics_chunks_mapping(self, mapping: Dict[str, List[str]]):
        """Save the topics-to-chunks mapping to JSON file"""
        self.topics_chunks_file.write_text(
            json.dumps(mapping, indent=2, ensure_ascii=False), 
            encoding="utf-8"
        )
    
    def add_chunk_to_topic(self, topic: str, chunk: str):
        """
        Add a chunk to a topic in the mapping
        
        Args:
            topic: The topic name
            chunk: The full chunk text (will be stored completely, not as preview)
        """
        if not topic:
            return
        
        mapping = self._load_topics_chunks_mapping()
        
        # Store the complete chunk text
        if topic not in mapping:
            mapping[topic] = []
        
        # Add the full chunk (not just a preview)
        mapping[topic].append(chunk)
        self._save_topics_chunks_mapping(mapping)
    
    def get_chunks_for_topic(self, topic: str) -> List[str]:
        """
        Get all chunks associated with a topic
        
        Args:
            topic: The topic name
            
        Returns:
            List of full chunk texts for this topic
        """
        mapping = self._load_topics_chunks_mapping()
        return mapping.get(topic, [])
    
    def get_topics_chunks_mapping(self) -> Dict[str, List[str]]:
        """
        Get the complete topics-to-chunks mapping
        
        Returns:
            Dictionary mapping topic names to lists of full chunk texts
        """
        return self._load_topics_chunks_mapping()
    
    def clear_topics_chunks_mapping(self):
        """Clear all topics-to-chunks mappings"""
        self._save_topics_chunks_mapping({})
        print("✓ Cleared topics-chunks mapping")
    
    def get_topics_summary(self) -> Dict[str, int]:
        """
        Get a summary of topics and their chunk counts
        
        Returns:
            Dictionary mapping topic names to number of chunks
        """
        mapping = self._load_topics_chunks_mapping()
        return {topic: len(chunks) for topic, chunks in mapping.items()}
