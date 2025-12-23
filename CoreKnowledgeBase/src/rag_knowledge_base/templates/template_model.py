"""Template model for PostgreSQL storage."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text
from src.rag_knowledge_base.auth.database import Base


class Template(Base):
    """Template model for storing template metadata in PostgreSQL."""

    __tablename__ = 'templates'

    template_id = Column(Integer, primary_key=True, autoincrement=True)
    template_name = Column(String(255), nullable=False, unique=True, index=True)
    version = Column(String(50), default='1.0', nullable=False)
    url = Column(String(1000), nullable=False)  # Azure Blob Storage URL
    description = Column(Text, nullable=True)

    # Audit fields
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f"<Template(id={self.template_id}, name='{self.template_name}', version='{self.version}')>"

    def to_dict(self):
        """Convert template to dictionary for API responses."""
        return {
            'template_id': self.template_id,
            'template_name': self.template_name,
            'version': self.version,
            'url': self.url,
            'description': self.description,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
