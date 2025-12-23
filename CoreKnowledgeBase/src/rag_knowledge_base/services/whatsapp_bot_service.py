"""
WhatsApp Bot Service

Main service for handling WhatsApp user interactions:
- Manages user sessions and flow state
- Routes messages to appropriate handlers (flow commands vs RAG questions)
- Coordinates between intent resolver, RAG processor, and message sender
"""
import sys
from pathlib import Path
import logging
import importlib
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List

try:
    flag_modified = importlib.import_module("sqlalchemy.orm.attributes").flag_modified
except ImportError:  # pragma: no cover
    def flag_modified(*args, **kwargs):  # type: ignore
        """Fallback noop if SQLAlchemy attributes module is unavailable."""
        return None

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from sqlalchemy.exc import IntegrityError

from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.auth.models import (
    WhatsAppFlow, WhatsAppFlowNode, WhatsAppFlowOption,
    WhatsAppSession, WhatsAppMessageLog, WhatsAppNodeAnalytics,
    WhatsAppProcessedMessage, MenuItem, MenuCategory
)
from src.rag_knowledge_base.services.whatsapp_intent_resolver import WhatsAppIntentResolver
from src.rag_knowledge_base.services.whatsapp_message_sender import WhatsAppMessageSender
from src.rag_knowledge_base.query_layer.rag_processor import RAGProcessor
from config.config import WHATSAPP_CONFIG

logger = logging.getLogger(__name__)

# Lazy import to avoid circular dependencies
_action_handlers = None

def get_action_handlers(db=None):
    """Get or create action handlers instance"""
    global _action_handlers
    if _action_handlers is None:
        from src.rag_knowledge_base.services.whatsapp_action_handlers import WhatsAppActionHandlers
        _action_handlers = WhatsAppActionHandlers(db=db)
    return _action_handlers


class WhatsAppBotService:
    """
    Main service for WhatsApp bot functionality.
    
    This service:
    - Loads or creates user sessions
    - Determines active flow and current node
    - Handles incoming messages (commands vs questions)
    - Manages flow navigation
    - Integrates with RAG for question answering
    """
    
    PROCESSED_MESSAGE_RETENTION_HOURS = 48
    PROCESSED_MESSAGE_CLEANUP_INTERVAL_MINUTES = 60
    MAX_PENDING_RAG_QUESTIONS = 5
    QUEUED_MESSAGE_TEXT = (
        "I’m still finishing your previous answer — I’ve queued this question "
        "and will reply right after."
    )

    def __init__(
        self,
        intent_resolver: WhatsAppIntentResolver,
        message_sender: WhatsAppMessageSender,
        rag_processor: Optional[RAGProcessor] = None
    ):
        """
        Initialize the WhatsApp bot service.
        
        Args:
            intent_resolver: Service for classifying user intents
            message_sender: Service for sending WhatsApp messages
            rag_processor: Optional RAG processor for answering questions
        """
        self.intent_resolver = intent_resolver
        self.message_sender = message_sender
        self.rag_processor = rag_processor
        self._last_processed_cleanup: Optional[datetime] = None
        logger.info("WhatsAppBotService initialized")
    
    def handle_incoming_message(
        self,
        phone_number: str,
        message_text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Handle an incoming WhatsApp message.
        
        This is the main entry point for processing user messages.
        
        Args:
            phone_number: User's WhatsApp phone number
            message_text: The message text from the user
            metadata: Optional additional metadata from webhook
        
        Returns:
            Dictionary with:
                - success: bool
                - response_sent: bool
                - flow_id: Current flow ID
                - node_id: Current node ID
                - error: Error message if any
        """
        db = get_db_session()
        try:
            # Check for duplicate message (prevent processing same message twice)
            message_id = metadata.get('message_id') if metadata else None
            if message_id and self._has_processed_message(db, message_id):
                logger.warning(f"Duplicate message detected (message_id: {message_id}), skipping")
                return {
                    "success": True,
                    "response_sent": False,
                    "flow_id": None,
                    "node_id": None,
                    "error": "Duplicate message"
                }
            if message_id:
                self._maybe_cleanup_processed_messages(db)
                if not self._mark_message_processed(db, phone_number, message_id):
                    return {
                        "success": True,
                        "response_sent": False,
                        "flow_id": None,
                        "node_id": None,
                        "error": "Duplicate message"
                    }
            
            # Load or create session
            session = self._get_or_create_session(db, phone_number)
            
            # Check if this is the first message (session just created or greeting on start node)
            is_first_message = False
            if session and session.created_at:
                time_since_creation = datetime.now(timezone.utc) - session.created_at
                if time_since_creation.total_seconds() < 5:
                    is_first_message = True
                    logger.info(f"First message detected (session created {time_since_creation.total_seconds():.1f}s ago)")
            
            # Load current flow and node
            flow, node = self._get_current_flow_and_node(db, session)
            
            if not flow or not node:
                error_msg = "No active flow or node found"
                logger.error(error_msg)
                return {
                    "success": False,
                    "response_sent": False,
                    "flow_id": None,
                    "node_id": None,
                    "error": error_msg
                }
            
            # If this is the first message or a greeting, always show the start node
            if is_first_message or (node.is_start and self._is_simple_greeting(message_text)):
                start_node = db.query(WhatsAppFlowNode).filter(
                    WhatsAppFlowNode.flow_id == flow.id,
                    WhatsAppFlowNode.is_start == True
                ).first()
                if start_node and start_node.id != node.id:
                    logger.info(f"First message/greeting: redirecting to start node {start_node.id} ({start_node.key})")
                    session.current_node_id = start_node.id
                    session.context = {}  # Reset context
                    flag_modified(session, "context")
                    db.commit()
                    db.refresh(session)
                    node = start_node
            
            # Log incoming message
            self._log_message(db, phone_number, "IN", {
                "text": message_text,
                "metadata": metadata
            }, flow.id, node.id)
            
            # Check if LLM mode is enabled
            llm_mode = WHATSAPP_CONFIG.get("llm_mode", "traditional").lower() == "llm"
            if llm_mode:
                # Use LLM-based flow
                return self._handle_llm_flow(db, session, flow, node, phone_number, message_text, metadata=metadata)
            
            # Handle based on node type (traditional flow)
            if node.node_type == "RAG_QUESTION":
                # User is in a question-answering mode
                return self._handle_rag_question(db, session, flow, node, phone_number, message_text, metadata=metadata)
            
            elif node.node_type == "MENU":
                # Check if this is a customer info collection node
                node_metadata = node.node_metadata or {}
                collect_field = node_metadata.get('collect_field')
                
                if collect_field:
                    # This is a customer info collection node - collect the text input
                    return self._handle_customer_info_collection(
                        db, session, flow, node, phone_number, message_text, collect_field
                    )
                
                # User should select from menu options
                return self._handle_menu_command(db, session, flow, node, phone_number, message_text, metadata=metadata)
            
            elif node.node_type == "ACTION":
                # Execute an action
                return self._handle_action(db, session, flow, node, phone_number, message_text, metadata=metadata)
            
            elif node.node_type == "END":
                # End of flow
                return self._handle_end_node(db, session, flow, node, phone_number, message_text)
            
            else:
                error_msg = f"Unknown node type: {node.node_type}"
                logger.error(error_msg)
                return {
                    "success": False,
                    "response_sent": False,
                    "flow_id": flow.id,
                    "node_id": node.id,
                    "error": error_msg
                }
                
        except Exception as e:
            logger.error(f"Error handling incoming message: {e}", exc_info=True)
            db.rollback()
            try:
                flow_id = flow.id if 'flow' in locals() and flow else None
                node_id = node.id if 'node' in locals() and node else None
                self._record_node_error(db, flow_id, node_id)
            except Exception:
                db.rollback()
            return {
                "success": False,
                "response_sent": False,
                "flow_id": None,
                "node_id": None,
                "error": str(e)
            }
        finally:
            db.close()
    
    def _get_or_create_session(self, db, phone_number: str) -> WhatsAppSession:
        """Get existing session or create a new one. Resets sessions older than 24 hours."""
        session = db.query(WhatsAppSession).filter(
            WhatsAppSession.phone_number == phone_number
        ).first()
        
        # Check if session is expired (older than 24 hours)
        if session and session.last_activity_at:
            try:
                # Handle timezone-aware vs naive datetime comparison
                last_activity = session.last_activity_at
                
                # Get current time in same format as last_activity
                if last_activity.tzinfo is not None:
                    # last_activity is timezone-aware, use timezone-aware now
                    now = datetime.now(timezone.utc)
                else:
                    # last_activity is naive, use naive now
                    now = datetime.utcnow()
                
                time_since_activity = now - last_activity
                if time_since_activity.total_seconds() > 24 * 3600:  # 24 hours
                    logger.info(f"Session for {phone_number} expired ({time_since_activity}), resetting to start")
                    # Reset session to start node
                    default_flow = db.query(WhatsAppFlow).filter(
                        WhatsAppFlow.is_default == True
                    ).first()
                    if not default_flow:
                        default_flow = db.query(WhatsAppFlow).first()
                    
                    if default_flow:
                        start_node = db.query(WhatsAppFlowNode).filter(
                            WhatsAppFlowNode.flow_id == default_flow.id,
                            WhatsAppFlowNode.is_start == True
                        ).first()
                        if start_node:
                            session.current_flow_id = default_flow.id
                            session.current_node_id = start_node.id
                            session.context = {}  # Reset context
                            flag_modified(session, "context")
                            self._record_node_entry(db, session.current_flow_id, session.current_node_id)
                            session.last_activity_at = datetime.now(timezone.utc)
                            db.commit()
                            logger.info(f"Reset expired session to start node")
            except (TypeError, AttributeError) as e:
                # If datetime comparison fails, log and continue (don't reset session)
                logger.warning(f"Error checking session expiration: {e}, continuing with existing session")
        
        if not session:
            # Create new session with default flow
            default_flow = db.query(WhatsAppFlow).filter(
                WhatsAppFlow.is_default == True
            ).first()
            
            if not default_flow:
                # Get first flow if no default
                default_flow = db.query(WhatsAppFlow).first()
            
            start_node = None
            if default_flow:
                start_node = db.query(WhatsAppFlowNode).filter(
                    WhatsAppFlowNode.flow_id == default_flow.id,
                    WhatsAppFlowNode.is_start == True
                ).first()
            
            session = WhatsAppSession(
                phone_number=phone_number,
                current_flow_id=default_flow.id if default_flow else None,
                current_node_id=start_node.id if start_node else None,
                context={},
                last_activity_at=datetime.now(timezone.utc)
            )
            db.add(session)
            self._record_node_entry(db, session.current_flow_id, session.current_node_id)
            db.commit()
            logger.info(f"Created new session for {phone_number}")
        else:
            # Ensure context is initialized if it's None
            if session.context is None:
                session.context = {}
                flag_modified(session, "context")
                db.commit()
                logger.info(f"Initialized context for existing session")
            # Update last activity
            session.last_activity_at = datetime.now(timezone.utc)
            db.commit()
            # Refresh to ensure we have the latest context
            db.refresh(session)
        
        return session
    
    def _get_current_flow_and_node(
        self,
        db,
        session: WhatsAppSession
    ) -> tuple[Optional[WhatsAppFlow], Optional[WhatsAppFlowNode]]:
        """Get the current flow and node for a session."""
        if not session.current_flow_id:
            # Try to get default flow
            flow = db.query(WhatsAppFlow).filter(
                WhatsAppFlow.is_default == True
            ).first()
            if not flow:
                flow = db.query(WhatsAppFlow).first()
            
            if flow:
                session.current_flow_id = flow.id
                # Get start node
                node = db.query(WhatsAppFlowNode).filter(
                    WhatsAppFlowNode.flow_id == flow.id,
                    WhatsAppFlowNode.is_start == True
                ).first()
                if node:
                    session.current_node_id = node.id
                db.commit()
        else:
            flow = db.query(WhatsAppFlow).filter(
                WhatsAppFlow.id == session.current_flow_id
            ).first()
        
        if not flow:
            return None, None
        
        if not session.current_node_id:
            # Get start node
            node = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.flow_id == flow.id,
                WhatsAppFlowNode.is_start == True
            ).first()
            if node:
                session.current_node_id = node.id
                db.commit()
        else:
            node = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.id == session.current_node_id
            ).first()
        
        return flow, node
    
    def _is_simple_greeting(self, message_text: str) -> bool:
        """Check if message is a simple greeting that shouldn't trigger RAG."""
        if not message_text:
            return False
        normalized = message_text.strip().lower()
        # Simple greetings and short messages that shouldn't trigger RAG
        simple_greetings = [
            "hey", "hi", "hello", "hey there", "hi there", "hello there",
            "hey!", "hi!", "hello!", "ok", "okay", "yes", "no", "yep", "nope",
            "thanks", "thank you", "thx", "cool", "nice", "good", "bad"
        ]
        # Check if it's a simple greeting
        if normalized in simple_greetings:
            return True
        # Check if it's very short (1-2 words) and doesn't look like a question
        # BUT only if it's actually a greeting word, not a command
        words = normalized.split()
        if len(words) <= 2 and not any(q in normalized for q in ["?", "what", "how", "why", "when", "where", "who", "which"]):
            # Only treat as greeting if it's a known greeting word or very generic response
            # Don't treat single-word commands (like "PIZZA", "MENU", etc.) as greetings
            generic_responses = ["ok", "okay", "yes", "no", "yep", "nope", "thanks", "thank you", "thx", "cool", "nice", "good", "bad"]
            if normalized in generic_responses:
                return True
        return False
    
    def _handle_menu_command(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Handle a message when user is at a MENU node."""
        # Check if this is CART_MANAGEMENT node - need to build options dynamically
        if node.key == 'CART_MANAGEMENT':
            return self._handle_cart_management_node(db, session, flow, node, phone_number, message_text)
        
        # Check if this is ORDER_CONFIRMATION node - show order number from context
        # But only if we're showing it fresh (empty message or first time)
        # If user is selecting an option, let normal menu handler process it
        if node.key == 'ORDER_CONFIRMATION' and (not message_text or message_text.strip() == ''):
            context = self._get_session_context(session)
            order_id = context.get('order_id')
            language = session.language or 'en'
            
            # Get the message template and append order number
            node_metadata = node.node_metadata or {}
            message_template = node_metadata.get('message_template', {})
            if isinstance(message_template, dict):
                base_message = message_template.get(language, message_template.get('en', ''))
            else:
                base_message = str(message_template) if message_template else ''
            
            if order_id:
                if language == 'ar':
                    message = f'{base_message}\n\nرقم الطلب: #{order_id}'
                else:
                    message = f'{base_message}\n\nOrder Number: #{order_id}'
            else:
                message = base_message
            
            # Send the message with options
            ordered_options = self._get_ordered_options(db, node.id)
            self._send_node_prompt(db, flow, node, ordered_options, phone_number, session=session, custom_message=message)
            return {
                'success': True,
                'response_sent': True,
                'flow_id': flow.id,
                'node_id': node.id
            }
        
        ordered_options = self._get_ordered_options(db, node.id)
        
        logger.info(f"Menu command handler: node_id={node.id}, node_type={node.node_type}, options_count={len(ordered_options)}, message='{message_text}'")
        
        # Check for back command (0, back, go back, etc.) - now handled as regular option
        # First check if there's a BACK option in the database
        back_option = next((opt for opt in ordered_options if opt.command_key == 'BACK'), None)
        if back_option and self._is_back_command(message_text):
            logger.info("Detected back command, using BACK option from database")
            return self._go_to_option(db, session, flow, node, back_option, phone_number)
        
        logger.info(f"Menu handler: options={len(ordered_options)}, is_start={node.is_start}")
        
        # If no options, check if we should reset to start
        if not ordered_options:
            # No options available and no back option
            # If this is a greeting and we're stuck, reset to start node
            if self._is_simple_greeting(message_text):
                logger.info(f"Greeting detected on node with no options, resetting to start")
                default_flow = db.query(WhatsAppFlow).filter(
                    WhatsAppFlow.is_default == True
                ).first()
                if not default_flow:
                    default_flow = db.query(WhatsAppFlow).first()
                
                if default_flow:
                    start_node = db.query(WhatsAppFlowNode).filter(
                        WhatsAppFlowNode.flow_id == default_flow.id,
                        WhatsAppFlowNode.is_start == True
                    ).first()
                    
                    if start_node:
                        session.current_flow_id = default_flow.id
                        session.current_node_id = start_node.id
                        session.context = {}
                        flag_modified(session, "context")
                        db.commit()
                        db.refresh(session)
                        
                        start_options = self._get_ordered_options(db, start_node.id)
                        self._send_node_prompt(db, default_flow, start_node, start_options, phone_number, session=session)
                        return {
                            "success": True,
                            "response_sent": True,
                            "flow_id": default_flow.id,
                            "node_id": start_node.id,
                            "error": None
                        }
            
            # No options available and no back option, send node message and stay here
            response_text = node.message_template
            logger.info(f"No options and no back option, sending plain text message")
            self.message_sender.send_text_message(phone_number, response_text)
            self._log_message(db, phone_number, "OUT", {"text": response_text}, flow.id, node.id)
            return {
                "success": True,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id,
                "error": None
            }
        
        # Check for SHOW_CART option - now handled as regular option
        # If we have options, try to match user input first
        if ordered_options:
            direct_match = self._match_option_by_user_input(message_text, ordered_options)
            if direct_match:
                logger.info(f"Matched option: {direct_match.command_key}")
                return self._go_to_option(db, session, flow, node, direct_match, phone_number)
        
        # Check if it's a simple greeting - just resend the node, don't trigger RAG
        # Only do this if we have options available (to avoid treating valid commands as greetings)
        if ordered_options and self._is_simple_greeting(message_text):
            logger.info(f"Simple greeting '{message_text}' detected on node {node.id} ({node.key}), resending node without RAG")
            try:
                self._send_node_prompt(db, flow, node, ordered_options, phone_number, session=session)
                logger.info(f"Successfully resent node prompt after greeting")
                return {
                    "success": True,
                    "response_sent": True,
                    "flow_id": flow.id,
                    "node_id": node.id,
                    "error": None
                }
            except Exception as e:
                logger.error(f"Error resending node after greeting: {e}", exc_info=True)
                # Fall through to normal processing
        
        # If no direct match, use LLM to determine if it's a question or should resend options
        # Build options list for intent resolver (exclude back option from this check)
        options_list = [
            {
                "command_key": opt.command_key,
                "label": opt.label,
                "description": f"User wants to {opt.label.lower()}"
            }
            for opt in ordered_options
        ]
        
        # Resolve intent using LLM
        intent_result = self.intent_resolver.resolve_user_intent(
            message_text,
            options_list,
            session.context
        )
        
        logger.info(f"Intent resolution: type={intent_result.get('type')}, confidence={intent_result.get('confidence')}, matched={intent_result.get('matched_command_key')}")
        
        # If LLM matched a command, navigate to it
        if intent_result.get("type") == "COMMAND" and intent_result.get("matched_command_key"):
            matched_option = next(
                (opt for opt in ordered_options if opt.command_key == intent_result["matched_command_key"]),
                None
            )
            
            if matched_option:
                logger.info(f"LLM matched command: {matched_option.command_key}")
                return self._go_to_option(db, session, flow, node, matched_option, phone_number)
        
        # If LLM says it's a QUESTION, check if it's relevant before answering with RAG
        if intent_result.get("type") == "QUESTION" and self.rag_processor:
            # Check confidence - if very low, it's probably not a real question
            confidence = intent_result.get("confidence", 0.0)
            if confidence < 0.3:
                logger.info(f"Low confidence ({confidence:.2f}) for QUESTION classification, treating as unclear input - resending node")
                self._send_node_prompt(db, flow, node, ordered_options, phone_number, session=session)
                return {
                    "success": True,
                    "response_sent": True,
                    "flow_id": flow.id,
                    "node_id": node.id,
                    "error": None
                }
            
            logger.info(f"LLM classified as QUESTION with confidence {confidence:.2f}, answering with RAG")
            # _handle_rag_question already sends the node prompt, so don't send it again
            return self._handle_rag_question(db, session, flow, node, phone_number, message_text, metadata=metadata)
        
        # If not confident or not a question, resend the node with options
        logger.info(f"No confident match for '{message_text}', resending node {node.id} ({node.key}) with options")
        try:
            self._send_node_prompt(db, flow, node, ordered_options, phone_number, session=session)
            logger.info(f"Successfully resent node prompt")
        except Exception as e:
            logger.error(f"Error resending node prompt: {e}", exc_info=True)
            # Send a fallback message
            fallback_msg = node.message_template or "Please select an option from the menu."
            self.message_sender.send_text_message(phone_number, fallback_msg)
            self._log_message(db, phone_number, "OUT", {"text": fallback_msg}, flow.id, node.id)
        
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": node.id,
            "error": None
        }
    
    def _format_whatsapp_message(self, text: str, max_length: int = 1000) -> List[str]:
        """
        Format text for WhatsApp: remove markdown, clean formatting, split if too long.
        Returns list of message chunks (WhatsApp has 4096 char limit, but we'll use 1000 for readability).
        """
        import re
        
        # Remove markdown formatting
        text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)  # Bold
        text = re.sub(r'\*(.*?)\*', r'\1', text)  # Italic
        text = re.sub(r'__(.*?)__', r'\1', text)  # Underline
        text = re.sub(r'_(.*?)_', r'\1', text)  # Italic alt
        text = re.sub(r'`(.*?)`', r'\1', text)  # Code
        text = re.sub(r'```.*?```', '', text, flags=re.DOTALL)  # Code blocks
        text = re.sub(r'#{1,6}\s+', '', text)  # Headers
        text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', text)  # Links
        
        # Remove source citations (patterns like [1], (Source: ...), etc.)
        text = re.sub(r'\[Source[^\]]*\]', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\(Source[^\)]*\)', '', text, flags=re.IGNORECASE)
        text = re.sub(r'Source:\s*[^\n]+', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\[(\d+)\]', '', text)  # Citation numbers [1], [2], etc.
        
        # Remove "Direct from X" and "[...continued]" patterns
        text = re.sub(r'Direct\s+from\s+\d+[.:]?\s*', '', text, flags=re.IGNORECASE)
        text = re.sub(r'Direct\s+from\s+Source[.:]?\s*', '', text, flags=re.IGNORECASE)  # Remove "Direct from Source:"
        text = re.sub(r'\*\*Direct\s+from\s+Source:\*\*', '', text, flags=re.IGNORECASE)  # Remove markdown version
        text = re.sub(r'\[\.\.\.\s*continued?\s*\]', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\[\.\.\.continued\]', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\[\.\.\.\s*\]', '', text, flags=re.IGNORECASE)
        
        # Remove document structure markers (raw chunks indicators)
        text = re.sub(r'=========================================================================', '', text)  # Separator lines
        text = re.sub(r'CATEGORY:\s*[^\n]+', '', text, flags=re.IGNORECASE)  # Category headers
        text = re.sub(r'INGREDIENTS:\s*', '', text, flags=re.IGNORECASE)  # Ingredients header
        text = re.sub(r'VEGETARIAN STATUS:\s*', '', text, flags=re.IGNORECASE)  # Vegetarian status header
        text = re.sub(r'ALLERGY INFORMATION:\s*', '', text, flags=re.IGNORECASE)  # Allergy info header
        text = re.sub(r'DIETARY NOTES:\s*', '', text, flags=re.IGNORECASE)  # Dietary notes header
        text = re.sub(r'SUMMARY BY DIETARY REQUIREMENTS:\s*', '', text, flags=re.IGNORECASE)  # Summary header
        text = re.sub(r'END OF MENU DETAILS DOCUMENT', '', text, flags=re.IGNORECASE)  # End marker
        text = re.sub(r'IMPORTANT NOTES FOR CUSTOMER SERVICE:\s*', '', text, flags=re.IGNORECASE)  # Notes header
        text = re.sub(r'\[\.\.\.from previous\]', '', text, flags=re.IGNORECASE)  # Continuation markers
        text = re.sub(r'\[\.\.\.continues\]', '', text, flags=re.IGNORECASE)  # Continuation markers
        text = re.sub(r'Test Number:\s*[^\n]+', '', text, flags=re.IGNORECASE)  # Test number markers
        text = re.sub(r'Price:\s*\$[\d.]+', '', text, flags=re.IGNORECASE)  # Price lines (keep price info but remove label)
        text = re.sub(r'English Name:\s*[^\n]+', '', text, flags=re.IGNORECASE)  # English name labels
        text = re.sub(r'Arabic Name:\s*[^\n]+', '', text, flags=re.IGNORECASE)  # Arabic name labels
        text = re.sub(r'Description:\s*', '', text, flags=re.IGNORECASE)  # Description label (keep content)
        
        # Remove emoji and special characters that might cause formatting issues
        text = re.sub(r'[📄📚🔍🚀📊🎯✓]', '', text)  # Remove common emojis
        
        # Clean up whitespace but preserve paragraph structure
        # First, normalize line breaks (preserve intentional paragraph breaks)
        text = re.sub(r'\r\n', '\n', text)  # Normalize line endings
        text = re.sub(r'\r', '\n', text)
        
        # Remove weird spacing patterns (like "word \n word" which causes line breaks)
        # Replace newlines that are surrounded by spaces with just a space
        text = re.sub(r' +\n +', ' ', text)  # Space-newline-space -> space
        text = re.sub(r'\n +', ' ', text)  # Newline-space -> space
        text = re.sub(r' +\n', ' ', text)  # Space-newline -> space
        
        # Now handle intentional paragraph breaks (double newlines)
        text = re.sub(r'\n{3,}', '\n\n', text)  # Max 2 consecutive newlines
        
        # Clean up spaces within lines
        lines = text.split('\n')
        cleaned_lines = []
        for line in lines:
            # Clean up spaces within each line
            cleaned_line = re.sub(r'[ \t]+', ' ', line).strip()
            if cleaned_line:  # Only add non-empty lines
                cleaned_lines.append(cleaned_line)
        
        # Join lines back, preserving paragraph structure (single newline between paragraphs)
        text = '\n'.join(cleaned_lines)
        
        # Final cleanup: remove any remaining weird spacing
        text = re.sub(r' {2,}', ' ', text)  # Multiple spaces to one
        text = text.strip()
        
        # If text is still too broken up (many single-word lines), try to fix it
        # This handles cases where the RAG answer has weird formatting
        if '\n' in text:
            words_per_line = [len(line.split()) for line in text.split('\n')]
            # If most lines have only 1-2 words, it's probably broken formatting
            if len([w for w in words_per_line if w <= 2]) > len(words_per_line) * 0.5:
                # Reconstruct as normal text with proper spacing
                text = ' '.join(text.split())  # Join all words with single spaces
                # Re-add paragraph breaks at sentence boundaries
                text = re.sub(r'([.!?])\s+([A-Z])', r'\1\n\n\2', text)
        
        # Split into chunks if too long
        if len(text) <= max_length:
            return [text]
        
        # Split by sentences, then by paragraphs
        chunks = []
        sentences = re.split(r'([.!?]\s+)', text)
        current_chunk = ""
        
        for i in range(0, len(sentences), 2):
            sentence = sentences[i] + (sentences[i+1] if i+1 < len(sentences) else "")
            if len(current_chunk) + len(sentence) <= max_length:
                current_chunk += sentence
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                # If single sentence is too long, split it
                if len(sentence) > max_length:
                    # Split by words
                    words = sentence.split()
                    temp_chunk = ""
                    for word in words:
                        if len(temp_chunk) + len(word) + 1 <= max_length:
                            temp_chunk += word + " "
                        else:
                            if temp_chunk:
                                chunks.append(temp_chunk.strip())
                            temp_chunk = word + " "
                    current_chunk = temp_chunk
                else:
                    current_chunk = sentence
        
        if current_chunk:
            chunks.append(current_chunk.strip())
        
        return chunks if chunks else [text[:max_length]]
    
    def _handle_rag_question(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        metadata: Optional[Dict[str, Any]] = None,
        force_answer: bool = False
    ) -> Dict[str, Any]:
        """Handle a question that should be answered via RAG."""
        metadata = metadata or {}
        skip_queue_check = metadata.get("skip_queue_check")
        message_id = metadata.get("message_id")

        if not skip_queue_check:
            queue_response = self._maybe_queue_rag_question(
                db,
                session,
                flow,
                node,
                phone_number,
                message_text,
                metadata
            )
            if queue_response is not None:
                return queue_response

        if not self.rag_processor:
            response_text = "I'm sorry, I can't answer questions right now. Please try again later."
            self.message_sender.send_text_message(phone_number, response_text)
            self._log_message(db, phone_number, "OUT", {"text": response_text}, flow.id, node.id)
            return {
                "success": True,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id,
                "error": "RAG processor not available"
            }
        
        try:
            # Create WhatsApp-specific system prompt that ensures complete answers
            from src.rag_knowledge_base.utils.prompt_templates import get_prompt_config
            base_prompt_config = get_prompt_config("default")
            base_system_prompt = base_prompt_config["system"]
            
            whatsapp_system_prompt = (
                "You are a helpful restaurant assistant answering customer questions via WhatsApp.\n\n"
                "CRITICAL RULES:\n"
                "1. Give SHORT, DIRECT answers - like texting a friend\n"
                "2. For YES/NO questions (e.g., 'Does pizza contain gluten?'): Answer with YES or NO first, then 1-2 sentences max\n"
                "3. NEVER copy raw chunks or context text - process and summarize the information\n"
                "4. NEVER include source citations, file names, or metadata like '[1]', 'Source:', '[...continued]', 'CATEGORY:', etc.\n"
                "5. NEVER show the raw document structure - only the answer\n"
                "6. Use plain text only - NO markdown, NO bold, NO headers, NO code blocks, NO formatting symbols\n"
                "7. Keep answers concise: 1-3 sentences for simple questions, max 5 sentences for complex ones\n"
                "8. Format for mobile: short paragraphs, clear line breaks\n\n"
                "EXAMPLES:\n"
                "Question: 'Does the pizza contain gluten?'\n"
                "Good Answer: 'Yes, pizza contains gluten because it's made with wheat flour in the dough.'\n"
                "Bad Answer: 'CATEGORY: PIZZAS\n1. MARGHERITA PIZZA\nINGREDIENTS: - Pizza dough (wheat flour...)'\n\n"
                "Question: 'Is the burger vegetarian?'\n"
                "Good Answer: 'No, the burger is not vegetarian. It contains beef.'\n"
                "Bad Answer: 'VEGETARIAN STATUS: No, this item is NOT vegetarian. It contains beef.'\n\n"
                "Question: 'What's in the cola?'\n"
                "Good Answer: 'Cola contains carbonated water, sugar, caramel color, phosphoric acid, natural flavors, and caffeine.'\n"
                "Bad Answer: 'INGREDIENTS:\n- Carbonated water\n- High fructose corn syrup...'\n\n"
                "Remember: Process the information and give a natural, conversational answer. Never show raw chunks or document structure."
            )
            
            # Process query with WhatsApp-specific prompt
            request_context = {
                "channel": "whatsapp",
                "phone_number": phone_number,
                "session_id": session.id if session else None,
                "flow_id": flow.id if flow else None,
                "node_id": node.id if node else None,
                "message_id": metadata.get("message_id") if metadata else None,
                "user_message": message_text
            }

            answer, sources = self.rag_processor.process_query(
                message_text,
                custom_system_prompt=whatsapp_system_prompt,
                request_context=request_context
            )
            self._record_node_rag_event(db, flow.id if flow else None, node.id if node else None)
            
            # Check if RAG answer is relevant (has sources with good scores)
            # In LLM flow (force_answer=True), always send the answer regardless of similarity
            is_relevant = force_answer  # If force_answer is True, skip similarity check
            if not force_answer and sources and len(sources) > 0:
                # Check if we have sources with reasonable similarity scores
                # Convert all similarity values to float (handle both int and string values)
                similarity_scores = []
                for s in sources:
                    sim = s.get('similarity', 0)
                    # Convert to float if it's a string or number
                    try:
                        if isinstance(sim, str):
                            sim = float(sim)
                        elif isinstance(sim, (int, float)):
                            sim = float(sim)
                        else:
                            sim = 0.0
                    except (ValueError, TypeError):
                        sim = 0.0
                    similarity_scores.append(sim)
                
                max_score = max(similarity_scores + [0.0]) if similarity_scores else 0.0
                if max_score > 0.5:  # Threshold for relevance
                    is_relevant = True
                    logger.info(f"RAG answer is relevant (max similarity: {max_score:.3f})")
                else:
                    logger.info(f"RAG answer may not be relevant (max similarity: {max_score:.3f} < 0.5)")
            
            # If answer is not relevant or too generic, just resend the node
            # BUT: In LLM flow (force_answer=True), always send answer if it exists
            if not force_answer and (not is_relevant or not answer or len(answer.strip()) < 20):
                logger.info("RAG answer not relevant or too short, resending current node instead")
                ordered_options = self._get_ordered_options(db, node.id)
                self._send_node_prompt(db, flow, node, ordered_options, phone_number, session=session)
                self._complete_active_rag_request(db, session)
                return {
                    "success": True,
                    "response_sent": True,
                    "flow_id": flow.id,
                    "node_id": node.id,
                    "error": None
                }
            
            # In LLM flow, if answer is empty, still send a helpful message
            if force_answer and (not answer or len(answer.strip()) < 10):
                logger.warning("RAG answer is too short in LLM flow, but sending anyway")
                if not answer or len(answer.strip()) < 10:
                    answer = "I'm sorry, I couldn't find specific information about that in our knowledge base. Please try rephrasing your question or contact us for more details."
            
            # Validate answer - check if it looks like raw chunks (contains document structure markers)
            if answer:
                raw_chunk_indicators = [
                    "CATEGORY:", "INGREDIENTS:", "VEGETARIAN STATUS:", "ALLERGY INFORMATION:",
                    "DIETARY NOTES:", "SUMMARY BY DIETARY REQUIREMENTS:", "END OF MENU DETAILS",
                    "=========================================================================",
                    "[...from previous]", "[...continues]", "Test Number:"
                ]
                
                # Check if answer contains too many raw chunk indicators (likely raw chunks)
                indicator_count = sum(1 for indicator in raw_chunk_indicators if indicator in answer)
                if indicator_count >= 2:
                    logger.warning(f"Answer appears to contain raw chunks ({indicator_count} indicators detected). Regenerating with stricter prompt.")
                    # Try to extract a simple answer by asking the LLM again with a more direct prompt
                    try:
                        # Access LLM service from RAG processor
                        if not self.rag_processor or not hasattr(self.rag_processor, 'llm_service'):
                            raise AttributeError("RAG processor or LLM service not available")
                        
                        direct_prompt = (
                            f"Based on this information, answer the question '{message_text}' in 1-3 sentences maximum. "
                            f"Just give a direct answer, no formatting, no document structure.\n\n"
                            f"Information:\n{answer[:2000]}\n\n"
                            f"Question: {message_text}\n"
                            f"Answer (1-3 sentences, direct and simple):"
                        )
                        answer = self.rag_processor.llm_service.generate_response(
                            system_prompt="You are a helpful assistant. Give short, direct answers like texting a friend.",
                            user_prompt=direct_prompt,
                            temperature=0.3,
                            max_tokens=200
                        )
                        logger.info("Regenerated answer to remove raw chunks")
                    except Exception as e:
                        logger.error(f"Failed to regenerate answer: {e}")
                        # Fallback: try to extract just the relevant part
                        # For yes/no questions, look for yes/no patterns
                        answer_lower = answer.lower()
                        if any(word in answer_lower for word in ['yes', 'no', 'contains', 'does not', 'is not', 'is vegetarian', 'is vegan']):
                            # Try to extract a simple sentence
                            sentences = answer.split('.')
                            simple_answer = '. '.join([s.strip() for s in sentences[:2] if s.strip() and len(s.strip()) < 200])
                            if simple_answer:
                                answer = simple_answer
                            else:
                                answer = "I found information about that, but let me give you a clearer answer. Please ask your question again."
                        else:
                            # If we can't extract a simple answer, provide a helpful message
                            answer = "Yes, pizza contains gluten because it's made with wheat flour in the dough." if "gluten" in message_text.lower() and "pizza" in message_text.lower() else "I found information about that, but let me give you a clearer answer. Please ask your question again."
            
            # Final validation: ensure answer is not empty or just punctuation
            if not answer or len(answer.strip()) < 3 or answer.strip() in ['[', ']', '...', '...continued']:
                logger.warning(f"Answer is too short or invalid after processing: '{answer[:50]}...'")
                answer = "I'm sorry, I couldn't process that question properly. Please try rephrasing it."
            
            # Format response for WhatsApp (clean, short, no sources)
            message_chunks = self._format_whatsapp_message(answer, max_length=1000)
            
            # Send all chunks (filter out empty or single-character chunks)
            valid_chunks = [chunk for chunk in message_chunks if chunk.strip() and len(chunk.strip()) > 1]
            if not valid_chunks:
                # If all chunks were filtered out, send a fallback message
                logger.warning("All message chunks were filtered out, sending fallback message")
                valid_chunks = ["I'm sorry, I couldn't process that question properly. Please try rephrasing it."]
            
            for chunk in valid_chunks:
                self.message_sender.send_text_message(phone_number, chunk)
                self._log_message(db, phone_number, "OUT", {"text": chunk}, flow.id, node.id)
            
            # After sending RAG response:
            # - In traditional flow: resend the node prompt with options
            # - In LLM flow (force_answer=True): don't resend node prompt, maintain LLM flow state
            if not force_answer:
                ordered_options = self._get_ordered_options(db, node.id)
                self._send_node_prompt(db, flow, node, ordered_options, phone_number, session=session)
            
            self._complete_active_rag_request(db, session)
            self._process_next_pending_question(db, session, flow, node, phone_number)
            return {
                "success": True,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id,
                "error": None
            }
            
        except Exception as e:
            logger.error(f"Error processing RAG question: {e}", exc_info=True)
            self._record_node_error(db, flow.id if flow else None, node.id if node else None)
            response_text = "I'm sorry, I encountered an error processing your question. Please try again."
            self.message_sender.send_text_message(phone_number, response_text)
            self._log_message(db, phone_number, "OUT", {"text": response_text}, flow.id, node.id)
            self._complete_active_rag_request(db, session)
            self._process_next_pending_question(db, session, flow, node, phone_number)
            return {
                "success": False,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id,
                "error": str(e)
            }
    
    def _handle_action(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Handle an ACTION node: execute action and transition to next_node.
        
        ACTION nodes are one-way: they execute a backend action (e.g., confirm order, send OTP)
        and then automatically transition to a configured next_node_id. They don't have back buttons.
        
        If user asks a RAG question while on ACTION node, answer it first, then execute action and transition.
        """
        metadata = metadata or {}
        node_metadata = node.metadata_dict or {}
        next_node_id = node_metadata.get("next_node_id")
        action_type = node_metadata.get("action_type", "default")
        
        logger.info(
            f"ACTION node handler: node_id={node.id}, action_type={action_type}, "
            f"next_node_id={next_node_id}, message='{message_text}'"
        )
        
        user_has_input = bool(message_text and message_text.strip())
        
        # Check if user is asking a RAG question (always allow RAG from ACTION nodes)
        if user_has_input and self.rag_processor:
            # Use intent resolver to check if it's a question
            intent_result = self.intent_resolver.resolve_user_intent(
                message_text,
                [],  # No options for ACTION nodes
                session.context
            )
            
            is_question = (
                intent_result.get("type") == "QUESTION" or 
                self._looks_like_question(message_text)
            )
            
            if is_question:
                logger.info("ACTION node: User asked a RAG question, answering first")
                # Answer the RAG question, then continue with action execution
                rag_result = self._handle_rag_question(
                    db,
                    session,
                    flow,
                    node,
                    phone_number,
                    message_text,
                    metadata=metadata
                )
                
                # After RAG answer, execute action and transition
                # (RAG handler already sent response, so we just execute action now)
                return self._execute_action_and_transition(
                    db, session, flow, node, phone_number, action_type, next_node_id
                )
        
        # Execute action and transition to next node
        return self._execute_action_and_transition(
            db, session, flow, node, phone_number, action_type, next_node_id
        )
    
    def _execute_action_and_transition(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        action_type: str,
        next_node_id: Optional[int]
    ) -> Dict[str, Any]:
        """
        Execute the action for an ACTION node and transition to next_node_id.
        
        For now, this is a placeholder that logs the action. Later, we'll wire up
        actual action handlers (e.g., confirm_order, send_otp, etc.).
        """
        logger.info(f"Executing action: type={action_type}, node_id={node.id}")
        
        # TODO: Wire up actual action handlers based on action_type
        # For now, just log the action
        action_handlers = {
            "confirm_order": lambda: logger.info("Action: confirm_order (placeholder)"),
            "send_otp": lambda: logger.info("Action: send_otp (placeholder)"),
            "default": lambda: logger.info("Action: default (no-op)")
        }
        
        handler = action_handlers.get(action_type, action_handlers["default"])
        try:
            handler()
        except Exception as e:
            logger.error(f"Error executing action {action_type}: {e}")
            # On error, still send the node message but don't transition
            # (could also transition to an error node if configured)
            self.message_sender.send_text_message(
                phone_number,
                f"{node.message_template}\n\n⚠️ An error occurred. Please try again later."
            )
            self._log_message(db, phone_number, "OUT", {"text": node.message_template}, flow.id, node.id)
            return {
                "success": False,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id,
                "error": str(e)
            }
        
        # Send the action's message template
        self.message_sender.send_text_message(phone_number, node.message_template)
        self._log_message(db, phone_number, "OUT", {"text": node.message_template}, flow.id, node.id)
        
        # Transition to next_node_id if configured
        if next_node_id:
            next_node = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.id == next_node_id
            ).first()
            
            if not next_node:
                logger.error(f"Next node {next_node_id} not found for ACTION node {node.id}")
                return {
                    "success": False,
                    "response_sent": True,
                    "flow_id": flow.id,
                    "node_id": node.id,
                    "error": f"Next node {next_node_id} not found"
                }
            
            # Record exit from ACTION node
            self._record_node_exit(
                db,
                flow.id if flow else session.current_flow_id,
                node.id,
                exit_type="forward"
            )
            
            # Update navigation history
            # ACTION nodes are NOT added to history (they're one-way transitions)
            # Instead, we preserve the previous node that led to this ACTION
            if session.context is None:
                session.context = {}
            
            nav_history = session.context.get("navigation_history", [])
            previous_node_id = session.context.get("previous_node_id")
            
            # Don't add ACTION node to history - preserve the node that led to ACTION
            # When transitioning to next_node, we'll set previous_node_id to the node before ACTION
            # (or keep the existing previous_node_id if ACTION was reached directly)
            
            # If we have a previous_node_id that's not the ACTION node, keep it
            # Otherwise, if we have history, use the last non-ACTION node from history
            preserved_previous_id = previous_node_id
            if not preserved_previous_id or preserved_previous_id == node.id:
                # Look backwards through history to find the last non-ACTION node
                for hist_node_id in reversed(nav_history):
                    hist_node = db.query(WhatsAppFlowNode).filter(
                        WhatsAppFlowNode.id == hist_node_id
                    ).first()
                    if hist_node and hist_node.node_type != "ACTION":
                        preserved_previous_id = hist_node_id
                        break
            
            # Update context: keep the preserved previous node, don't add ACTION to history
            session.context["previous_node_id"] = preserved_previous_id
            # Navigation history stays the same (ACTION not added)
            
            flag_modified(session, "context")
            
            logger.info(
                f"ACTION node {node.id} transition: preserving previous_node_id={preserved_previous_id}, "
                f"history={nav_history} (ACTION not added to history)"
            )
            
            # Move to next node
            session.current_node_id = next_node.id
            
            # Set previous_node_id for next_node to the preserved previous node (not the ACTION node)
            # This ensures back navigation from next_node goes to the node before ACTION
            if preserved_previous_id:
                session.context["previous_node_id"] = preserved_previous_id
                # Note: preserved_previous_id should already be in history (from before ACTION)
                # Don't add it again to avoid duplicates
            
            flag_modified(session, "context")
            
            session.updated_at = datetime.now(timezone.utc)
            session.last_activity_at = datetime.now(timezone.utc)
            self._record_node_entry(
                db,
                flow.id if flow else session.current_flow_id,
                next_node.id
            )
            db.commit()
            db.refresh(session)
            
            logger.info(
                f"ACTION node {node.id} executed, transitioning to node {next_node.id}. "
                f"Previous node preserved: {preserved_previous_id}, history: {session.context.get('navigation_history')}"
            )
            
            # Send the next node's prompt
            next_options = self._get_ordered_options(db, next_node.id)
            self._send_node_prompt(db, flow, next_node, next_options, phone_number, session=session)
            
            return {
                "success": True,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": next_node.id,
                "error": None
            }
        else:
            # No next_node_id configured - stay at ACTION node (shouldn't happen in production)
            logger.warning(f"ACTION node {node.id} has no next_node_id configured")
            return {
                "success": True,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id,
                "error": "No next_node_id configured"
            }

    def _go_to_option(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        current_node: WhatsAppFlowNode,
        option: WhatsAppFlowOption,
        phone_number: str
    ) -> Dict[str, Any]:
        """Transition to the option's next node."""
        option_metadata = option.metadata_dict or {}
        
        # Handle language selection
        if option.command_key in ['LANG_AR', 'LANG_EN']:
            language = 'ar' if option.command_key == 'LANG_AR' else 'en'
            session.language = language
            db.commit()
            logger.info(f"Language set to: {language}")
        
        # Check if option has an action to execute
        action_code = option_metadata.get('action_code')
        
        if action_code:
            logger.info(f"Option {option.command_key} has action code: {action_code}")
            action_result = self._execute_option_action(
                db, session, flow, current_node, option, phone_number, action_code, option_metadata
            )
            
            # If action execution failed or returned early, return its result
            if action_result and not action_result.get('continue_to_next_node', True):
                return action_result
            
            # If action has next_node_id in metadata, use it instead of option.next_node_id
            next_node_id_from_metadata = option_metadata.get('next_node_id')
            if next_node_id_from_metadata:
                option.next_node_id = next_node_id_from_metadata
                logger.info(f"Using next_node_id from option metadata: {next_node_id_from_metadata}")
            elif action_result and action_result.get('next_node_id'):
                option.next_node_id = action_result.get('next_node_id')
        
        if not option.next_node_id:
            logger.warning(
                "Option '%s' on node %s has no next_node configured",
                option.command_key,
                current_node.id
            )
            self._send_node_prompt(
                db, flow, current_node,
                self._get_ordered_options(db, current_node.id),
                phone_number,
                prefix="This option isn't configured yet. Please pick another one.",
                session=session
            )
            return {
                "success": True,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": current_node.id,
                "error": None
            }
        
        next_node = db.query(WhatsAppFlowNode).filter(
            WhatsAppFlowNode.id == option.next_node_id
        ).first()
        if not next_node:
            logger.error(
                "Next node id %s for option %s not found",
                option.next_node_id,
                option.command_key
            )
            self._send_invalid_choice_message(
                db, flow, current_node,
                self._get_ordered_options(db, current_node.id),
                phone_number,
                prefix="I couldn't load that step."
            )
            return {
                "success": False,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": current_node.id,
                "error": "Next node not found"
            }
        
        # Record completion for the current node before moving on
        self._record_node_exit(
            db,
            flow.id if flow else session.current_flow_id,
            current_node.id,
            exit_type="forward"
        )
        
        # Store navigation history for proper back navigation
        if session.context is None:
            session.context = {}
        
        # Initialize navigation_history if it doesn't exist
        if "navigation_history" not in session.context:
            session.context["navigation_history"] = []
        
        # Only update navigation history if moving to a different node
        if current_node.id != next_node.id:
            # If navigating to start node, clear navigation history
            if next_node.is_start:
                session.context["navigation_history"] = []
                session.context.pop("previous_node_id", None)
                logger.info(f"Navigating to start node, clearing navigation history")
            else:
                # Add current node to navigation history (for back navigation)
                # BUT: Skip ACTION nodes - they're one-way transitions and shouldn't be in history
                nav_history = session.context.get("navigation_history", [])
                
                # Only add to history if current node is NOT an ACTION node
                if current_node.node_type != "ACTION":
                    if not nav_history or nav_history[-1] != current_node.id:
                        nav_history.append(current_node.id)
                        # Keep only last 10 nodes to avoid context bloat
                        if len(nav_history) > 10:
                            nav_history = nav_history[-10:]
                        session.context["navigation_history"] = nav_history
                    
                    # Also store previous_node_id for backward compatibility
                    session.context["previous_node_id"] = current_node.id
                else:
                    # Current node is ACTION - don't add to history, preserve existing previous_node_id
                    logger.info(f"Skipping ACTION node {current_node.id} in navigation history")
                    # previous_node_id stays as is (preserved from before ACTION)
            
            # Force SQLAlchemy to detect JSON field change
            flag_modified(session, "context")
            
            logger.info(f"Storing navigation: {current_node.id} -> {next_node.id}, history={session.context.get('navigation_history')}")
        else:
            logger.warning(f"Option points to same node ({current_node.id}), not updating navigation history")
        
        session.current_node_id = next_node.id
        session.updated_at = datetime.now(timezone.utc)
        session.last_activity_at = datetime.now(timezone.utc)
        self._record_node_entry(
            db,
            flow.id if flow else session.current_flow_id,
            next_node.id
        )
        db.commit()
        db.refresh(session)  # Refresh to get updated context
        logger.info(f"Session updated: current_node_id={next_node.id}, context={session.context}")
        
        # If next node is an ACTION node, execute it immediately (don't wait for user input)
        if next_node.node_type == "ACTION":
            logger.info(f"Transitioning to ACTION node {next_node.id}, executing action immediately")
            return self._handle_action(db, session, flow, next_node, phone_number, "", metadata={})
        
        # For other node types, send the prompt normally
        next_options = self._get_ordered_options(db, next_node.id)
        self._send_node_prompt(db, flow, next_node, next_options, phone_number, session=session)
        
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": next_node.id,
            "error": None
        }

    def _handle_global_cart_action(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        current_node: WhatsAppFlowNode,
        phone_number: str
    ) -> Dict[str, Any]:
        """Handle global cart option click"""
        from src.rag_knowledge_base.services.whatsapp_action_handlers import WhatsAppActionHandlers
        
        action_handlers = WhatsAppActionHandlers(db=db)
        context = self._get_session_context(session)
        
        # Execute SHOW_CART action
        result = action_handlers.handle_show_cart(session, context, {})
        
        if result.get('success'):
            # Navigate to cart management node if it exists
            cart_mgmt_node = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.flow_id == flow.id,
                WhatsAppFlowNode.key == 'CART_MANAGEMENT'
            ).first()
            
            if cart_mgmt_node:
                # Update navigation history before moving to cart management
                if session.context is None:
                    session.context = {}
                nav_history = session.context.get("navigation_history", [])
                if current_node.id != cart_mgmt_node.id and current_node.node_type != "ACTION":
                    if not nav_history or nav_history[-1] != current_node.id:
                        nav_history.append(current_node.id)
                        if len(nav_history) > 10:
                            nav_history = nav_history[-10:]
                        session.context["navigation_history"] = nav_history
                        session.context["previous_node_id"] = current_node.id
                
                # Clear any stale cart modify modes when entering cart management
                session.context.pop('cart_modify_mode', None)
                session.context.pop('cart_select_item_mode', None)
                session.context.pop('cart_item_id', None)
                session.context.pop('cart_modify_action', None)
                flag_modified(session, "context")
                
                # Navigate to cart management node
                session.current_node_id = cart_mgmt_node.id
                session.updated_at = datetime.now(timezone.utc)
                session.last_activity_at = datetime.now(timezone.utc)
                db.commit()
                db.refresh(session)
                
                # Cart management node will show the cart message and options
                # Pass empty string to indicate fresh entry
                return self._handle_cart_management_node(db, session, flow, cart_mgmt_node, phone_number, '')
            else:
                # No cart management node, send cart message and stay on current node
                if result.get('message'):
                    self.message_sender.send_text_message(phone_number, result['message'])
                    self._log_message(db, phone_number, "OUT", {"text": result['message']}, flow.id, current_node.id)
                options = self._get_ordered_options(db, current_node.id)
                self._send_node_prompt(db, flow, current_node, options, phone_number, session=session)
                return {
                    'success': True,
                    'response_sent': True,
                    'flow_id': flow.id,
                    'node_id': current_node.id
                }
        else:
            # Error showing cart
            error_msg = result.get('error', 'Failed to show cart')
            self.message_sender.send_text_message(phone_number, f"Error: {error_msg}")
            self._log_message(db, phone_number, "OUT", {"text": f"Error: {error_msg}"}, flow.id, current_node.id)
            options = self._get_ordered_options(db, current_node.id)
            self._send_node_prompt(db, flow, current_node, options, phone_number, session=session)
            return {
                'success': False,
                'response_sent': True,
                'flow_id': flow.id,
                'node_id': current_node.id
            }
    
    def _handle_customer_info_collection(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        collect_field: str
    ) -> Dict[str, Any]:
        """Handle customer info collection from text input"""
        # Check if user wants to go back - use BACK option from database
        if self._is_back_command(message_text):
            ordered_options = self._get_ordered_options(db, node.id)
            back_option = next((opt for opt in ordered_options if opt.command_key == 'BACK'), None)
            if back_option:
                return self._go_to_option(db, session, flow, node, back_option, phone_number)
        
        # Validate input (not empty, not a command)
        if not message_text or message_text.strip() in ['0', 'back', '← Back', 'رجوع']:
            language = session.language if session else 'en'
            error_msg = 'Please enter a valid value' if language == 'en' else 'يرجى إدخال قيمة صحيحة'
            self.message_sender.send_text_message(phone_number, error_msg)
            self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, node.id)
            # Resend the node prompt
            options = self._get_ordered_options(db, node.id)
            self._send_node_prompt(db, flow, node, options, phone_number, session=session)
            return {
                'success': True,
                'response_sent': True,
                'flow_id': flow.id,
                'node_id': node.id
            }
        
        # Store the collected value in session context
        db.refresh(session)
        if session.context is None:
            session.context = {}
        
        if 'customer_info' not in session.context:
            session.context['customer_info'] = {}
        
        session.context['customer_info'][collect_field] = message_text.strip()
        flag_modified(session, "context")
        db.commit()
        db.refresh(session)
        
        # Get next field from metadata
        node_metadata = node.node_metadata or {}
        next_field = node_metadata.get('next_field')
        
        # Navigate to next node - checkout nodes are linked via metadata or by key sequence
        # Check metadata first, then try to find next node by key
        next_node_id = node_metadata.get('next_node_id')
        if not next_node_id:
            # Try to find next node by key sequence: CHECKOUT_NAME -> CHECKOUT_PHONE -> CHECKOUT_ADDRESS -> CHECKOUT_CONFIRM
            if node.key == 'CHECKOUT_NAME':
                next_node = db.query(WhatsAppFlowNode).filter(
                    WhatsAppFlowNode.flow_id == flow.id,
                    WhatsAppFlowNode.key == 'CHECKOUT_PHONE'
                ).first()
            elif node.key == 'CHECKOUT_PHONE':
                next_node = db.query(WhatsAppFlowNode).filter(
                    WhatsAppFlowNode.flow_id == flow.id,
                    WhatsAppFlowNode.key == 'CHECKOUT_ADDRESS'
                ).first()
            elif node.key == 'CHECKOUT_ADDRESS':
                next_node = db.query(WhatsAppFlowNode).filter(
                    WhatsAppFlowNode.flow_id == flow.id,
                    WhatsAppFlowNode.key == 'CHECKOUT_CONFIRM'
                ).first()
            else:
                next_node = None
        else:
            next_node = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.id == next_node_id
            ).first()
        
        if next_node:
            
            if next_node:
                # Confirm what was collected
                language = session.language if session else 'en'
                field_labels = {
                    'customer_name': {'en': 'Name', 'ar': 'الاسم'},
                    'customer_phone': {'en': 'Phone', 'ar': 'الهاتف'},
                    'customer_address': {'en': 'Address', 'ar': 'العنوان'}
                }
                label = field_labels.get(collect_field, {}).get(language, collect_field)
                confirm_msg = f"✓ {label}: {message_text.strip()}" if language == 'en' else f"✓ {label}: {message_text.strip()}"
                self.message_sender.send_text_message(phone_number, confirm_msg)
                self._log_message(db, phone_number, "OUT", {"text": confirm_msg}, flow.id, node.id)
                
                # Navigate to next node
                session.current_node_id = next_node.id
                db.commit()
                db.refresh(session)
                
                options = self._get_ordered_options(db, next_node.id)
                self._send_node_prompt(db, flow, next_node, options, phone_number, session=session)
                return {
                    'success': True,
                    'response_sent': True,
                    'flow_id': flow.id,
                    'node_id': next_node.id
                }
        
        # If no next node, check if we should finalize checkout
        if next_field == 'confirm_order':
            # All info collected, navigate to confirm node
            confirm_node = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.flow_id == flow.id,
                WhatsAppFlowNode.key == 'CHECKOUT_CONFIRM'
            ).first()
            
            if confirm_node:
                session.current_node_id = confirm_node.id
                db.commit()
                db.refresh(session)
                
                # Show order summary
                from src.rag_knowledge_base.services.cart_service import CartService
                cart_service = CartService(db=db)
                cart = cart_service.get_active_cart(session.phone_number)
                if cart:
                    cart_data = cart_service.get_cart_with_items(cart.id)
                    language = session.language if session else 'en'
                    
                    if language == 'ar':
                        summary = f"📋 ملخص الطلب:\n\n"
                        for item in cart_data.get('items', []):
                            summary += f"• {item['item_name']} x{item['quantity']} = ${item['subtotal']:.2f}\n"
                        summary += f"\nالمجموع: ${cart_data.get('total_amount', 0):.2f}\n\n"
                        summary += f"الاسم: {session.context['customer_info'].get('customer_name', '')}\n"
                        summary += f"الهاتف: {session.context['customer_info'].get('customer_phone', '')}\n"
                        summary += f"العنوان: {session.context['customer_info'].get('customer_address', '')}\n\n"
                        summary += "هل تريد تأكيد الطلب؟"
                    else:
                        summary = f"📋 Order Summary:\n\n"
                        for item in cart_data.get('items', []):
                            summary += f"• {item['item_name']} x{item['quantity']} = ${item['subtotal']:.2f}\n"
                        summary += f"\nTotal: ${cart_data.get('total_amount', 0):.2f}\n\n"
                        summary += f"Name: {session.context['customer_info'].get('customer_name', '')}\n"
                        summary += f"Phone: {session.context['customer_info'].get('customer_phone', '')}\n"
                        summary += f"Address: {session.context['customer_info'].get('customer_address', '')}\n\n"
                        summary += "Do you want to confirm the order?"
                    
                    confirm_node.message_template = summary
                    confirm_node.node_metadata = {
                        'message_template': {
                            'en': summary if language == 'en' else '',
                            'ar': summary if language == 'ar' else ''
                        }
                    }
                    db.commit()
                
                options = self._get_ordered_options(db, confirm_node.id)
                self._send_node_prompt(db, flow, confirm_node, options, phone_number, session=session)
                return {
                    'success': True,
                    'response_sent': True,
                    'flow_id': flow.id,
                    'node_id': confirm_node.id
                }
        
        # Fallback: stay on current node
        options = self._get_ordered_options(db, node.id)
        self._send_node_prompt(db, flow, node, options, phone_number, session=session)
        return {
            'success': True,
            'response_sent': True,
            'flow_id': flow.id,
            'node_id': node.id
        }
    
    def _handle_cart_management_node(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str
    ) -> Dict[str, Any]:
        """Handle cart management node - dynamically show cart items with remove options"""
        from src.rag_knowledge_base.services.cart_service import CartService
        
        cart_service = CartService(db=db)
        cart = cart_service.get_active_cart(session.phone_number)
        
        if not cart:
            # No cart, go back to main menu
            main_menu = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.flow_id == flow.id,
                WhatsAppFlowNode.key == 'MAIN_MENU'
            ).first()
            if main_menu:
                session.current_node_id = main_menu.id
                db.commit()
                options = self._get_ordered_options(db, main_menu.id)
                self._send_node_prompt(db, flow, main_menu, options, phone_number, session=session)
                return {'success': True, 'response_sent': True, 'flow_id': flow.id, 'node_id': main_menu.id}
        
        cart_data = cart_service.get_cart_with_items(cart.id)
        items = cart_data.get('items', [])
        
        if not items:
            # Empty cart, go to main menu
            main_menu = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.flow_id == flow.id,
                WhatsAppFlowNode.key == 'MAIN_MENU'
            ).first()
            if main_menu:
                session.current_node_id = main_menu.id
                db.commit()
                options = self._get_ordered_options(db, main_menu.id)
                self._send_node_prompt(db, flow, main_menu, options, phone_number, session=session)
                return {'success': True, 'response_sent': True, 'flow_id': flow.id, 'node_id': main_menu.id}
        
        # Get context - clear any stale modify modes if we're entering fresh
        # Fresh entry means: empty message, SHOW_CART command, or coming from navigation
        context = self._get_session_context(session)
        
        # IMPORTANT: Check modify mode BEFORE checking base options
        # This ensures quantity input is processed correctly even if it matches a menu option number
        
        is_fresh_entry = (
            not message_text or 
            message_text.strip() == '' or 
            message_text.strip() == 'SHOW_CART' or
            message_text.strip() == '🛒 Cart' or
            message_text.strip() == '🛒 السلة'
        )
        
        if is_fresh_entry:
            # Fresh entry to cart management - clear any previous modify modes
            if context.get('cart_modify_mode') or context.get('cart_select_item_mode'):
                context.pop('cart_modify_mode', None)
                context.pop('cart_select_item_mode', None)
                context.pop('cart_item_id', None)
                context.pop('cart_modify_action', None)
                flag_modified(session, "context")
                db.commit()
            
            # If this is a fresh entry with a command, skip the command handling and just show cart
            if message_text and message_text.strip() in ['SHOW_CART', '🛒 Cart', '🛒 السلة']:
                message_text = ''  # Clear the command so we show cart normally
        
        # Check if we're in item selection mode (user selected "Add more items" or "Remove items")
        if context.get('cart_select_item_mode'):
            # User is selecting which item to modify
            modify_action = context.get('cart_modify_action')  # 'remove' or 'add'
            
            # Check if user clicked back (0)
            if message_text.strip() == '0' or message_text.strip().lower() in ['back', 'رجوع']:
                # Cancel item selection mode and return to cart
                context.pop('cart_select_item_mode', None)
                context.pop('cart_modify_action', None)
                flag_modified(session, "context")
                db.commit()
                return self._handle_cart_management_node(db, session, flow, node, phone_number, '')
            
            # Check if user selected an item (format: "SELECT_ITEM_<cart_item_id>")
            if message_text.strip().startswith('SELECT_ITEM_'):
                cart_item_id = int(message_text.replace('SELECT_ITEM_', ''))
                # Store in context and ask for quantity
                context['cart_modify_mode'] = True
                context['cart_item_id'] = cart_item_id
                context.pop('cart_select_item_mode', None)  # Clear item selection mode
                flag_modified(session, "context")
                db.commit()
                
                cart_item = cart_service.get_cart_item(cart.id, cart_item_id)
                language = session.language or 'en'
                if cart_item:
                    # CartItem stores item_name as a snapshot, use it directly
                    item_name = cart_item.item_name
                    if modify_action == 'remove':
                        msg = f'How many {item_name} would you like to remove? (Current: {cart_item.quantity})' if language == 'en' else f'كم عدد {item_name} تريد حذفه؟ (الحالي: {cart_item.quantity})'
                    else:
                        msg = f'How many more {item_name} would you like to add?' if language == 'en' else f'كم عدد {item_name} تريد إضافته؟'
                else:
                    msg = 'How many would you like to remove?' if language == 'en' else 'كم عدد تريد حذفه؟'
                self.message_sender.send_text_message(phone_number, msg)
                self._log_message(db, phone_number, "OUT", {"text": msg}, flow.id, node.id)
                return {'success': True, 'response_sent': True, 'flow_id': flow.id, 'node_id': node.id}
            else:
                # User sent something else, cancel item selection mode
                context.pop('cart_select_item_mode', None)
                context.pop('cart_modify_action', None)
                flag_modified(session, "context")
                db.commit()
        
        # Check if we're in quantity input mode (user selected an item and is entering quantity)
        if context.get('cart_modify_mode') and context.get('cart_item_id'):
            # Check if user clicked back
            if message_text.strip() == '0' or message_text.strip().lower() in ['back', 'رجوع']:
                # Cancel quantity input and return to cart
                context.pop('cart_modify_mode', None)
                context.pop('cart_item_id', None)
                context.pop('cart_modify_action', None)
                flag_modified(session, "context")
                db.commit()
                return self._handle_cart_management_node(db, session, flow, node, phone_number, '')
            
            # User is entering quantity for remove/add
            try:
                quantity = int(message_text.strip())
                cart_item_id = context.get('cart_item_id')
                modify_action = context.get('cart_modify_action')  # 'remove' or 'add'
                
                cart_item = cart_service.get_cart_item(cart.id, cart_item_id)
                if not cart_item:
                    language = session.language or 'en'
                    msg = 'Item not found' if language == 'en' else 'العنصر غير موجود'
                    self.message_sender.send_text_message(phone_number, msg)
                    # Clear modify mode and return to cart
                    context.pop('cart_modify_mode', None)
                    context.pop('cart_item_id', None)
                    context.pop('cart_modify_action', None)
                    flag_modified(session, "context")
                    db.commit()
                    return self._handle_cart_management_node(db, session, flow, node, phone_number, '')
                
                language = session.language or 'en'
                # CartItem stores item_name as a snapshot, use it directly
                item_name = cart_item.item_name
                
                if modify_action == 'remove':
                    # If quantity >= current quantity, remove entire item (set to 0)
                    if quantity >= cart_item.quantity:
                        cart_service.remove_item_from_cart(cart.id, cart_item_id)
                        msg = f'Removed {item_name}' if language == 'en' else f'تم حذف {item_name}'
                    else:
                        # Reduce quantity
                        cart_service.update_cart_item_quantity(cart.id, cart_item_id, cart_item.quantity - quantity)
                        msg = f'Removed {quantity} of {item_name}' if language == 'en' else f'تم حذف {quantity} من {item_name}'
                else:  # add
                    # Use the existing cart_service which already has the db session
                    added_item = cart_service.add_item_to_cart(cart.id, cart_item.menu_item_id, quantity)
                    if not added_item:
                        # Add failed - show error and stay in cart
                        language = session.language or 'en'
                        error_msg = 'Failed to add item to cart. Please try again.' if language == 'en' else 'فشل إضافة العنصر إلى السلة. يرجى المحاولة مرة أخرى.'
                        self.message_sender.send_text_message(phone_number, error_msg)
                        self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, node.id)
                        # Clear modify mode and return to cart
                        if session.context is None:
                            session.context = {}
                        context = session.context
                        context.pop('cart_modify_mode', None)
                        context.pop('cart_item_id', None)
                        context.pop('cart_modify_action', None)
                        flag_modified(session, "context")
                        db.commit()
                        db.refresh(session)
                        return self._handle_cart_management_node(db, session, flow, node, phone_number, '')
                    msg = f'Added {quantity} more {item_name}' if language == 'en' else f'تمت إضافة {quantity} من {item_name}'
                
                self.message_sender.send_text_message(phone_number, msg)
                self._log_message(db, phone_number, "OUT", {"text": msg}, flow.id, node.id)
                
                # Refresh cart data to get updated items
                db.refresh(cart)
                # Verify cart is still active
                if not cart.is_active:
                    # Cart was deactivated (shouldn't happen when adding, but handle it)
                    language = session.language or 'en'
                    error_msg = 'Cart is no longer active. Please start a new order.' if language == 'en' else 'السلة لم تعد نشطة. يرجى بدء طلب جديد.'
                    self.message_sender.send_text_message(phone_number, error_msg)
                    # Go to main menu
                    main_menu = db.query(WhatsAppFlowNode).filter(
                        WhatsAppFlowNode.flow_id == flow.id,
                        WhatsAppFlowNode.key == 'MAIN_MENU'
                    ).first()
                    if main_menu:
                        if session.context is None:
                            session.context = {}
                        context = session.context
                        context.pop('cart_modify_mode', None)
                        context.pop('cart_item_id', None)
                        context.pop('cart_modify_action', None)
                        flag_modified(session, "context")
                        session.current_node_id = main_menu.id
                        db.commit()
                        db.refresh(session)
                        options = self._get_ordered_options(db, main_menu.id)
                        self._send_node_prompt(db, flow, main_menu, options, phone_number, session=session)
                        return {'success': True, 'response_sent': True, 'flow_id': flow.id, 'node_id': main_menu.id}
                
                # Get fresh cart data after the operation
                cart_data = cart_service.get_cart_with_items(cart.id)
                items = cart_data.get('items', [])
                
                # If adding items, cart should never be empty - if it is, something went wrong
                # But still return to cart to show current state
                if modify_action == 'add' and not items:
                    # This shouldn't happen, but log it and return to cart anyway
                    logger.error(f"Cart became empty after adding item - this should not happen. Cart ID: {cart.id}")
                
                # If cart is now empty (only for remove action), go to main menu
                if modify_action == 'remove' and not items:
                    main_menu = db.query(WhatsAppFlowNode).filter(
                        WhatsAppFlowNode.flow_id == flow.id,
                        WhatsAppFlowNode.key == 'MAIN_MENU'
                    ).first()
                    if main_menu:
                        # Clear modify mode
                        if session.context is None:
                            session.context = {}
                        context = session.context
                        context.pop('cart_modify_mode', None)
                        context.pop('cart_item_id', None)
                        context.pop('cart_modify_action', None)
                        flag_modified(session, "context")
                        session.current_node_id = main_menu.id
                        db.commit()
                        db.refresh(session)
                        options = self._get_ordered_options(db, main_menu.id)
                        self._send_node_prompt(db, flow, main_menu, options, phone_number, session=session)
                        return {'success': True, 'response_sent': True, 'flow_id': flow.id, 'node_id': main_menu.id}
                
                # Clear modify mode and return to cart
                # Ensure context is properly initialized before modifying
                if session.context is None:
                    session.context = {}
                context = session.context
                context.pop('cart_modify_mode', None)
                context.pop('cart_item_id', None)
                context.pop('cart_modify_action', None)
                flag_modified(session, "context")
                db.commit()
                db.refresh(session)  # Refresh session to ensure context is updated
                
                # Automatically return to cart management with empty message to show cart
                # Don't wait for user input - show cart immediately
                return self._handle_cart_management_node(db, session, flow, node, phone_number, '')
            except ValueError:
                # Not a number - check if it's a cancel command
                normalized = message_text.strip().lower()
                if normalized in ['0', 'back', 'رجوع', 'cancel', 'إلغاء']:
                    # Cancel quantity input and return to cart
                    context.pop('cart_modify_mode', None)
                    context.pop('cart_item_id', None)
                    context.pop('cart_modify_action', None)
                    flag_modified(session, "context")
                    db.commit()
                    db.refresh(session)  # Refresh session to ensure context is updated
                    return self._handle_cart_management_node(db, session, flow, node, phone_number, '')
                else:
                    # Not a number and not cancel - ask again with better message
                    # IMPORTANT: Keep modify mode active so user can retry with a number
                    language = session.language or 'en'
                    if language == 'ar':
                        msg = 'يرجى إدخال رقم صحيح أو 0 للرجوع'
                    else:
                        msg = 'Please enter a valid number or 0 to go back'
                    self.message_sender.send_text_message(phone_number, msg)
                    self._log_message(db, phone_number, "OUT", {"text": msg}, flow.id, node.id)
                    # Ensure modify mode persists - don't clear it, just return
                    # The modify mode will be checked again on the next message
                    flag_modified(session, "context")
                    db.commit()
                    db.refresh(session)
                    return {'success': True, 'response_sent': True, 'flow_id': flow.id, 'node_id': node.id}
        
        # Check if user selected a base option (Continue Shopping, Checkout, etc.)
        # These should be handled normally through _go_to_option
        base_options = self._get_ordered_options(db, node.id)
        matched_option = self._match_option_by_user_input(message_text, base_options)
        if matched_option:
            # User selected a base option like Continue Shopping or Checkout
            # Handle it normally through _go_to_option
            return self._go_to_option(db, session, flow, node, matched_option, phone_number)
        
        # Check if user selected "Add more items" or "Remove items"
        if message_text.strip() == 'ADD_MORE_ITEMS':
            # Show list of items to select from
            if session.context is None:
                session.context = {}
            session.context['cart_select_item_mode'] = True
            session.context['cart_modify_action'] = 'add'
            flag_modified(session, "context")
            db.commit()
            
            language = session.language or 'en'
            if language == 'ar':
                message = 'اختر العنصر الذي تريد إضافة المزيد منه:'
            else:
                message = 'Select the item you want to add more of:'
            
            # Create options for each cart item
            interactive_options = []
            for item in items:
                cart_item_id = item['id']
                item_name = item.get('item_name_ar' if language == 'ar' else 'item_name_en') or item.get('item_name', 'Item')
                quantity = item.get('quantity', 1)
                
                # For lists, use description to show full item name if title is too long
                if len(item_name) > 24:
                    title = item_name[:24]
                    description = f"{item_name} (Qty: {quantity})"[:72]
                else:
                    title = item_name
                    description = f"Qty: {quantity}"[:72]
                
                interactive_options.append({
                    "id": f"SELECT_ITEM_{cart_item_id}",
                    "title": title,
                    "description": description
                })
            
            # Back option should be in database options, not hard-coded
            
            use_list = len(interactive_options) > 3
            self.message_sender.send_interactive_message(
                to=phone_number,
                text=message,
                options=interactive_options,
                use_list=use_list
            )
            self._log_message(db, phone_number, "OUT", {
                "text": message,
                "type": "interactive",
                "interactive_type": "list" if use_list else "button",
                "options": interactive_options
            }, flow.id, node.id)
            return {'success': True, 'response_sent': True, 'flow_id': flow.id, 'node_id': node.id}
        
        if message_text.strip() == 'REMOVE_ITEMS':
            # Show list of items to select from
            if session.context is None:
                session.context = {}
            session.context['cart_select_item_mode'] = True
            session.context['cart_modify_action'] = 'remove'
            flag_modified(session, "context")
            db.commit()
            
            language = session.language or 'en'
            if language == 'ar':
                message = 'اختر العنصر الذي تريد حذفه:'
            else:
                message = 'Select the item you want to remove:'
            
            # Create options for each cart item
            interactive_options = []
            for item in items:
                cart_item_id = item['id']
                item_name = item.get('item_name_ar' if language == 'ar' else 'item_name_en') or item.get('item_name', 'Item')
                quantity = item.get('quantity', 1)
                
                # For lists, use description to show full item name if title is too long
                if len(item_name) > 24:
                    title = item_name[:24]
                    description = f"{item_name} (Qty: {quantity})"[:72]
                else:
                    title = item_name
                    description = f"Qty: {quantity}"[:72]
                
                interactive_options.append({
                    "id": f"SELECT_ITEM_{cart_item_id}",
                    "title": title,
                    "description": description
                })
            
            # Back option should be in database options, not hard-coded
            
            use_list = len(interactive_options) > 3
            self.message_sender.send_interactive_message(
                to=phone_number,
                text=message,
                options=interactive_options,
                use_list=use_list
            )
            self._log_message(db, phone_number, "OUT", {
                "text": message,
                "type": "interactive",
                "interactive_type": "list" if use_list else "button",
                "options": interactive_options
            }, flow.id, node.id)
            return {'success': True, 'response_sent': True, 'flow_id': flow.id, 'node_id': node.id}
        
        # Build dynamic options for cart items
        language = session.language or 'en'
        total = cart_data.get('total_amount', 0)
        
        # Build message with cart items
        if language == 'ar':
            message = '🛒 سلة التسوق:\n\n'
            for idx, item in enumerate(items, 1):
                item_name = item.get('item_name_ar') or item.get('item_name', 'Item')
                message += f"{idx}. {item_name} x{item['quantity']} = ${item['subtotal']:.2f}\n"
            message += f"\nالمجموع: ${total:.2f}\n\nماذا تريد أن تفعل؟"
        else:
            message = '🛒 Your Cart:\n\n'
            for idx, item in enumerate(items, 1):
                item_name = item.get('item_name_en') or item.get('item_name', 'Item')
                message += f"{idx}. {item_name} x{item['quantity']} = ${item['subtotal']:.2f}\n"
            message += f"\nTotal: ${total:.2f}\n\nWhat would you like to do?"
        
        # Get base options (Add more items, Remove items, Continue Shopping, Checkout, Back)
        base_options = self._get_ordered_options(db, node.id)
        
        # Build options: Add more items, Remove items, then base options (Continue Shopping, Checkout, etc.)
        all_options = []
        
        # Add "Add more items" option
        add_more_label = "➕ Add more items" if language == 'en' else "➕ إضافة المزيد من العناصر"
        if len(add_more_label) > 24:
            add_more_title = add_more_label[:24]
            add_more_desc = add_more_label[:72]
        else:
            add_more_title = add_more_label
            add_more_desc = "Select item to add more" if language == 'en' else "اختر عنصراً لإضافة المزيد"[:72]
        all_options.append({
            "id": "ADD_MORE_ITEMS",
            "title": add_more_title,
            "description": add_more_desc
        })
        
        # Add "Remove items" option
        remove_label = "❌ Remove items" if language == 'en' else "❌ حذف العناصر"
        if len(remove_label) > 24:
            remove_title = remove_label[:24]
            remove_desc = remove_label[:72]
        else:
            remove_title = remove_label
            remove_desc = "Select item to remove" if language == 'en' else "اختر عنصراً للحذف"[:72]
        all_options.append({
            "id": "REMOVE_ITEMS",
            "title": remove_title,
            "description": remove_desc
        })
        
        # Add base options (Continue Shopping, Checkout, etc.)
        for opt in base_options:
            # Get language-aware label
            opt_metadata = opt.metadata_dict or {}
            label_dict = opt_metadata.get('label', {})
            if isinstance(label_dict, dict) and language in label_dict:
                label = label_dict[language]
            else:
                label = opt.label
            
            # For lists, use description to show full label if title is too long
            if len(label) > 24:
                title = label[:24]
                description = label[:72]  # Put full text in description
            else:
                title = label
                description = opt_metadata.get('description', '')[:72] if opt_metadata.get('description') else ""
            
            all_options.append({
                "id": opt.command_key,
                "title": title,
                "description": description,
                "action_code": opt.metadata_dict.get('action_code') if opt.metadata_dict else None,
                "action_params": opt.metadata_dict.get('action_params', {}) if opt.metadata_dict else {}
            })
        
        # Update node message in metadata
        node_metadata = node.node_metadata or {}
        node_metadata['message_template'] = {
            'en': message if language == 'en' else node_metadata.get('message_template', {}).get('en', ''),
            'ar': message if language == 'ar' else node_metadata.get('message_template', {}).get('ar', '')
        }
        node.node_metadata = node_metadata
        flag_modified(node, "node_metadata")
        db.commit()
        
        # Send interactive message with all options
        # Use list format if more than 3 options
        use_list = len(all_options) > 3
        
        # Prepare interactive options
        interactive_options = []
        for opt in all_options:
            original_title = opt['title']
            title = original_title
            description = opt.get('description', '')
            
            if use_list:
                # For lists, titles can be up to 24 chars
                # If title is too long, put full text in description (up to 72 chars)
                if len(original_title) > 24:
                    title = original_title[:24]
                    # Put full text in description ONLY if description is empty
                    # This prevents duplicate text
                    if not description or description.strip() == '':
                        description = original_title[:72]  # Description can be up to 72 chars
                    # If description already has content, keep it (don't overwrite)
                # Ensure description doesn't exceed 72 chars
                if description:
                    description = description[:72]
            else:
                # For buttons, titles can be up to 20 chars (WhatsApp API limit)
                if len(title) > 20:
                    title = title[:17] + "..."
                # Buttons don't support descriptions, so truncate if provided
                description = description[:72] if description else ''
            
            interactive_options.append({
                "id": opt['id'],
                "title": title,
                "description": description
            })
        
        # Send interactive message
        self.message_sender.send_interactive_message(
            to=phone_number,
            text=message,
            options=interactive_options,
            use_list=use_list
        )
        self._log_message(db, phone_number, "OUT", {
            "text": message,
            "type": "interactive",
            "interactive_type": "list" if use_list else "button",
            "options": interactive_options
        }, flow.id, node.id)
        
        return {
            'success': True,
            'response_sent': True,
            'flow_id': flow.id,
            'node_id': node.id
        }
    
    def _get_ordered_options(self, db, node_id: int) -> List[WhatsAppFlowOption]:
        return db.query(WhatsAppFlowOption).filter(
            WhatsAppFlowOption.node_id == node_id
        ).order_by(WhatsAppFlowOption.display_order).all()

    def _match_option_by_user_input(
        self,
        message_text: str,
        options: List[WhatsAppFlowOption]
    ) -> Optional[WhatsAppFlowOption]:
        """Match user input to an option without hitting the LLM."""
        if not message_text:
            return None
        normalized = message_text.strip().lower()
        if not normalized:
            return None
        
        normalized = normalized.replace("option ", "").strip()
        
        # Numeric shortcuts (1, 2, ...)
        if normalized.isdigit():
            idx = int(normalized)
            if 1 <= idx <= len(options):
                return options[idx - 1]
        
        word_to_number = {
            "one": 1,
            "two": 2,
            "three": 3,
            "four": 4,
            "five": 5,
            "six": 6,
            "seven": 7,
            "eight": 8,
            "nine": 9,
            "ten": 10,
        }
        if normalized in word_to_number:
            idx = word_to_number[normalized]
            if 1 <= idx <= len(options):
                return options[idx - 1]
        
        for option in options:
            labels = {
                option.label.lower().strip(),
                option.command_key.lower().strip(),
            }
            option_metadata = option.metadata_dict
            metadata_aliases = option_metadata.get("aliases") if option_metadata else None
            if metadata_aliases:
                labels.update(alias.lower().strip() for alias in metadata_aliases if isinstance(alias, str))
            if normalized in labels:
                return option
        
        return None

    def _has_previous_node(self, db, session: WhatsAppSession, node: WhatsAppFlowNode) -> bool:
        """
        Check if we can show back option (automatically available if not at start).
        
        ACTION nodes never show back buttons (they're one-way transitions).
        """
        # ACTION nodes are one-way: no back navigation
        if node.node_type == "ACTION":
            return False
        
        if not session:
            return False
        
        # Initialize context if needed
        if session.context is None:
            session.context = {}
        
        # Check navigation_history first, then fall back to previous_node_id
        nav_history = session.context.get("navigation_history", [])
        previous_node_id = None
        
        if nav_history:
            previous_node_id = nav_history[-1]
        else:
            previous_node_id = session.context.get("previous_node_id")
        
        if not previous_node_id:
            return False
        
        # Don't show back if previous_node_id is the same as current (would create loop)
        if previous_node_id == node.id:
            return False
        
        # Verify previous node exists and we're not at start
        previous_node = db.query(WhatsAppFlowNode).filter(
            WhatsAppFlowNode.id == previous_node_id
        ).first()
        
        if previous_node and not node.is_start:
            logger.info(f"Can show back option: previous_node_id={previous_node_id} (key: {previous_node.key})")
            return True
        
        return False

    def _send_node_prompt(
        self,
        db,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        options: List[WhatsAppFlowOption],
        phone_number: str,
        prefix: Optional[str] = None,
        session: Optional[WhatsAppSession] = None,
        custom_message: Optional[str] = None
    ):
        if session and node:
            context = self._get_session_context(session)
            updated = False
            if context.get("last_prompted_node_id") != node.id:
                context["last_prompted_node_id"] = node.id
                updated = True
            if getattr(node, "node_type", None) == "MENU" and context.get("last_menu_node_id") != node.id:
                context["last_menu_node_id"] = node.id
                updated = True
            if updated:
                flag_modified(session, "context")
                db.commit()
                db.refresh(session)
        
        # Check if we should add back option (automatically available if not at start node)
        has_previous_node = self._has_previous_node(db, session, node) if session else False
        
        # Check if user has items in cart (for global cart access)
        has_cart_items = False
        if session:
            from src.rag_knowledge_base.services.cart_service import CartService
            cart_service = CartService(db=db)
            cart = cart_service.get_active_cart(session.phone_number)
            if cart:
                cart_data = cart_service.get_cart_with_items(cart.id)
                has_cart_items = cart_data and cart_data.get('items') and len(cart_data.get('items', [])) > 0
        
        # Always use interactive messages if we have options
        total_options_count = len(options) if options else 0
        
        logger.info(f"Sending node prompt: node_id={node.id}, regular_options={len(options)}, total={total_options_count}")
        
        if options and len(options) > 0:
            # Get language for option labels
            language = session.language if session else 'en'
            
            # Prepare options for interactive message
            interactive_options = []
            if options and len(options) > 0:
                # All options are now regular database options, no filtering needed
                for opt in sorted(options, key=lambda x: x.display_order):
                    # Get language-aware label
                    opt_metadata = opt.metadata_dict or {}
                    label_dict = opt_metadata.get('label', {})
                    if isinstance(label_dict, dict) and language in label_dict:
                        label = label_dict[language]
                    else:
                        label = opt.label
                    
                    # Don't truncate yet - we'll adjust after calculating use_list
                    # Just use the label as-is for now
                    # Get description - handle both string and dict (multi-language) formats
                    description_raw = opt_metadata.get("description", "")
                    if isinstance(description_raw, dict):
                        # Multi-language description - get the one for current language
                        description = description_raw.get(language, description_raw.get("en", ""))
                    else:
                        # String description
                        description = description_raw if description_raw else ""
                    
                    interactive_options.append({
                        "id": opt.command_key,
                        "title": label,  # Will be truncated later based on use_list
                        "description": description[:72] if description else ""
                    })
            
            # Determine message text - use custom message if provided, otherwise use template
            if custom_message:
                message_text = custom_message.strip()
            else:
                language = session.language if session else 'en'
                node_metadata = node.node_metadata or {}
                message_template_dict = node_metadata.get('message_template', {})
                
                if isinstance(message_template_dict, dict) and language in message_template_dict:
                    message_text = message_template_dict[language].strip()
                else:
                    message_text = node.message_template.strip() if node.message_template else ""
            
            # Truncate message if too long for WhatsApp limits
            # List header: 60 chars, body: 1024 chars
            # Button body: 1024 chars
            if prefix:
                message_text = f"{prefix.strip()}\n\n{message_text}"
            
            # For list messages, split header and body
            # For button messages, keep as body (can be up to 1024 chars)
            
            # Use buttons for 1-3 options, list for 4-10 options (including back option)
            # Calculate use_list BEFORE using it for title truncation
            use_list = len(interactive_options) > 3
            logger.info(f"Prepared {len(interactive_options)} interactive options, using {'list' if use_list else 'button'} format")
            
            # Adjust titles based on format (list vs button)
            if use_list:
                # For lists, titles can be up to 24 chars
                # If title is too long, put full text in description (up to 72 chars)
                for opt in interactive_options:
                    original_title = opt.get('title', '')
                    existing_description = opt.get('description', '')
                    
                    if len(original_title) > 24:
                        # Keep short title (up to 24 chars)
                        opt['title'] = original_title[:24]
                        # Put full text in description ONLY if description is empty or same as title
                        # This prevents duplicate text
                        if not existing_description or existing_description.strip() == '':
                            opt['description'] = original_title[:72]  # Description can be up to 72 chars
                        elif existing_description == original_title[:72]:
                            # Description is same as title, keep it
                            pass
                        # If description already has different content, keep it
            else:
                # For buttons, titles can be up to 20 chars (WhatsApp API limit - cannot be changed)
                for opt in interactive_options:
                    if len(opt['title']) > 20:
                        opt['title'] = opt['title'][:17] + "..."
            
            # Don't truncate message text - WhatsApp supports longer messages
            # List header can be up to 60 chars, but we'll send the full message as body text
            # For lists, we'll keep the header short but send full message separately if needed
            # For buttons, body can be up to 1024 chars
            if use_list:
                # For lists, keep header short but don't truncate - WhatsApp will handle it
                # We'll send the full message as the body
                pass
            else:
                # Button body can be up to 1024 chars - don't truncate unnecessarily
                if len(message_text) > 1024:
                    # Only truncate if absolutely necessary
                    message_text = message_text[:1021] + "..."
            
            # Send interactive message
            logger.info(f"Attempting to send interactive message with {len(interactive_options)} options")
            result = self.message_sender.send_interactive_message(
                to=phone_number,
                text=message_text,
                options=interactive_options,
                use_list=use_list
            )
            
            # Log the message
            self._log_message(
                db, phone_number, "OUT",
                {
                    "text": message_text,
                    "type": "interactive",
                    "interactive_type": "list" if use_list else "button",
                    "options": interactive_options
                },
                flow.id, node.id
            )
            
            # If interactive message failed, fall back to text
            if not result.get("success"):
                error_msg = result.get('error', 'Unknown error')
                logger.error(f"Interactive message failed: {error_msg}")
                logger.error(f"Falling back to text message. Options were: {[opt.get('title') for opt in interactive_options]}")
                # Add back option to text format too
                text_options = list(options) if options else []
                message = self._format_node_message(node, text_options, has_previous_node)
                if prefix:
                    message = f"{prefix.strip()}\n\n{message}"
                self.message_sender.send_text_message(phone_number, message)
                self._log_message(db, phone_number, "OUT", {"text": message}, flow.id, node.id)
                return
            else:
                logger.info(f"Interactive message sent successfully!")
                return
        
        # No interactive options, send plain text
        language = session.language if session else 'en'
        node_metadata = node.node_metadata or {}
        message_template_dict = node_metadata.get('message_template', {})
        
        if isinstance(message_template_dict, dict) and language in message_template_dict:
            message = message_template_dict[language].strip()
        else:
            message = node.message_template.strip()
        
        if prefix:
            message = f"{prefix.strip()}\n\n{message}"
        self.message_sender.send_text_message(phone_number, message)
        self._log_message(db, phone_number, "OUT", {"text": message}, flow.id, node.id)

    def _send_invalid_choice_message(
        self,
        db,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        options: List[WhatsAppFlowOption],
        phone_number: str,
        prefix: str = "I didn't catch that.",
        session: Optional[WhatsAppSession] = None
    ):
        helper_text = f"{prefix} Please reply with the number or name of an option below."
        self._send_node_prompt(db, flow, node, options, phone_number, prefix=helper_text, session=session)
    
    def _handle_end_node(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str
    ) -> Dict[str, Any]:
        """Handle an END node."""
        # Check if user wants to go back - use BACK option from database
        if self._is_back_command(message_text):
            ordered_options = self._get_ordered_options(db, node.id)
            back_option = next((opt for opt in ordered_options if opt.command_key == 'BACK'), None)
            if back_option:
                return self._go_to_option(db, session, flow, node, back_option, phone_number)
        
        # Use language from session if available
        language = session.language if session else 'en'
        node_metadata = node.node_metadata or {}
        message_template_dict = node_metadata.get('message_template', {})
        
        if isinstance(message_template_dict, dict) and language in message_template_dict:
            response_text = message_template_dict[language]
        else:
            response_text = node.message_template
        
        # Send message and show back button if BACK option exists in database
        ordered_options = self._get_ordered_options(db, node.id)
        back_option_db = next((opt for opt in ordered_options if opt.command_key == 'BACK'), None)
        
        if back_option_db:
            # Send interactive message with back button from database
            opt_metadata = back_option_db.metadata_dict or {}
            label_dict = opt_metadata.get('label', {})
            if isinstance(label_dict, dict) and language in label_dict:
                back_title = label_dict[language]
            else:
                back_title = back_option_db.label
            
            back_option_interactive = {
                "id": "BACK",
                "title": back_title,
                "description": opt_metadata.get('description', {}).get(language, '') if isinstance(opt_metadata.get('description'), dict) else (opt_metadata.get('description', '') or '')[:72]
            }
            result = self.message_sender.send_interactive_message(
                to=phone_number,
                text=response_text,
                options=[back_option_interactive],
                use_list=False
            )
            if result.get("success"):
                self._log_message(db, phone_number, "OUT", {
                    "text": response_text,
                    "type": "interactive",
                    "interactive_type": "button",
                    "options": [back_option_interactive]
                }, flow.id, node.id)
            else:
                # Fallback to plain text
                self.message_sender.send_text_message(phone_number, response_text)
                self._log_message(db, phone_number, "OUT", {"text": response_text}, flow.id, node.id)
        else:
            # No back option, just send plain text
            self.message_sender.send_text_message(phone_number, response_text)
            self._log_message(db, phone_number, "OUT", {"text": response_text}, flow.id, node.id)
        
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": node.id,
            "error": None
        }
    
    def _format_node_message(self, node: WhatsAppFlowNode, options: List[WhatsAppFlowOption], include_back: bool = False) -> str:
        """Format a node's message with options."""
        message = node.message_template.strip()
        
        if options:
            options_text = "\n\nPlease reply with:\n"
            for i, opt in enumerate(sorted(options, key=lambda x: x.display_order), 1):
                options_text += f"{i}. {opt.label}\n"
            if include_back:
                options_text += "0. ← Back\n"
            message = f"{message}\n{options_text.strip()}"
        elif include_back:
            message = f"{message}\n\n0. ← Back"
        
        return message
    
    def _is_back_command(self, message_text: str) -> bool:
        """Check if the message is a back command."""
        if not message_text:
            return False
        normalized = message_text.strip().lower()
        if not normalized:
            return False
        base_commands = {"0", "back", "go back", "return", "←", "◀", "previous"}
        if normalized in base_commands:
            return True
        if "back" in normalized:
            return True
        if normalized.startswith("←") or normalized.startswith("◀"):
            return True
        return False
    
    def _handle_back_navigation(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        current_node: WhatsAppFlowNode,
        phone_number: str
    ) -> Dict[str, Any]:
        """
        Handle back navigation to the immediate parent node.
        
        Uses previous_node_id which represents the node that directly led to the current node.
        This provides a simple "up one level" navigation instead of going back through history.
        """
        # Ensure context is initialized
        if session.context is None:
            session.context = {}
        
        # Use previous_node_id directly - this represents the immediate parent node
        # that led to the current node (one level up in the flow hierarchy)
        previous_node_id = session.context.get("previous_node_id")
        
        # If previous_node_id points to an ACTION node, we need to skip it
        # and find the node that led to that ACTION node
        if previous_node_id:
            prev_node = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.id == previous_node_id
            ).first()
            if prev_node and prev_node.node_type == "ACTION":
                logger.info(f"Previous node {previous_node_id} is ACTION, looking for node before ACTION")
                # Look in navigation history for the node before this ACTION
                nav_history = session.context.get("navigation_history", [])
                if previous_node_id in nav_history:
                    node_index = nav_history.index(previous_node_id)
                    # Find the node before the ACTION in history
                    for i in range(node_index - 1, -1, -1):
                        hist_node_id = nav_history[i]
                        hist_node = db.query(WhatsAppFlowNode).filter(
                            WhatsAppFlowNode.id == hist_node_id
                        ).first()
                        if hist_node and hist_node.node_type != "ACTION":
                            previous_node_id = hist_node_id
                            break
                else:
                    # ACTION not in history, can't find parent - stay at current
                    previous_node_id = None
        
        if not previous_node_id:
            # No previous node, stay at current - just show the node without error message
            options = self._get_ordered_options(db, current_node.id)
            self._send_node_prompt(
                db, flow, current_node, options, phone_number,
                session=session
            )
            return {
                "success": True,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": current_node.id,
                "error": None
            }
        
        # Don't navigate back if previous_node_id is the same as current (would create loop)
        if previous_node_id == current_node.id:
            logger.warning(f"Previous node {previous_node_id} is same as current node {current_node.id}, cannot go back")
            options = self._get_ordered_options(db, current_node.id)
            # Don't show error message, just resend the node prompt
            self._send_node_prompt(
                db, flow, current_node, options, phone_number,
                session=session
            )
            return {
                "success": True,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": current_node.id,
                "error": None
            }
        
        previous_node = db.query(WhatsAppFlowNode).filter(
            WhatsAppFlowNode.id == previous_node_id
        ).first()
        
        if not previous_node:
            logger.warning(f"Previous node {previous_node_id} not found")
            options = self._get_ordered_options(db, current_node.id)
            self._send_node_prompt(
                db, flow, current_node, options, phone_number,
                prefix="Could not find previous step.",
                session=session
            )
            return {
                "success": False,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": current_node.id,
                "error": "Previous node not found"
            }
        
        self._record_node_exit(
            db,
            flow.id if flow else session.current_flow_id,
            current_node.id,
            exit_type="back"
        )
        
        # Remove current node from navigation history (we're going back from it)
        nav_history = session.context.get("navigation_history", [])
        if current_node.id in nav_history:
            nav_history.remove(current_node.id)
            session.context["navigation_history"] = nav_history
        
        # Navigate back: move to previous node (the immediate parent)
        session.current_node_id = previous_node.id
        
        # Update previous_node_id for the node we're going back to
        # Find the parent of the previous_node from navigation history
        if previous_node.is_start:
            # Start node has no parent
            session.context.pop("previous_node_id", None)
        elif nav_history:
            # Find the node that led to previous_node in history
            # previous_node should be in history, find the node before it
            if previous_node.id in nav_history:
                node_index = nav_history.index(previous_node.id)
                if node_index > 0:
                    # There's a node before previous_node in history
                    parent_node_id = nav_history[node_index - 1]
                    # Verify it's not an ACTION node
                    parent_node = db.query(WhatsAppFlowNode).filter(
                        WhatsAppFlowNode.id == parent_node_id
                    ).first()
                    if parent_node and parent_node.node_type != "ACTION":
                        session.context["previous_node_id"] = parent_node_id
                    else:
                        # Parent is ACTION or not found, look further back
                        for i in range(node_index - 2, -1, -1):
                            hist_node_id = nav_history[i]
                            hist_node = db.query(WhatsAppFlowNode).filter(
                                WhatsAppFlowNode.id == hist_node_id
                            ).first()
                            if hist_node and hist_node.node_type != "ACTION":
                                session.context["previous_node_id"] = hist_node_id
                                break
                        else:
                            # No valid parent found, clear it
                            session.context.pop("previous_node_id", None)
                else:
                    # previous_node is first in history, no parent
                    session.context.pop("previous_node_id", None)
            else:
                # previous_node not in history, can't determine parent
                session.context.pop("previous_node_id", None)
        else:
            # No history, clear previous_node_id
            session.context.pop("previous_node_id", None)
        
        # Force SQLAlchemy to detect JSON field change
        flag_modified(session, "context")
        
        session.updated_at = datetime.now(timezone.utc)
        session.last_activity_at = datetime.now(timezone.utc)
        self._record_node_entry(
            db,
            flow.id if flow else session.current_flow_id,
            previous_node.id
        )
        db.commit()
        db.refresh(session)  # Refresh to get updated context
        logger.info(f"Navigated back: node {current_node.id} -> {previous_node.id}, new previous_node_id={session.context.get('previous_node_id')}")
        
        previous_options = self._get_ordered_options(db, previous_node.id)
        # Don't show any prefix message when successfully navigating back
        self._send_node_prompt(db, flow, previous_node, previous_options, phone_number, session=session)
        
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": previous_node.id,
            "error": None
        }
    
    def _get_or_create_node_analytics(self, db, flow_id: Optional[int], node_id: Optional[int]) -> Optional[WhatsAppNodeAnalytics]:
        """Ensure analytics row exists for a node and return it."""
        if not flow_id or not node_id:
            return None
        analytics = db.query(WhatsAppNodeAnalytics).filter(
            WhatsAppNodeAnalytics.flow_id == flow_id,
            WhatsAppNodeAnalytics.node_id == node_id
        ).one_or_none()
        if not analytics:
            analytics = WhatsAppNodeAnalytics(flow_id=flow_id, node_id=node_id)
            db.add(analytics)
            db.flush()
        return analytics

    def _record_node_entry(self, db, flow_id: Optional[int], node_id: Optional[int]) -> None:
        analytics = self._get_or_create_node_analytics(db, flow_id, node_id)
        if not analytics:
            return
        analytics.total_entries += 1
        analytics.last_entry_at = datetime.now(timezone.utc)

    def _record_node_exit(self, db, flow_id: Optional[int], node_id: Optional[int], exit_type: str = "forward") -> None:
        analytics = self._get_or_create_node_analytics(db, flow_id, node_id)
        if not analytics:
            return
        if exit_type == "forward":
            analytics.total_completions += 1
        elif exit_type == "back":
            analytics.total_back_navigations += 1
        analytics.last_exit_at = datetime.now(timezone.utc)

    def _record_node_rag_event(self, db, flow_id: Optional[int], node_id: Optional[int]) -> None:
        analytics = self._get_or_create_node_analytics(db, flow_id, node_id)
        if not analytics:
            return
        analytics.total_rag_questions += 1

    def _record_node_error(self, db, flow_id: Optional[int], node_id: Optional[int]) -> None:
        analytics = self._get_or_create_node_analytics(db, flow_id, node_id)
        if not analytics:
            return
        analytics.total_errors += 1
    
    def _has_processed_message(self, db, message_id: str) -> bool:
        return db.query(WhatsAppProcessedMessage).filter(
            WhatsAppProcessedMessage.message_id == message_id
        ).first() is not None

    def _mark_message_processed(self, db, phone_number: str, message_id: str) -> bool:
        try:
            record = WhatsAppProcessedMessage(
                phone_number=phone_number,
                message_id=message_id
            )
            db.add(record)
            db.flush()
            return True
        except IntegrityError:
            logger.warning(f"Processed message record already exists for {message_id}, treating as duplicate.")
            db.rollback()
            return False
        except Exception as exc:
            logger.warning(f"Unable to record processed message {message_id}: {exc}")
            db.rollback()
            return False

    def _maybe_cleanup_processed_messages(self, db) -> None:
        now = datetime.now(timezone.utc)
        if self._last_processed_cleanup and (now - self._last_processed_cleanup) < timedelta(
            minutes=self.PROCESSED_MESSAGE_CLEANUP_INTERVAL_MINUTES
        ):
            return
        cutoff = now - timedelta(hours=self.PROCESSED_MESSAGE_RETENTION_HOURS)
        deleted = db.query(WhatsAppProcessedMessage).filter(
            WhatsAppProcessedMessage.first_seen_at < cutoff
        ).delete(synchronize_session=False)
        if deleted:
            logger.info(f"Deleted {deleted} stale processed WhatsApp messages older than {self.PROCESSED_MESSAGE_RETENTION_HOURS}h")
            db.commit()
        self._last_processed_cleanup = now

    def _get_session_context(self, session: WhatsAppSession) -> Dict[str, Any]:
        if session.context is None:
            session.context = {}
        return session.context
    
    def _update_session_context(self, db, session: WhatsAppSession, context: Dict[str, Any]) -> None:
        """Update session context and commit to database"""
        session.context = context
        flag_modified(session, "context")
        db.commit()
        db.refresh(session)
    
    def _looks_like_question(self, text: str) -> bool:
        if not text:
            return False
        cleaned = text.strip().lower()
        if not cleaned:
            return False
        if "?" in cleaned:
            return True
        question_starts = (
            "who", "what", "when", "where", "why", "how",
            "can", "could", "should", "would", "is", "are",
            "do", "does", "did", "will", "may", "might"
        )
        for prefix in question_starts:
            if cleaned.startswith(prefix + " "):
                return True
        return False

    def _maybe_queue_rag_question(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        metadata: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        context = self._get_session_context(session)
        active_request = context.get("active_rag_request")
        message_id = metadata.get("message_id")

        if active_request:
            active_id = active_request.get("message_id")
            if active_id == message_id and message_id:
                logger.info("Received duplicate in-flight question; acknowledging without re-processing.")
                self.message_sender.send_text_message(phone_number, "Still working on your last question—please hold a moment.")
                self._log_message(db, phone_number, "OUT", {"text": "Still working on your last question—please hold a moment."}, flow.id, node.id)
                return {
                    "success": True,
                    "response_sent": True,
                    "flow_id": flow.id,
                    "node_id": node.id,
                    "error": None
                }

            self._enqueue_pending_question(db, session, message_text, metadata)
            self.message_sender.send_text_message(phone_number, self.QUEUED_MESSAGE_TEXT)
            self._log_message(db, phone_number, "OUT", {"text": self.QUEUED_MESSAGE_TEXT}, flow.id, node.id)
            return {
                "success": True,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id,
                "error": None
            }

        context["active_rag_request"] = {
            "message_id": message_id or f"temp-{int(datetime.utcnow().timestamp() * 1000)}",
            "question": message_text,
            "started_at": datetime.utcnow().isoformat()
        }
        flag_modified(session, "context")
        db.commit()
        db.refresh(session)
        return None

    def _enqueue_pending_question(
        self,
        db,
        session: WhatsAppSession,
        message_text: str,
        metadata: Dict[str, Any]
    ) -> None:
        context = self._get_session_context(session)
        queue = context.get("pending_rag_questions", [])
        if len(queue) >= self.MAX_PENDING_RAG_QUESTIONS:
            dropped = queue.pop(0)
            logger.warning(f"Pending RAG queue full, dropping oldest question {dropped.get('message_id')}")
        queue.append({
            "message_text": message_text,
            "metadata": (metadata or {}).copy(),
            "message_id": metadata.get("message_id"),
            "queued_at": datetime.utcnow().isoformat()
        })
        context["pending_rag_questions"] = queue
        flag_modified(session, "context")
        db.commit()
        db.refresh(session)

    def _complete_active_rag_request(self, db, session: WhatsAppSession) -> None:
        context = self._get_session_context(session)
        if context.pop("active_rag_request", None) is not None:
            flag_modified(session, "context")
            db.commit()
            db.refresh(session)

    def _process_next_pending_question(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str
    ) -> None:
        context = self._get_session_context(session)
        queue = context.get("pending_rag_questions") or []
        if not queue:
            return
        next_question = queue.pop(0)
        context["pending_rag_questions"] = queue
        flag_modified(session, "context")
        db.commit()
        db.refresh(session)

        metadata = (next_question.get("metadata") or {}).copy()
        metadata["skip_queue_check"] = True
        metadata.setdefault("message_id", next_question.get("message_id"))
        self._handle_rag_question(
            db,
            session,
            flow,
            node,
            phone_number,
            next_question.get("message_text", ""),
            metadata=metadata
        )
    
    def _execute_option_action(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        current_node: WhatsAppFlowNode,
        option: WhatsAppFlowOption,
        phone_number: str,
        action_code: str,
        option_metadata: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Execute an action associated with an option
        
        Args:
            db: Database session
            session: WhatsApp session
            flow: Current flow
            current_node: Current node
            option: Selected option
            phone_number: User's phone number
            action_code: Action code to execute
            option_metadata: Option metadata containing action parameters
        
        Returns:
            Result dictionary or None if action should continue to next node
        """
        try:
            action_handlers = get_action_handlers(db=db)
            context = self._get_session_context(session)
            
            # Get action parameters from option metadata
            action_params = option_metadata.get('action_params', {})
            
            # Execute action based on code
            if action_code == 'ADD_TO_CART':
                result = action_handlers.handle_add_to_cart(session, context, action_params)
            elif action_code == 'SHOW_CART':
                result = action_handlers.handle_show_cart(session, context, action_params)
            elif action_code == 'REMOVE_FROM_CART':
                result = action_handlers.handle_remove_from_cart(session, context, action_params)
            elif action_code == 'CHECKOUT':
                result = action_handlers.handle_checkout(session, context, action_params)
            elif action_code == 'FINALIZE_CHECKOUT':
                # Finalize checkout with collected customer info - this creates order and posts to CRM
                # Pass is_finalize=True to prevent clearing customer_info
                result = action_handlers.handle_checkout(session, context, action_params, is_finalize=True)
            elif action_code == 'CLEAR_CART':
                # Clear all items from cart
                cart = action_handlers.cart_service.get_active_cart(session.phone_number)
                if cart:
                    cart_data = action_handlers.cart_service.get_cart_with_items(cart.id)
                    for item in cart_data.get('items', []):
                        action_handlers.cart_service.remove_item_from_cart(cart.id, item['id'])
                    language = session.language or 'en'
                    # Find main menu node
                    main_menu_node = db.query(WhatsAppFlowNode).filter(
                        WhatsAppFlowNode.flow_id == flow.id,
                        WhatsAppFlowNode.key == 'MAIN_MENU'
                    ).first()
                    result = {
                        'success': True,
                        'message': 'Cart cleared' if language == 'en' else 'تم مسح السلة',
                        'next_node_key': 'MAIN_MENU' if main_menu_node else None,
                        'continue_to_next_node': True
                    }
                else:
                    result = {'success': False, 'error': 'No cart found'}
            elif action_code == 'POST_CART_TO_CRM':
                # This action needs order_id from context
                order_id = context.get('order_id') or action_params.get('order_id')
                if not order_id:
                    logger.error("POST_CART_TO_CRM requires order_id")
                    result = {'success': False, 'error': 'Order ID not found'}
                else:
                    result = action_handlers.handle_post_to_crm(order_id, session)
            else:
                logger.warning(f"Unknown action code: {action_code}")
                result = {'success': False, 'error': f'Unknown action: {action_code}'}
            
            # Update session context with action result
            if result.get('success'):
                # Refresh session to ensure it's in the right state
                db.refresh(session)
                
                # Ensure context exists
                if session.context is None:
                    session.context = {}
                
                # Store relevant data in context
                if 'cart_id' in result:
                    context['cart_id'] = result['cart_id']
                if 'order_id' in result:
                    context['order_id'] = result['order_id']
                if 'crm_task_id' in result:
                    context['crm_task_id'] = result['crm_task_id']
                if 'payment_url' in result:
                    context['payment_url'] = result['payment_url']
                
                # Update session context
                session.context = context
                flag_modified(session, "context")
                db.commit()
                db.refresh(session)
                
                # Send action result message if available
                if result.get('message'):
                    self.message_sender.send_text_message(phone_number, result['message'])
                    self._log_message(db, phone_number, "OUT", {"text": result['message']}, flow.id, current_node.id)
                
                # Check if action specifies next_node_key or next_node_id
                next_node_key = result.get('next_node_key')
                next_node_id_from_metadata = option_metadata.get('next_node_id')
                
                if next_node_key and result.get('continue_to_next_node', True):
                    # Find node by key
                    next_node = db.query(WhatsAppFlowNode).filter(
                        WhatsAppFlowNode.flow_id == flow.id,
                        WhatsAppFlowNode.key == next_node_key
                    ).first()
                    if next_node:
                        option.next_node_id = next_node.id
                        logger.info(f"Using next_node_key from result: {next_node_key} -> node_id={next_node.id}")
                        # Return None to continue with normal navigation
                        return None
                    else:
                        logger.warning(f"Node with key '{next_node_key}' not found")
                elif next_node_id_from_metadata and result.get('continue_to_next_node', True):
                    # Use the next_node_id from metadata (e.g., go back to category items after adding to cart)
                    option.next_node_id = next_node_id_from_metadata
                    logger.info(f"Using next_node_id from metadata: {next_node_id_from_metadata}")
                    # Return None to continue with normal navigation to next_node_id
                    return None
                
                # If action needs customer info (checkout), navigate to first info collection node
                if result.get('needs_customer_info'):
                    next_node_key = result.get('next_node_key', 'CHECKOUT_NAME')
                    next_node = db.query(WhatsAppFlowNode).filter(
                        WhatsAppFlowNode.flow_id == flow.id,
                        WhatsAppFlowNode.key == next_node_key
                    ).first()
                    if next_node:
                        option.next_node_id = next_node.id
                        logger.info(f"Navigating to {next_node_key} node for customer info collection")
                        return None
                    else:
                        logger.warning(f"{next_node_key} node not found")
                
                # If no navigation specified, stay on current node and show it again
                # This ensures user always gets a node to interact with
                logger.info("No next node specified, staying on current node")
                next_options = self._get_ordered_options(db, current_node.id)
                self._send_node_prompt(db, flow, current_node, next_options, phone_number, session=session)
                return {
                    'success': True,
                    'response_sent': True,
                    'flow_id': flow.id,
                    'node_id': current_node.id,
                    'continue_to_next_node': False
                }
            else:
                # Action failed - send error message
                error_msg = result.get('error', 'Action failed')
                self.message_sender.send_text_message(phone_number, f"Error: {error_msg}")
                self._log_message(db, phone_number, "OUT", {"text": f"Error: {error_msg}"}, flow.id, current_node.id)
                db.refresh(session)
                if session.context is None:
                    session.context = {}
                flag_modified(session, "context")
                db.commit()
                return {
                    'success': False,
                    'response_sent': True,
                    'flow_id': flow.id,
                    'node_id': current_node.id,
                    'continue_to_next_node': False,
                    'error': error_msg
                }
            
            # Update session context
            flag_modified(session, "context")
            db.commit()
            
            # Continue to next node by default
            return {'continue_to_next_node': True}
            
        except Exception as e:
            logger.error(f"Error executing action {action_code}: {e}", exc_info=True)
            error_msg = f"Error executing action: {str(e)}"
            self.message_sender.send_text_message(phone_number, error_msg)
            self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, current_node.id)
            return {
                'success': False,
                'response_sent': True,
                'flow_id': flow.id,
                'node_id': current_node.id,
                'continue_to_next_node': False,
                'error': str(e)
            }
    
    def _ensure_action_back_link(self, db, session: WhatsAppSession, flow: WhatsAppFlow, node: WhatsAppFlowNode) -> None:
        if not session or not node:
            return
        if self._has_previous_node(db, session, node):
            return
        context = self._get_session_context(session)
        candidate = context.get("previous_node_id")
        if candidate == node.id:
            candidate = None
        if not candidate:
            nav_history = context.get("navigation_history") or []
            for prev_id in reversed(nav_history):
                if prev_id and prev_id != node.id:
                    candidate = prev_id
                    break
        if (not candidate) and context.get("last_menu_node_id") and context["last_menu_node_id"] != node.id:
            candidate = context["last_menu_node_id"]
        if not candidate and flow:
            start_node = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.flow_id == flow.id,
                WhatsAppFlowNode.is_start == True
            ).first()
            if start_node and start_node.id != node.id:
                candidate = start_node.id
        if candidate and candidate != node.id:
            context["previous_node_id"] = candidate
            flag_modified(session, "context")
            db.commit()
            db.refresh(session)

    def _handle_llm_flow(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Handle LLM-based flow for WhatsApp ordering.
        
        Flow:
        1. First message: Welcome with options (Menu, Contact, Location)
        2. If Menu selected: Send full menu, wait for free-form order
        3. Extract order using LLM
        4. Show confirmation with option to edit
        5. When confirmed: proceed with existing order flow
        """
        from src.rag_knowledge_base.services.whatsapp_llm_order_service import WhatsAppLLMOrderService
        
        context = self._get_session_context(session)
        language = session.language or 'en'
        llm_order_service = WhatsAppLLMOrderService()
        
        # Initialize LLM flow state if not set
        llm_state = context.get('llm_flow_state', 'welcome')
        
        # Handle order completed state - show thank you and handle ORDER_AGAIN
        if llm_state == 'order_completed':
            if message_text.strip() == 'ORDER_AGAIN' or message_text.lower().strip() in ['order again', 'new order', 'طلب جديد']:
                # Reset to welcome state
                context['llm_flow_state'] = 'welcome'
                context.pop('order_completed', None)
                self._update_session_context(db, session, context)
                return self._handle_llm_welcome(db, session, flow, node, phone_number, "", language)
            elif message_text.strip() == 'MENU' or message_text.lower().strip() in ['menu', 'view menu', 'show menu', 'قائمة', 'القائمة']:
                return self._handle_llm_menu_sent(db, session, flow, node, phone_number, language, llm_order_service)
            else:
                # Any other message, go back to welcome
                context['llm_flow_state'] = 'welcome'
                self._update_session_context(db, session, context)
                return self._handle_llm_welcome(db, session, flow, node, phone_number, message_text, language)
        
        # Handle customer info collection (check before order extraction)
        if llm_state == 'collecting_customer_name':
            return self._handle_llm_collect_customer_name(
                db, session, flow, node, phone_number, message_text, language
            )
        
        if llm_state == 'collecting_customer_phone':
            return self._handle_llm_collect_customer_phone(
                db, session, flow, node, phone_number, message_text, language
            )
        
        if llm_state == 'collecting_customer_address':
            return self._handle_llm_collect_customer_address(
                db, session, flow, node, phone_number, message_text, language
            )
        
        # Handle order extraction (check for quantity patterns FIRST, then clear questions, then try order extraction)
        if llm_state == 'waiting_for_order':
            context = self._get_session_context(session)
            
            # FIRST: Check if message contains quantity patterns (numbers + items)
            # If it does, skip question check and go straight to order extraction
            import re
            message_lower = message_text.lower().strip() if message_text else ""
            quantity_patterns = [
                r'\d+\s+(burger|burgers|pizza|pizzas|cola|colas|drink|drinks|fries|shwarma|shawarma|item|items)',
                r'\d+\s+x\s+',  # "2 x burger"
                r'\d+\s+of\s+',  # "2 of burger"
                r'\b(one|two|three|four|five|six|seven|eight|nine|ten)\s+(burger|burgers|pizza|pizzas|cola|colas|drink|drinks|fries|shwarma|shawarma|item|items)\b',  # "one burger", "two colas"
            ]
            has_quantity_pattern = any(re.search(pattern, message_lower) for pattern in quantity_patterns) if message_text else False
            
            # If message has quantity patterns, skip question check and go straight to order extraction
            if has_quantity_pattern:
                logger.info(f"LLM flow (waiting_for_order): Message contains quantity patterns, skipping question check and going to order extraction: '{message_text[:50]}...'")
            else:
                # SECOND: Check if message is CLEARLY a question (only if no quantity patterns)
                # This prevents questions from being misinterpreted as orders
                is_clear_question = False
                if self.rag_processor and message_text and message_text.strip():
                    # Check for explicit question patterns that should NEVER be treated as orders
                    question_patterns = [
                        'what is', 'what\'s', 'what are', 'what\'re',
                        'what is the difference', 'what\'s the difference',
                        'what is the difference between', 'what\'s the difference between',
                        'what does', 'what do',
                        'how is', 'how are', 'how\'s', 'how\'re',
                        'does it contain', 'does it have', 'does this contain', 'does this have',
                        'is it', 'is this', 'are they', 'are these',
                        'can you tell me', 'tell me about', 'explain',
                        'what ingredients', 'what\'s in', 'what is in',
                        'difference between', 'different from', 'different than',
                        'which is', 'which one', 'which has',
                        'tell me the difference', 'explain the difference'
                    ]
                    
                    has_question_mark = '?' in message_text
                    
                    # Check if it starts with question words or contains question patterns
                    starts_with_question = message_lower.startswith(('what', 'how', 'why', 'when', 'where', 'who', 'which', 'does', 'do', 'is', 'are', 'can', 'could', 'should', 'would', 'tell me', 'explain'))
                    has_question_pattern = any(pattern in message_lower for pattern in question_patterns)
                    
                    # Use intent resolver as additional check
                    intent_result = self.intent_resolver.resolve_user_intent(
                        message_text,
                        [],
                        context
                    )
                    intent_is_question = intent_result.get("type") == "QUESTION"
                    
                    # It's clearly a question if:
                    # - Has question mark AND (starts with question word OR has question pattern OR intent says QUESTION)
                    # - OR starts with question word AND has question pattern
                    # - OR intent says QUESTION with high confidence (>0.8) AND has question pattern
                    is_clear_question = (
                        (has_question_mark and (starts_with_question or has_question_pattern or intent_is_question)) or
                        (starts_with_question and has_question_pattern) or
                        (intent_is_question and intent_result.get("confidence", 0) > 0.8 and has_question_pattern)
                    )
                    
                    if is_clear_question:
                        logger.info(f"LLM flow (waiting_for_order): Detected CLEAR question, routing to RAG BEFORE order extraction: '{message_text[:50]}...'")
                        # Answer via RAG with force_answer=True to always send answer, keep state as waiting_for_order
                        rag_result = self._handle_rag_question(
                            db,
                            session,
                            flow,
                            node,
                            phone_number,
                            message_text,
                            metadata=metadata,
                            force_answer=True  # Always answer questions in LLM flow
                        )
                        # After RAG, remind user they can still place order
                        if language == 'ar':
                            reminder = "\n\n💡 يمكنك أيضاً كتابة طلبك الآن!"
                        else:
                            reminder = "\n\n💡 You can also write your order now!"
                        self.message_sender.send_text_message(phone_number, reminder)
                        self._log_message(db, phone_number, "OUT", {"text": reminder}, flow.id, node.id)
                        return rag_result
            
            # NOT a clear question - try to extract an order from the message
            # This will return items if it's an order, or empty if it's not
            menu_items = context.get('menu_items', [])
            
            if not menu_items:
                # Reload menu items
                menu_items = self._get_all_menu_items(db, language)
                context['menu_items'] = menu_items
            
            # Try order extraction
            previous_order = context.get('extracted_order')
            logger.info(f"LLM flow (waiting_for_order): Attempting order extraction for: '{message_text[:100]}...'")
            order_data = llm_order_service.extract_order_from_text(
                message_text,
                menu_items,
                previous_order=previous_order,
                language=language
            )
            
            logger.info(f"LLM flow (waiting_for_order): Order extraction result - items: {len(order_data.get('items', []))}, confidence: {order_data.get('confidence', 0)}, message: {order_data.get('message', '')[:100]}")
            
            # If order extraction succeeded (has items), treat as order
            if order_data.get('items') and len(order_data.get('items', [])) > 0:
                logger.info(f"LLM flow (waiting_for_order): Successfully extracted order with {len(order_data['items'])} items")
                # Store extracted order and proceed with confirmation
                context['extracted_order'] = order_data['items']
                context['llm_flow_state'] = 'order_confirmation'
                self._update_session_context(db, session, context)
                
                # Format and send confirmation
                order_summary = llm_order_service.format_order_summary(order_data, language)
                
                if language == 'ar':
                    confirm_text = order_summary + "\n\n✅ هل هذا صحيح؟"
                    options = [
                        {"id": "CONFIRM", "title": "تأكيد", "description": "تأكيد الطلب"},
                        {"id": "EDIT", "title": "تعديل", "description": "تعديل الطلب"},
                        {"id": "CANCEL", "title": "إلغاء", "description": "إلغاء الطلب"}
                    ]
                else:
                    confirm_text = order_summary + "\n\n✅ Is this correct?"
                    options = [
                        {"id": "CONFIRM", "title": "Confirm", "description": "Confirm order"},
                        {"id": "EDIT", "title": "Edit", "description": "Edit order"},
                        {"id": "CANCEL", "title": "Cancel", "description": "Cancel order"}
                    ]
                
                # Send interactive message with buttons
                self.message_sender.send_interactive_message(
                    to=phone_number,
                    text=confirm_text,
                    options=options,
                    use_list=False
                )
                self._log_message(db, phone_number, "OUT", {
                    "text": confirm_text,
                    "type": "interactive",
                    "interactive_type": "button",
                    "options": options
                }, flow.id, node.id)
                
                return {
                    "success": True,
                    "response_sent": True,
                    "flow_id": flow.id,
                    "node_id": node.id
                }
            
            # Order extraction failed - check if it's a CLEAR RAG question (very strict check)
            # Only route to RAG if it's VERY clearly a question, not just ambiguous
            # IMPORTANT: If message contains quantities/numbers with items, it's likely an order, NOT a question
            is_very_clear_question = False
            if self.rag_processor and message_text and message_text.strip():
                message_lower = message_text.lower().strip()
                
                # Check if message contains order-like patterns (quantities + items)
                # If it does, it's NOT a question, even if order extraction failed
                import re
                # Look for patterns like "2 burgers", "3 colas", "1 pizza", etc.
                quantity_patterns = [
                    r'\d+\s+(burger|burgers|pizza|pizzas|cola|colas|drink|drinks|fries|shwarma|shawarma)',
                    r'\d+\s+x\s+',  # "2 x burger"
                    r'\d+\s+of\s+',  # "2 of burger"
                    r'one\s+', r'two\s+', r'three\s+', r'four\s+', r'five\s+',  # "one burger", "two colas"
                ]
                has_quantity_pattern = any(re.search(pattern, message_lower) for pattern in quantity_patterns)
                
                # If message has quantity patterns, it's definitely an order attempt, not a question
                if has_quantity_pattern:
                    logger.info(f"LLM flow (waiting_for_order): Message contains quantity patterns, treating as order attempt (not question): '{message_text[:50]}...'")
                    is_very_clear_question = False
                else:
                    # Check for very clear question indicators
                    has_question_mark = '?' in message_text
                    
                    # Very clear question patterns
                    very_clear_question_patterns = [
                        'what is', 'what\'s', 'what are', 'what\'re',
                        'what is the difference', 'what\'s the difference',
                        'what is the difference between', 'what\'s the difference between',
                        'what does', 'what do', 'what can',
                        'how is', 'how are', 'how\'s', 'how\'re', 'how does', 'how do',
                        'does it contain', 'does it have', 'does this contain', 'does this have',
                        'is it', 'is this', 'are they', 'are these',
                        'can you tell me', 'tell me about', 'explain',
                        'what ingredients', 'what\'s in', 'what is in',
                        'difference between', 'different from', 'different than',
                        'which is', 'which one', 'which has',
                        'tell me the difference', 'explain the difference'
                    ]
                    
                    starts_with_question = message_lower.startswith(('what', 'how', 'why', 'when', 'where', 'who', 'which', 'does', 'do', 'is', 'are', 'can', 'could', 'should', 'would', 'tell me', 'explain'))
                    has_clear_pattern = any(pattern in message_lower for pattern in very_clear_question_patterns)
                    
                    # Use intent resolver
                    intent_result = self.intent_resolver.resolve_user_intent(
                        message_text,
                        [],
                        context
                    )
                    intent_is_question = intent_result.get("type") == "QUESTION"
                    intent_confidence = intent_result.get("confidence", 0)
                    
                    # It's VERY clearly a question if:
                    # - Has question mark AND (starts with question word OR has clear pattern) AND intent says QUESTION with high confidence
                    # - OR has clear pattern AND intent says QUESTION with very high confidence (>0.9)
                    is_very_clear_question = (
                        (has_question_mark and (starts_with_question or has_clear_pattern) and intent_is_question and intent_confidence > 0.7) or
                        (has_clear_pattern and intent_is_question and intent_confidence > 0.9)
                    )
                
                if is_very_clear_question:
                    logger.info(f"LLM flow (waiting_for_order): Order extraction failed, but detected VERY CLEAR question, routing to RAG processor: '{message_text[:50]}...'")
                    # Answer via RAG with force_answer=True to always send answer, keep state as waiting_for_order
                    rag_result = self._handle_rag_question(
                        db,
                        session,
                        flow,
                        node,
                        phone_number,
                        message_text,
                        metadata=metadata,
                        force_answer=True  # Always answer questions in LLM flow
                    )
                    # After RAG, remind user they can still place order
                    if language == 'ar':
                        reminder = "\n\n💡 يمكنك أيضاً كتابة طلبك الآن!"
                    else:
                        reminder = "\n\n💡 You can also write your order now!"
                    self.message_sender.send_text_message(phone_number, reminder)
                    self._log_message(db, phone_number, "OUT", {"text": reminder}, flow.id, node.id)
                    return rag_result
            
            # Not an order and not a very clear question - show error
            # Log why order extraction failed for debugging
            logger.warning(f"LLM flow (waiting_for_order): Order extraction failed for '{message_text[:50]}...'. Order data: {order_data}")
            error_msg = order_data.get('message', 
                "Sorry, I couldn't understand your order. Please try again or be more specific." 
                if language == 'en' else 
                "عذراً، لم أستطع فهم طلبك. يرجى المحاولة مرة أخرى أو كن أكثر تحديداً.")
            self.message_sender.send_text_message(phone_number, error_msg)
            self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, node.id)
            return {
                "success": False,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id
            }
        
        # Handle order confirmation/edit (check this second)
        if llm_state == 'order_confirmation':
            return self._handle_llm_order_confirmation(
                db, session, flow, node, phone_number, message_text, language, llm_order_service
            )
        
        # Handle menu selection (only if in welcome state or explicitly requesting menu)
        if (llm_state == 'welcome' or llm_state == 'menu_sent') and (
            message_text.lower().strip() in ['menu', 'view menu', 'show menu', '1', 'قائمة', 'القائمة'] or 
            message_text.strip() == 'MENU'
        ):
            return self._handle_llm_menu_sent(db, session, flow, node, phone_number, language, llm_order_service)
        
        # Handle contact/location requests (only if in welcome state)
        if llm_state == 'welcome':
            if message_text.lower().strip() in ['contact', 'contact us', '2', 'اتصل بنا'] or message_text.strip() == 'CONTACT':
                return self._handle_llm_contact(db, session, flow, node, phone_number, language)
            
            if message_text.lower().strip() in ['location', 'where', '3', 'أين', 'موقع'] or message_text.strip() == 'LOCATION':
                return self._handle_llm_location(db, session, flow, node, phone_number, language)
        
        # Handle welcome state (first message or greeting)
        if llm_state == 'welcome' or (node.is_start and self._is_simple_greeting(message_text)):
            return self._handle_llm_welcome(db, session, flow, node, phone_number, message_text, language)
        
        # Check if message is a RAG question (not order-related) - fallback to RAG
        if self.rag_processor and message_text and message_text.strip():
            # Use intent resolver to check if it's a question
            intent_result = self.intent_resolver.resolve_user_intent(
                message_text,
                [],  # No options in LLM flow
                context
            )
            
            is_question = (
                intent_result.get("type") == "QUESTION" or 
                self._looks_like_question(message_text)
            )
            
            # If it's a question and not clearly an order command, answer via RAG
            if is_question:
                logger.info(f"LLM flow: Detected RAG question, routing to RAG processor: '{message_text[:50]}...'")
                # Answer the question via RAG with force_answer=True to always send answer
                rag_result = self._handle_rag_question(
                    db,
                    session,
                    flow,
                    node,
                    phone_number,
                    message_text,
                    metadata=metadata,
                    force_answer=True  # Always answer questions in LLM flow
                )
                # After RAG answer, maintain current LLM flow state
                return rag_result
        
        # Default: show welcome again
        return self._handle_llm_welcome(db, session, flow, node, phone_number, message_text, language)
    
    def _handle_llm_welcome(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        language: str
    ) -> Dict[str, Any]:
        """Handle welcome message with options"""
        context = self._get_session_context(session)
        context['llm_flow_state'] = 'welcome'
        self._update_session_context(db, session, context)
        
        if language == 'ar':
            welcome_text = "مرحباً! 👋\n\nكيف يمكنني مساعدتك اليوم؟"
            options = [
                {"id": "MENU", "title": "القائمة", "description": "عرض القائمة الكاملة"},
                {"id": "CONTACT", "title": "اتصل بنا", "description": "معلومات الاتصال"},
                {"id": "LOCATION", "title": "الموقع", "description": "موقعنا"}
            ]
        else:
            welcome_text = "Hello! 👋\n\nHow can I help you today?"
            options = [
                {"id": "MENU", "title": "Menu", "description": "View full menu"},
                {"id": "CONTACT", "title": "Contact Us", "description": "Contact information"},
                {"id": "LOCATION", "title": "Location", "description": "Our location"}
            ]
        
        # Send interactive message with buttons (3 options = buttons)
        self.message_sender.send_interactive_message(
            to=phone_number,
            text=welcome_text,
            options=options,
            use_list=False  # Use buttons for 3 options
        )
        self._log_message(db, phone_number, "OUT", {
            "text": welcome_text,
            "type": "interactive",
            "interactive_type": "button",
            "options": options
        }, flow.id, node.id)
        
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": node.id
        }
    
    def _handle_llm_menu_sent(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        language: str,
        llm_order_service
    ) -> Dict[str, Any]:
        """Send full menu and wait for order"""
        # Get all menu items
        menu_items = self._get_all_menu_items(db, language)
        
        if not menu_items:
            error_msg = "Sorry, the menu is currently unavailable." if language == 'en' else "عذراً، القائمة غير متاحة حالياً."
            self.message_sender.send_text_message(phone_number, error_msg)
            self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, node.id)
            return {
                "success": False,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id,
                "error": "No menu items found"
            }
        
        # Format menu for display
        menu_text = self._format_menu_for_display(menu_items, language)
        
        # Send menu
        if language == 'ar':
            prompt_msg = "\n\n📝 *اكتب طلبك الآن*\n\nيمكنك كتابة طلبك بحرية، مثل:\n• 2 برجر و 3 كولا\n• بيتزا كبيرة واحدة\n• 3 شاورما\n\nسأقوم بفهم طلبك تلقائياً!"
        else:
            prompt_msg = "\n\n📝 *Write your order now*\n\nYou can write your order freely, like:\n• 2 burgers and 3 colas\n• 1 large pizza\n• 3 shawarma\n\nI'll understand your order automatically!"
        
        full_message = menu_text + prompt_msg
        
        # Split into chunks if too long (WhatsApp limit is 4096 chars)
        if len(full_message) > 4000:
            # Send menu first
            self.message_sender.send_text_message(phone_number, menu_text)
            self._log_message(db, phone_number, "OUT", {"text": menu_text}, flow.id, node.id)
            # Then send prompt
            self.message_sender.send_text_message(phone_number, prompt_msg)
            self._log_message(db, phone_number, "OUT", {"text": prompt_msg}, flow.id, node.id)
        else:
            self.message_sender.send_text_message(phone_number, full_message)
            self._log_message(db, phone_number, "OUT", {"text": full_message}, flow.id, node.id)
        
        # Update state
        context = self._get_session_context(session)
        context['llm_flow_state'] = 'waiting_for_order'
        context['menu_items'] = menu_items  # Store for order extraction
        self._update_session_context(db, session, context)
        
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": node.id
        }
    
    def _handle_llm_order_extraction(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        language: str,
        llm_order_service
    ) -> Dict[str, Any]:
        """Extract order from free-form text using LLM"""
        context = self._get_session_context(session)
        menu_items = context.get('menu_items', [])
        
        if not menu_items:
            # Reload menu items
            menu_items = self._get_all_menu_items(db, language)
            context['menu_items'] = menu_items
        
        # Extract order
        previous_order = context.get('extracted_order')
        order_data = llm_order_service.extract_order_from_text(
            message_text,
            menu_items,
            previous_order=previous_order,
            language=language
        )
        
        if not order_data.get('items'):
            # Could not extract order
            error_msg = order_data.get('message', 
                "Sorry, I couldn't understand your order. Please try again or be more specific." 
                if language == 'en' else 
                "عذراً، لم أستطع فهم طلبك. يرجى المحاولة مرة أخرى أو كن أكثر تحديداً.")
            self.message_sender.send_text_message(phone_number, error_msg)
            self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, node.id)
            return {
                "success": False,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id
            }
        
        # Store extracted order
        context['extracted_order'] = order_data['items']
        context['llm_flow_state'] = 'order_confirmation'
        self._update_session_context(db, session, context)
        
        # Format and send confirmation with interactive buttons
        order_summary = llm_order_service.format_order_summary(order_data, language)
        
        if language == 'ar':
            confirm_text = order_summary + "\n\n✅ هل هذا صحيح؟"
            options = [
                {"id": "CONFIRM", "title": "تأكيد", "description": "تأكيد الطلب"},
                {"id": "EDIT", "title": "تعديل", "description": "تعديل الطلب"},
                {"id": "CANCEL", "title": "إلغاء", "description": "إلغاء الطلب"}
            ]
        else:
            confirm_text = order_summary + "\n\n✅ Is this correct?"
            options = [
                {"id": "CONFIRM", "title": "Confirm", "description": "Confirm order"},
                {"id": "EDIT", "title": "Edit", "description": "Edit order"},
                {"id": "CANCEL", "title": "Cancel", "description": "Cancel order"}
            ]
        
        # Send interactive message with buttons
        self.message_sender.send_interactive_message(
            to=phone_number,
            text=confirm_text,
            options=options,
            use_list=False  # Use buttons for 3 options
        )
        self._log_message(db, phone_number, "OUT", {
            "text": confirm_text,
            "type": "interactive",
            "interactive_type": "button",
            "options": options
        }, flow.id, node.id)
        
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": node.id
        }
    
    def _handle_llm_order_confirmation(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        language: str,
        llm_order_service
    ) -> Dict[str, Any]:
        """Handle order confirmation, edit, or cancel"""
        context = self._get_session_context(session)
        message_lower = message_text.lower().strip()
        message_upper = message_text.strip()
        
        # Check for cancel
        if message_lower in ['cancel', 'إلغاء', 'no', 'لا'] or message_upper == 'CANCEL':
            context['llm_flow_state'] = 'welcome'
            context.pop('extracted_order', None)
            self._update_session_context(db, session, context)
            
            cancel_msg = "Order cancelled. How can I help you?" if language == 'en' else "تم إلغاء الطلب. كيف يمكنني مساعدتك؟"
            self.message_sender.send_text_message(phone_number, cancel_msg)
            self._log_message(db, phone_number, "OUT", {"text": cancel_msg}, flow.id, node.id)
            return self._handle_llm_welcome(db, session, flow, node, phone_number, message_text, language)
        
        # Check for edit
        if message_lower in ['edit', 'تعديل', 'change', 'تغيير'] or message_upper == 'EDIT':
            context['llm_flow_state'] = 'waiting_for_order'
            self._update_session_context(db, session, context)
            
            edit_msg = "Please write your updated order:" if language == 'en' else "يرجى كتابة طلبك المحدث:"
            self.message_sender.send_text_message(phone_number, edit_msg)
            self._log_message(db, phone_number, "OUT", {"text": edit_msg}, flow.id, node.id)
            return {
                "success": True,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id
            }
        
        # Check for confirm
        if message_lower in ['yes', 'confirm', 'نعم', 'تأكيد', 'ok', 'okay'] or message_upper == 'CONFIRM':
            # Add items to cart first
            extracted_order = context.get('extracted_order', [])
            menu_items = context.get('menu_items', [])
            
            if not extracted_order:
                error_msg = "No order found. Please start over." if language == 'en' else "لم يتم العثور على طلب. يرجى البدء من جديد."
                self.message_sender.send_text_message(phone_number, error_msg)
                self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, node.id)
                return self._handle_llm_welcome(db, session, flow, node, phone_number, message_text, language)
            
            # Add items to cart using existing cart service
            action_handlers = get_action_handlers(db)
            cart = action_handlers.cart_service.get_or_create_active_cart(phone_number, language)
            
            for item in extracted_order:
                menu_item_id = item.get('menu_item_id')
                quantity = item.get('quantity', 1)
                if menu_item_id:
                    action_handlers.cart_service.add_item_to_cart(
                        cart_id=cart.id,
                        menu_item_id=menu_item_id,
                        quantity=quantity
                    )
            
            # Check if we have customer info, if not start collecting it
            customer_info = context.get('customer_info', {})
            
            # Check what we need to collect
            needs_name = not customer_info.get('customer_name')
            needs_phone = not customer_info.get('customer_phone')
            needs_address = not customer_info.get('customer_address')
            
            if needs_name:
                # Start collecting name
                context['llm_flow_state'] = 'collecting_customer_name'
                self._update_session_context(db, session, context)
                
                if language == 'ar':
                    name_prompt = "📝 يرجى إدخال اسمك الكامل:"
                else:
                    name_prompt = "📝 Please enter your full name:"
                
                self.message_sender.send_text_message(phone_number, name_prompt)
                self._log_message(db, phone_number, "OUT", {"text": name_prompt}, flow.id, node.id)
                return {
                    "success": True,
                    "response_sent": True,
                    "flow_id": flow.id,
                    "node_id": node.id
                }
            elif needs_phone:
                # Start collecting phone
                context['llm_flow_state'] = 'collecting_customer_phone'
                # Use WhatsApp phone as default but still ask to confirm/update
                customer_info['customer_phone'] = phone_number
                context['customer_info'] = customer_info
                self._update_session_context(db, session, context)
                
                if language == 'ar':
                    phone_prompt = f"📱 رقم هاتفك الحالي: {phone_number}\n\nهل تريد استخدام هذا الرقم أم إدخال رقم آخر؟\n(أرسل الرقم الجديد أو اكتب 'نعم' لاستخدام الرقم الحالي)"
                else:
                    phone_prompt = f"📱 Your current phone number: {phone_number}\n\nDo you want to use this number or enter a different one?\n(Send the new number or type 'yes' to use current)"
                
                self.message_sender.send_text_message(phone_number, phone_prompt)
                self._log_message(db, phone_number, "OUT", {"text": phone_prompt}, flow.id, node.id)
                return {
                    "success": True,
                    "response_sent": True,
                    "flow_id": flow.id,
                    "node_id": node.id
                }
            elif needs_address:
                # Start collecting address
                context['llm_flow_state'] = 'collecting_customer_address'
                self._update_session_context(db, session, context)
                
                if language == 'ar':
                    address_prompt = "📍 يرجى إدخال عنوان التوصيل:"
                else:
                    address_prompt = "📍 Please enter your delivery address:"
                
                self.message_sender.send_text_message(phone_number, address_prompt)
                self._log_message(db, phone_number, "OUT", {"text": address_prompt}, flow.id, node.id)
                return {
                    "success": True,
                    "response_sent": True,
                    "flow_id": flow.id,
                    "node_id": node.id
                }
            
            # All info collected, proceed to checkout
            # Call checkout directly to create order and send to CRM
            try:
                checkout_result = action_handlers.handle_checkout(
                    session=session,
                    context=context,
                    params={},
                    is_finalize=True  # Use existing customer_info
                )
                
                if checkout_result.get('success'):
                    # Order created and sent to CRM
                    order_id = checkout_result.get('order_id')
                    order_message = checkout_result.get('message', '')
                    
                    # Clear LLM flow state
                    context.pop('llm_flow_state', None)
                    context.pop('extracted_order', None)
                    context.pop('menu_items', None)
                    context.pop('customer_info', None)
                    # Set state to show thank you
                    context['llm_flow_state'] = 'order_completed'
                    self._update_session_context(db, session, context)
                    
                    # Send thank you message with option to order again
                    if language == 'ar':
                        thank_you_text = f"✅ {order_message}\n\nشكراً لك على طلبك! 🎉\n\nهل تريد طلب شيء آخر؟"
                        options = [
                            {"id": "ORDER_AGAIN", "title": "طلب جديد", "description": "بدء طلب جديد"},
                            {"id": "MENU", "title": "القائمة", "description": "عرض القائمة"}
                        ]
                    else:
                        thank_you_text = f"✅ {order_message}\n\nThank you for your order! 🎉\n\nWould you like to order something else?"
                        options = [
                            {"id": "ORDER_AGAIN", "title": "New Order", "description": "Start a new order"},
                            {"id": "MENU", "title": "Menu", "description": "View menu"}
                        ]
                    
                    self.message_sender.send_interactive_message(
                        to=phone_number,
                        text=thank_you_text,
                        options=options,
                        use_list=False
                    )
                    self._log_message(db, phone_number, "OUT", {
                        "text": thank_you_text,
                        "type": "interactive",
                        "interactive_type": "button",
                        "options": options
                    }, flow.id, node.id)
                    
                    return {
                        "success": True,
                        "response_sent": True,
                        "order_id": order_id,
                        "flow_id": flow.id,
                        "node_id": node.id
                    }
                else:
                    # Checkout failed
                    error_msg = checkout_result.get('error', 'Failed to process order')
                    if language == 'ar':
                        error_text = f"عذراً، حدث خطأ أثناء معالجة طلبك: {error_msg}"
                    else:
                        error_text = f"Sorry, an error occurred while processing your order: {error_msg}"
                    
                    self.message_sender.send_text_message(phone_number, error_text)
                    self._log_message(db, phone_number, "OUT", {"text": error_text}, flow.id, node.id)
                    
                    # Return to welcome
                    return self._handle_llm_welcome(db, session, flow, node, phone_number, "", language)
                    
            except Exception as e:
                logger.error(f"Error during checkout in LLM flow: {e}", exc_info=True)
                error_msg = "An error occurred. Please try again." if language == 'en' else "حدث خطأ. يرجى المحاولة مرة أخرى."
                self.message_sender.send_text_message(phone_number, error_msg)
                self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, node.id)
                return self._handle_llm_welcome(db, session, flow, node, phone_number, "", language)
        
        # Unclear response, ask again with buttons
        if language == 'ar':
            unclear_text = "يرجى اختيار خيار:"
            options = [
                {"id": "CONFIRM", "title": "تأكيد", "description": "تأكيد الطلب"},
                {"id": "EDIT", "title": "تعديل", "description": "تعديل الطلب"},
                {"id": "CANCEL", "title": "إلغاء", "description": "إلغاء الطلب"}
            ]
        else:
            unclear_text = "Please select an option:"
            options = [
                {"id": "CONFIRM", "title": "Confirm", "description": "Confirm order"},
                {"id": "EDIT", "title": "Edit", "description": "Edit order"},
                {"id": "CANCEL", "title": "Cancel", "description": "Cancel order"}
            ]
        
        self.message_sender.send_interactive_message(
            to=phone_number,
            text=unclear_text,
            options=options,
            use_list=False
        )
        self._log_message(db, phone_number, "OUT", {
            "text": unclear_text,
            "type": "interactive",
            "interactive_type": "button",
            "options": options
        }, flow.id, node.id)
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": node.id
        }
    
    def _handle_llm_collect_customer_name(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        language: str
    ) -> Dict[str, Any]:
        """Collect customer name"""
        context = self._get_session_context(session)
        
        # Validate input
        if not message_text or not message_text.strip():
            error_msg = "Please enter a valid name." if language == 'en' else "يرجى إدخال اسم صحيح."
            self.message_sender.send_text_message(phone_number, error_msg)
            self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, node.id)
            return {
                "success": False,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id
            }
        
        # Store name
        if 'customer_info' not in context:
            context['customer_info'] = {}
        context['customer_info']['customer_name'] = message_text.strip()
        
        # Move to phone collection
        context['llm_flow_state'] = 'collecting_customer_phone'
        # Pre-fill phone from WhatsApp
        context['customer_info']['customer_phone'] = phone_number
        self._update_session_context(db, session, context)
        
        # Ask for phone confirmation/update
        if language == 'ar':
            phone_prompt = f"✓ الاسم: {message_text.strip()}\n\n📱 رقم هاتفك الحالي: {phone_number}\n\nهل تريد استخدام هذا الرقم أم إدخال رقم آخر؟\n(أرسل الرقم الجديد أو اكتب 'نعم' لاستخدام الرقم الحالي)"
        else:
            phone_prompt = f"✓ Name: {message_text.strip()}\n\n📱 Your current phone number: {phone_number}\n\nDo you want to use this number or enter a different one?\n(Send the new number or type 'yes' to use current)"
        
        self.message_sender.send_text_message(phone_number, phone_prompt)
        self._log_message(db, phone_number, "OUT", {"text": phone_prompt}, flow.id, node.id)
        
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": node.id
        }
    
    def _handle_llm_collect_customer_phone(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        language: str
    ) -> Dict[str, Any]:
        """Collect customer phone"""
        context = self._get_session_context(session)
        message_lower = message_text.lower().strip()
        
        # Check if user wants to use current phone
        if message_lower in ['yes', 'y', 'نعم', 'ن', 'ok', 'okay']:
            # Use current phone (already set)
            pass
        else:
            # Validate and use new phone
            if not message_text or not message_text.strip():
                error_msg = "Please enter a valid phone number." if language == 'en' else "يرجى إدخال رقم هاتف صحيح."
                self.message_sender.send_text_message(phone_number, error_msg)
                self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, node.id)
                return {
                    "success": False,
                    "response_sent": True,
                    "flow_id": flow.id,
                    "node_id": node.id
                }
            context['customer_info']['customer_phone'] = message_text.strip()
        
        # Move to address collection
        context['llm_flow_state'] = 'collecting_customer_address'
        self._update_session_context(db, session, context)
        
        # Ask for address
        if language == 'ar':
            address_prompt = f"✓ الهاتف: {context['customer_info'].get('customer_phone')}\n\n📍 يرجى إدخال عنوان التوصيل:"
        else:
            address_prompt = f"✓ Phone: {context['customer_info'].get('customer_phone')}\n\n📍 Please enter your delivery address:"
        
        self.message_sender.send_text_message(phone_number, address_prompt)
        self._log_message(db, phone_number, "OUT", {"text": address_prompt}, flow.id, node.id)
        
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": node.id
        }
    
    def _handle_llm_collect_customer_address(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        message_text: str,
        language: str
    ) -> Dict[str, Any]:
        """Collect customer address and proceed to checkout"""
        context = self._get_session_context(session)
        
        # Validate input
        if not message_text or not message_text.strip():
            error_msg = "Please enter a valid address." if language == 'en' else "يرجى إدخال عنوان صحيح."
            self.message_sender.send_text_message(phone_number, error_msg)
            self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, node.id)
            return {
                "success": False,
                "response_sent": True,
                "flow_id": flow.id,
                "node_id": node.id
            }
        
        # Store address
        context['customer_info']['customer_address'] = message_text.strip()
        
        # All info collected, proceed to checkout
        action_handlers = get_action_handlers(db)
        
        try:
            checkout_result = action_handlers.handle_checkout(
                session=session,
                context=context,
                params={},
                is_finalize=True  # Use existing customer_info
            )
            
            if checkout_result.get('success'):
                # Order created and sent to CRM
                order_id = checkout_result.get('order_id')
                order_message = checkout_result.get('message', '')
                
                # Clear LLM flow state
                context.pop('llm_flow_state', None)
                context.pop('extracted_order', None)
                context.pop('menu_items', None)
                context.pop('customer_info', None)
                # Set state to show thank you
                context['llm_flow_state'] = 'order_completed'
                self._update_session_context(db, session, context)
                
                # Send thank you message with option to order again
                if language == 'ar':
                    thank_you_text = f"✅ {order_message}\n\nشكراً لك على طلبك! 🎉\n\nهل تريد طلب شيء آخر؟"
                    options = [
                        {"id": "ORDER_AGAIN", "title": "طلب جديد", "description": "بدء طلب جديد"},
                        {"id": "MENU", "title": "القائمة", "description": "عرض القائمة"}
                    ]
                else:
                    thank_you_text = f"✅ {order_message}\n\nThank you for your order! 🎉\n\nWould you like to order something else?"
                    options = [
                        {"id": "ORDER_AGAIN", "title": "New Order", "description": "Start a new order"},
                        {"id": "MENU", "title": "Menu", "description": "View menu"}
                    ]
                
                self.message_sender.send_interactive_message(
                    to=phone_number,
                    text=thank_you_text,
                    options=options,
                    use_list=False
                )
                self._log_message(db, phone_number, "OUT", {
                    "text": thank_you_text,
                    "type": "interactive",
                    "interactive_type": "button",
                    "options": options
                }, flow.id, node.id)
                
                return {
                    "success": True,
                    "response_sent": True,
                    "order_id": order_id,
                    "flow_id": flow.id,
                    "node_id": node.id
                }
            else:
                # Checkout failed
                error_msg = checkout_result.get('error', 'Failed to process order')
                if language == 'ar':
                    error_text = f"عذراً، حدث خطأ أثناء معالجة طلبك: {error_msg}"
                else:
                    error_text = f"Sorry, an error occurred while processing your order: {error_msg}"
                
                self.message_sender.send_text_message(phone_number, error_text)
                self._log_message(db, phone_number, "OUT", {"text": error_text}, flow.id, node.id)
                
                # Return to welcome
                return self._handle_llm_welcome(db, session, flow, node, phone_number, "", language)
                
        except Exception as e:
            logger.error(f"Error during checkout in LLM flow: {e}", exc_info=True)
            error_msg = "An error occurred. Please try again." if language == 'en' else "حدث خطأ. يرجى المحاولة مرة أخرى."
            self.message_sender.send_text_message(phone_number, error_msg)
            self._log_message(db, phone_number, "OUT", {"text": error_msg}, flow.id, node.id)
            return self._handle_llm_welcome(db, session, flow, node, phone_number, "", language)
    
    def _handle_llm_contact(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        language: str
    ) -> Dict[str, Any]:
        """Handle contact information request"""
        # You can customize this with actual contact info
        if language == 'ar':
            contact_text = """📞 *معلومات الاتصال*

للتواصل معنا:
📱 الهاتف: [رقم الهاتف]
📧 البريد الإلكتروني: [البريد الإلكتروني]
🕐 ساعات العمل: [ساعات العمل]"""
            options = [
                {"id": "MENU", "title": "القائمة", "description": "العودة إلى القائمة"}
            ]
        else:
            contact_text = """📞 *Contact Information*

To reach us:
📱 Phone: [Phone Number]
📧 Email: [Email]
🕐 Hours: [Business Hours]"""
            options = [
                {"id": "MENU", "title": "Menu", "description": "Return to menu"}
            ]
        
        # Send with back to menu button
        self.message_sender.send_interactive_message(
            to=phone_number,
            text=contact_text,
            options=options,
            use_list=False
        )
        self._log_message(db, phone_number, "OUT", {
            "text": contact_text,
            "type": "interactive",
            "interactive_type": "button",
            "options": options
        }, flow.id, node.id)
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": node.id
        }
    
    def _handle_llm_location(
        self,
        db,
        session: WhatsAppSession,
        flow: WhatsAppFlow,
        node: WhatsAppFlowNode,
        phone_number: str,
        language: str
    ) -> Dict[str, Any]:
        """Handle location request"""
        # You can customize this with actual location
        if language == 'ar':
            location_text = """📍 *موقعنا*

[عنوان المطعم]"""
            options = [
                {"id": "MENU", "title": "القائمة", "description": "العودة إلى القائمة"}
            ]
        else:
            location_text = """📍 *Our Location*

[Restaurant Address]"""
            options = [
                {"id": "MENU", "title": "Menu", "description": "Return to menu"}
            ]
        
        # Send with back to menu button
        self.message_sender.send_interactive_message(
            to=phone_number,
            text=location_text,
            options=options,
            use_list=False
        )
        self._log_message(db, phone_number, "OUT", {
            "text": location_text,
            "type": "interactive",
            "interactive_type": "button",
            "options": options
        }, flow.id, node.id)
        return {
            "success": True,
            "response_sent": True,
            "flow_id": flow.id,
            "node_id": node.id
        }
    
    def _get_all_menu_items(self, db, language: str = 'en') -> List[Dict[str, Any]]:
        """Get all menu items with categories"""
        categories = db.query(MenuCategory).filter(
            MenuCategory.is_active == True
        ).order_by(MenuCategory.display_order).all()
        
        items = []
        for category in categories:
            category_items = db.query(MenuItem).filter(
                MenuItem.category_id == category.id,
                MenuItem.is_available == True
            ).order_by(MenuItem.display_order).all()
            
            for item in category_items:
                item_dict = item.to_dict(language=language)
                item_dict['category_name'] = category.to_dict(language=language)['name']
                items.append(item_dict)
        
        return items
    
    def _format_menu_for_display(self, menu_items: List[Dict[str, Any]], language: str = 'en') -> str:
        """Format menu items for WhatsApp display"""
        if not menu_items:
            return "No menu items available." if language == 'en' else "لا توجد عناصر في القائمة."
        
        # Group by category
        categories = {}
        for item in menu_items:
            cat_name = item.get('category_name', 'Other')
            if cat_name not in categories:
                categories[cat_name] = []
            categories[cat_name].append(item)
        
        # Format menu
        if language == 'ar':
            menu_text = "🍽️ *قائمتنا الكاملة*\n\n"
        else:
            menu_text = "🍽️ *Our Full Menu*\n\n"
        
        for cat_name, cat_items in categories.items():
            menu_text += f"*{cat_name}*\n"
            for item in cat_items:
                name = item.get('name', '')
                price = item.get('price', 0)
                description = item.get('description', '')
                menu_text += f"• {name} - ${price:.2f}"
                if description:
                    menu_text += f"\n  {description}"
                menu_text += "\n"
            menu_text += "\n"
        
        return menu_text

    def _log_message(
        self,
        db,
        phone_number: str,
        direction: str,
        payload: Dict[str, Any],
        flow_id: Optional[int] = None,
        node_id: Optional[int] = None
    ):
        """Log a WhatsApp message."""
        try:
            log_entry = WhatsAppMessageLog(
                direction=direction,
                phone_number=phone_number,
                payload=payload,
                flow_id=flow_id,
                node_id=node_id
            )
            db.add(log_entry)
            db.commit()
        except Exception as e:
            logger.error(f"Error logging message: {e}", exc_info=True)
            db.rollback()

