"""
Query Router Service

Routes queries to appropriate processing mode:
1. Template mode - template file requests
2. Instruction mode - create/execute following LynxAI guidelines
3. Information mode - traditional RAG Q&A
"""

from typing import Dict, Any, Optional, List, Tuple
from .simple_classifier_service import SimpleClassifierService
from .instruction_processor_service import InstructionProcessorService
from config.config import INSTRUCTION_MODE_ENABLED


class QueryRouterService:
    """
    Routes queries to the appropriate processing mode based on classification
    """

    def __init__(self,
                 classifier_service: SimpleClassifierService,
                 instruction_processor: InstructionProcessorService,
                 gpt5_service):
        """
        Initialize query router

        Args:
            classifier_service: Service to classify query intent
            instruction_processor: Service to process instruction-following queries
            gpt5_service: GPT-5 service for answer generation
        """
        self.classifier = classifier_service
        self.instruction_processor = instruction_processor
        self.gpt5_service = gpt5_service

    def classify_and_route(self,
                           query: str,
                           conversation_history: Optional[List[Dict]] = None) -> Dict[str, Any]:
        """
        Classify query and determine processing mode

        Args:
            query: User's question
            conversation_history: Optional conversation history

        Returns:
            Dict with:
                - classification: Full classification result
                - mode: "template" | "instruction" | "information"
                - needs_rag: Boolean
                - needs_web_search: Boolean (initial guess)
        """

        # Get classification
        classification = self.classifier.classify_query(
            query=query,
            conversation_history=conversation_history
        )

        # Determine mode
        if classification.get('is_template'):
            mode = 'template'
            needs_rag = False
            needs_web_search = False
        elif INSTRUCTION_MODE_ENABLED and classification.get('query_intent') == 'instruction_following':
            mode = 'instruction'
            needs_rag = True  # Need RAG to get guidelines
            # Check if instruction type requires web search
            instruction_type = classification.get('instruction_type')
            needs_web_search = (instruction_type == 'web_research_with_style')
        else:
            mode = 'information'
            needs_rag = True
            needs_web_search = False  # Will be determined by GPT-5

        return {
            'classification': classification,
            'mode': mode,
            'needs_rag': needs_rag,
            'needs_web_search': needs_web_search,
            'instruction_type': classification.get('instruction_type'),
            'query_intent': classification.get('query_intent')
        }

    def process_instruction_mode(self,
                                query: str,
                                rag_context: str,
                                rag_sources: List[Dict],
                                classification: Dict,
                                web_results: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Process instruction-following query

        Args:
            query: User's request
            rag_context: Retrieved guidelines from RAG
            rag_sources: Source metadata
            classification: Classification result
            web_results: Optional web search results

        Returns:
            Dict with answer and metadata
        """

        print(f"\n🎯 [INSTRUCTION MODE]")
        print(f"  Instruction Type: {classification.get('instruction_type')}")
        print(f"  RAG Provides: Guidelines/Style/Format")
        print(f"  Task: Execute user's request following guidelines")

        # Use GPT-5 instruction mode
        result = self.gpt5_service.generate_following_instructions(
            query=query,
            instructions=rag_context,
            classification=classification,
            web_results=web_results
        )

        # Add sources
        result['sources'] = rag_sources
        result['mode'] = 'instruction_following'

        return result

    def process_information_mode(self,
                                query: str,
                                rag_context: str,
                                rag_sources: List[Dict],
                                avg_similarity: float,
                                classification: Dict) -> Dict[str, Any]:
        """
        Process information-seeking query (traditional RAG)

        Args:
            query: User's question
            rag_context: Retrieved answers from RAG
            rag_sources: Source metadata
            avg_similarity: Average similarity score
            classification: Classification result

        Returns:
            Dict with answer and metadata
        """

        print(f"\n📚 [INFORMATION MODE]")
        print(f"  RAG Provides: Answers/Information")
        print(f"  Task: Generate answer based on retrieved context")

        # Use GPT-5 standard mode (with function calling for web search if needed)
        result = self.gpt5_service.generate_and_decide(
            query=query,
            rag_context=rag_context,
            rag_sources=rag_sources,
            avg_similarity=avg_similarity,
            classification=classification
        )

        result['mode'] = 'information_seeking'

        return result
