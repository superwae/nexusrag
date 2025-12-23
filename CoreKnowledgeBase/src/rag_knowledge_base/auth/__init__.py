"""
Authentication module for RAG Knowledge Base
Provides JWT-based authentication, user management, and rate limiting
"""
from .auth_service import AuthService
from .middleware import require_auth, require_role, rate_limit
from .models import User, Role

__all__ = [
    'AuthService',
    'require_auth',
    'require_role', 
    'rate_limit',
    'User',
    'Role'
]

