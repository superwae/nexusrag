#!/usr/bin/env python3
"""
Reset all WhatsApp sessions and carts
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
from src.rag_knowledge_base.auth.models import WhatsAppSession, Cart, CartItem, Order, OrderItem, Payment

def reset_all():
    """Reset all sessions and carts"""
    db = get_db_session()
    try:
        # Delete all cart items
        cart_items_count = db.query(CartItem).count()
        db.query(CartItem).delete()
        print(f"✅ Deleted {cart_items_count} cart items")
        
        # Delete all carts
        carts_count = db.query(Cart).count()
        db.query(Cart).delete()
        print(f"✅ Deleted {carts_count} carts")
        
        # Delete all order items
        order_items_count = db.query(OrderItem).count()
        db.query(OrderItem).delete()
        print(f"✅ Deleted {order_items_count} order items")
        
        # Delete all orders
        orders_count = db.query(Order).count()
        db.query(Order).delete()
        print(f"✅ Deleted {orders_count} orders")
        
        # Delete all payments
        payments_count = db.query(Payment).count()
        db.query(Payment).delete()
        print(f"✅ Deleted {payments_count} payments")
        
        # Reset all sessions (clear context and reset to start node)
        sessions = db.query(WhatsAppSession).all()
        sessions_count = len(sessions)
        
        # Get default flow and start node
        from src.rag_knowledge_base.auth.models import WhatsAppFlow, WhatsAppFlowNode
        default_flow = db.query(WhatsAppFlow).filter(
            WhatsAppFlow.is_default == True
        ).first()
        if not default_flow:
            default_flow = db.query(WhatsAppFlow).first()
        
        start_node = None
        if default_flow:
            start_node = db.query(WhatsAppFlowNode).filter(
                WhatsAppFlowNode.flow_id == default_flow.id,
                WhatsAppFlowNode.is_start == True
            ).first()
        
        for session in sessions:
            session.context = {}
            if default_flow:
                session.current_flow_id = default_flow.id
            if start_node:
                session.current_node_id = start_node.id
            session.language = None
        
        db.commit()
        print(f"✅ Reset {sessions_count} sessions")
        
        print(f"\n✅ Successfully reset all sessions and carts!")
        print(f"   - {sessions_count} sessions reset to start")
        print(f"   - {carts_count} carts deleted")
        print(f"   - {cart_items_count} cart items deleted")
        print(f"   - {orders_count} orders deleted")
        print(f"   - {order_items_count} order items deleted")
        print(f"   - {payments_count} payments deleted")
        
    except Exception as e:
        print(f"❌ Error resetting: {e}")
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Reset all WhatsApp sessions and carts')
    parser.add_argument('--confirm', action='store_true', help='Confirm reset (required)')
    
    args = parser.parse_args()
    
    if not args.confirm:
        print("⚠️  This will delete ALL carts, orders, and reset ALL sessions!")
        print("   Run with --confirm to proceed")
        sys.exit(1)
    
    reset_all()


