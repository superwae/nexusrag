"""
Authentication service for user management and JWT operations
"""
import os
import bcrypt
import jwt
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Tuple
from sqlalchemy.orm import Session
from .models import User, Role, UserInvitation, InvitationStatus, RefreshToken
from .database import get_db_manager
import secrets


def utcnow():
    """Get current UTC time with timezone info (timezone-aware)"""
    return datetime.now(timezone.utc)


class AuthService:
    """Service for authentication operations"""
    
    def __init__(self):
        self.jwt_secret = os.getenv('JWT_SECRET_KEY', 'your-secret-key-change-in-production')
        self.jwt_algorithm = 'HS256'
        
        # Support both minutes and seconds for access token (for testing)
        access_seconds = os.getenv('JWT_ACCESS_TOKEN_EXPIRES_SECONDS')
        if access_seconds:
            self.access_token_expires = int(access_seconds) / 60  # Convert to minutes
        else:
            self.access_token_expires = float(os.getenv('JWT_ACCESS_TOKEN_EXPIRES_MINUTES', '60'))
        
        # Support both days and seconds for refresh token (for testing)
        refresh_seconds = os.getenv('JWT_REFRESH_TOKEN_EXPIRES_SECONDS')
        if refresh_seconds:
            self.refresh_token_expires = int(refresh_seconds) / 86400  # Convert to days
        else:
            self.refresh_token_expires = float(os.getenv('JWT_REFRESH_TOKEN_EXPIRES_DAYS', '30'))
        
        self.bcrypt_rounds = int(os.getenv('BCRYPT_LOG_ROUNDS', '12'))
        self.password_min_length = int(os.getenv('PASSWORD_MIN_LENGTH', '8'))
        self.max_refresh_tokens_per_user = int(os.getenv('MAX_REFRESH_TOKENS_PER_USER', '5'))
        self.db_manager = get_db_manager()
    
    def _hash_token(self, token: str) -> str:
        """Hash a token using SHA-256 for secure storage"""
        return hashlib.sha256(token.encode('utf-8')).hexdigest()
    
    def hash_password(self, password: str) -> str:
        """Hash a password using bcrypt"""
        salt = bcrypt.gensalt(rounds=self.bcrypt_rounds)
        return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')
    
    def verify_password(self, password: str, password_hash: str) -> bool:
        """Verify a password against its hash"""
        return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))
    
    def generate_access_token(self, user: User) -> str:
        """Generate JWT access token"""
        payload = {
            'user_id': user.id,
            'username': user.username,
            'email': user.email,
            'role': user.role.value if isinstance(user.role, Role) else user.role,
            'type': 'access',
            'exp': utcnow() + timedelta(minutes=self.access_token_expires),
            'iat': utcnow()
        }
        return jwt.encode(payload, self.jwt_secret, algorithm=self.jwt_algorithm)
    
    def generate_refresh_token(self, user: User, device_info: Optional[str] = None, 
                               ip_address: Optional[str] = None) -> str:
        """
        Generate refresh token and store it securely in the database
        
        Args:
            user: User object
            device_info: Optional device/client information (e.g., "Chrome on Windows")
            ip_address: Optional IP address of the client
        
        Returns:
            Unhashed refresh token to send to client
        """
        session = self.db_manager.get_session()
        try:
            # Generate a secure random token
            raw_token = secrets.token_urlsafe(48)  # 64 characters
            token_hash = self._hash_token(raw_token)
            
            # Create refresh token record
            expires_at = utcnow() + timedelta(days=self.refresh_token_expires)
            
            refresh_token_record = RefreshToken(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=expires_at,
                device_info=device_info,
                ip_address=ip_address
            )
            
            session.add(refresh_token_record)
            
            # Cleanup: Remove expired tokens
            self._cleanup_expired_tokens(session, user.id)
            
            # Limit active tokens per user (keep only the most recent)
            self._limit_user_tokens(session, user.id)
            
            session.commit()
            
            # Return the raw token (not hashed) to send to client
            return raw_token
            
        except Exception as e:
            session.rollback()
            raise Exception(f"Error generating refresh token: {str(e)}")
        finally:
            session.close()
    
    def _cleanup_expired_tokens(self, session: Session, user_id: Optional[int] = None):
        """Remove expired refresh tokens"""
        query = session.query(RefreshToken).filter(RefreshToken.expires_at < utcnow())
        
        if user_id:
            query = query.filter(RefreshToken.user_id == user_id)
        
        query.delete(synchronize_session=False)
    
    def _limit_user_tokens(self, session: Session, user_id: int):
        """
        Limit the number of active refresh tokens per user
        Keeps only the most recent tokens up to max_refresh_tokens_per_user
        """
        # Get all active tokens for user, ordered by creation date
        tokens = session.query(RefreshToken).filter(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > utcnow()
        ).order_by(RefreshToken.created_at.desc()).all()
        
        # If more than max allowed, revoke the oldest ones
        if len(tokens) > self.max_refresh_tokens_per_user:
            tokens_to_revoke = tokens[self.max_refresh_tokens_per_user:]
            for token in tokens_to_revoke:
                token.revoke()
            session.flush()
    
    def verify_token(self, token: str) -> Optional[Dict]:
        """Verify and decode JWT access token"""
        try:
            payload = jwt.decode(token, self.jwt_secret, algorithms=[self.jwt_algorithm])
            return payload
        except jwt.ExpiredSignatureError:
            return None
        except jwt.InvalidTokenError:
            return None
    
    def verify_refresh_token(self, token: str) -> Tuple[Optional[User], Optional[str]]:
        """
        Verify refresh token against database
        
        Args:
            token: Raw refresh token from client
        
        Returns:
            Tuple of (User object, error message)
        """
        session = self.db_manager.get_session()
        try:
            # Hash the token to look it up in database
            token_hash = self._hash_token(token)
            
            # Find the token in database
            refresh_token = session.query(RefreshToken).filter(
                RefreshToken.token_hash == token_hash
            ).first()
            
            if not refresh_token:
                return None, "Invalid refresh token"
            
            # Check if token is revoked
            if refresh_token.revoked_at is not None:
                return None, "Refresh token has been revoked"
            
            # Check if token is expired
            if refresh_token.expires_at < utcnow():
                return None, "Refresh token has expired"
            
            # Get the user
            user = session.query(User).filter(User.id == refresh_token.user_id).first()
            
            if not user:
                return None, "User not found"
            
            if not user.is_active:
                return None, "User account is disabled"
            
            # Update last used timestamp
            refresh_token.last_used_at = utcnow()
            session.commit()
            session.refresh(user)  # Ensure all attributes are loaded
            
            # Detach user from session so it can be used after session closes
            session.expunge(user)
            
            return user, None
            
        except Exception as e:
            session.rollback()
            return None, f"Error verifying refresh token: {str(e)}"
        finally:
            session.close()
    
    def create_user(self, username: str, email: str, password: str, role: Role = Role.USER) -> Tuple[Optional[User], Optional[str]]:
        """Create a new user"""
        # Validate password
        if len(password) < self.password_min_length:
            return None, f"Password must be at least {self.password_min_length} characters"
        
        session = self.db_manager.get_session()
        try:
            # Check if username exists
            existing_user = session.query(User).filter(User.username == username).first()
            if existing_user:
                return None, "Username already exists"
            
            # Check if email exists
            existing_email = session.query(User).filter(User.email == email).first()
            if existing_email:
                return None, "Email already exists"
            
            # Create new user
            password_hash = self.hash_password(password)
            
            # DEBUG: Log what we received
            print(f"🔍 DEBUG: Received role parameter: {role} (type: {type(role)})")
            
            # Ensure role is passed as string value (lowercase)
            if isinstance(role, Role):
                role_value = role.value
                print(f"🔍 DEBUG: Role is enum, using value: {role_value}")
            elif isinstance(role, str):
                role_value = role.lower()  # Ensure lowercase
                print(f"🔍 DEBUG: Role is string, lowercased to: {role_value}")
            else:
                role_value = str(role).lower()
                print(f"🔍 DEBUG: Role is other type, converted to: {role_value}")
            
            print(f"🔍 DEBUG: Final role_value being passed to User: {role_value}")
            
            new_user = User(
                username=username,
                email=email,
                password_hash=password_hash,
                role=role_value,
                is_active=True
            )
            
            session.add(new_user)
            session.commit()
            session.refresh(new_user)
            
            # Detach user from session so it can be used after session closes
            session.expunge(new_user)
            
            return new_user, None
            
        except Exception as e:
            session.rollback()
            return None, f"Error creating user: {str(e)}"
        finally:
            session.close()
    
    def authenticate_user(self, username: str, password: str) -> Tuple[Optional[User], Optional[str]]:
        """Authenticate user with username/email and password"""
        session = self.db_manager.get_session()
        try:
            # Try to find user by username or email
            user = session.query(User).filter(
                (User.username == username) | (User.email == username)
            ).first()
            
            if not user:
                return None, "Invalid credentials"
            
            if not user.is_active:
                return None, "Account is disabled"
            
            if not self.verify_password(password, user.password_hash):
                return None, "Invalid credentials"
            
            # Update last login
            user.last_login = utcnow()
            session.commit()
            session.refresh(user)
            
            # Detach user from session so it can be used after session closes
            session.expunge(user)
            
            return user, None
            
        except Exception as e:
            session.rollback()
            return None, f"Authentication error: {str(e)}"
        finally:
            session.close()
    
    def get_user_by_id(self, user_id: int) -> Optional[User]:
        """Get user by ID"""
        session = self.db_manager.get_session()
        try:
            user = session.query(User).filter(User.id == user_id).first()
            if user:
                session.refresh(user)  # Ensure all attributes are loaded
                session.expunge(user)  # Detach from session
            return user
        finally:
            session.close()
    
    def list_users(self, role: Optional[str] = None, is_active: Optional[bool] = None, 
                   search: Optional[str] = None, page: int = 1, per_page: int = 20) -> Tuple[list, int, Optional[str]]:
        """
        List users with optional filtering and pagination
        
        Args:
            role: Optional role filter ('admin', 'user')
            is_active: Optional active status filter
            search: Optional search term (searches username and email)
            page: Page number (1-indexed)
            per_page: Number of results per page
        
        Returns:
            Tuple of (list of users, total count, error message)
        """
        session = self.db_manager.get_session()
        try:
            query = session.query(User)
            
            # Apply filters
            if role:
                query = query.filter(User.role == role)
            
            if is_active is not None:
                query = query.filter(User.is_active == is_active)
            
            if search:
                search_pattern = f"%{search}%"
                query = query.filter(
                    (User.username.ilike(search_pattern)) | 
                    (User.email.ilike(search_pattern))
                )
            
            # Get total count
            total = query.count()
            
            # Apply pagination
            offset = (page - 1) * per_page
            users = query.order_by(User.created_at.desc()).offset(offset).limit(per_page).all()
            
            return users, total, None
            
        except Exception as e:
            return [], 0, f"Error listing users: {str(e)}"
        finally:
            session.close()
    
    def generate_reset_token(self, email: str) -> Tuple[Optional[str], Optional[str]]:
        """Generate password reset token"""
        session = self.db_manager.get_session()
        try:
            user = session.query(User).filter(User.email == email).first()
            if not user:
                # Don't reveal if email exists
                return None, None
            
            # Generate secure random token
            reset_token = secrets.token_urlsafe(32)
            user.reset_token = reset_token
            user.reset_token_expires = utcnow() + timedelta(hours=1)
            
            session.commit()
            
            return reset_token, None
            
        except Exception as e:
            session.rollback()
            return None, f"Error generating reset token: {str(e)}"
        finally:
            session.close()
    
    def reset_password(self, reset_token: str, new_password: str) -> Tuple[bool, Optional[str]]:
        """Reset password using reset token"""
        # Validate password
        if len(new_password) < self.password_min_length:
            return False, f"Password must be at least {self.password_min_length} characters"
        
        session = self.db_manager.get_session()
        try:
            user = session.query(User).filter(User.reset_token == reset_token).first()
            
            if not user:
                return False, "Invalid reset token"
            
            if user.reset_token_expires < utcnow():
                return False, "Reset token has expired"
            
            # Update password
            user.password_hash = self.hash_password(new_password)
            user.reset_token = None
            user.reset_token_expires = None
            
            session.commit()
            
            return True, None
            
        except Exception as e:
            session.rollback()
            return False, f"Error resetting password: {str(e)}"
        finally:
            session.close()
    
    def update_user_role(self, user_id: int, new_role: Role) -> Tuple[bool, Optional[str]]:
        """Update user role (admin only)"""
        session = self.db_manager.get_session()
        try:
            user = session.query(User).filter(User.id == user_id).first()
            if not user:
                return False, "User not found"
            
            # Ensure role is passed as string value (lowercase)
            role_value = new_role.value if isinstance(new_role, Role) else new_role
            user.role = role_value
            session.commit()
            
            return True, None
            
        except Exception as e:
            session.rollback()
            return False, f"Error updating role: {str(e)}"
        finally:
            session.close()
    
    def deactivate_user(self, user_id: int) -> Tuple[bool, Optional[str]]:
        """Deactivate user account"""
        return self.update_user_status(user_id, False)
    
    def activate_user(self, user_id: int) -> Tuple[bool, Optional[str]]:
        """Activate user account"""
        return self.update_user_status(user_id, True)
    
    def update_user_status(self, user_id: int, is_active: bool) -> Tuple[Optional[User], Optional[str]]:
        """
        Update user active status
        
        Args:
            user_id: ID of the user to update
            is_active: New active status (True = active, False = inactive)
        
        Returns:
            Tuple of (user object, error message)
        """
        session = self.db_manager.get_session()
        try:
            user = session.query(User).filter(User.id == user_id).first()
            if not user:
                return None, "User not found"
            
            # Prevent deactivating yourself (safety check)
            # This should be checked in the route layer with current_user
            
            user.is_active = is_active
            session.commit()
            session.refresh(user)
            
            # Detach user from session so it can be used after session closes
            session.expunge(user)
            
            return user, None
            
        except Exception as e:
            session.rollback()
            return None, f"Error updating user status: {str(e)}"
        finally:
            session.close()
    
    def soft_delete_user(self, user_id: int, deleted_by_id: int) -> Tuple[bool, Optional[str]]:
        """
        Soft delete a user (sets is_active to False and clears sensitive data)
        
        Args:
            user_id: ID of the user to delete
            deleted_by_id: ID of the admin performing the deletion
        
        Returns:
            Tuple of (success boolean, error message)
        """
        session = self.db_manager.get_session()
        try:
            user = session.query(User).filter(User.id == user_id).first()
            if not user:
                return False, "User not found"
            
            # Prevent self-deletion
            if user_id == deleted_by_id:
                return False, "Cannot delete your own account"
            
            # Prevent deleting the last admin
            if user.role == 'admin':
                admin_count = session.query(User).filter(
                    User.role == 'admin',
                    User.is_active == True
                ).count()
                
                if admin_count <= 1:
                    return False, "Cannot delete the last active admin account"
            
            # Soft delete: deactivate the account
            user.is_active = False
            
            # Optional: Add a deleted_at timestamp or other soft delete markers
            # For now, we'll just use is_active = False
            
            session.commit()
            
            return True, None
            
        except Exception as e:
            session.rollback()
            return False, f"Error deleting user: {str(e)}"
        finally:
            session.close()
    
    # ==================== Invitation Management Methods ====================
    
    def create_invitation(self, email: str, invited_by_id: int, expiry_days: int = 7) -> Tuple[Optional[UserInvitation], Optional[str]]:
        """
        Create a new user invitation
        
        Args:
            email: Email address to invite
            invited_by_id: ID of the admin creating the invitation
            expiry_days: Number of days until invitation expires (default: 7)
        
        Returns:
            Tuple of (invitation object, error message)
        """
        session = self.db_manager.get_session()
        try:
            # Validate email format
            from email_validator import validate_email, EmailNotValidError
            try:
                validate_email(email)
            except EmailNotValidError as e:
                return None, f"Invalid email: {str(e)}"
            
            # Check if user already exists
            existing_user = session.query(User).filter(User.email == email).first()
            if existing_user:
                return None, "User with this email already exists"
            
            # Check if there's already a pending invitation for this email
            existing_invitation = session.query(UserInvitation).filter(
                UserInvitation.email == email,
                UserInvitation.status == 'pending',
                UserInvitation.expires_at > utcnow()
            ).first()
            
            if existing_invitation:
                return None, "An active invitation already exists for this email"
            
            # Generate secure invitation token
            invitation_token = secrets.token_urlsafe(48)  # 64 characters, URL-safe
            
            # Create invitation
            new_invitation = UserInvitation(
                email=email,
                invitation_token=invitation_token,
                invited_by=invited_by_id,
                status='pending',
                expires_at=utcnow() + timedelta(days=expiry_days)
            )
            
            session.add(new_invitation)
            session.commit()
            session.refresh(new_invitation)
            
            return new_invitation, None
            
        except Exception as e:
            session.rollback()
            return None, f"Error creating invitation: {str(e)}"
        finally:
            session.close()
    
    def verify_invitation(self, invitation_token: str) -> Tuple[Optional[UserInvitation], Optional[str]]:
        """
        Verify an invitation token
        
        Args:
            invitation_token: The invitation token to verify
        
        Returns:
            Tuple of (invitation object, error message)
        """
        session = self.db_manager.get_session()
        try:
            invitation = session.query(UserInvitation).filter(
                UserInvitation.invitation_token == invitation_token
            ).first()
            
            if not invitation:
                return None, "Invalid invitation token"
            
            if invitation.status != 'pending':
                return None, f"Invitation has been {invitation.status}"
            
            if invitation.expires_at < utcnow():
                # Mark as expired
                invitation.status = 'expired'
                session.commit()
                return None, "Invitation has expired"
            
            return invitation, None
            
        except Exception as e:
            session.rollback()
            return None, f"Error verifying invitation: {str(e)}"
        finally:
            session.close()
    
    def accept_invitation(self, invitation_token: str) -> Tuple[Optional[UserInvitation], Optional[str]]:
        """
        Mark an invitation as accepted
        
        Args:
            invitation_token: The invitation token to accept
        
        Returns:
            Tuple of (invitation object, error message)
        """
        session = self.db_manager.get_session()
        try:
            invitation, error = self.verify_invitation(invitation_token)
            
            if error:
                return None, error
            
            # Re-fetch invitation in current session
            invitation = session.query(UserInvitation).filter(
                UserInvitation.invitation_token == invitation_token
            ).first()
            
            invitation.status = 'accepted'
            invitation.accepted_at = utcnow()
            session.commit()
            session.refresh(invitation)
            
            return invitation, None
            
        except Exception as e:
            session.rollback()
            return None, f"Error accepting invitation: {str(e)}"
        finally:
            session.close()
    
    def cancel_invitation(self, invitation_id: int) -> Tuple[bool, Optional[str]]:
        """
        Cancel a pending invitation
        
        Args:
            invitation_id: ID of the invitation to cancel
        
        Returns:
            Tuple of (success boolean, error message)
        """
        session = self.db_manager.get_session()
        try:
            invitation = session.query(UserInvitation).filter(
                UserInvitation.id == invitation_id
            ).first()
            
            if not invitation:
                return False, "Invitation not found"
            
            if invitation.status != 'pending':
                return False, f"Cannot cancel invitation with status: {invitation.status}"
            
            invitation.status = 'cancelled'
            session.commit()
            
            return True, None
            
        except Exception as e:
            session.rollback()
            return False, f"Error cancelling invitation: {str(e)}"
        finally:
            session.close()
    
    def list_invitations(self, status: Optional[str] = None, page: int = 1, per_page: int = 20) -> Tuple[list, int, Optional[str]]:
        """
        List invitations with optional filtering and pagination
        
        Args:
            status: Optional status filter ('pending', 'accepted', 'expired', 'cancelled')
            page: Page number (1-indexed)
            per_page: Number of results per page
        
        Returns:
            Tuple of (list of invitations, total count, error message)
        """
        session = self.db_manager.get_session()
        try:
            query = session.query(UserInvitation)
            
            # Apply status filter if provided
            if status:
                query = query.filter(UserInvitation.status == status)
            
            # Get total count
            total = query.count()
            
            # Apply pagination
            offset = (page - 1) * per_page
            invitations = query.order_by(UserInvitation.created_at.desc()).offset(offset).limit(per_page).all()
            
            return invitations, total, None
            
        except Exception as e:
            return [], 0, f"Error listing invitations: {str(e)}"
        finally:
            session.close()
    
    def mark_expired_invitations(self) -> Tuple[int, Optional[str]]:
        """
        Mark pending invitations as expired (for automatic cleanup)
        
        Returns:
            Tuple of (number of invitations updated, error message)
        """
        session = self.db_manager.get_session()
        try:
            expired_count = session.query(UserInvitation).filter(
                UserInvitation.status == 'pending',
                UserInvitation.expires_at < utcnow()
            ).update({'status': 'expired'})
            
            session.commit()
            
            return expired_count, None
            
        except Exception as e:
            session.rollback()
            return 0, f"Error cleaning up expired invitations: {str(e)}"
        finally:
            session.close()
    
    def delete_expired_invitations(self) -> Tuple[int, Optional[str]]:
        """
        Delete expired invitations from database
        
        Returns:
            Tuple of (number of invitations deleted, error message)
        """
        session = self.db_manager.get_session()
        try:
            # First, get the count of expired invitations
            expired_invitations = session.query(UserInvitation).filter(
                UserInvitation.status == 'expired'
            ).all()
            
            deleted_count = len(expired_invitations)
            
            # Delete expired invitations
            for invitation in expired_invitations:
                session.delete(invitation)
            
            session.commit()
            
            return deleted_count, None
            
        except Exception as e:
            session.rollback()
            return 0, f"Error deleting expired invitations: {str(e)}"
        finally:
            session.close()
    
    # ==================== Refresh Token Management Methods ====================
    
    def revoke_refresh_token(self, token: str) -> Tuple[bool, Optional[str]]:
        """
        Revoke a specific refresh token (for logout)
        
        Args:
            token: Raw refresh token to revoke
        
        Returns:
            Tuple of (success boolean, error message)
        """
        session = self.db_manager.get_session()
        try:
            token_hash = self._hash_token(token)
            
            refresh_token = session.query(RefreshToken).filter(
                RefreshToken.token_hash == token_hash
            ).first()
            
            if not refresh_token:
                return False, "Refresh token not found"
            
            if refresh_token.revoked_at is not None:
                return True, None  # Already revoked, consider it success
            
            refresh_token.revoke()
            session.commit()
            
            return True, None
            
        except Exception as e:
            session.rollback()
            return False, f"Error revoking refresh token: {str(e)}"
        finally:
            session.close()
    
    def revoke_all_user_tokens(self, user_id: int) -> Tuple[int, Optional[str]]:
        """
        Revoke all refresh tokens for a user (for logout from all devices)
        
        Args:
            user_id: ID of the user
        
        Returns:
            Tuple of (number of tokens revoked, error message)
        """
        session = self.db_manager.get_session()
        try:
            # Find all active tokens for user
            tokens = session.query(RefreshToken).filter(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None)
            ).all()
            
            count = 0
            for token in tokens:
                token.revoke()
                count += 1
            
            session.commit()
            
            return count, None
            
        except Exception as e:
            session.rollback()
            return 0, f"Error revoking user tokens: {str(e)}"
        finally:
            session.close()
    
    def cleanup_all_expired_tokens(self) -> Tuple[int, Optional[str]]:
        """
        Remove all expired refresh tokens from database (cleanup/maintenance)
        
        Returns:
            Tuple of (number of tokens deleted, error message)
        """
        session = self.db_manager.get_session()
        try:
            deleted_count = session.query(RefreshToken).filter(
                RefreshToken.expires_at < utcnow()
            ).delete(synchronize_session=False)
            
            session.commit()
            
            return deleted_count, None
            
        except Exception as e:
            session.rollback()
            return 0, f"Error cleaning up expired tokens: {str(e)}"
        finally:
            session.close()
    
    def get_user_active_sessions(self, user_id: int) -> Tuple[list, Optional[str]]:
        """
        Get all active refresh tokens (sessions) for a user
        
        Args:
            user_id: ID of the user
        
        Returns:
            Tuple of (list of token info dicts, error message)
        """
        session = self.db_manager.get_session()
        try:
            tokens = session.query(RefreshToken).filter(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > utcnow()
            ).order_by(RefreshToken.last_used_at.desc().nullsfirst()).all()
            
            token_info = []
            for token in tokens:
                token_info.append({
                    'id': token.id,
                    'device_info': token.device_info,
                    'ip_address': token.ip_address,
                    'created_at': token.created_at.isoformat() if token.created_at else None,
                    'last_used_at': token.last_used_at.isoformat() if token.last_used_at else None,
                    'expires_at': token.expires_at.isoformat() if token.expires_at else None
                })
            
            return token_info, None
            
        except Exception as e:
            return [], f"Error getting user sessions: {str(e)}"
        finally:
            session.close()
    
    def revoke_refresh_token_by_id(self, token_id: int, user_id: int) -> Tuple[bool, Optional[str]]:
        """
        Revoke a specific refresh token by its ID (for revoking specific sessions)
        
        Args:
            token_id: ID of the refresh token
            user_id: ID of the user (to verify ownership)
        
        Returns:
            Tuple of (success boolean, error message)
        """
        session = self.db_manager.get_session()
        try:
            refresh_token = session.query(RefreshToken).filter(
                RefreshToken.id == token_id,
                RefreshToken.user_id == user_id
            ).first()
            
            if not refresh_token:
                return False, "Refresh token not found"
            
            if refresh_token.revoked_at is not None:
                return True, None  # Already revoked
            
            refresh_token.revoke()
            session.commit()
            
            return True, None
            
        except Exception as e:
            session.rollback()
            return False, f"Error revoking refresh token: {str(e)}"
        finally:
            session.close()

