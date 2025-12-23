"""
Authentication middleware for JWT verification, rate limiting, and role-based access
"""
import os
from functools import wraps
from flask import request, jsonify, g
from datetime import datetime, timedelta
from typing import Optional, List
from .auth_service import AuthService
from .models import Role
from collections import defaultdict
import threading


# In-memory rate limiting (thread-safe)
# For production, consider Redis or database-backed rate limiting
class RateLimiter:
    """Simple in-memory rate limiter"""
    
    def __init__(self):
        self.requests = defaultdict(list)  # {user_id: [(timestamp, endpoint), ...]}
        self.lock = threading.Lock()
        self.enabled = os.getenv('RATE_LIMIT_ENABLED', 'true').lower() == 'true'
        self.per_minute = int(os.getenv('RATE_LIMIT_PER_MINUTE', '100'))
        self.per_hour = int(os.getenv('RATE_LIMIT_PER_HOUR', '1000'))
        self.per_day = int(os.getenv('RATE_LIMIT_PER_DAY', '10000'))
    
    def is_allowed(self, user_id: int, endpoint: str) -> tuple[bool, Optional[str]]:
        """Check if request is allowed under rate limits"""
        if not self.enabled:
            return True, None
        
        now = datetime.utcnow()
        key = f"{user_id}:{endpoint}"
        
        with self.lock:
            # Clean old requests
            self.requests[key] = [
                (ts, ep) for ts, ep in self.requests[key]
                if now - ts < timedelta(days=1)
            ]
            
            # Count requests in different windows
            minute_ago = now - timedelta(minutes=1)
            hour_ago = now - timedelta(hours=1)
            day_ago = now - timedelta(days=1)
            
            requests_last_minute = sum(1 for ts, _ in self.requests[key] if ts >= minute_ago)
            requests_last_hour = sum(1 for ts, _ in self.requests[key] if ts >= hour_ago)
            requests_last_day = sum(1 for ts, _ in self.requests[key] if ts >= day_ago)
            
            # Check limits
            if requests_last_minute >= self.per_minute:
                return False, f"Rate limit exceeded: {self.per_minute} requests per minute"
            if requests_last_hour >= self.per_hour:
                return False, f"Rate limit exceeded: {self.per_hour} requests per hour"
            if requests_last_day >= self.per_day:
                return False, f"Rate limit exceeded: {self.per_day} requests per day"
            
            # Add current request
            self.requests[key].append((now, endpoint))
            
            return True, None
    
    def get_limits(self, user_id: int, endpoint: str) -> dict:
        """Get current rate limit status"""
        now = datetime.utcnow()
        key = f"{user_id}:{endpoint}"
        
        with self.lock:
            minute_ago = now - timedelta(minutes=1)
            hour_ago = now - timedelta(hours=1)
            day_ago = now - timedelta(days=1)
            
            requests_last_minute = sum(1 for ts, _ in self.requests[key] if ts >= minute_ago)
            requests_last_hour = sum(1 for ts, _ in self.requests[key] if ts >= hour_ago)
            requests_last_day = sum(1 for ts, _ in self.requests[key] if ts >= day_ago)
            
            return {
                'per_minute': {
                    'limit': self.per_minute,
                    'used': requests_last_minute,
                    'remaining': self.per_minute - requests_last_minute
                },
                'per_hour': {
                    'limit': self.per_hour,
                    'used': requests_last_hour,
                    'remaining': self.per_hour - requests_last_hour
                },
                'per_day': {
                    'limit': self.per_day,
                    'used': requests_last_day,
                    'remaining': self.per_day - requests_last_day
                }
            }


# Global instances
auth_service = AuthService()
rate_limiter = RateLimiter()


def extract_token_from_header() -> Optional[str]:
    """Extract JWT token from Authorization header"""
    auth_header = request.headers.get('Authorization')
    if not auth_header:
        return None
    
    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != 'bearer':
        return None
    
    return parts[1]


def require_auth(f):
    """Decorator to require authentication for endpoint"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Allow OPTIONS requests (CORS preflight) to pass through
        if request.method == 'OPTIONS':
            return f(*args, **kwargs)
        
        token = extract_token_from_header()
        
        if not token:
            return jsonify({'error': 'No authorization token provided'}), 401
        
        payload = auth_service.verify_token(token)
        if not payload:
            return jsonify({'error': 'Invalid or expired token'}), 401
        
        # Check token type
        if payload.get('type') != 'access':
            return jsonify({'error': 'Invalid token type'}), 401
        
        # Get user from database to ensure still active
        user = auth_service.get_user_by_id(payload['user_id'])
        if not user or not user.is_active:
            return jsonify({'error': 'User account is disabled'}), 401
        
        # Store user info in request context
        g.current_user = user
        g.token_payload = payload
        
        return f(*args, **kwargs)
    
    return decorated_function


def require_role(allowed_roles: List[Role]):
    """Decorator to require specific role(s) for endpoint"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Allow OPTIONS requests (CORS preflight) to pass through
            if request.method == 'OPTIONS':
                return f(*args, **kwargs)
            
            # First check authentication
            token = extract_token_from_header()
            
            if not token:
                return jsonify({'error': 'No authorization token provided'}), 401
            
            payload = auth_service.verify_token(token)
            if not payload:
                return jsonify({'error': 'Invalid or expired token'}), 401
            
            # Get user from database
            user = auth_service.get_user_by_id(payload['user_id'])
            if not user or not user.is_active:
                return jsonify({'error': 'User account is disabled'}), 401
            
            # Check role
            user_role = user.role if isinstance(user.role, Role) else Role(user.role)
            if user_role not in allowed_roles:
                return jsonify({
                    'error': 'Insufficient permissions',
                    'required_roles': [r.value for r in allowed_roles],
                    'your_role': user_role.value
                }), 403
            
            # Store user info in request context
            g.current_user = user
            g.token_payload = payload
            
            return f(*args, **kwargs)
        
        return decorated_function
    return decorator


def rate_limit(custom_limits: dict = None):
    """
    Decorator to apply rate limiting to endpoint
    
    Args:
        custom_limits: Optional dict with custom limits {'per_minute': 50, 'per_hour': 500, 'per_day': 5000}
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Allow OPTIONS requests (CORS preflight) to pass through
            if request.method == 'OPTIONS':
                return f(*args, **kwargs)
            
            # Get user ID from context (set by require_auth)
            user = getattr(g, 'current_user', None)
            
            if not user:
                # If no user in context, check token directly
                token = extract_token_from_header()
                if token:
                    payload = auth_service.verify_token(token)
                    if payload:
                        user_id = payload.get('user_id')
                    else:
                        return jsonify({'error': 'Invalid token for rate limiting'}), 401
                else:
                    return jsonify({'error': 'Authentication required for rate limiting'}), 401
            else:
                user_id = user.id
            
            endpoint = request.endpoint or request.path
            
            # Apply custom limits if provided
            if custom_limits:
                old_limits = (rate_limiter.per_minute, rate_limiter.per_hour, rate_limiter.per_day)
                rate_limiter.per_minute = custom_limits.get('per_minute', rate_limiter.per_minute)
                rate_limiter.per_hour = custom_limits.get('per_hour', rate_limiter.per_hour)
                rate_limiter.per_day = custom_limits.get('per_day', rate_limiter.per_day)
            
            # Check rate limit
            allowed, message = rate_limiter.is_allowed(user_id, endpoint)
            
            # Restore old limits if custom were applied
            if custom_limits:
                rate_limiter.per_minute, rate_limiter.per_hour, rate_limiter.per_day = old_limits
            
            if not allowed:
                return jsonify({
                    'error': 'Rate limit exceeded',
                    'message': message,
                    'limits': rate_limiter.get_limits(user_id, endpoint)
                }), 429
            
            # Add rate limit info to response headers
            limits = rate_limiter.get_limits(user_id, endpoint)
            response = f(*args, **kwargs)
            
            # If response is a tuple, extract the response object
            if isinstance(response, tuple):
                resp_obj = response[0]
            else:
                resp_obj = response
            
            # Add rate limit headers if response has headers attribute
            if hasattr(resp_obj, 'headers'):
                resp_obj.headers['X-RateLimit-Limit-Minute'] = str(limits['per_minute']['limit'])
                resp_obj.headers['X-RateLimit-Remaining-Minute'] = str(limits['per_minute']['remaining'])
                resp_obj.headers['X-RateLimit-Limit-Hour'] = str(limits['per_hour']['limit'])
                resp_obj.headers['X-RateLimit-Remaining-Hour'] = str(limits['per_hour']['remaining'])
            
            return response
        
        return decorated_function
    return decorator


def optional_auth(f):
    """Decorator that adds user info if authenticated, but doesn't require it"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        token = extract_token_from_header()
        
        if token:
            payload = auth_service.verify_token(token)
            if payload and payload.get('type') == 'access':
                user = auth_service.get_user_by_id(payload['user_id'])
                if user and user.is_active:
                    g.current_user = user
                    g.token_payload = payload
        
        return f(*args, **kwargs)
    
    return decorated_function

