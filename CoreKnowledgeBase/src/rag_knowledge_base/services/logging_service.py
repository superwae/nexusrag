"""
Logging service for tracking queries and activities
"""
import json
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from src.rag_knowledge_base.auth.models import QueryLog, ActivityLog


class LoggingService:
    """Service for logging queries and activities to database"""
    
    def __init__(self, db_session: Session):
        """
        Initialize logging service
        
        Args:
            db_session: SQLAlchemy database session
        """
        self.db = db_session
    
    def log_query(
        self,
        user_id: int,
        question: str,
        answer: str,
        question_type: Optional[str] = None,
        is_template_response: bool = False,
        template_name: Optional[str] = None,
        chunks_used: Optional[List[Dict[str, Any]]] = None,
        sources: Optional[List[Dict[str, Any]]] = None,
        top_k: Optional[int] = None,
        time_classification_ms: Optional[int] = None,
        time_retrieval_ms: Optional[int] = None,
        time_llm_response_ms: Optional[int] = None,
        time_total_ms: Optional[int] = None,
        llm_provider: Optional[str] = None,
        model_used: Optional[str] = None,
        classification_llm_provider: Optional[str] = None,
        classification_llm_model: Optional[str] = None,
        vector_db_used: Optional[str] = None,
        error_message: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> QueryLog:
        """
        Log a query to the database
        
        Args:
            user_id: ID of the user making the query
            question: The question asked
            answer: The answer provided
            question_type: Type of question (general, specific, template, etc.)
            is_template_response: Whether this was a template response
            template_name: Name of template if used
            chunks_used: List of chunks used with metadata
            sources: List of sources with similarity scores
            top_k: Number of chunks retrieved
            time_classification_ms: Time for question classification
            time_retrieval_ms: Time for chunk retrieval or template loading
            time_llm_response_ms: Time for LLM to generate response
            time_total_ms: Total response time
            llm_provider: LLM provider used (openai, gemini, etc.)
            model_used: Specific model used (gpt-4, gemini-pro, etc.)
            vector_db_used: Vector database used (pinecone, qdrant, azure)
            error_message: Error message if query failed
            ip_address: IP address of requester
            user_agent: User agent of requester
            
        Returns:
            QueryLog: The created query log entry
        """
        try:
            query_log = QueryLog(
                user_id=user_id,
                question=question,
                answer=answer,
                question_type=question_type,
                is_template_response=is_template_response,
                template_name=template_name,
                chunks_used=chunks_used,  # SQLAlchemy handles JSON serialization
                sources=sources,  # SQLAlchemy handles JSON serialization
                top_k=top_k,
                time_classification_ms=time_classification_ms,
                time_retrieval_ms=time_retrieval_ms,
                time_llm_response_ms=time_llm_response_ms,
                time_total_ms=time_total_ms,
                llm_provider=llm_provider,
                model_used=model_used,
                classification_llm_provider=classification_llm_provider,
                classification_llm_model=classification_llm_model,
                vector_db_used=vector_db_used,
                error_message=error_message,
                ip_address=ip_address,
                user_agent=user_agent
            )
            
            self.db.add(query_log)
            self.db.commit()
            self.db.refresh(query_log)
            
            return query_log
        except Exception as e:
            self.db.rollback()
            print(f"Error logging query: {str(e)}")
            raise
    
    def log_activity(
        self,
        activity_type: str,
        activity_category: str,
        description: str,
        status: str,
        user_id: Optional[int] = None,
        target: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> ActivityLog:
        """
        Log an activity to the database
        
        Args:
            activity_type: Specific activity type (invitation_created, file_upload, etc.)
            activity_category: Broader category (invitation, ingestion, system, auth)
            description: Human-readable description
            status: Status of activity (success, failed, in_progress)
            user_id: ID of user performing the activity (optional for system activities)
            target: What was affected (email, filename, database name, etc.)
            metadata: Additional activity-specific data
            ip_address: IP address of requester
            user_agent: User agent of requester
            
        Returns:
            ActivityLog: The created activity log entry
        """
        try:
            activity_log = ActivityLog(
                user_id=user_id,
                activity_type=activity_type,
                activity_category=activity_category,
                description=description,
                status=status,
                target=target,
                extra_metadata=metadata,  # SQLAlchemy handles JSON serialization
                ip_address=ip_address,
                user_agent=user_agent
            )
            
            self.db.add(activity_log)
            self.db.commit()
            self.db.refresh(activity_log)
            
            return activity_log
        except Exception as e:
            self.db.rollback()
            print(f"Error logging activity: {str(e)}")
            raise

