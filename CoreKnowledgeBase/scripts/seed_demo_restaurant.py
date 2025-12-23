"""
Demo Restaurant Seeder

One-command setup for full WhatsApp restaurant ordering flow:
- Seeds actions (if not exists)
- Seeds menu categories and items (Arabic + English)
- Seeds WhatsApp flow nodes (language selection, menu browsing, cart, checkout)
- Links everything together with options and actions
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
from src.rag_knowledge_base.auth.models import (
    WhatsAppFlow, WhatsAppFlowNode, WhatsAppFlowOption,
    MenuCategory, MenuItem, Action, WhatsAppNodeAnalytics
)
from src.rag_knowledge_base.services.action_service import ActionService


def seed_actions_if_needed(db):
    """Seed actions if they don't exist"""
    print("🌱 Checking actions...")
    service = ActionService(db=db)
    
    actions_to_create = [
        {
            'code': 'ADD_TO_CART',
            'name': 'Add to Cart',
            'description': 'Add a menu item to the shopping cart',
            'metadata': {'type': 'cart_operation', 'requires_params': ['menu_item_id', 'quantity']}
        },
        {
            'code': 'SHOW_CART',
            'name': 'Show Cart',
            'description': 'Display the current shopping cart contents',
            'metadata': {'type': 'cart_operation', 'requires_params': []}
        },
        {
            'code': 'REMOVE_FROM_CART',
            'name': 'Remove from Cart',
            'description': 'Remove an item from the shopping cart',
            'metadata': {'type': 'cart_operation', 'requires_params': ['cart_item_id']}
        },
        {
            'code': 'CHECKOUT',
            'name': 'Checkout',
            'description': 'Proceed to checkout and collect customer information',
            'metadata': {'type': 'order_operation', 'requires_params': []}
        },
        {
            'code': 'POST_CART_TO_CRM',
            'name': 'Post Cart to CRM',
            'description': 'Create a task in the CRM system for the order',
            'metadata': {'type': 'crm_operation', 'requires_params': ['order_id']}
        }
    ]
    
    created = 0
    for action_data in actions_to_create:
        if not service.action_exists(action_data['code']):
            service.create_action(
                code=action_data['code'],
                name=action_data['name'],
                description=action_data['description'],
                metadata=action_data.get('metadata')
            )
            created += 1
    
    if created > 0:
        print(f"✅ Created {created} new actions")
    else:
        print("✅ All actions already exist")


def seed_menu_categories(db):
    """Seed menu categories"""
    print("\n🍕 Seeding menu categories...")
    
    categories_data = [
        {'name_en': 'Pizzas', 'name_ar': 'بيتزا', 'order': 1},
        {'name_en': 'Burgers', 'name_ar': 'برجر', 'order': 2},
        {'name_en': 'Drinks', 'name_ar': 'مشروبات', 'order': 3}
    ]
    
    categories = {}
    for cat_data in categories_data:
        existing = db.query(MenuCategory).filter(
            MenuCategory.name_en == cat_data['name_en']
        ).first()
        
        if existing:
            categories[cat_data['name_en']] = existing
            print(f"  ⏭️  Category '{cat_data['name_en']}' already exists")
        else:
            category = MenuCategory(
                name_en=cat_data['name_en'],
                name_ar=cat_data['name_ar'],
                display_order=cat_data['order'],
                is_active=True
            )
            db.add(category)
            db.flush()
            categories[cat_data['name_en']] = category
            print(f"  ✅ Created category: {cat_data['name_en']} / {cat_data['name_ar']}")
    
    db.commit()
    return categories


def seed_menu_items(db, categories):
    """Seed menu items"""
    print("\n🍔 Seeding menu items...")
    
    items_data = [
        # Pizzas
        {
            'category': 'Pizzas',
            'name_en': 'Margherita Pizza',
            'name_ar': 'بيتزا مارغريتا',
            'description_en': 'Classic pizza with tomato sauce, mozzarella, and fresh basil',
            'description_ar': 'بيتزا كلاسيكية مع صلصة الطماطم والموتزاريلا والريحان الطازج',
            'price': 12.99,
            'order': 1
        },
        {
            'category': 'Pizzas',
            'name_en': 'Pepperoni Pizza',
            'name_ar': 'بيتزا بيبروني',
            'description_en': 'Delicious pizza topped with pepperoni and mozzarella cheese',
            'description_ar': 'بيتزا لذيذة مع بيبروني وجبنة موتزاريلا',
            'price': 14.99,
            'order': 2
        },
        {
            'category': 'Pizzas',
            'name_en': 'Vegetarian Pizza',
            'name_ar': 'بيتزا نباتية',
            'description_en': 'Fresh vegetables, mushrooms, and mozzarella on a crispy crust',
            'description_ar': 'خضار طازجة وفطر وموتزاريلا على قشرة مقرمشة',
            'price': 13.99,
            'order': 3
        },
        {
            'category': 'Pizzas',
            'name_en': 'Hawaiian Pizza',
            'name_ar': 'بيتزا هاواي',
            'description_en': 'Ham, pineapple, and mozzarella - a tropical favorite',
            'description_ar': 'لحم الخنزير والأناناس والموتزاريلا - المفضل الاستوائي',
            'price': 15.99,
            'order': 4
        },
        # Burgers
        {
            'category': 'Burgers',
            'name_en': 'Classic Burger',
            'name_ar': 'برجر كلاسيكي',
            'description_en': 'Juicy beef patty with lettuce, tomato, and special sauce',
            'description_ar': 'لحم بقري طري مع خس وطماطم وصلصة خاصة',
            'price': 8.99,
            'order': 1
        },
        {
            'category': 'Burgers',
            'name_en': 'Cheeseburger',
            'name_ar': 'برجر بالجبن',
            'description_en': 'Classic burger with melted cheese, pickles, and onions',
            'description_ar': 'برجر كلاسيكي مع جبنة ذائبة ومخلل وبصل',
            'price': 9.99,
            'order': 2
        },
        {
            'category': 'Burgers',
            'name_en': 'Chicken Burger',
            'name_ar': 'برجر دجاج',
            'description_en': 'Grilled chicken breast with mayo and fresh vegetables',
            'description_ar': 'صدر دجاج مشوي مع المايونيز والخضار الطازجة',
            'price': 8.49,
            'order': 3
        },
        {
            'category': 'Burgers',
            'name_en': 'BBQ Burger',
            'name_ar': 'برجر باربيكيو',
            'description_en': 'Beef patty with BBQ sauce, bacon, and cheddar cheese',
            'description_ar': 'لحم بقري مع صلصة الباربيكيو واللحم المقدد وجبنة الشيدر',
            'price': 11.99,
            'order': 4
        },
        # Drinks
        {
            'category': 'Drinks',
            'name_en': 'Cola',
            'name_ar': 'كولا',
            'description_en': 'Refreshing cola drink',
            'description_ar': 'مشروب كولا منعش',
            'price': 2.99,
            'order': 1
        },
        {
            'category': 'Drinks',
            'name_en': 'Orange Juice',
            'name_ar': 'عصير برتقال',
            'description_en': 'Fresh squeezed orange juice',
            'description_ar': 'عصير برتقال طازج',
            'price': 3.49,
            'order': 2
        },
        {
            'category': 'Drinks',
            'name_en': 'Water',
            'name_ar': 'ماء',
            'description_en': 'Bottled water',
            'description_ar': 'ماء معبأ',
            'price': 1.99,
            'order': 3
        },
        {
            'category': 'Drinks',
            'name_en': 'Lemonade',
            'name_ar': 'ليمونادة',
            'description_en': 'Fresh lemonade with mint',
            'description_ar': 'ليمونادة طازجة مع النعناع',
            'price': 3.99,
            'order': 4
        }
    ]
    
    items = {}
    for item_data in items_data:
        category = categories[item_data['category']]
        
        existing = db.query(MenuItem).filter(
            MenuItem.name_en == item_data['name_en'],
            MenuItem.category_id == category.id
        ).first()
        
        if existing:
            items[item_data['name_en']] = existing
            print(f"  ⏭️  Item '{item_data['name_en']}' already exists")
        else:
            item = MenuItem(
                category_id=category.id,
                name_en=item_data['name_en'],
                name_ar=item_data['name_ar'],
                description_en=item_data['description_en'],
                description_ar=item_data['description_ar'],
                price=item_data['price'],
                display_order=item_data['order'],
                is_available=True
            )
            db.add(item)
            db.flush()
            items[item_data['name_en']] = item
            print(f"  ✅ Created item: {item_data['name_en']} (${item_data['price']})")
    
    db.commit()
    return items


def seed_whatsapp_flow(db, categories, items):
    """Seed WhatsApp flow nodes - deletes all existing flows and creates complete flow"""
    print("\n💬 Seeding WhatsApp flow...")
    
    # Delete all existing flows (must delete analytics first due to NOT NULL constraints)
    print("  🗑️  Deleting existing flows...")
    existing_flows = db.query(WhatsAppFlow).all()
    flow_ids = [f.id for f in existing_flows]
    
    if flow_ids:
        # Delete analytics records first (they have NOT NULL foreign keys)
        analytics_count = db.query(WhatsAppNodeAnalytics).filter(
            WhatsAppNodeAnalytics.flow_id.in_(flow_ids)
        ).delete(synchronize_session=False)
        print(f"  🗑️  Deleted {analytics_count} analytics records")
        
        # Now delete the flows (cascade will delete nodes and options)
        for flow in existing_flows:
            db.delete(flow)
        db.commit()
        print(f"  ✅ Deleted {len(existing_flows)} existing flows")
    else:
        print("  ℹ️  No existing flows to delete")
    
    # Create new flow
    flow = WhatsAppFlow(
        name='Restaurant Ordering Flow',
        slug='restaurant-ordering',
        is_default=True,
        language='multi'
    )
    db.add(flow)
    db.flush()
    db.refresh(flow)
    print(f"  ✅ Created flow: {flow.name}")
    
    nodes = {}
    
    # 1. Language Selection Node (START)
    lang_node = WhatsAppFlowNode(
        flow_id=flow.id,
        key='LANGUAGE_SELECTION',
        title='Language Selection',
        message_template='Welcome! Please choose your language:\n\n1. العربية\n2. English',
        is_start=True,
        node_type='MENU',
        node_metadata={'message_template': {'en': 'Welcome! Please choose your language:\n\n1. العربية\n2. English', 'ar': 'مرحباً! يرجى اختيار لغتك:\n\n1. العربية\n2. English'}}
    )
    db.add(lang_node)
    db.flush()
    nodes['LANGUAGE_SELECTION'] = lang_node
    print("  ✅ Created node: LANGUAGE_SELECTION")
    
    # Language options
    ar_option = WhatsAppFlowOption(
        node_id=lang_node.id,
        label='1. العربية',
        command_key='LANG_AR',
        display_order=1,
        option_metadata={'language': 'ar', 'set_session_language': True}
    )
    db.add(ar_option)
    
    en_option = WhatsAppFlowOption(
        node_id=lang_node.id,
        label='2. English',
        command_key='LANG_EN',
        display_order=2,
        option_metadata={'language': 'en', 'set_session_language': True}
    )
    db.add(en_option)
    
    # 2. Main Menu Node
    main_menu_node = WhatsAppFlowNode(
        flow_id=flow.id,
        key='MAIN_MENU',
        title='Main Menu',
        message_template='Main Menu:\n\n1. Menu\n2. Contact us\n3. Location\n4. View cart\n5. Checkout',
        is_start=False,
        node_type='MENU',
        node_metadata={'message_template': {'en': 'Main Menu:\n\n1. Menu\n2. Contact us\n3. Location\n4. View cart\n5. Checkout', 'ar': 'القائمة الرئيسية:\n\n1. القائمة\n2. اتصل بنا\n3. الموقع\n4. عرض السلة\n5. الدفع'}}
    )
    db.add(main_menu_node)
    db.flush()
    nodes['MAIN_MENU'] = main_menu_node
    print("  ✅ Created node: MAIN_MENU")
    
    # Link language selection to main menu
    ar_option.next_node_id = main_menu_node.id
    en_option.next_node_id = main_menu_node.id
    
    # Main menu options (SHOW_CART and CHECKOUT will be added after cart_management_node is created)
    main_menu_options = [
        {'label_en': '1. Menu', 'label_ar': '1. القائمة', 'command': 'VIEW_MENU', 'order': 1},
        {'label_en': '2. Contact us', 'label_ar': '2. اتصل بنا', 'command': 'CONTACT', 'order': 2},
        {'label_en': '3. Location', 'label_ar': '3. الموقع', 'command': 'LOCATION', 'order': 3}
    ]
    
    for opt_data in main_menu_options:
        option = WhatsAppFlowOption(
            node_id=main_menu_node.id,
            label=opt_data['label_en'],
            command_key=opt_data['command'],
            display_order=opt_data['order'],
            option_metadata={
                'label': {'en': opt_data['label_en'], 'ar': opt_data.get('label_ar', opt_data['label_en'])}
            }
        )
        db.add(option)
    
    # 3. Categories Node
    categories_node = WhatsAppFlowNode(
        flow_id=flow.id,
        key='CATEGORIES',
        title='Categories',
        message_template='Select a category:\n\n1. Pizzas\n2. Burgers\n3. Drinks',
        is_start=False,
        node_type='MENU',
        node_metadata={'message_template': {'en': 'Select a category:\n\n1. Pizzas\n2. Burgers\n3. Drinks', 'ar': 'اختر فئة:\n\n1. بيتزا\n2. برجر\n3. مشروبات'}}
    )
    db.add(categories_node)
    db.flush()
    nodes['CATEGORIES'] = categories_node
    print("  ✅ Created node: CATEGORIES")
    
    # Add BACK option to categories node (points to main menu)
    back_option_categories = WhatsAppFlowOption(
        node_id=categories_node.id,
        label='← Back',
        command_key='BACK',
        display_order=10,
        next_node_id=main_menu_node.id,
        option_metadata={
            'label': {'en': '← Back', 'ar': '← رجوع'},
            'description': {'en': 'Go back to main menu', 'ar': 'العودة إلى القائمة الرئيسية'}
        }
    )
    db.add(back_option_categories)
    
    # Link VIEW_MENU to categories
    view_menu_opt = db.query(WhatsAppFlowOption).filter(
        WhatsAppFlowOption.node_id == main_menu_node.id,
        WhatsAppFlowOption.command_key == 'VIEW_MENU'
    ).first()
    view_menu_opt.next_node_id = categories_node.id
    
    # Category options - create nodes for each category's items
    category_list = list(categories.values())
    for idx, category in enumerate(category_list, 1):
        option = WhatsAppFlowOption(
            node_id=categories_node.id,
            label=f'{idx}. {category.name_en}',
            command_key=f'CAT_{category.id}',
            display_order=idx,
            option_metadata={
                'category_id': category.id,
                'label': {'en': category.name_en, 'ar': category.name_ar}
            }
        )
        db.add(option)
        
        # Create category items node
        category_items = [item for item in items.values() if item.category_id == category.id]
        category_items_node = WhatsAppFlowNode(
            flow_id=flow.id,
            key=f'CATEGORY_{category.id}_ITEMS',
            title=f'{category.name_en} Items',
            message_template='',  # Will be generated dynamically
            is_start=False,
            node_type='MENU',
            node_metadata={'category_id': category.id}
        )
        db.add(category_items_node)
        db.flush()
        nodes[f'CATEGORY_{category.id}_ITEMS'] = category_items_node
        
        # Link category option to its items node
        option.next_node_id = category_items_node.id
        
        # Create message template for category items (shorter, prices in options)
        items_text_en = f'{category.name_en}:\n\nSelect an item:'
        items_text_ar = f'{category.name_ar}:\n\nاختر عنصراً:'
        category_items_node.message_template = items_text_en
        category_items_node.node_metadata = {
            'category_id': category.id,
            'message_template': {'en': items_text_en, 'ar': items_text_ar}
        }
        
        # Create options for each item in category (with prices in labels)
        for item_idx, item in enumerate(category_items, 1):
            item_option = WhatsAppFlowOption(
                node_id=category_items_node.id,
                label=f'{item_idx}. {item.name_en} - ${item.price:.2f}',
                command_key=f'ITEM_{item.id}',
                display_order=item_idx,
                option_metadata={
                    'label': {
                        'en': f'{item_idx}. {item.name_en} - ${item.price:.2f}',
                        'ar': f'{item_idx}. {item.name_ar} - ${item.price:.2f}'
                    }
                }
            )
            db.add(item_option)
            
            # Create quantity selection node for this item (shorter messages)
            quantity_node = WhatsAppFlowNode(
                flow_id=flow.id,
                key=f'ITEM_{item.id}_QUANTITY',
                title=f'{item.name_en} - Quantity',
                message_template=f'{item.name_en}\n${item.price:.2f}\n\nSelect quantity:',
                is_start=False,
                node_type='MENU',
                node_metadata={
                    'menu_item_id': item.id,
                    'message_template': {
                        'en': f'{item.name_en}\n${item.price:.2f}\n\nSelect quantity:',
                        'ar': f'{item.name_ar}\n${item.price:.2f}\n\nاختر الكمية:'
                    }
                }
            )
            db.add(quantity_node)
            db.flush()
            nodes[f'ITEM_{item.id}_QUANTITY'] = quantity_node
            
            # Link item option to quantity node
            item_option.next_node_id = quantity_node.id
            
            # Create quantity options (1-5) with action_params structure
            for qty in range(1, 6):
                qty_option = WhatsAppFlowOption(
                    node_id=quantity_node.id,
                    label=f'{qty}',
                    command_key=f'QTY_{qty}',
                    display_order=qty,
                    option_metadata={
                        'action_code': 'ADD_TO_CART',
                        'action_params': {
                            'menu_item_id': item.id,
                            'quantity': qty
                        },
                        'label': {'en': str(qty), 'ar': str(qty)},
                        'next_node_id': category_items_node.id  # Go back to items after adding
                    }
                )
                db.add(qty_option)
            
            # Add BACK option to quantity node (points back to category items)
            back_option_qty = WhatsAppFlowOption(
                node_id=quantity_node.id,
                label='← Back',
                command_key='BACK',
                display_order=10,  # Default order for back button
                next_node_id=category_items_node.id,
                option_metadata={
                    'label': {'en': '← Back', 'ar': '← رجوع'},
                    'description': {'en': 'Go back to items', 'ar': 'العودة إلى العناصر'}
                }
            )
            db.add(back_option_qty)
        
        # Add BACK option to category items node (points to categories)
        back_option_items = WhatsAppFlowOption(
            node_id=category_items_node.id,
            label='← Back',
            command_key='BACK',
            display_order=10,  # Default order for back button
            next_node_id=categories_node.id,
            option_metadata={
                'label': {'en': '← Back', 'ar': '← رجوع'},
                'description': {'en': 'Go back to categories', 'ar': 'العودة إلى الفئات'}
            }
        )
        db.add(back_option_items)
        
        # Add SHOW_CART option to category items node (will be updated after cart_management_node is created)
        # We'll add this after cart_management_node is created
    
    # 4. Contact Us Node (END type)
    contact_node = WhatsAppFlowNode(
        flow_id=flow.id,
        key='CONTACT',
        title='Contact Us',
        message_template='📞 Contact Us\n\n📍 Address: 123 Main Street, City\n📱 Phone: +1 (555) 123-4567\n🕐 Hours: Mon-Sun 11am-10pm\n📧 Email: info@nexusrestaurant.com\n\nWe\'re here to help!',
        is_start=False,
        node_type='END',
        node_metadata={'message_template': {
            'en': '📞 Contact Us\n\n📍 Address: 123 Main Street, City\n📱 Phone: +1 (555) 123-4567\n🕐 Hours: Mon-Sun 11am-10pm\n📧 Email: info@nexusrestaurant.com\n\nWe\'re here to help!',
            'ar': '📞 اتصل بنا\n\n📍 العنوان: 123 الشارع الرئيسي، المدينة\n📱 الهاتف: +1 (555) 123-4567\n🕐 ساعات العمل: الاثنين-الأحد 11 صباحاً-10 مساءً\n📧 البريد الإلكتروني: info@nexusrestaurant.com\n\nنحن هنا لمساعدتك!'
        }}
    )
    db.add(contact_node)
    db.flush()
    nodes['CONTACT'] = contact_node
    print("  ✅ Created node: CONTACT")
    
    # Link CONTACT option to contact node
    contact_opt = db.query(WhatsAppFlowOption).filter(
        WhatsAppFlowOption.node_id == main_menu_node.id,
        WhatsAppFlowOption.command_key == 'CONTACT'
    ).first()
    contact_opt.next_node_id = contact_node.id
    
    # 5. Location Node (END type with Google Maps link)
    # Random location: Dubai, UAE (25.2048° N, 55.2708° E)
    location_node = WhatsAppFlowNode(
        flow_id=flow.id,
        key='LOCATION',
        title='Location',
        message_template='📍 Our Location\n\n123 Main Street, Dubai, UAE\n\n🗺️ View on Google Maps:\nhttps://maps.google.com/?q=25.2048,55.2708\n\nWe look forward to seeing you!',
        is_start=False,
        node_type='END',
        node_metadata={'message_template': {
            'en': '📍 Our Location\n\n123 Main Street, Dubai, UAE\n\n🗺️ View on Google Maps:\nhttps://maps.google.com/?q=25.2048,55.2708\n\nWe look forward to seeing you!',
            'ar': '📍 موقعنا\n\n123 الشارع الرئيسي، دبي، الإمارات العربية المتحدة\n\n🗺️ عرض على خرائط Google:\nhttps://maps.google.com/?q=25.2048,55.2708\n\nنتطلع لرؤيتك!'
        }}
    )
    db.add(location_node)
    db.flush()
    nodes['LOCATION'] = location_node
    print("  ✅ Created node: LOCATION")
    
    # Link LOCATION option to location node
    location_opt = db.query(WhatsAppFlowOption).filter(
        WhatsAppFlowOption.node_id == main_menu_node.id,
        WhatsAppFlowOption.command_key == 'LOCATION'
    ).first()
    location_opt.next_node_id = location_node.id
    
    # 6. Cart Management Node (shown after SHOW_CART action)
    cart_management_node = WhatsAppFlowNode(
        flow_id=flow.id,
        key='CART_MANAGEMENT',
        title='Cart Management',
        message_template='What would you like to do?',
        is_start=False,
        node_type='MENU',
        node_metadata={'message_template': {
            'en': 'What would you like to do?',
            'ar': 'ماذا تريد أن تفعل؟'
        }}
    )
    db.add(cart_management_node)
    db.flush()
    nodes['CART_MANAGEMENT'] = cart_management_node
    print("  ✅ Created node: CART_MANAGEMENT")
    
    # Cart management options (Add more items and Remove items are handled dynamically, only static options here)
    cart_mgmt_options = [
        {'label_en': 'Continue Shopping', 'label_ar': 'متابعة التسوق', 'command': 'CONTINUE_SHOPPING', 'order': 3, 'next_node_id': main_menu_node.id},
        {'label_en': 'Checkout', 'label_ar': 'الدفع', 'command': 'CHECKOUT', 'order': 4, 'action_code': 'CHECKOUT'}
    ]
    
    for opt_data in cart_mgmt_options:
        option = WhatsAppFlowOption(
            node_id=cart_management_node.id,
            label=opt_data['label_en'],
            command_key=opt_data['command'],
            display_order=opt_data['order'],
            next_node_id=opt_data.get('next_node_id'),
            option_metadata={
                'label': {'en': opt_data['label_en'], 'ar': opt_data.get('label_ar', opt_data['label_en'])},
                'action_code': opt_data.get('action_code')
            } if opt_data.get('action_code') else {
                'label': {'en': opt_data['label_en'], 'ar': opt_data.get('label_ar', opt_data['label_en'])}
            }
        )
        db.add(option)
    
    # Add BACK option to cart management node (points to main menu)
    back_option_cart = WhatsAppFlowOption(
        node_id=cart_management_node.id,
        label='← Back',
        command_key='BACK',
        display_order=10,
        next_node_id=main_menu_node.id,
        option_metadata={
            'label': {'en': '← Back', 'ar': '← رجوع'},
            'description': {'en': 'Go back to main menu', 'ar': 'العودة إلى القائمة الرئيسية'}
        }
    )
    db.add(back_option_cart)
    
    # Now add SHOW_CART options to nodes that should have it (categories, category items, quantity nodes)
    # Also update main menu SHOW_CART option to point to cart_management_node
    main_menu_show_cart = WhatsAppFlowOption(
        node_id=main_menu_node.id,
        label='🛒 Cart',
        command_key='SHOW_CART',
        display_order=9,  # Default order for cart button
        next_node_id=cart_management_node.id,
        option_metadata={
            'label': {'en': '🛒 Cart', 'ar': '🛒 السلة'},
            'description': {'en': 'View your cart', 'ar': 'عرض السلة'},
            'action_code': 'SHOW_CART'
        }
    )
    db.add(main_menu_show_cart)
    
    # Add SHOW_CART to categories node
    categories_show_cart = WhatsAppFlowOption(
        node_id=categories_node.id,
        label='🛒 Cart',
        command_key='SHOW_CART',
        display_order=9,
        next_node_id=cart_management_node.id,
        option_metadata={
            'label': {'en': '🛒 Cart', 'ar': '🛒 السلة'},
            'description': {'en': 'View your cart', 'ar': 'عرض السلة'},
            'action_code': 'SHOW_CART'
        }
    )
    db.add(categories_show_cart)
    
    # Add SHOW_CART to all category items nodes and quantity nodes
    for category in category_list:
        category_items_node = nodes.get(f'CATEGORY_{category.id}_ITEMS')
        if category_items_node:
            cart_option_items = WhatsAppFlowOption(
                node_id=category_items_node.id,
                label='🛒 Cart',
                command_key='SHOW_CART',
                display_order=9,
                next_node_id=cart_management_node.id,
                option_metadata={
                    'label': {'en': '🛒 Cart', 'ar': '🛒 السلة'},
                    'description': {'en': 'View your cart', 'ar': 'عرض السلة'},
                    'action_code': 'SHOW_CART'
                }
            )
            db.add(cart_option_items)
        
        # Add SHOW_CART to quantity nodes for this category
        category_items = [item for item in items.values() if item.category_id == category.id]
        for item in category_items:
            quantity_node = nodes.get(f'ITEM_{item.id}_QUANTITY')
            if quantity_node:
                cart_option_qty = WhatsAppFlowOption(
                    node_id=quantity_node.id,
                    label='🛒 Cart',
                    command_key='SHOW_CART',
                    display_order=9,
                    next_node_id=cart_management_node.id,
                    option_metadata={
                        'label': {'en': '🛒 Cart', 'ar': '🛒 السلة'},
                        'description': {'en': 'View your cart', 'ar': 'عرض السلة'},
                        'action_code': 'SHOW_CART'
                    }
                )
                db.add(cart_option_qty)
    
    # 7. Checkout Flow Nodes - Collect Customer Information
    # 7a. Ask for Name
    checkout_name_node = WhatsAppFlowNode(
        flow_id=flow.id,
        key='CHECKOUT_NAME',
        title='Checkout - Name',
        message_template='Please enter your name:',
        is_start=False,
        node_type='MENU',
        node_metadata={'message_template': {
            'en': 'Please enter your name:',
            'ar': 'يرجى إدخال اسمك:'
        }, 'collect_field': 'customer_name', 'next_field': 'customer_phone'}
    )
    db.add(checkout_name_node)
    db.flush()
    nodes['CHECKOUT_NAME'] = checkout_name_node
    print("  ✅ Created node: CHECKOUT_NAME")
    
    # 7b. Ask for Phone
    checkout_phone_node = WhatsAppFlowNode(
        flow_id=flow.id,
        key='CHECKOUT_PHONE',
        title='Checkout - Phone',
        message_template='Please enter your phone number:',
        is_start=False,
        node_type='MENU',
        node_metadata={'message_template': {
            'en': 'Please enter your phone number:',
            'ar': 'يرجى إدخال رقم هاتفك:'
        }, 'collect_field': 'customer_phone', 'next_field': 'customer_address'}
    )
    db.add(checkout_phone_node)
    db.flush()
    nodes['CHECKOUT_PHONE'] = checkout_phone_node
    print("  ✅ Created node: CHECKOUT_PHONE")
    
    # 7c. Ask for Address
    checkout_address_node = WhatsAppFlowNode(
        flow_id=flow.id,
        key='CHECKOUT_ADDRESS',
        title='Checkout - Address',
        message_template='Please enter your delivery address:',
        is_start=False,
        node_type='MENU',
        node_metadata={'message_template': {
            'en': 'Please enter your delivery address:',
            'ar': 'يرجى إدخال عنوان التوصيل:'
        }, 'collect_field': 'customer_address', 'next_field': 'confirm_order'}
    )
    db.add(checkout_address_node)
    db.flush()
    nodes['CHECKOUT_ADDRESS'] = checkout_address_node
    print("  ✅ Created node: CHECKOUT_ADDRESS")
    
    # 7d. Confirm Order (shows summary and finalizes)
    checkout_confirm_node = WhatsAppFlowNode(
        flow_id=flow.id,
        key='CHECKOUT_CONFIRM',
        title='Checkout - Confirm',
        message_template='Review your order and confirm:',
        is_start=False,
        node_type='MENU',
        node_metadata={'message_template': {
            'en': 'Review your order and confirm:',
            'ar': 'راجع طلبك وأكد:'
        }}
    )
    db.add(checkout_confirm_node)
    db.flush()
    nodes['CHECKOUT_CONFIRM'] = checkout_confirm_node
    print("  ✅ Created node: CHECKOUT_CONFIRM")
    
    # 7e. Order Confirmation Node (after order is created) - CREATE THIS FIRST
    order_confirmation_node = WhatsAppFlowNode(
        flow_id=flow.id,
        key='ORDER_CONFIRMATION',
        title='Order Confirmation',
        message_template='Your order has been placed successfully!',
        is_start=False,
        node_type='MENU',  # Changed to MENU so we can add options
        node_metadata={'message_template': {
            'en': 'Thank you! We have received your order. We will contact you soon.',
            'ar': 'شكراً لك! تم استلام طلبك. سنتواصل معك قريباً.'
        }}
    )
    db.add(order_confirmation_node)
    db.flush()
    nodes['ORDER_CONFIRMATION'] = order_confirmation_node
    print("  ✅ Created node: ORDER_CONFIRMATION")
    
    # Add options to order confirmation node
    new_order_option = WhatsAppFlowOption(
        node_id=order_confirmation_node.id,
        label='New Order',
        command_key='NEW_ORDER',
        display_order=1,
        next_node_id=main_menu_node.id,
        option_metadata={
            'label': {'en': 'New Order', 'ar': 'طلب جديد'}
        }
    )
    db.add(new_order_option)
    
    back_to_menu_option = WhatsAppFlowOption(
        node_id=order_confirmation_node.id,
        label='Back to Menu',
        command_key='BACK_TO_MENU',
        display_order=2,
        next_node_id=main_menu_node.id,
        option_metadata={
            'label': {'en': 'Back to Menu', 'ar': 'العودة إلى القائمة'}
        }
    )
    db.add(back_to_menu_option)
    
    # Add confirm option to checkout_confirm_node (now that order_confirmation_node exists)
    confirm_option = WhatsAppFlowOption(
        node_id=checkout_confirm_node.id,
        label='Confirm Order',
        command_key='CONFIRM_ORDER',
        display_order=1,
        next_node_id=order_confirmation_node.id,
        option_metadata={
            'action_code': 'FINALIZE_CHECKOUT',
            'label': {'en': 'Confirm Order', 'ar': 'تأكيد الطلب'}
        }
    )
    db.add(confirm_option)
    
    # Link checkout nodes in sequence: Name -> Phone -> Address -> Confirm
    # Store next_node_id in metadata since WhatsAppFlowNode doesn't have this attribute
    checkout_name_metadata = checkout_name_node.node_metadata or {}
    checkout_name_metadata['next_node_id'] = checkout_phone_node.id
    checkout_name_node.node_metadata = checkout_name_metadata
    
    checkout_phone_metadata = checkout_phone_node.node_metadata or {}
    checkout_phone_metadata['next_node_id'] = checkout_address_node.id
    checkout_phone_node.node_metadata = checkout_phone_metadata
    
    checkout_address_metadata = checkout_address_node.node_metadata or {}
    checkout_address_metadata['next_node_id'] = checkout_confirm_node.id
    checkout_address_node.node_metadata = checkout_address_metadata
    
    # Link CHECKOUT option from main menu and cart management to checkout name node
    checkout_opt = db.query(WhatsAppFlowOption).filter(
        WhatsAppFlowOption.node_id == main_menu_node.id,
        WhatsAppFlowOption.command_key == 'CHECKOUT'
    ).first()
    if checkout_opt:
        checkout_opt.next_node_id = checkout_name_node.id
    
    cart_checkout_opt = db.query(WhatsAppFlowOption).filter(
        WhatsAppFlowOption.node_id == cart_management_node.id,
        WhatsAppFlowOption.command_key == 'CHECKOUT'
    ).first()
    if cart_checkout_opt:
        cart_checkout_opt.next_node_id = checkout_name_node.id
    
    # Link SHOW_CART action to cart management node
    show_cart_opt = db.query(WhatsAppFlowOption).filter(
        WhatsAppFlowOption.node_id == main_menu_node.id,
        WhatsAppFlowOption.command_key == 'SHOW_CART'
    ).first()
    if show_cart_opt:
        show_cart_opt.next_node_id = cart_management_node.id
    
    db.commit()
    print(f"  ✅ Flow nodes created: {len(nodes)} nodes")
    
    return flow, nodes


def main():
    """Main seeding function"""
    print("=" * 60)
    print("🍽️  DEMO RESTAURANT SEEDER")
    print("=" * 60)
    
    db = get_db_session()
    try:
        # 1. Seed actions
        seed_actions_if_needed(db)
        
        # 2. Seed menu categories
        categories = seed_menu_categories(db)
        
        # 3. Seed menu items
        items = seed_menu_items(db, categories)
        
        # 4. Seed WhatsApp flow
        flow, nodes = seed_whatsapp_flow(db, categories, items)
        
        print("\n" + "=" * 60)
        print("✅ DEMO RESTAURANT SEEDING COMPLETE!")
        print("=" * 60)
        print(f"\n📊 Summary:")
        print(f"  - Flow: {flow.name} (ID: {flow.id})")
        print(f"  - Categories: {len(categories)}")
        print(f"  - Menu Items: {len(items)}")
        print(f"  - Flow Nodes: {len(nodes)}")
        print(f"\n🚀 You can now test the WhatsApp ordering flow!")
        print(f"   Start node: LANGUAGE_SELECTION")
        
    except Exception as e:
        print(f"\n❌ Error during seeding: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()
        return False
    finally:
        db.close()
    
    return True


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)

