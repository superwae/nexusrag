#!/usr/bin/env python3
"""
Check and manage WhatsApp sessions
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.auth.models import WhatsAppSession, WhatsAppFlowNode, WhatsAppFlow

def check_session(phone_number: str = None):
    """Check session status for a phone number or all sessions"""
    db = get_db_session()
    try:
        if phone_number:
            session = db.query(WhatsAppSession).filter(
                WhatsAppSession.phone_number == phone_number
            ).first()
            
            if not session:
                print(f"❌ No session found for {phone_number}")
                return
            
            print(f"\n📱 Session for {phone_number}:")
            print(f"   ID: {session.id}")
            print(f"   Current Flow ID: {session.current_flow_id}")
            print(f"   Current Node ID: {session.current_node_id}")
            print(f"   Language: {session.language}")
            print(f"   Last Activity: {session.last_activity_at}")
            print(f"   Created: {session.created_at}")
            print(f"   Updated: {session.updated_at}")
            
            if session.current_node_id:
                node = db.query(WhatsAppFlowNode).filter(
                    WhatsAppFlowNode.id == session.current_node_id
                ).first()
                if node:
                    print(f"\n📍 Current Node:")
                    print(f"   Key: {node.key}")
                    print(f"   Title: {node.title}")
                    print(f"   Type: {node.node_type}")
                    print(f"   Message: {node.message_template[:100]}..." if len(node.message_template) > 100 else f"   Message: {node.message_template}")
            
            if session.flow:
                print(f"\n🔄 Flow: {session.flow.name}")
            
            if session.context:
                print(f"\n📦 Context: {session.context}")
        else:
            sessions = db.query(WhatsAppSession).order_by(WhatsAppSession.updated_at.desc()).limit(10).all()
            print(f"\n📱 Found {len(sessions)} recent sessions:")
            for s in sessions:
                node_info = "N/A"
                if s.current_node_id:
                    node = db.query(WhatsAppFlowNode).filter(WhatsAppFlowNode.id == s.current_node_id).first()
                    if node:
                        node_info = f"{node.key} ({node.node_type})"
                
                print(f"   {s.phone_number}: Node={node_info}, Last Activity={s.last_activity_at}")
    finally:
        db.close()

def reset_session(phone_number: str):
    """Reset a session to the start node"""
    db = get_db_session()
    try:
        session = db.query(WhatsAppSession).filter(
            WhatsAppSession.phone_number == phone_number
        ).first()
        
        if not session:
            print(f"❌ No session found for {phone_number}")
            return False
        
        # Get default flow and start node
        default_flow = db.query(WhatsAppFlow).filter(
            WhatsAppFlow.is_default == True
        ).first()
        if not default_flow:
            default_flow = db.query(WhatsAppFlow).first()
        
        if not default_flow:
            print("❌ No flow found in database")
            return False
        
        start_node = db.query(WhatsAppFlowNode).filter(
            WhatsAppFlowNode.flow_id == default_flow.id,
            WhatsAppFlowNode.is_start == True
        ).first()
        
        if not start_node:
            print("❌ No start node found")
            return False
        
        # Reset session
        session.current_flow_id = default_flow.id
        session.current_node_id = start_node.id
        session.context = {}
        from datetime import datetime, timezone
        session.last_activity_at = datetime.now(timezone.utc)
        db.commit()
        
        print(f"✅ Session reset for {phone_number}")
        print(f"   Flow: {default_flow.name}")
        print(f"   Start Node: {start_node.key} ({start_node.title})")
        return True
    except Exception as e:
        print(f"❌ Error resetting session: {e}")
        db.rollback()
        return False
    finally:
        db.close()

if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Check or reset WhatsApp sessions')
    parser.add_argument('action', choices=['check', 'reset'], help='Action to perform')
    parser.add_argument('--phone', help='Phone number (optional for check, required for reset)')
    
    args = parser.parse_args()
    
    if args.action == 'check':
        check_session(args.phone)
    elif args.action == 'reset':
        if not args.phone:
            print("❌ Phone number required for reset")
            sys.exit(1)
        reset_session(args.phone)


