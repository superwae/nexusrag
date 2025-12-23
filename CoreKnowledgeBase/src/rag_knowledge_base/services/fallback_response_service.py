"""
Fallback Response Service

Handles cases where LLM says "no information found" but we have relevant chunks (>40% similarity).
Returns a warning message with the best matching content.
"""


class FallbackResponseService:
    """Service to handle fallback responses when LLM can't answer but we have relevant chunks"""

    def __init__(self):
        pass

    @staticmethod
    def check_if_no_info_response(answer: str) -> bool:
        """
        Check if the LLM response indicates no information was found.

        Args:
            answer: The LLM response text

        Returns:
            True if response indicates no information found, False otherwise
        """
        no_info_phrases = [
            "The provided documents do not contain information about that.",
            "the provided documents do not contain information about that....",
            "The provided documents do not contain information about that"
        ]

        result = any(phrase in answer for phrase in no_info_phrases)

        print(f"🔍 No-info check: answer='{answer[:100]}...' -> {result}")

        return result

    @staticmethod
    def has_relevant_chunks(sources: list, threshold: float = 0.4) -> bool:
        """
        Check if any source has similarity score above threshold.

        Args:
            sources: List of source dictionaries with 'similarity' field
            threshold: Minimum similarity threshold (default 0.4 = 40%)

        Returns:
            True if any source exceeds threshold, False otherwise
        """
        if not sources:
            return False

        for source in sources:
            similarity_str = source.get('similarity', '0.000')
            try:
                # Convert "0.750" -> 0.750
                similarity = float(similarity_str)
                if similarity > threshold:
                    return True
            except (ValueError, TypeError):
                continue

        return False

    @staticmethod
    def get_best_chunk_content(sources: list, search_results: list) -> dict:
        """
        Get the content of the highest scoring chunk.

        Args:
            sources: List of source dictionaries
            search_results: Original search results with 'text' field

        Returns:
            Dictionary with 'content', 'source', 'similarity'
        """
        if not sources or not search_results:
            return None

        # Find the best source
        best_source = max(sources, key=lambda s: float(s.get('similarity', '0')))
        best_similarity = float(best_source.get('similarity', '0'))
        best_file = best_source.get('file', 'Unknown')

        # Get the corresponding chunk content (first result has highest score)
        best_chunk_content = search_results[0].get('text', '') if search_results else ''

        return {
            'content': best_chunk_content,
            'source': best_file,
            'similarity': best_similarity
        }

    @staticmethod
    def format_fallback_response(best_chunk: dict, original_question: str) -> str:
        """
        Format a fallback response with warning and best matching content.

        Args:
            best_chunk: Dictionary with 'content', 'source', 'similarity'
            original_question: The user's original question

        Returns:
            Formatted fallback response with warning
        """
        if not best_chunk or not best_chunk.get('content'):
            return "I couldn't find relevant information to answer your question."

        content = best_chunk['content']
        source = best_chunk['source']
        similarity = best_chunk['similarity']

        # Format the warning message
        warning = (
            "⚠️ **WARNING: The provided documents do not contain a direct answer to your question.**\n\n"
            "However, here is the most relevant information I found that might be helpful:\n\n"
            "---\n\n"
        )

        # Add the best chunk content
        response = (
            f"{warning}"
            f"{content}\n\n"
            f"---\n\n"
            f"**Source:** {source}\n"
            f"**Relevance Score:** {similarity:.1%}\n\n"
            f"*Note: This content may not directly answer your question \"{original_question}\" "
            f"but it was the closest match found in the knowledge base.*"
        )

        return response

    def should_use_fallback(self, answer: str, sources: list, threshold: float = 0.4) -> bool:
        """
        Determine if we should use fallback response.

        Args:
            answer: The LLM response
            sources: List of source dictionaries
            threshold: Minimum similarity threshold (default 40%)

        Returns:
            True if fallback should be used, False otherwise
        """
        # Check both conditions:
        # 1. LLM says no info found
        # 2. We have relevant chunks (>threshold similarity)
        is_no_info = self.check_if_no_info_response(answer)
        has_relevant = self.has_relevant_chunks(sources, threshold)

        print(f"🔍 Fallback check: is_no_info={is_no_info}, has_relevant={has_relevant}, sources_count={len(sources)}")

        return is_no_info and has_relevant

    def create_fallback_response(self, original_answer: str, sources: list,
                                 search_results: list, question: str,
                                 threshold: float = 0.4) -> tuple:
        """
        Create a fallback response if conditions are met.

        Args:
            original_answer: The original LLM answer
            sources: List of source dictionaries
            search_results: Original search results with content
            question: The user's original question
            threshold: Minimum similarity threshold (default 40%)

        Returns:
            Tuple of (answer, should_use_fallback)
            - If fallback should be used: (fallback_response, True)
            - Otherwise: (original_answer, False)
        """
        if not self.should_use_fallback(original_answer, sources, threshold):
            return original_answer, False

        # Get best chunk and format fallback response
        best_chunk = self.get_best_chunk_content(sources, search_results)
        if not best_chunk:
            return original_answer, False

        fallback_response = self.format_fallback_response(best_chunk, question)
        return fallback_response, True
