"""
Action Service for WhatsApp Flow Actions

Manages action definitions and execution for WhatsApp flow options.
Actions are stored in the database and referenced by code (e.g., "ADD_TO_CART").
"""
import logging
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session

from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.auth.models import Action

logger = logging.getLogger(__name__)


class ActionService:
    """Service for managing and executing actions"""
    
    def __init__(self, db: Optional[Session] = None):
        """
        Initialize ActionService
        
        Args:
            db: Optional database session. If not provided, will create one per operation.
        """
        self.db = db
    
    def get_action_by_code(self, code: str) -> Optional[Action]:
        """
        Get an action by its code
        
        Args:
            code: Action code (e.g., "ADD_TO_CART")
        
        Returns:
            Action object or None if not found
        """
        db = self.db or get_db_session()
        try:
            action = db.query(Action).filter(Action.code == code).first()
            return action
        except Exception as e:
            logger.error(f"Error getting action by code {code}: {e}", exc_info=True)
            return None
        finally:
            if not self.db:
                db.close()
    
    def get_all_actions(self) -> List[Action]:
        """
        Get all actions
        
        Returns:
            List of Action objects
        """
        db = self.db or get_db_session()
        try:
            actions = db.query(Action).order_by(Action.code).all()
            return actions
        except Exception as e:
            logger.error(f"Error getting all actions: {e}", exc_info=True)
            return []
        finally:
            if not self.db:
                db.close()
    
    def create_action(
        self,
        code: str,
        name: str,
        description: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[Action]:
        """
        Create a new action
        
        Args:
            code: Unique action code
            name: Display name
            description: Optional description
            metadata: Optional metadata dictionary
        
        Returns:
            Created Action object or None if creation failed
        """
        db = self.db or get_db_session()
        try:
            # Check if action already exists
            existing = db.query(Action).filter(Action.code == code).first()
            if existing:
                logger.warning(f"Action with code {code} already exists")
                return existing
            
            action = Action(
                code=code,
                name=name,
                description=description,
                action_metadata=metadata or {}
            )
            db.add(action)
            db.commit()
            db.refresh(action)
            logger.info(f"Created action: {code}")
            return action
        except Exception as e:
            db.rollback()
            logger.error(f"Error creating action {code}: {e}", exc_info=True)
            return None
        finally:
            if not self.db:
                db.close()
    
    def action_exists(self, code: str) -> bool:
        """
        Check if an action exists by code
        
        Args:
            code: Action code
        
        Returns:
            True if action exists, False otherwise
        """
        return self.get_action_by_code(code) is not None

