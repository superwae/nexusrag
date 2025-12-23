"""
Database configuration and session management for authentication
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from .models import Base


class DatabaseManager:
    """Manages database connections and sessions"""
    
    def __init__(self, connection_string: str = None):
        """Initialize database manager"""
        self.connection_string = connection_string or os.getenv(
            'POSTGRES_CONNECTION_STRING',
            'postgresql://postgres:postgres@localhost:5432/rag_auth_db'
        )
        
        # Create engine with optimized connection pooling for Azure
        self.engine = create_engine(
            self.connection_string,
            pool_pre_ping=True,  # Verify connections before using
            pool_size=20,        # Increased pool size
            max_overflow=30,     # Increased overflow
            pool_recycle=3600,   # Recycle connections every hour
            pool_timeout=30,     # Timeout for getting connection
            echo=False,          # Set to True for SQL query logging
            connect_args={
                "connect_timeout": 10,  # Connection timeout
                "application_name": "rag_app"  # Identify our app
            }
        )
        
        # Create session factory
        session_factory = sessionmaker(bind=self.engine)
        self.SessionLocal = scoped_session(session_factory)
    
    def create_tables(self):
        """Create all tables defined in models"""
        Base.metadata.create_all(bind=self.engine)
        print("✅ Database tables created successfully")
    
    def drop_tables(self):
        """Drop all tables (use with caution!)"""
        Base.metadata.drop_all(bind=self.engine)
        print("⚠️  All tables dropped")
    
    def get_session(self):
        """Get a new database session"""
        return self.SessionLocal()
    
    def close_session(self):
        """Close the scoped session"""
        self.SessionLocal.remove()


# Global database manager instance
_db_manager = None


def get_db_manager() -> DatabaseManager:
    """Get or create the global database manager instance"""
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager()
    return _db_manager


def get_db_session():
    """Get a database session (use with try/finally or call directly)"""
    db_manager = get_db_manager()
    return db_manager.get_session()


def get_db_context():
    """Get a database session as a context manager (use with 'with' statement)"""
    db_manager = get_db_manager()
    session = db_manager.get_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

