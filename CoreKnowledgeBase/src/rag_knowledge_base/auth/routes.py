"""
Authentication routes for user registration, login, and password management
"""
from flask import request, jsonify, Blueprint
from .auth_service import AuthService
from .models import Role
from .middleware import require_auth, require_role
from .email_service import get_email_service
import os


# Create blueprint for auth routes
auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

# Initialize auth service
auth_service = AuthService()


@auth_bp.route('/register', methods=['POST'])
def register():
    """Register a new user with invitation token"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        invitation_token = data.get('invitation_token')
        username = data.get('username')
        password = data.get('password')
        
        # Validate required fields
        if not invitation_token:
            return jsonify({'error': 'Invitation token is required. Users can only register through admin invitation.'}), 400
        if not username:
            return jsonify({'error': 'Username is required'}), 400
        if not password:
            return jsonify({'error': 'Password is required'}), 400
        
        # Verify invitation token
        invitation, error = auth_service.verify_invitation(invitation_token)
        if error:
            return jsonify({'error': f'Invalid invitation: {error}'}), 400
        
        # Email comes from the invitation
        email = invitation.email
        
        # Create user (default role is USER)
        user, error = auth_service.create_user(username, email, password, Role.USER)
        
        if error:
            return jsonify({'error': error}), 400
        
        # Mark invitation as accepted
        auth_service.accept_invitation(invitation_token)
        
        # Get device info and IP address
        device_info = request.headers.get('User-Agent', 'Unknown')
        ip_address = request.remote_addr
        
        # Generate tokens
        access_token = auth_service.generate_access_token(user)
        refresh_token = auth_service.generate_refresh_token(user, device_info, ip_address)
        
        return jsonify({
            'message': 'User registered successfully',
            'user': user.to_dict(),
            'access_token': access_token,
            'refresh_token': refresh_token
        }), 201
        
    except Exception as e:
        return jsonify({'error': f'Registration failed: {str(e)}'}), 500


@auth_bp.route('/verify-invitation', methods=['POST'])
def verify_invitation():
    """Verify an invitation token"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        invitation_token = data.get('invitation_token')
        
        if not invitation_token:
            return jsonify({'error': 'Invitation token is required'}), 400
        
        # Verify invitation
        invitation, error = auth_service.verify_invitation(invitation_token)
        
        if error:
            return jsonify({'error': error, 'valid': False}), 400
        
        return jsonify({
            'valid': True,
            'email': invitation.email,
            'expires_at': invitation.expires_at.isoformat() if invitation.expires_at else None
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Verification failed: {str(e)}', 'valid': False}), 500


@auth_bp.route('/login', methods=['POST'])
def login():
    """User login"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        username = data.get('username')
        password = data.get('password')
        
        if not username:
            return jsonify({'error': 'Username or email is required'}), 400
        if not password:
            return jsonify({'error': 'Password is required'}), 400
        
        # Authenticate user
        user, error = auth_service.authenticate_user(username, password)
        
        if error:
            return jsonify({'error': error}), 401
        
        # Get device info and IP address
        device_info = request.headers.get('User-Agent', 'Unknown')
        ip_address = request.remote_addr
        
        # Generate tokens
        access_token = auth_service.generate_access_token(user)
        refresh_token = auth_service.generate_refresh_token(user, device_info, ip_address)
        
        return jsonify({
            'message': 'Login successful',
            'user': user.to_dict(),
            'access_token': access_token,
            'refresh_token': refresh_token
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Login failed: {str(e)}'}), 500


@auth_bp.route('/refresh', methods=['POST'])
def refresh():
    """Refresh access token using refresh token"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        refresh_token = data.get('refresh_token')
        
        if not refresh_token:
            return jsonify({'error': 'Refresh token is required'}), 400
        
        # Verify refresh token against database
        user, error = auth_service.verify_refresh_token(refresh_token)
        
        if error:
            return jsonify({'error': error}), 401
        
        # Generate new access token
        new_access_token = auth_service.generate_access_token(user)
        
        return jsonify({
            'message': 'Token refreshed successfully',
            'access_token': new_access_token
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Token refresh failed: {str(e)}'}), 500


@auth_bp.route('/logout', methods=['POST'])
def logout():
    """Logout by revoking the current refresh token"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        refresh_token = data.get('refresh_token')
        
        if not refresh_token:
            return jsonify({'error': 'Refresh token is required'}), 400
        
        # Revoke the refresh token
        success, error = auth_service.revoke_refresh_token(refresh_token)
        
        if not success:
            # Still return success to avoid information leakage
            return jsonify({'message': 'Logged out successfully'}), 200
        
        return jsonify({'message': 'Logged out successfully'}), 200
        
    except Exception as e:
        # Still return success to avoid information leakage
        return jsonify({'message': 'Logged out successfully'}), 200


@auth_bp.route('/logout-all', methods=['POST'])
@require_auth
def logout_all():
    """Logout from all devices by revoking all refresh tokens"""
    try:
        from flask import g
        
        user = g.current_user
        
        # Revoke all refresh tokens for the user
        count, error = auth_service.revoke_all_user_tokens(user.id)
        
        if error:
            return jsonify({'error': error}), 500
        
        return jsonify({
            'message': f'Logged out from all devices successfully',
            'sessions_revoked': count
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Logout failed: {str(e)}'}), 500


@auth_bp.route('/sessions', methods=['GET'])
@require_auth
def get_sessions():
    """Get all active sessions (refresh tokens) for the current user"""
    try:
        from flask import g
        
        user = g.current_user
        
        sessions, error = auth_service.get_user_active_sessions(user.id)
        
        if error:
            return jsonify({'error': error}), 500
        
        return jsonify({
            'sessions': sessions,
            'count': len(sessions)
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to get sessions: {str(e)}'}), 500


@auth_bp.route('/sessions/<int:session_id>', methods=['DELETE'])
@require_auth
def revoke_session(session_id):
    """Revoke a specific session (refresh token) by ID"""
    try:
        from flask import g
        
        user = g.current_user
        
        success, error = auth_service.revoke_refresh_token_by_id(session_id, user.id)
        
        if not success:
            return jsonify({'error': error}), 400
        
        return jsonify({'message': 'Session revoked successfully'}), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to revoke session: {str(e)}'}), 500


@auth_bp.route('/forgot-password', methods=['POST'])
def forgot_password():
    """Request password reset"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        email = data.get('email')
        
        if not email:
            return jsonify({'error': 'Email is required'}), 400
        
        # Generate reset token
        reset_token, error = auth_service.generate_reset_token(email)
        
        # Send password reset email if token was generated
        if reset_token:
            email_service = get_email_service()
            
            # Get user to include username in email
            from .database import get_db_manager
            from .models import User
            session = get_db_manager().get_session()
            try:
                user = session.query(User).filter(User.email == email).first()
                username = user.username if user else "User"
            finally:
                session.close()
            
            if email_service.is_configured:
                # Send actual email via SendGrid
                email_sent, email_error = email_service.send_password_reset_email(
                    to_email=email,
                    reset_token=reset_token,
                    username=username
                )
                
                # Always return generic message for security
                return jsonify({
                    'message': 'If the email exists, a password reset link has been sent'
                }), 200
            else:
                # Development mode - return token in response
                return jsonify({
                    'message': 'Password reset email sent (dev mode)',
                    'reset_token': reset_token,
                    'note': 'In production, this token would be sent via email'
                }), 200
        else:
            # Always return success to avoid email enumeration
            return jsonify({
                'message': 'If the email exists, a password reset link has been sent'
            }), 200
        
    except Exception as e:
        # Still return success to avoid information leakage
        return jsonify({
            'message': 'If the email exists, a password reset link has been sent'
        }), 200


@auth_bp.route('/reset-password', methods=['POST'])
def reset_password():
    """Reset password using reset token"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        reset_token = data.get('reset_token')
        new_password = data.get('new_password')
        
        if not reset_token:
            return jsonify({'error': 'Reset token is required'}), 400
        if not new_password:
            return jsonify({'error': 'New password is required'}), 400
        
        # Reset password
        success, error = auth_service.reset_password(reset_token, new_password)
        
        if not success:
            return jsonify({'error': error}), 400
        
        return jsonify({
            'message': 'Password reset successfully'
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Password reset failed: {str(e)}'}), 500


@auth_bp.route('/me', methods=['GET'])
@require_auth
def get_current_user():
    """Get current authenticated user info"""
    from flask import g
    
    user = g.current_user
    return jsonify({
        'user': user.to_dict()
    }), 200


@auth_bp.route('/change-password', methods=['POST'])
@require_auth
def change_password():
    """Change password for authenticated user"""
    try:
        from flask import g
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        current_password = data.get('current_password')
        new_password = data.get('new_password')
        
        if not current_password:
            return jsonify({'error': 'Current password is required'}), 400
        if not new_password:
            return jsonify({'error': 'New password is required'}), 400
        
        user = g.current_user
        
        # Verify current password
        if not auth_service.verify_password(current_password, user.password_hash):
            return jsonify({'error': 'Current password is incorrect'}), 401
        
        # Validate new password
        if len(new_password) < auth_service.password_min_length:
            return jsonify({
                'error': f'Password must be at least {auth_service.password_min_length} characters'
            }), 400
        
        # Update password
        from .database import get_db_manager
        session = get_db_manager().get_session()
        try:
            user.password_hash = auth_service.hash_password(new_password)
            session.add(user)
            session.commit()
            
            return jsonify({
                'message': 'Password changed successfully'
            }), 200
        finally:
            session.close()
        
    except Exception as e:
        return jsonify({'error': f'Password change failed: {str(e)}'}), 500


@auth_bp.route('/users', methods=['GET'])
@require_role([Role.ADMIN])
def list_users():
    """List all users with pagination and filtering (admin only)"""
    try:
        # Get query parameters
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        role = request.args.get('role', None, type=str)
        is_active = request.args.get('is_active', None, type=str)
        search = request.args.get('search', None, type=str)
        
        # Validate per_page
        if per_page > 100:
            per_page = 100
        if per_page < 1:
            per_page = 20
        
        # Convert is_active to boolean
        is_active_bool = None
        if is_active:
            is_active_bool = is_active.lower() in ['true', '1', 'yes']
        
        # Get users
        users, total, error = auth_service.list_users(
            role=role,
            is_active=is_active_bool,
            search=search,
            page=page,
            per_page=per_page
        )
        
        if error:
            return jsonify({'error': error}), 500
        
        # Calculate pagination metadata
        total_pages = (total + per_page - 1) // per_page
        
        return jsonify({
            'users': [user.to_dict() for user in users],
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'total_pages': total_pages,
                'has_next': page < total_pages,
                'has_prev': page > 1
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to list users: {str(e)}'}), 500


@auth_bp.route('/users/<int:user_id>/role', methods=['PUT'])
@require_role([Role.ADMIN])
def update_user_role(user_id):
    """Update user role (admin only)"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        role_str = data.get('role')
        
        if not role_str:
            return jsonify({'error': 'Role is required'}), 400
        
        try:
            new_role = Role(role_str)
        except ValueError:
            return jsonify({
                'error': f'Invalid role: {role_str}',
                'valid_roles': [r.value for r in Role]
            }), 400
        
        success, error = auth_service.update_user_role(user_id, new_role)
        
        if not success:
            return jsonify({'error': error}), 400
        
        return jsonify({
            'message': 'User role updated successfully'
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to update role: {str(e)}'}), 500


@auth_bp.route('/users/<int:user_id>/deactivate', methods=['POST'])
@require_role([Role.ADMIN])
def deactivate_user(user_id):
    """Deactivate user account (admin only) - DEPRECATED: Use PUT /users/{id}/status instead"""
    try:
        from flask import g
        
        # Prevent self-deactivation
        if g.current_user.id == user_id:
            return jsonify({'error': 'Cannot deactivate your own account'}), 400
        
        user, error = auth_service.update_user_status(user_id, False)
        
        if error:
            return jsonify({'error': error}), 400
        
        return jsonify({
            'message': 'User deactivated successfully',
            'user': user.to_dict()
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to deactivate user: {str(e)}'}), 500


@auth_bp.route('/admin/users/<int:user_id>/status', methods=['PUT'])
@require_role([Role.ADMIN])
def update_user_status(user_id):
    """Update user active status (admin only)"""
    try:
        from flask import g
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        is_active = data.get('is_active')
        
        if is_active is None:
            return jsonify({'error': 'is_active field is required'}), 400
        
        if not isinstance(is_active, bool):
            return jsonify({'error': 'is_active must be a boolean (true or false)'}), 400
        
        # Prevent self-deactivation
        if g.current_user.id == user_id and not is_active:
            return jsonify({'error': 'Cannot deactivate your own account'}), 400
        
        user, error = auth_service.update_user_status(user_id, is_active)
        
        if error:
            return jsonify({'error': error}), 400
        
        status_text = 'activated' if is_active else 'deactivated'
        return jsonify({
            'message': f'User {status_text} successfully',
            'user': user.to_dict()
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to update user status: {str(e)}'}), 500


@auth_bp.route('/admin/users/<int:user_id>', methods=['DELETE'])
@require_role([Role.ADMIN])
def delete_user(user_id):
    """Soft delete user account (admin only)"""
    try:
        from flask import g
        
        # Use the current admin's ID for audit trail
        admin_id = g.current_user.id
        
        success, error = auth_service.soft_delete_user(user_id, admin_id)
        
        if not success:
            return jsonify({'error': error}), 400
        
        return jsonify({
            'message': 'User deleted successfully'
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to delete user: {str(e)}'}), 500


# ==================== Admin Invitation Management Endpoints ====================

@auth_bp.route('/admin/invite', methods=['POST'])
@require_role([Role.ADMIN])
def invite_user():
    """Invite a new user by email (admin only)"""
    try:
        from flask import g
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        email = data.get('email')
        expiry_days = data.get('expiry_days', 7)
        
        if not email:
            return jsonify({'error': 'Email is required'}), 400
        
        # Validate expiry_days
        if not isinstance(expiry_days, int) or expiry_days < 1 or expiry_days > 30:
            expiry_days = 7
        
        # Get current admin user
        admin_user = g.current_user
        
        # Create invitation
        invitation, error = auth_service.create_invitation(email, admin_user.id, expiry_days)
        
        if error:
            return jsonify({'error': error}), 400
        
        # Generate invitation URL
        # In production, this should be your frontend URL
        base_url = os.getenv('FRONTEND_URL', request.host_url)
        # Ensure base_url ends with / for proper URL construction
        if not base_url.endswith('/'):
            base_url += '/'
        invitation_url = f"{base_url}auth/register?token={invitation.invitation_token}"
        
        # Send invitation email
        email_service = get_email_service()
        email_sent = False
        email_error = None
        
        if email_service.is_configured:
            # SendGrid is configured - send actual email
            email_sent, email_error = email_service.send_invitation_email(
                to_email=email,
                invitation_token=invitation.invitation_token,
                invited_by=admin_user.username
            )
        
        response_data = {
            'message': 'Invitation created successfully',
            'invitation': invitation.to_dict()
        }
        
        if email_sent:
            # Email sent successfully
            response_data['email_sent'] = True
            response_data['message'] = f'Invitation sent to {email} via email'
        else:
            # Development mode or email failed - include link in response
            response_data['invitation_url'] = invitation_url
            response_data['email_sent'] = False
            
            if email_error:
                response_data['email_error'] = email_error
                response_data['note'] = 'Email sending failed. Please share this link manually.'
            else:
                response_data['note'] = 'SendGrid not configured. Share this link with the user.'
        
        return jsonify(response_data), 201
        
    except Exception as e:
        return jsonify({'error': f'Failed to create invitation: {str(e)}'}), 500


@auth_bp.route('/admin/invitations', methods=['GET'])
@require_role([Role.ADMIN])
def list_invitations():
    """List all invitations with pagination and filtering (admin only)"""
    try:
        # Get query parameters
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        status = request.args.get('status', None, type=str)
        
        # Validate per_page
        if per_page > 100:
            per_page = 100
        if per_page < 1:
            per_page = 20
        
        # Validate status
        valid_statuses = ['pending', 'accepted', 'expired', 'cancelled']
        if status and status not in valid_statuses:
            return jsonify({
                'error': f'Invalid status: {status}',
                'valid_statuses': valid_statuses
            }), 400
        
        # Get invitations
        invitations, total, error = auth_service.list_invitations(
            status=status,
            page=page,
            per_page=per_page
        )
        
        if error:
            return jsonify({'error': error}), 500
        
        # Calculate pagination metadata
        total_pages = (total + per_page - 1) // per_page
        
        return jsonify({
            'invitations': [inv.to_dict() for inv in invitations],
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'total_pages': total_pages,
                'has_next': page < total_pages,
                'has_prev': page > 1
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to list invitations: {str(e)}'}), 500


@auth_bp.route('/admin/invitations/<int:invitation_id>/cancel', methods=['POST'])
@require_role([Role.ADMIN])
def cancel_invitation(invitation_id):
    """Cancel a pending invitation (admin only)"""
    try:
        success, error = auth_service.cancel_invitation(invitation_id)
        
        if not success:
            return jsonify({'error': error}), 400
        
        return jsonify({
            'message': 'Invitation cancelled successfully'
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to cancel invitation: {str(e)}'}), 500


@auth_bp.route('/admin/invitations/mark-expired', methods=['POST'])
@require_role([Role.ADMIN])
def mark_expired_invitations():
    """Mark pending invitations as expired (admin only)"""
    try:
        count, error = auth_service.mark_expired_invitations()
        
        if error:
            return jsonify({'error': error}), 500
        
        return jsonify({
            'message': f'Marked {count} invitation(s) as expired'
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to cleanup invitations: {str(e)}'}), 500


@auth_bp.route('/admin/invitations/delete-expired', methods=['POST'])
@require_role([Role.ADMIN])
def delete_expired_invitations():
    """Delete expired invitations from database (admin only)"""
    try:
        count, error = auth_service.delete_expired_invitations()
        
        if error:
            return jsonify({'error': error}), 500
        
        return jsonify({
            'message': f'Deleted {count} expired invitation(s)'
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to delete expired invitations: {str(e)}'}), 500


@auth_bp.route('/admin/tokens/cleanup', methods=['POST'])
@require_role([Role.ADMIN])
def cleanup_expired_tokens():
    """Remove expired refresh tokens from database (admin only)"""
    try:
        count, error = auth_service.cleanup_all_expired_tokens()
        
        if error:
            return jsonify({'error': error}), 500
        
        return jsonify({
            'message': f'Deleted {count} expired refresh token(s)'
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to cleanup tokens: {str(e)}'}), 500


def register_auth_routes(app):
    """Register authentication routes with Flask app"""
    app.register_blueprint(auth_bp)
    print("✅ Authentication routes registered")

