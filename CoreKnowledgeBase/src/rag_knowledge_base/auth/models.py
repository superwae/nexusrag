"""
SQLAlchemy models for authentication
"""
from datetime import datetime
from enum import Enum
import uuid
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Enum as SQLEnum, ForeignKey, JSON, UniqueConstraint, Text, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

Base = declarative_base()


class Role(str, Enum):
    """User roles enumeration"""
    ADMIN = "admin"
    USER = "user"


class InvitationStatus(str, Enum):
    """Invitation status enumeration"""
    PENDING = "pending"
    ACCEPTED = "accepted"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class MessageType(str, Enum):
    """Message type enumeration for conversation messages"""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class User(Base):
    """User model for authentication"""
    __tablename__ = 'users'
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    # Use String column since database has string enum type
    role = Column(String(10), nullable=False, default='user')
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_login = Column(DateTime(timezone=True), nullable=True)
    
    # Password reset fields
    reset_token = Column(String(255), nullable=True)
    reset_token_expires = Column(DateTime(timezone=True), nullable=True)
    
    def to_dict(self):
        """Convert user to dictionary (excluding sensitive data)"""
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'role': self.role.value if isinstance(self.role, Role) else self.role,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'last_login': self.last_login.isoformat() if self.last_login else None
        }


class RateLimitLog(Base):
    """Rate limit tracking model"""
    __tablename__ = 'rate_limit_logs'
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    endpoint = Column(String(255), nullable=False)
    request_count = Column(Integer, default=1, nullable=False)
    window_start = Column(DateTime(timezone=True), nullable=False)
    window_end = Column(DateTime(timezone=True), nullable=False)
    
    def __repr__(self):
        return f"<RateLimitLog user_id={self.user_id} endpoint={self.endpoint} count={self.request_count}>"


class RefreshToken(Base):
    """Refresh token model for secure session management"""
    __tablename__ = 'refresh_tokens'
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    token_hash = Column(String(255), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    
    # Optional: Track device/client info for better UX
    device_info = Column(String(255), nullable=True)
    ip_address = Column(String(45), nullable=True)  # IPv6 max length
    
    # Relationship to user
    user = relationship("User", backref="refresh_tokens")
    
    def is_valid(self) -> bool:
        """Check if refresh token is still valid"""
        return (
            self.revoked_at is None and
            self.expires_at > datetime.utcnow()
        )
    
    def revoke(self):
        """Revoke this refresh token"""
        self.revoked_at = datetime.utcnow()
    
    def __repr__(self):
        return f"<RefreshToken user_id={self.user_id} expires={self.expires_at}>"


class UserInvitation(Base):
    """User invitation model for admin-based user onboarding"""
    __tablename__ = 'user_invitations'
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(100), nullable=False, index=True)
    invitation_token = Column(String(255), unique=True, nullable=False, index=True)
    invited_by = Column(Integer, ForeignKey('users.id'), nullable=False)
    status = Column(String(20), nullable=False, default='pending')
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationship to the inviting user
    inviter = relationship("User", foreign_keys=[invited_by])
    
    def to_dict(self):
        """Convert invitation to dictionary"""
        return {
            'id': self.id,
            'email': self.email,
            'status': self.status,
            'invited_by': self.invited_by,
            'expires_at': self.expires_at.isoformat() if self.expires_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'accepted_at': self.accepted_at.isoformat() if self.accepted_at else None
        }
    
    def is_valid(self) -> bool:
        """Check if invitation is still valid"""
        return (
            self.status == 'pending' and
            self.expires_at > datetime.utcnow()
        )
    
    def __repr__(self):
        return f"<UserInvitation email={self.email} status={self.status}>"


class QueryLog(Base):
    """Query log model for tracking Q&A interactions"""
    __tablename__ = 'query_logs'
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    question = Column(String, nullable=False)  # TEXT type
    answer = Column(String, nullable=False)  # TEXT type
    question_type = Column(String(50), nullable=True, index=True)
    is_template_response = Column(Boolean, nullable=False, default=False)
    template_name = Column(String(255), nullable=True)
    chunks_used = Column(JSON, nullable=True)  # JSON type - auto-parsed by SQLAlchemy
    sources = Column(JSON, nullable=True)  # JSON type - auto-parsed by SQLAlchemy
    top_k = Column(Integer, nullable=True)
    
    # Detailed timing breakdown
    time_classification_ms = Column(Integer, nullable=True)
    time_retrieval_ms = Column(Integer, nullable=True)
    time_llm_response_ms = Column(Integer, nullable=True)
    time_total_ms = Column(Integer, nullable=True)
    
    # Answer generation LLM
    llm_provider = Column(String(50), nullable=True)
    model_used = Column(String(100), nullable=True)
    # Classification/Template detection LLM
    classification_llm_provider = Column(String(50), nullable=True)
    classification_llm_model = Column(String(100), nullable=True)
    vector_db_used = Column(String(50), nullable=True)
    error_message = Column(String, nullable=True)  # TEXT type
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    
    # Relationship to user
    user = relationship("User", backref="query_logs")
    
    def to_dict(self):
        """Convert query log to dictionary"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'question': self.question,
            'answer': self.answer,
            'question_type': self.question_type,
            'is_template_response': self.is_template_response,
            'template_name': self.template_name,
            'chunks_used': self.chunks_used,  # Already parsed by SQLAlchemy
            'sources': self.sources,  # Already parsed by SQLAlchemy
            'top_k': self.top_k,
            'timing': {
                'classification_ms': self.time_classification_ms,
                'retrieval_ms': self.time_retrieval_ms,
                'llm_response_ms': self.time_llm_response_ms,
                'total_ms': self.time_total_ms
            },
            'llm_provider': self.llm_provider,
            'model_used': self.model_used,
            'classification_llm_provider': self.classification_llm_provider,
            'classification_llm_model': self.classification_llm_model,
            'vector_db_used': self.vector_db_used,
            'error_message': self.error_message,
            'ip_address': self.ip_address,
            'user_agent': self.user_agent,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
    
    def __repr__(self):
        return f"<QueryLog id={self.id} user_id={self.user_id} question_type={self.question_type}>"


class ActivityLog(Base):
    """Activity log model for tracking all system activities"""
    __tablename__ = 'activity_logs'
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True)
    activity_type = Column(String(50), nullable=False, index=True)
    activity_category = Column(String(50), nullable=False, index=True)
    description = Column(String, nullable=False)  # TEXT type
    status = Column(String(50), nullable=False, index=True)
    target = Column(String(255), nullable=True)
    extra_metadata = Column(JSON, nullable=True)  # JSON type - auto-parsed by SQLAlchemy
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    
    # Relationship to user
    user = relationship("User", backref="activity_logs")
    
    def to_dict(self):
        """Convert activity log to dictionary"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'activity_type': self.activity_type,
            'activity_category': self.activity_category,
            'description': self.description,
            'status': self.status,
            'target': self.target,
            'metadata': self.extra_metadata,  # Already parsed by SQLAlchemy
            'ip_address': self.ip_address,
            'user_agent': self.user_agent,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
    
    def __repr__(self):
        return f"<ActivityLog id={self.id} type={self.activity_type} category={self.activity_category}>"


class Conversation(Base):
    """Conversation model for grouping chat messages into threads"""
    __tablename__ = 'conversations'

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    title = Column(String(255), nullable=True)  # Auto-generated from first message
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_message_at = Column(DateTime(timezone=True), nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)

    # Metadata for storing conversation summaries and other info
    conversation_metadata = Column(JSON, nullable=True)  # Store summaries, tags, etc.

    # Message count for quick access
    message_count = Column(Integer, default=0, nullable=False)

    # Relationship to user and messages
    user = relationship("User", backref="conversations")
    messages = relationship("ConversationMessage", back_populates="conversation",
                          cascade="all, delete-orphan", order_by="ConversationMessage.sequence_number")

    def to_dict(self, include_messages=False):
        """Convert conversation to dictionary"""
        result = {
            'id': str(self.id),  # Convert UUID to string for JSON serialization
            'user_id': self.user_id,
            'title': self.title,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'last_message_at': self.last_message_at.isoformat() if self.last_message_at else None,
            'is_active': self.is_active,
            'archived_at': self.archived_at.isoformat() if self.archived_at else None,
            'metadata': self.conversation_metadata,
            'message_count': self.message_count
        }

        if include_messages and self.messages:
            result['messages'] = [msg.to_dict() for msg in self.messages]

        return result

    def update_last_message_time(self):
        """Update the last message timestamp"""
        self.last_message_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()

    def increment_message_count(self):
        """Increment the message count"""
        self.message_count += 1

    def archive(self):
        """Archive this conversation"""
        self.is_active = False
        self.archived_at = datetime.utcnow()

    def __repr__(self):
        return f"<Conversation id={self.id} user_id={self.user_id} title={self.title}>"


class ConversationMessage(Base):
    """Individual messages within a conversation"""
    __tablename__ = 'conversation_messages'

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey('conversations.id', ondelete='CASCADE'),
                            nullable=False, index=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)

    # Message content and type
    message_type = Column(String(20), nullable=False)  # 'user', 'assistant', 'system'
    content = Column(String, nullable=False)  # TEXT type
    sequence_number = Column(Integer, nullable=False)  # Order in conversation: 1, 2, 3...

    # RAG and LLM metadata (for assistant messages)
    sources = Column(JSON, nullable=True)  # RAG sources used
    chunks_used = Column(JSON, nullable=True)  # RAG chunks
    model_used = Column(String(100), nullable=True)  # LLM model
    llm_provider = Column(String(50), nullable=True)  # OpenAI, Gemini, etc.

    # Performance metrics
    tokens_used = Column(Integer, nullable=True)  # Total tokens
    response_time_ms = Column(Integer, nullable=True)  # Response time

    # Query processing metadata
    rewritten_query = Column(String, nullable=True)  # De-contextualized query (for user messages)
    routing_decision = Column(String(50), nullable=True)  # 'rag', 'chat_only', 'small_talk'
    template_name = Column(String(255), nullable=True)  # If template was used

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    # Relationships
    conversation = relationship("Conversation", back_populates="messages")
    user = relationship("User", backref="conversation_messages")

    def to_dict(self):
        """Convert message to dictionary"""
        return {
            'id': self.id,
            'conversation_id': str(self.conversation_id),  # Convert UUID to string
            'user_id': self.user_id,
            'message_type': self.message_type,
            'content': self.content,
            'sequence_number': self.sequence_number,
            'sources': self.sources,
            'chunks_used': self.chunks_used,
            'model_used': self.model_used,
            'llm_provider': self.llm_provider,
            'tokens_used': self.tokens_used,
            'response_time_ms': self.response_time_ms,
            'rewritten_query': self.rewritten_query,
            'routing_decision': self.routing_decision,
            'template_name': self.template_name,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

    def __repr__(self):
        return f"<ConversationMessage id={self.id} conv_id={self.conversation_id} type={self.message_type} seq={self.sequence_number}>"


# ============================================================================
# WhatsApp Business Integration Models
# ============================================================================

class WhatsAppFlow(Base):
    """WhatsApp conversation flow model for defining dynamic bot flows"""
    __tablename__ = 'whatsapp_flows'
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    slug = Column(String(255), unique=True, nullable=False, index=True)
    is_default = Column(Boolean, default=False, nullable=False, index=True)
    language = Column(String(10), nullable=False, default='en')  # e.g., "en", "ar", "multi"
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    nodes = relationship("WhatsAppFlowNode", back_populates="flow", cascade="all, delete-orphan")
    sessions = relationship("WhatsAppSession", back_populates="flow")
    
    def to_dict(self, include_nodes=False):
        """Convert flow to dictionary"""
        result = {
            'id': self.id,
            'name': self.name,
            'slug': self.slug,
            'is_default': self.is_default,
            'language': self.language,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
        if include_nodes and self.nodes:
            result['nodes'] = [node.to_dict(include_options=True) for node in self.nodes]
        return result
    
    def __repr__(self):
        return f"<WhatsAppFlow id={self.id} name={self.name} slug={self.slug}>"


class WhatsAppFlowNode(Base):
    """Node within a WhatsApp flow (represents a step in the conversation)"""
    __tablename__ = 'whatsapp_flow_nodes'
    
    id = Column(Integer, primary_key=True, index=True)
    flow_id = Column(Integer, ForeignKey('whatsapp_flows.id', ondelete='CASCADE'), nullable=False, index=True)
    key = Column(String(255), nullable=False)  # Unique per flow, e.g. "MAIN_MENU", "CHECKOUT"
    title = Column(String(255), nullable=True)
    message_template = Column(String, nullable=False)  # TEXT - message sent to user
    is_start = Column(Boolean, default=False, nullable=False, index=True)
    node_type = Column(String(50), nullable=False)  # "MENU", "ACTION", "END", "RAG_QUESTION"
    node_metadata = Column("metadata", JSON, nullable=True)  # Extra configuration
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    flow = relationship("WhatsAppFlow", back_populates="nodes")
    options = relationship("WhatsAppFlowOption", back_populates="node", cascade="all, delete-orphan", foreign_keys="WhatsAppFlowOption.node_id")
    next_options = relationship("WhatsAppFlowOption", back_populates="next_node", foreign_keys="WhatsAppFlowOption.next_node_id")
    sessions = relationship("WhatsAppSession", back_populates="current_node")
    
    # Unique constraint: key must be unique per flow
    __table_args__ = (
        {'sqlite_autoincrement': True},
    )
    
    def to_dict(self, include_options=False):
        """Convert node to dictionary"""
        result = {
            'id': self.id,
            'flow_id': self.flow_id,
            'key': self.key,
            'title': self.title,
            'message_template': self.message_template,
            'is_start': self.is_start,
            'node_type': self.node_type,
            'metadata': self.metadata_dict,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
        if include_options and self.options:
            result['options'] = [opt.to_dict() for opt in sorted(self.options, key=lambda x: x.display_order)]
        return result
    
    def __repr__(self):
        return f"<WhatsAppFlowNode id={self.id} flow_id={self.flow_id} key={self.key} type={self.node_type}>"

    @property
    def metadata_dict(self):
        return self.node_metadata or {}

    @metadata_dict.setter
    def metadata_dict(self, value):
        self.node_metadata = value or {}

    @property
    def metadata_proxy(self):
        return self.node_metadata or {}

    @metadata_proxy.setter
    def metadata_proxy(self, value):
        self.node_metadata = value or {}

class WhatsAppFlowOption(Base):
    """Option/choice available at a flow node"""
    __tablename__ = 'whatsapp_flow_options'
    
    id = Column(Integer, primary_key=True, index=True)
    node_id = Column(Integer, ForeignKey('whatsapp_flow_nodes.id', ondelete='CASCADE'), nullable=False, index=True)
    label = Column(String(255), nullable=False)  # Display label, e.g. "Checkout"
    command_key = Column(String(255), nullable=False)  # Canonical command, e.g. "CHECKOUT", "VIEW_CART"
    display_order = Column(Integer, nullable=False, default=0)
    next_node_id = Column(Integer, ForeignKey('whatsapp_flow_nodes.id', ondelete='SET NULL'), nullable=True)
    option_metadata = Column("metadata", JSON, nullable=True)  # Extra config, e.g. conditions, action types
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    node = relationship("WhatsAppFlowNode", foreign_keys=[node_id], back_populates="options")
    next_node = relationship("WhatsAppFlowNode", foreign_keys=[next_node_id], back_populates="next_options")
    
    def to_dict(self):
        """Convert option to dictionary"""
        return {
            'id': self.id,
            'node_id': self.node_id,
            'label': self.label,
            'command_key': self.command_key,
            'display_order': self.display_order,
            'next_node_id': self.next_node_id,
            'metadata': self.metadata_dict,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
    
    def __repr__(self):
        return f"<WhatsAppFlowOption id={self.id} node_id={self.node_id} command_key={self.command_key}>"

    @property
    def metadata_dict(self):
        return self.option_metadata or {}

    @metadata_dict.setter
    def metadata_dict(self, value):
        self.option_metadata = value or {}

    @property
    def metadata_proxy(self):
        return self.option_metadata or {}

    @metadata_proxy.setter
    def metadata_proxy(self, value):
        self.option_metadata = value or {}

class WhatsAppSession(Base):
    """Session state for each WhatsApp user"""
    __tablename__ = 'whatsapp_sessions'
    
    id = Column(Integer, primary_key=True, index=True)
    phone_number = Column(String(50), nullable=False, index=True)  # WhatsApp phone number
    current_flow_id = Column(Integer, ForeignKey('whatsapp_flows.id', ondelete='SET NULL'), nullable=True, index=True)
    current_node_id = Column(Integer, ForeignKey('whatsapp_flow_nodes.id', ondelete='SET NULL'), nullable=True, index=True)
    language = Column(String(10), nullable=True)  # User's preferred language
    context = Column(JSON, nullable=True)  # Transient state: cart, last question, etc.
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_activity_at = Column(DateTime(timezone=True), nullable=True, index=True)
    
    # Relationships
    flow = relationship("WhatsAppFlow", back_populates="sessions")
    current_node = relationship("WhatsAppFlowNode", back_populates="sessions")
    
    def to_dict(self):
        """Convert session to dictionary"""
        return {
            'id': self.id,
            'phone_number': self.phone_number,
            'current_flow_id': self.current_flow_id,
            'current_node_id': self.current_node_id,
            'language': self.language,
            'context': self.context,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'last_activity_at': self.last_activity_at.isoformat() if self.last_activity_at else None
        }
    
    def __repr__(self):
        return f"<WhatsAppSession id={self.id} phone={self.phone_number} flow_id={self.current_flow_id}>"


class WhatsAppMessageLog(Base):
    """Log of all incoming and outgoing WhatsApp messages"""
    __tablename__ = 'whatsapp_messages_log'
    
    id = Column(Integer, primary_key=True, index=True)
    direction = Column(String(10), nullable=False, index=True)  # "IN" or "OUT"
    phone_number = Column(String(50), nullable=False, index=True)
    payload = Column(JSON, nullable=False)  # Full WhatsApp webhook payload or sent message
    flow_id = Column(Integer, ForeignKey('whatsapp_flows.id', ondelete='SET NULL'), nullable=True, index=True)
    node_id = Column(Integer, ForeignKey('whatsapp_flow_nodes.id', ondelete='SET NULL'), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    
    # Relationships
    flow = relationship("WhatsAppFlow")
    node = relationship("WhatsAppFlowNode")
    
    def to_dict(self):
        """Convert message log to dictionary"""
        return {
            'id': self.id,
            'direction': self.direction,
            'phone_number': self.phone_number,
            'payload': self.payload,
            'flow_id': self.flow_id,
            'node_id': self.node_id,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
    
    def __repr__(self):
        return f"<WhatsAppMessageLog id={self.id} direction={self.direction} phone={self.phone_number}>"


class WhatsAppProcessedMessage(Base):
    """Tracks WhatsApp message IDs that have already been processed."""
    __tablename__ = 'whatsapp_processed_messages'

    id = Column(Integer, primary_key=True, index=True)
    phone_number = Column(String(50), nullable=False, index=True)
    message_id = Column(String(255), nullable=False, unique=True, index=True)
    first_seen_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    def __repr__(self):
        return f"<WhatsAppProcessedMessage id={self.id} phone={self.phone_number} message_id={self.message_id}>"


class WhatsAppNodeAnalytics(Base):
    """Aggregated analytics per node for WhatsApp flows"""
    __tablename__ = 'whatsapp_node_analytics'
    __table_args__ = (
        UniqueConstraint('flow_id', 'node_id', name='uq_whatsapp_node_analytics_flow_node'),
    )

    id = Column(Integer, primary_key=True, index=True)
    flow_id = Column(Integer, ForeignKey('whatsapp_flows.id', ondelete='CASCADE'), nullable=False, index=True)
    node_id = Column(Integer, ForeignKey('whatsapp_flow_nodes.id', ondelete='CASCADE'), nullable=False, index=True)

    total_entries = Column(Integer, nullable=False, default=0)
    total_completions = Column(Integer, nullable=False, default=0)
    total_back_navigations = Column(Integer, nullable=False, default=0)
    total_rag_questions = Column(Integer, nullable=False, default=0)
    total_errors = Column(Integer, nullable=False, default=0)

    last_entry_at = Column(DateTime(timezone=True), nullable=True)
    last_exit_at = Column(DateTime(timezone=True), nullable=True)

    flow = relationship("WhatsAppFlow", backref="node_analytics")
    node = relationship("WhatsAppFlowNode", backref="analytics_records")

    def to_dict(self):
        return {
            'flow_id': self.flow_id,
            'node_id': self.node_id,
            'total_entries': self.total_entries,
            'total_completions': self.total_completions,
            'total_back_navigations': self.total_back_navigations,
            'total_rag_questions': self.total_rag_questions,
            'total_errors': self.total_errors,
            'last_entry_at': self.last_entry_at.isoformat() if self.last_entry_at else None,
            'last_exit_at': self.last_exit_at.isoformat() if self.last_exit_at else None
        }


# ============================================================================
# Ordering System Models
# ============================================================================

class Action(Base):
    """Generic action definitions for WhatsApp flow options"""
    __tablename__ = 'actions'
    
    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(100), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    action_metadata = Column("metadata", JSON, nullable=True)  # DB column is "metadata", Python attr is "action_metadata"
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'code': self.code,
            'name': self.name,
            'description': self.description,
            'metadata': self.action_metadata or {},
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
    
    def __repr__(self):
        return f"<Action id={self.id} code={self.code}>"


class MenuCategory(Base):
    """Restaurant menu categories"""
    __tablename__ = 'menu_categories'
    
    id = Column(Integer, primary_key=True, index=True)
    name_en = Column(String(255), nullable=False)
    name_ar = Column(String(255), nullable=False)
    display_order = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    items = relationship("MenuItem", back_populates="category", cascade="all, delete-orphan")
    
    def to_dict(self, language='en'):
        return {
            'id': self.id,
            'name': self.name_ar if language == 'ar' else self.name_en,
            'name_en': self.name_en,
            'name_ar': self.name_ar,
            'display_order': self.display_order,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
    
    def __repr__(self):
        return f"<MenuCategory id={self.id} name_en={self.name_en}>"


class MenuItem(Base):
    """Restaurant menu items with multi-language support"""
    __tablename__ = 'menu_items'
    
    id = Column(Integer, primary_key=True, index=True)
    category_id = Column(Integer, ForeignKey('menu_categories.id', ondelete='CASCADE'), nullable=False, index=True)
    name_en = Column(String(255), nullable=False)
    name_ar = Column(String(255), nullable=False)
    description_en = Column(Text, nullable=True)
    description_ar = Column(Text, nullable=True)
    price = Column(Numeric(10, 2), nullable=False)
    is_available = Column(Boolean, nullable=False, default=True, index=True)
    display_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    category = relationship("MenuCategory", back_populates="items")
    
    def to_dict(self, language='en'):
        return {
            'id': self.id,
            'category_id': self.category_id,
            'name': self.name_ar if language == 'ar' else self.name_en,
            'name_en': self.name_en,
            'name_ar': self.name_ar,
            'description': self.description_ar if language == 'ar' else self.description_en,
            'description_en': self.description_en,
            'description_ar': self.description_ar,
            'price': float(self.price) if self.price else 0.0,
            'is_available': self.is_available,
            'display_order': self.display_order,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
    
    def __repr__(self):
        return f"<MenuItem id={self.id} name_en={self.name_en} price={self.price}>"


class Cart(Base):
    """Shopping cart for WhatsApp users"""
    __tablename__ = 'carts'
    
    id = Column(Integer, primary_key=True, index=True)
    user_identifier = Column(String(50), nullable=False, index=True)  # WhatsApp phone number
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    language = Column(String(10), nullable=True)  # "ar" or "en"
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    items = relationship("CartItem", back_populates="cart", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="cart")
    
    def to_dict(self, include_items=False):
        result = {
            'id': self.id,
            'user_identifier': self.user_identifier,
            'is_active': self.is_active,
            'language': self.language,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
        if include_items:
            result['items'] = [item.to_dict() for item in self.items]
            result['total_amount'] = sum(float(item.unit_price * item.quantity) for item in self.items)
        return result
    
    def __repr__(self):
        return f"<Cart id={self.id} user={self.user_identifier} active={self.is_active}>"


class CartItem(Base):
    """Items in a shopping cart"""
    __tablename__ = 'cart_items'
    
    id = Column(Integer, primary_key=True, index=True)
    cart_id = Column(Integer, ForeignKey('carts.id', ondelete='CASCADE'), nullable=False, index=True)
    menu_item_id = Column(Integer, ForeignKey('menu_items.id', ondelete='RESTRICT'), nullable=False, index=True)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Numeric(10, 2), nullable=False)  # Snapshot at time of add
    item_name = Column(String(255), nullable=False)  # Snapshot
    description = Column(Text, nullable=True)  # Optional snapshot
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    cart = relationship("Cart", back_populates="items")
    menu_item = relationship("MenuItem")
    
    def to_dict(self):
        return {
            'id': self.id,
            'cart_id': self.cart_id,
            'menu_item_id': self.menu_item_id,
            'quantity': self.quantity,
            'unit_price': float(self.unit_price) if self.unit_price else 0.0,
            'item_name': self.item_name,
            'description': self.description,
            'subtotal': float(self.unit_price * self.quantity) if self.unit_price else 0.0,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
    
    def __repr__(self):
        return f"<CartItem id={self.id} cart_id={self.cart_id} item={self.item_name} qty={self.quantity}>"


class Order(Base):
    """Completed orders"""
    __tablename__ = 'orders'
    
    id = Column(Integer, primary_key=True, index=True)
    cart_id = Column(Integer, ForeignKey('carts.id', ondelete='RESTRICT'), nullable=False, index=True)
    customer_name = Column(String(255), nullable=False)
    customer_phone = Column(String(50), nullable=False)
    customer_location = Column(String(500), nullable=True)
    customer_notes = Column(Text, nullable=True)
    total_amount = Column(Numeric(10, 2), nullable=False)
    status = Column(String(50), nullable=False, default='Pending', index=True)  # Pending, SentToCrm, Paid, Cancelled
    crm_task_id = Column(String(255), nullable=True, index=True)  # ID returned from CRM
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    cart = relationship("Cart", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="order", cascade="all, delete-orphan")
    
    def to_dict(self, include_items=False):
        result = {
            'id': self.id,
            'cart_id': self.cart_id,
            'customer_name': self.customer_name,
            'customer_phone': self.customer_phone,
            'customer_location': self.customer_location,
            'customer_notes': self.customer_notes,
            'total_amount': float(self.total_amount) if self.total_amount else 0.0,
            'status': self.status,
            'crm_task_id': self.crm_task_id,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
        if include_items:
            result['items'] = [item.to_dict() for item in self.items]
        return result
    
    def __repr__(self):
        return f"<Order id={self.id} customer={self.customer_name} status={self.status}>"


class OrderItem(Base):
    """Items in a completed order"""
    __tablename__ = 'order_items'
    
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, index=True)
    menu_item_id = Column(Integer, ForeignKey('menu_items.id', ondelete='RESTRICT'), nullable=False, index=True)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Numeric(10, 2), nullable=False)
    item_name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    subtotal = Column(Numeric(10, 2), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    # Relationships
    order = relationship("Order", back_populates="items")
    menu_item = relationship("MenuItem")
    
    def to_dict(self):
        return {
            'id': self.id,
            'order_id': self.order_id,
            'menu_item_id': self.menu_item_id,
            'quantity': self.quantity,
            'unit_price': float(self.unit_price) if self.unit_price else 0.0,
            'item_name': self.item_name,
            'description': self.description,
            'subtotal': float(self.subtotal) if self.subtotal else 0.0,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
    
    def __repr__(self):
        return f"<OrderItem id={self.id} order_id={self.order_id} item={self.item_name} qty={self.quantity}>"


class Payment(Base):
    """Payment links and status"""
    __tablename__ = 'payments'
    
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, index=True)
    provider = Column(String(50), nullable=False, default='Mamopay')
    payment_url = Column(String(1000), nullable=True)
    status = Column(String(50), nullable=False, default='Pending', index=True)  # Pending, Paid, Failed
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    order = relationship("Order", back_populates="payments")
    
    def to_dict(self):
        return {
            'id': self.id,
            'order_id': self.order_id,
            'provider': self.provider,
            'payment_url': self.payment_url,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
    
    def __repr__(self):
        return f"<Payment id={self.id} order_id={self.order_id} provider={self.provider} status={self.status}>"