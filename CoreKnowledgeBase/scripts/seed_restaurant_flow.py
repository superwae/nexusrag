"""
Seed database with restaurant WhatsApp flow for showcase.

This script:
1. Deletes existing test flows/nodes/options
2. Creates a proper restaurant flow with:
   - Welcome/Start node
   - Menu browsing
   - Order placement
   - Order tracking
   - FAQ/Questions (RAG)
   - Contact/Support
"""
import sys
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
project_root = Path(__file__).parent.parent
env_path = project_root / '.env'
if env_path.exists():
    load_dotenv(env_path)
    print(f"✓ Loaded .env from {env_path}")
else:
    print(f"⚠️  .env file not found at {env_path}, using environment variables")

# Add project root to Python path
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from datetime import datetime, timezone
from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.auth.models import (
    WhatsAppFlow, WhatsAppFlowNode, WhatsAppFlowOption
)

def seed_restaurant_flow():
    """Seed database with restaurant flow."""
    db = get_db_session()
    
    try:
        # Delete existing flows (cascade will delete nodes and options)
        print("🗑️  Deleting existing flows...")
        existing_flows = db.query(WhatsAppFlow).all()
        for flow in existing_flows:
            db.delete(flow)
        db.commit()
        print(f"✓ Deleted {len(existing_flows)} existing flows")
        
        # Create main restaurant flow
        print("\n🍽️  Creating restaurant flow...")
        restaurant_flow = WhatsAppFlow(
            name="Restaurant Ordering Flow",
            slug="restaurant-main",
            is_default=True,
            language="en",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc)
        )
        db.add(restaurant_flow)
        db.flush()  # Get the ID
        
        # Node 1: Welcome/Start Node
        print("  Creating welcome node...")
        welcome_node = WhatsAppFlowNode(
            flow_id=restaurant_flow.id,
            key="welcome",
            title="Welcome",
            message_template="🍽️ Welcome to NexusRestaurant!\n\nWe're here to help you:\n• Browse our menu\n• Place an order\n• Track your order\n• Ask questions\n\nHow can we assist you today?",
            is_start=True,
            node_type="MENU",
            node_metadata={},
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc)
        )
        db.add(welcome_node)
        db.flush()
        
        # Node 2: Menu Browser
        print("  Creating menu browser node...")
        menu_node = WhatsAppFlowNode(
            flow_id=restaurant_flow.id,
            key="menu",
            title="Menu",
            message_template="📋 Our Menu\n\n🍕 Pizzas\n🍔 Burgers\n🍝 Pasta\n🥗 Salads\n🍗 Chicken\n🥤 Drinks\n\nWhat would you like to see?",
            is_start=False,
            node_type="MENU",
            node_metadata={},
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc)
        )
        db.add(menu_node)
        db.flush()
        
        # Node 3: Pizza Menu
        print("  Creating pizza menu node...")
        pizza_node = WhatsAppFlowNode(
            flow_id=restaurant_flow.id,
            key="pizza-menu",
            title="Pizza Menu",
            message_template="🍕 Pizza Menu\n\n1. Margherita - $12\n   Classic tomato, mozzarella, basil\n\n2. Pepperoni - $14\n   Tomato, mozzarella, pepperoni\n\n3. Hawaiian - $15\n   Tomato, mozzarella, ham, pineapple\n\n4. Vegetarian - $13\n   Tomato, mozzarella, bell peppers, mushrooms, olives\n\nWould you like to order one?",
            is_start=False,
            node_type="MENU",
            node_metadata={},
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc)
        )
        db.add(pizza_node)
        db.flush()
        
        # Node 4: Order Confirmation
        print("  Creating order confirmation node...")
        order_node = WhatsAppFlowNode(
            flow_id=restaurant_flow.id,
            key="order",
            title="Place Order",
            message_template="🛒 Place Your Order\n\nPlease tell us what you'd like to order and we'll confirm the details.",
            is_start=False,
            node_type="MENU",
            node_metadata={},
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc)
        )
        db.add(order_node)
        db.flush()
        
        # Node 5: Order Tracking
        print("  Creating order tracking node...")
        tracking_node = WhatsAppFlowNode(
            flow_id=restaurant_flow.id,
            key="track-order",
            title="Track Order",
            message_template="📦 Track Your Order\n\nPlease provide your order number and we'll check the status for you.",
            is_start=False,
            node_type="MENU",
            node_metadata={},
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc)
        )
        db.add(tracking_node)
        db.flush()
        
        # Node 6: FAQ/Questions (RAG-enabled)
        print("  Creating FAQ node...")
        faq_node = WhatsAppFlowNode(
            flow_id=restaurant_flow.id,
            key="faq",
            title="FAQ",
            message_template="❓ Frequently Asked Questions\n\nAsk me anything about our restaurant, menu items, ingredients, opening hours, delivery options, or anything else!",
            is_start=False,
            node_type="MENU",
            node_metadata={},
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc)
        )
        db.add(faq_node)
        db.flush()
        
        # Node 7: Contact/Support
        print("  Creating contact node...")
        contact_node = WhatsAppFlowNode(
            flow_id=restaurant_flow.id,
            key="contact",
            title="Contact",
            message_template="📞 Contact Us\n\n📍 Address: 123 Main Street, City\n📱 Phone: +1 (555) 123-4567\n🕐 Hours: Mon-Sun 11am-10pm\n📧 Email: info@nexusrestaurant.com\n\nWe're here to help!",
            is_start=False,
            node_type="END",
            node_metadata={},
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc)
        )
        db.add(contact_node)
        db.flush()
        
        # Options for Welcome Node
        print("\n  Creating options...")
        welcome_options = [
            WhatsAppFlowOption(
                node_id=welcome_node.id,
                label="View Menu",
                command_key="MENU",
                display_order=1,
                next_node_id=menu_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            ),
            WhatsAppFlowOption(
                node_id=welcome_node.id,
                label="Place Order",
                command_key="ORDER",
                display_order=2,
                next_node_id=order_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            ),
            WhatsAppFlowOption(
                node_id=welcome_node.id,
                label="Track Order",
                command_key="TRACK",
                display_order=3,
                next_node_id=tracking_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            ),
            WhatsAppFlowOption(
                node_id=welcome_node.id,
                label="Ask Question",
                command_key="FAQ",
                display_order=4,
                next_node_id=faq_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            ),
            WhatsAppFlowOption(
                node_id=welcome_node.id,
                label="Contact Us",
                command_key="CONTACT",
                display_order=5,
                next_node_id=contact_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
        ]
        for opt in welcome_options:
            db.add(opt)
        
        # Options for Menu Node
        menu_options = [
            WhatsAppFlowOption(
                node_id=menu_node.id,
                label="Pizzas",
                command_key="PIZZA",
                display_order=1,
                next_node_id=pizza_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            ),
            WhatsAppFlowOption(
                node_id=menu_node.id,
                label="Burgers",
                command_key="BURGER",
                display_order=2,
                next_node_id=None,  # Not implemented yet
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            ),
            WhatsAppFlowOption(
                node_id=menu_node.id,
                label="Pasta",
                command_key="PASTA",
                display_order=3,
                next_node_id=None,  # Not implemented yet
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
        ]
        for opt in menu_options:
            db.add(opt)
        
        # Options for Pizza Menu Node
        pizza_options = [
            WhatsAppFlowOption(
                node_id=pizza_node.id,
                label="Order Margherita",
                command_key="ORDER_MARGHERITA",
                display_order=1,
                next_node_id=order_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            ),
            WhatsAppFlowOption(
                node_id=pizza_node.id,
                label="Order Pepperoni",
                command_key="ORDER_PEPPERONI",
                display_order=2,
                next_node_id=order_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            ),
            WhatsAppFlowOption(
                node_id=pizza_node.id,
                label="Order Hawaiian",
                command_key="ORDER_HAWAIIAN",
                display_order=3,
                next_node_id=order_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
        ]
        for opt in pizza_options:
            db.add(opt)
        
        # Options for Order Node (back to menu)
        order_options = [
            WhatsAppFlowOption(
                node_id=order_node.id,
                label="Browse Menu",
                command_key="MENU",
                display_order=1,
                next_node_id=menu_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
        ]
        for opt in order_options:
            db.add(opt)
        
        # Options for Tracking Node (back to menu)
        tracking_options = [
            WhatsAppFlowOption(
                node_id=tracking_node.id,
                label="Browse Menu",
                command_key="MENU",
                display_order=1,
                next_node_id=menu_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
        ]
        for opt in tracking_options:
            db.add(opt)
        
        # Options for FAQ Node (back to menu)
        faq_options = [
            WhatsAppFlowOption(
                node_id=faq_node.id,
                label="Browse Menu",
                command_key="MENU",
                display_order=1,
                next_node_id=menu_node.id,
                option_metadata={},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
        ]
        for opt in faq_options:
            db.add(opt)
        
        # Commit all changes
        db.commit()
        print("\n✅ Restaurant flow seeded successfully!")
        print(f"   Flow ID: {restaurant_flow.id}")
        print(f"   Nodes: 7")
        print(f"   Options: {len(welcome_options) + len(menu_options) + len(pizza_options) + len(order_options) + len(tracking_options) + len(faq_options)}")
        
    except Exception as e:
        db.rollback()
        print(f"\n❌ Error seeding restaurant flow: {e}")
        import traceback
        traceback.print_exc()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed_restaurant_flow()

