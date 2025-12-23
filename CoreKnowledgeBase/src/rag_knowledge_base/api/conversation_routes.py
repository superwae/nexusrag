"""
Flask API routes for conversation management

Endpoints:
1) POST /conversations : Create a new conversation
2) GET /conversations : List user's conversations
3) GET /conversations/<id> : Get specific conversation details
4) GET /conversations/<id>/messages : Get all messages in a conversation
5) PATCH/PUT /conversations/<id> : Update conversation (title, archive)
6) DELETE /conversations/<id> : Delete a conversation
"""
import sys
from pathlib import Path
from datetime import datetime

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from flask import request, jsonify, g
from sqlalchemy import desc
from src.rag_knowledge_base.auth.middleware import require_auth, rate_limit
from src.rag_knowledge_base.auth.models import Conversation, ConversationMessage, MessageType
from src.rag_knowledge_base.auth.database import get_db_session


def register_conversation_routes(app):
    """Register conversation management routes"""

    @app.route('/conversations', methods=['POST'])
    @require_auth
    @rate_limit(custom_limits={'per_minute': 20, 'per_hour': 200})
    def create_conversation():
        """
        Create a new conversation

        Request body (optional):
        {
            "title": "My conversation about Azure VNets"  # Optional
        }

        Returns:
        {
            "id": 1,
            "user_id": 123,
            "title": "My conversation about Azure VNets",
            "created_at": "2025-11-09T10:00:00",
            "message_count": 0
        }
        """
        try:
            current_user = g.current_user
            data = request.json or {}
            title = data.get('title')

            # Create new conversation
            db = get_db_session()
            try:
                conversation = Conversation(
                    user_id=current_user.id,
                    title=title,
                    is_active=True,
                    message_count=0
                )
                db.add(conversation)
                db.commit()
                db.refresh(conversation)

                return jsonify(conversation.to_dict()), 201

            finally:
                db.close()

        except Exception as e:
            return jsonify({"error": f"Failed to create conversation: {str(e)}"}), 500


    @app.route('/conversations', methods=['GET'])
    @require_auth
    @rate_limit(custom_limits={'per_minute': 50, 'per_hour': 500})
    def list_conversations():
        """
        List user's conversations

        Query parameters:
        - page: Page number (default: 1)
        - per_page: Items per page (default: 20, max: 100)
        - include_archived: Include archived conversations (default: false)

        Returns:
        {
            "conversations": [...],
            "total": 50,
            "page": 1,
            "per_page": 20,
            "total_pages": 3
        }
        """
        try:
            current_user = g.current_user
            page = max(1, int(request.args.get('page', 1)))
            per_page = min(100, max(1, int(request.args.get('per_page', 20))))
            include_archived = request.args.get('include_archived', 'false').lower() == 'true'

            db = get_db_session()
            try:
                # Build query
                query = db.query(Conversation).filter(Conversation.user_id == current_user.id)

                if not include_archived:
                    query = query.filter(Conversation.is_active == True)

                # Order by last message time (most recent first)
                query = query.order_by(desc(Conversation.last_message_at), desc(Conversation.created_at))

                # Get total count
                total = query.count()

                # Paginate
                conversations = query.offset((page - 1) * per_page).limit(per_page).all()

                return jsonify({
                    "conversations": [conv.to_dict() for conv in conversations],
                    "total": total,
                    "page": page,
                    "per_page": per_page,
                    "total_pages": (total + per_page - 1) // per_page
                }), 200

            finally:
                db.close()

        except Exception as e:
            return jsonify({"error": f"Failed to list conversations: {str(e)}"}), 500


    @app.route('/conversations/<uuid:conversation_id>', methods=['GET'])
    @require_auth
    @rate_limit(custom_limits={'per_minute': 100, 'per_hour': 1000})
    def get_conversation(conversation_id):
        """
        Get specific conversation details

        Query parameters:
        - include_messages: Include all messages (default: false)

        Returns conversation object with optional messages
        """
        try:
            current_user = g.current_user
            include_messages = request.args.get('include_messages', 'false').lower() == 'true'

            db = get_db_session()
            try:
                conversation = db.query(Conversation).filter(
                    Conversation.id == conversation_id,
                    Conversation.user_id == current_user.id
                ).first()

                if not conversation:
                    return jsonify({"error": "Conversation not found"}), 404

                return jsonify(conversation.to_dict(include_messages=include_messages)), 200

            finally:
                db.close()

        except Exception as e:
            return jsonify({"error": f"Failed to get conversation: {str(e)}"}), 500


    @app.route('/conversations/<uuid:conversation_id>/messages', methods=['GET'])
    @require_auth
    @rate_limit(custom_limits={'per_minute': 100, 'per_hour': 1000})
    def get_conversation_messages(conversation_id):
        """
        Get all messages in a conversation

        Query parameters:
        - page: Page number (default: 1)
        - per_page: Messages per page (default: 50, max: 200)
        - since_sequence: Only get messages after this sequence number

        Returns:
        {
            "messages": [...],
            "conversation_id": 1,
            "total": 100,
            "page": 1,
            "per_page": 50
        }
        """
        try:
            current_user = g.current_user
            page = max(1, int(request.args.get('page', 1)))
            per_page = min(200, max(1, int(request.args.get('per_page', 50))))
            since_sequence = request.args.get('since_sequence', type=int)

            db = get_db_session()
            try:
                # Verify conversation belongs to user
                conversation = db.query(Conversation).filter(
                    Conversation.id == conversation_id,
                    Conversation.user_id == current_user.id
                ).first()

                if not conversation:
                    return jsonify({"error": "Conversation not found"}), 404

                # Build query for messages
                query = db.query(ConversationMessage).filter(
                    ConversationMessage.conversation_id == conversation_id
                )

                # Filter by sequence if requested
                if since_sequence is not None:
                    query = query.filter(ConversationMessage.sequence_number > since_sequence)

                # Order by sequence number
                query = query.order_by(ConversationMessage.sequence_number)

                # Get total count
                total = query.count()

                # Paginate
                messages = query.offset((page - 1) * per_page).limit(per_page).all()

                return jsonify({
                    "messages": [msg.to_dict() for msg in messages],
                    "conversation_id": conversation_id,
                    "total": total,
                    "page": page,
                    "per_page": per_page,
                    "total_pages": (total + per_page - 1) // per_page
                }), 200

            finally:
                db.close()

        except Exception as e:
            return jsonify({"error": f"Failed to get messages: {str(e)}"}), 500


    @app.route('/conversations/<uuid:conversation_id>', methods=['PATCH', 'PUT'])
    @require_auth
    @rate_limit(custom_limits={'per_minute': 30, 'per_hour': 300})
    def update_conversation(conversation_id):
        """
        Update conversation details

        Request body:
        {
            "title": "New title",  # Optional
            "archived": true       # Optional - archive/unarchive
        }

        Note: Supports both PATCH and PUT methods for better API compatibility
        """
        try:
            current_user = g.current_user
            data = request.json or {}

            db = get_db_session()
            try:
                conversation = db.query(Conversation).filter(
                    Conversation.id == conversation_id,
                    Conversation.user_id == current_user.id
                ).first()

                if not conversation:
                    return jsonify({"error": "Conversation not found"}), 404

                # Update title if provided
                if 'title' in data:
                    conversation.title = data['title']

                # Archive/unarchive if requested
                if 'archived' in data:
                    if data['archived']:
                        conversation.archive()
                    else:
                        conversation.is_active = True
                        conversation.archived_at = None

                conversation.updated_at = datetime.utcnow()
                db.commit()
                db.refresh(conversation)

                return jsonify({
                    'success': True,
                    'conversation': conversation.to_dict(),
                    'message': 'Conversation updated successfully'
                }), 200

            except Exception as e:
                db.rollback()
                raise
            finally:
                db.close()

        except Exception as e:
            return jsonify({"error": f"Failed to update conversation: {str(e)}"}), 500


    @app.route('/conversations/<uuid:conversation_id>', methods=['DELETE'])
    @require_auth
    @rate_limit(custom_limits={'per_minute': 20, 'per_hour': 100})
    def delete_conversation(conversation_id):
        """
        Delete a conversation and all its messages

        This is a hard delete - the conversation and all messages will be permanently removed.
        Consider using PATCH with archived=true for soft delete instead.
        """
        try:
            current_user = g.current_user

            db = get_db_session()
            try:
                conversation = db.query(Conversation).filter(
                    Conversation.id == conversation_id,
                    Conversation.user_id == current_user.id
                ).first()

                if not conversation:
                    return jsonify({"error": "Conversation not found"}), 404

                # Delete conversation (cascade will delete all messages)
                db.delete(conversation)
                db.commit()

                return jsonify({
                    "message": "Conversation deleted successfully",
                    "conversation_id": conversation_id
                }), 200

            finally:
                db.close()

        except Exception as e:
            return jsonify({"error": f"Failed to delete conversation: {str(e)}"}), 500
