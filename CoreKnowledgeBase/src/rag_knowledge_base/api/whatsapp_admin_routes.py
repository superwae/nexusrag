"""
WhatsApp Admin API Routes

REST API endpoints for managing WhatsApp flows, nodes, and options.
Protected by admin authentication.
"""
import sys
from pathlib import Path
import logging
import time
from typing import Dict, Any, Optional
import re

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from flask import request, jsonify
from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.auth.models import (
    WhatsAppFlow, WhatsAppFlowNode, WhatsAppFlowOption, WhatsAppSession, Role
)
from src.rag_knowledge_base.auth.middleware import require_auth, require_role

logger = logging.getLogger(__name__)

def _slugify(value: str) -> str:
    """Generate a simple slug from provided value."""
    if not value:
        return ""
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9\s-]", "", value)
    value = re.sub(r"\s+", "-", value)
    value = re.sub(r"-{2,}", "-", value)
    return value[:255]

def _ensure_unique_node_key(db, flow_id: int, base_key: str) -> str:
    """Ensure node key is unique within a flow."""
    if not base_key:
        base_key = "node"
    key = base_key
    suffix = 1
    while db.query(WhatsAppFlowNode).filter(
        WhatsAppFlowNode.flow_id == flow_id,
        WhatsAppFlowNode.key == key
    ).first():
        key = f"{base_key}-{suffix}"
        suffix += 1
    return key


def register_whatsapp_admin_routes(app):
    """
    Register WhatsApp admin API routes for managing flows.
    
    Args:
        app: Flask application instance
    """
    
    # ============================================================================
    # Flow Management Endpoints
    # ============================================================================
    
    @app.route('/api/admin/whatsapp/flows', methods=['GET'])
    @require_auth
    @require_role([Role.ADMIN])
    def list_flows():
        """List all WhatsApp flows"""
        db = get_db_session()
        try:
            flows = db.query(WhatsAppFlow).order_by(WhatsAppFlow.created_at.desc()).all()
            return jsonify({
                "success": True,
                "flows": [flow.to_dict() for flow in flows]
            }), 200
        except Exception as e:
            logger.error(f"Error listing flows: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    @app.route('/api/admin/whatsapp/flows', methods=['POST'])
    @require_auth
    @require_role([Role.ADMIN])
    def create_flow():
        """Create a new WhatsApp flow"""
        db = get_db_session()
        try:
            data = request.get_json()
            
            # Validate required fields
            if not data.get('name'):
                return jsonify({
                    "success": False,
                    "error": "name is required"
                }), 400
            
            slug = data.get('slug') or _slugify(data['name'])
            if not slug:
                return jsonify({
                    "success": False,
                    "error": "Unable to generate identifier for this name"
                }), 400
            
            existing = db.query(WhatsAppFlow).filter(
                WhatsAppFlow.slug == slug
            ).first()
            if existing:
                return jsonify({
                    "success": False,
                    "error": f"Flow with identifier '{slug}' already exists"
                }), 400
            
            flow = WhatsAppFlow(
                name=data['name'],
                slug=slug,
                is_default=data.get('is_default', False),
                language=data.get('language', 'en')
            )
            
            if flow.is_default:
                db.query(WhatsAppFlow).update({WhatsAppFlow.is_default: False})
            
            db.add(flow)
            db.commit()
            db.refresh(flow)
            
            return jsonify({
                "success": True,
                "flow": flow.to_dict()
            }), 201
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error creating flow: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    @app.route('/api/admin/whatsapp/flows/<int:flow_id>', methods=['GET'])
    @require_auth
    @require_role([Role.ADMIN])
    def get_flow(flow_id: int):
        """Get a specific flow with its nodes"""
        db = get_db_session()
        try:
            flow = db.query(WhatsAppFlow).filter(WhatsAppFlow.id == flow_id).first()
            if not flow:
                return jsonify({
                    "success": False,
                    "error": "Flow not found"
                }), 404
            
            return jsonify({
                "success": True,
                "flow": flow.to_dict(include_nodes=True)
            }), 200
        except Exception as e:
            logger.error(f"Error getting flow: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    @app.route('/api/admin/whatsapp/flows/<int:flow_id>', methods=['PUT'])
    @require_auth
    @require_role([Role.ADMIN])
    def update_flow(flow_id: int):
        """Update a WhatsApp flow"""
        db = get_db_session()
        try:
            flow = db.query(WhatsAppFlow).filter(WhatsAppFlow.id == flow_id).first()
            if not flow:
                return jsonify({
                    "success": False,
                    "error": "Flow not found"
                }), 404
            
            data = request.get_json()
            
            # Update fields
            if 'name' in data and data['name']:
                flow.name = data['name']
                if not data.get('slug'):
                    data['slug'] = _slugify(data['name'])
            
            if data.get('slug'):
                new_slug = data['slug']
                if new_slug != flow.slug:
                    existing = db.query(WhatsAppFlow).filter(
                        WhatsAppFlow.slug == new_slug
                    ).first()
                    if existing:
                        return jsonify({
                            "success": False,
                            "error": f"Flow with identifier '{new_slug}' already exists"
                        }), 400
                    flow.slug = new_slug
            
            if 'is_default' in data:
                flow.is_default = data['is_default']
                if flow.is_default:
                    db.query(WhatsAppFlow).filter(
                        WhatsAppFlow.id != flow_id
                    ).update({WhatsAppFlow.is_default: False})
            
            if 'language' in data:
                flow.language = data['language']
            
            db.commit()
            db.refresh(flow)
            
            return jsonify({
                "success": True,
                "flow": flow.to_dict()
            }), 200
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error updating flow: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    @app.route('/api/admin/whatsapp/flows/<int:flow_id>', methods=['DELETE'])
    @require_auth
    @require_role([Role.ADMIN])
    def delete_flow(flow_id: int):
        """Delete a WhatsApp flow (cascades to nodes and options)"""
        db = get_db_session()
        try:
            flow = db.query(WhatsAppFlow).filter(WhatsAppFlow.id == flow_id).first()
            if not flow:
                return jsonify({
                    "success": False,
                    "error": "Flow not found"
                }), 404
            
            db.delete(flow)
            db.commit()
            
            return jsonify({
                "success": True,
                "message": "Flow deleted successfully"
            }), 200
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting flow: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    # ============================================================================
    # Node Management Endpoints
    # ============================================================================
    
    @app.route('/api/admin/whatsapp/flows/<int:flow_id>/nodes', methods=['GET'])
    @require_auth
    @require_role([Role.ADMIN])
    def list_nodes(flow_id: int):
        """List all nodes for a flow"""
        db = get_db_session()
        try:
            nodes = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.flow_id == flow_id
            ).order_by(WhatsAppFlowNode.created_at).all()
            
            return jsonify({
                "success": True,
                "nodes": [node.to_dict(include_options=True) for node in nodes]
            }), 200
        except Exception as e:
            logger.error(f"Error listing nodes: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    @app.route('/api/admin/whatsapp/flows/<int:flow_id>/nodes', methods=['POST'])
    @require_auth
    @require_role([Role.ADMIN])
    def create_node(flow_id: int):
        """Create a new node in a flow"""
        db = get_db_session()
        try:
            flow = db.query(WhatsAppFlow).filter(WhatsAppFlow.id == flow_id).first()
            if not flow:
                return jsonify({
                    "success": False,
                    "error": "Flow not found"
                }), 404
            
            data = request.get_json()
            
            if not data.get('message_template') or not data.get('node_type'):
                return jsonify({
                    "success": False,
                    "error": "message_template and node_type are required"
                }), 400
            
            provided_key = data.get('key')
            key_base = _slugify(provided_key or data.get('title') or "")
            if not key_base:
                key_base = "node"
            key = _ensure_unique_node_key(db, flow_id, key_base)
            
            node = WhatsAppFlowNode(
                flow_id=flow_id,
                key=key,
                title=data.get('title'),
                message_template=data['message_template'],
                is_start=data.get('is_start', False),
                node_type=data['node_type'],
                node_metadata=data.get('metadata')
            )
            
            if node.is_start:
                db.query(WhatsAppFlowNode).filter(
                    WhatsAppFlowNode.flow_id == flow_id,
                    WhatsAppFlowNode.id != node.id
                ).update({WhatsAppFlowNode.is_start: False})
            
            db.add(node)
            db.commit()
            db.refresh(node)
            
            return jsonify({
                "success": True,
                "node": node.to_dict()
            }), 201
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error creating node: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    @app.route('/api/admin/whatsapp/nodes/<int:node_id>', methods=['PUT'])
    @require_auth
    @require_role([Role.ADMIN])
    def update_node(node_id: int):
        """Update a node"""
        db = get_db_session()
        try:
            node = db.query(WhatsAppFlowNode).filter(WhatsAppFlowNode.id == node_id).first()
            if not node:
                return jsonify({
                    "success": False,
                    "error": "Node not found"
                }), 404
            
            data = request.get_json()
            
            # Update fields
            if 'key' in data:
                # Check if new key conflicts
                if data['key'] != node.key:
                    existing = db.query(WhatsAppFlowNode).filter(
                        WhatsAppFlowNode.flow_id == node.flow_id,
                        WhatsAppFlowNode.key == data['key']
                    ).first()
                    if existing:
                        return jsonify({
                            "success": False,
                            "error": f"Node with key '{data['key']}' already exists in this flow"
                        }), 400
                node.key = data['key']
            if 'title' in data:
                node.title = data['title']
            if 'message_template' in data:
                node.message_template = data['message_template']
            if 'is_start' in data:
                node.is_start = data['is_start']
                if node.is_start:
                    db.query(WhatsAppFlowNode).where(
                        WhatsAppFlowNode.flow_id == node.flow_id,
                        WhatsAppFlowNode.id != node.id
                    ).update({WhatsAppFlowNode.is_start: False})
            if 'node_type' in data:
                node.node_type = data['node_type']
            if 'metadata' in data:
                node.node_metadata = data['metadata']

            db.commit()
            db.refresh(node)
            
            return jsonify({
                "success": True,
                "node": node.to_dict(include_options=True)
            }), 200
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error updating node: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    @app.route('/api/admin/whatsapp/nodes/<int:node_id>', methods=['DELETE'])
    @require_auth
    @require_role([Role.ADMIN])
    def delete_node(node_id: int):
        """Delete a node (cascades to options)"""
        db = get_db_session()
        try:
            node = db.query(WhatsAppFlowNode).filter(WhatsAppFlowNode.id == node_id).first()
            if not node:
                return jsonify({
                    "success": False,
                    "error": "Node not found"
                }), 404
            
            db.delete(node)
            db.commit()
            
            return jsonify({
                "success": True,
                "message": "Node deleted successfully"
            }), 200
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting node: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    # ============================================================================
    # Option Management Endpoints
    # ============================================================================
    
    @app.route('/api/admin/whatsapp/nodes/<int:node_id>/options', methods=['POST'])
    @require_auth
    @require_role([Role.ADMIN])
    def create_option(node_id: int):
        """Create a new option for a node"""
        db = get_db_session()
        try:
            # Verify node exists
            node = db.query(WhatsAppFlowNode).filter(WhatsAppFlowNode.id == node_id).first()
            if not node:
                return jsonify({
                    "success": False,
                    "error": "Node not found"
                }), 404
            
            data = request.get_json()
            
            if not data.get('label'):
                return jsonify({
                    "success": False,
                    "error": "label is required"
                }), 400
            
            command_key = data.get('command_key') or _slugify(data['label']).upper()
            if not command_key:
                command_key = f"OPTION_{node_id}_{int(time.time())}"
            
            option = WhatsAppFlowOption(
                node_id=node_id,
                label=data['label'],
                command_key=command_key,
                display_order=data.get('display_order', 0),
                next_node_id=data.get('next_node_id'),
                option_metadata=data.get('metadata')
            )
            
            db.add(option)
            db.commit()
            db.refresh(option)
            
            return jsonify({
                "success": True,
                "option": option.to_dict()
            }), 201
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error creating option: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    @app.route('/api/admin/whatsapp/options/<int:option_id>', methods=['PUT'])
    @require_auth
    @require_role([Role.ADMIN])
    def update_option(option_id: int):
        """Update an option"""
        db = get_db_session()
        try:
            option = db.query(WhatsAppFlowOption).filter(WhatsAppFlowOption.id == option_id).first()
            if not option:
                return jsonify({
                    "success": False,
                    "error": "Option not found"
                }), 404
            
            data = request.get_json()
            
            # Update fields
            if 'label' in data and data['label']:
                option.label = data['label']
                if not data.get('command_key'):
                    option.command_key = _slugify(data['label']).upper()
            if 'command_key' in data and data['command_key']:
                option.command_key = data['command_key']
            if 'display_order' in data:
                option.display_order = data['display_order']
            if 'next_node_id' in data:
                option.next_node_id = data['next_node_id']
            if 'metadata' in data:
                option.option_metadata = data['metadata']
            
            db.commit()
            db.refresh(option)
            
            return jsonify({
                "success": True,
                "option": option.to_dict()
            }), 200
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error updating option: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    @app.route('/api/admin/whatsapp/options/<int:option_id>', methods=['DELETE'])
    @require_auth
    @require_role([Role.ADMIN])
    def delete_option(option_id: int):
        """Delete an option"""
        db = get_db_session()
        try:
            option = db.query(WhatsAppFlowOption).filter(WhatsAppFlowOption.id == option_id).first()
            if not option:
                return jsonify({
                    "success": False,
                    "error": "Option not found"
                }), 404
            
            db.delete(option)
            db.commit()
            
            return jsonify({
                "success": True,
                "message": "Option deleted successfully"
            }), 200
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting option: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()

    # ============================================================================
    # Session Monitoring Endpoints
    # ============================================================================

    @app.route('/api/admin/whatsapp/sessions', methods=['GET'])
    @require_auth
    @require_role([Role.ADMIN])
    def list_sessions():
        """List WhatsApp sessions with current flow/node context."""
        db = get_db_session()
        try:
            sessions = db.query(WhatsAppSession).order_by(WhatsAppSession.updated_at.desc()).all()
            payload = []
            for session in sessions:
                session_dict = session.to_dict()
                session_dict['flow'] = session.flow.to_dict(include_nodes=False) if session.flow else None
                node_dict = session.current_node.to_dict(include_options=False) if session.current_node else None
                session_dict['current_node'] = node_dict
                payload.append(session_dict)
            
            return jsonify({
                "success": True,
                "sessions": payload
            }), 200
        except Exception as e:
            logger.error(f"Error listing sessions: {e}", exc_info=True)
            return jsonify({"success": False, "error": str(e)}), 500
        finally:
            db.close()
    
    logger.info("WhatsApp admin API routes registered")


