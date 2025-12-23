"""
Seed initial actions for WhatsApp ordering flow

This script seeds the actions table with the required actions:
- ADD_TO_CART
- SHOW_CART
- REMOVE_FROM_CART
- CHECKOUT
- POST_CART_TO_CRM
"""
import sys
import os
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    env_path = project_root / '.env'
    if env_path.exists():
        load_dotenv(env_path)
        print(f"✅ Loaded environment from {env_path}")
except ImportError:
    # If python-dotenv is not installed, try to manually load .env
    env_path = project_root / '.env'
    if env_path.exists():
        with open(env_path, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    os.environ[key.strip()] = value.strip()
        print(f"✅ Loaded environment from {env_path}")

from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.services.action_service import ActionService


def seed_actions():
    """Seed all required actions"""
    db = get_db_session()
    try:
        service = ActionService(db=db)
        
        actions_to_create = [
            {
                'code': 'ADD_TO_CART',
                'name': 'Add to Cart',
                'description': 'Add a menu item to the shopping cart',
                'metadata': {
                    'type': 'cart_operation',
                    'requires_params': ['menu_item_id', 'quantity']
                }
            },
            {
                'code': 'SHOW_CART',
                'name': 'Show Cart',
                'description': 'Display the current shopping cart contents',
                'metadata': {
                    'type': 'cart_operation',
                    'requires_params': []
                }
            },
            {
                'code': 'REMOVE_FROM_CART',
                'name': 'Remove from Cart',
                'description': 'Remove an item from the shopping cart',
                'metadata': {
                    'type': 'cart_operation',
                    'requires_params': ['cart_item_id']
                }
            },
            {
                'code': 'CHECKOUT',
                'name': 'Checkout',
                'description': 'Proceed to checkout and collect customer information',
                'metadata': {
                    'type': 'order_operation',
                    'requires_params': []
                }
            },
            {
                'code': 'POST_CART_TO_CRM',
                'name': 'Post Cart to CRM',
                'description': 'Create a task in the CRM system for the order',
                'metadata': {
                    'type': 'crm_operation',
                    'requires_params': ['order_id']
                }
            }
        ]
        
        created_count = 0
        skipped_count = 0
        
        for action_data in actions_to_create:
            if service.action_exists(action_data['code']):
                print(f"⏭️  Action {action_data['code']} already exists, skipping")
                skipped_count += 1
            else:
                action = service.create_action(
                    code=action_data['code'],
                    name=action_data['name'],
                    description=action_data['description'],
                    metadata=action_data.get('metadata')
                )
                if action:
                    print(f"✅ Created action: {action_data['code']} - {action_data['name']}")
                    created_count += 1
                else:
                    print(f"❌ Failed to create action: {action_data['code']}")
        
        print(f"\n📊 Summary: {created_count} created, {skipped_count} skipped")
        return created_count > 0 or skipped_count > 0
        
    except Exception as e:
        print(f"❌ Error seeding actions: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        db.close()


if __name__ == '__main__':
    print("🌱 Seeding actions for WhatsApp ordering flow...\n")
    success = seed_actions()
    if success:
        print("\n✅ Action seeding completed!")
    else:
        print("\n❌ Action seeding failed!")
        sys.exit(1)

