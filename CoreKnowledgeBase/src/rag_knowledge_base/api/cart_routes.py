"""
Cart API Routes

REST endpoints for cart operations (for testing and admin use).
"""
import logging
from flask import Blueprint, request, jsonify
from sqlalchemy.orm import Session

from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.services.cart_service import CartService

logger = logging.getLogger(__name__)

cart_bp = Blueprint('cart', __name__, url_prefix='/api/cart')


@cart_bp.route('', methods=['GET'])
def get_cart():
    """Get current active cart for a user"""
    phone_number = request.args.get('phone_number')
    if not phone_number:
        return jsonify({'error': 'phone_number parameter is required'}), 400
    
    db = get_db_session()
    try:
        service = CartService(db=db)
        cart = service.get_active_cart(phone_number)
        
        if not cart:
            return jsonify({
                'cart': None,
                'message': 'No active cart found'
            }), 200
        
        cart_data = service.get_cart_with_items(cart.id)
        return jsonify(cart_data), 200
    except Exception as e:
        logger.error(f"Error getting cart: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@cart_bp.route('/items', methods=['POST'])
def add_item():
    """Add item to cart"""
    data = request.json
    phone_number = data.get('phone_number')
    menu_item_id = data.get('menu_item_id')
    quantity = data.get('quantity', 1)
    language = data.get('language', 'en')
    
    if not phone_number or not menu_item_id:
        return jsonify({'error': 'phone_number and menu_item_id are required'}), 400
    
    db = get_db_session()
    try:
        service = CartService(db=db)
        cart = service.get_or_create_active_cart(phone_number, language)
        cart_item = service.add_item_to_cart(cart.id, menu_item_id, quantity)
        
        if cart_item:
            return jsonify(cart_item.to_dict()), 201
        else:
            return jsonify({'error': 'Failed to add item to cart'}), 400
    except Exception as e:
        logger.error(f"Error adding item to cart: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@cart_bp.route('/items/<int:item_id>', methods=['PUT'])
def update_item(item_id):
    """Update cart item quantity"""
    data = request.json
    phone_number = data.get('phone_number')
    quantity = data.get('quantity')
    
    if not phone_number or quantity is None:
        return jsonify({'error': 'phone_number and quantity are required'}), 400
    
    db = get_db_session()
    try:
        service = CartService(db=db)
        cart = service.get_active_cart(phone_number)
        
        if not cart:
            return jsonify({'error': 'No active cart found'}), 404
        
        cart_item = service.update_cart_item_quantity(cart.id, item_id, quantity)
        
        if cart_item:
            return jsonify(cart_item.to_dict()), 200
        else:
            return jsonify({'error': 'Failed to update item'}), 400
    except Exception as e:
        logger.error(f"Error updating cart item: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@cart_bp.route('/items/<int:item_id>', methods=['DELETE'])
def remove_item(item_id):
    """Remove item from cart"""
    phone_number = request.args.get('phone_number')
    if not phone_number:
        return jsonify({'error': 'phone_number parameter is required'}), 400
    
    db = get_db_session()
    try:
        service = CartService(db=db)
        cart = service.get_active_cart(phone_number)
        
        if not cart:
            return jsonify({'error': 'No active cart found'}), 404
        
        success = service.remove_item_from_cart(cart.id, item_id)
        
        if success:
            return jsonify({'message': 'Item removed from cart'}), 200
        else:
            return jsonify({'error': 'Failed to remove item'}), 400
    except Exception as e:
        logger.error(f"Error removing cart item: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@cart_bp.route('/checkout', methods=['POST'])
def checkout():
    """Perform checkout"""
    data = request.json
    phone_number = data.get('phone_number')
    customer_info = data.get('customer_info', {})
    
    if not phone_number:
        return jsonify({'error': 'phone_number is required'}), 400
    
    if not customer_info.get('customer_name') or not customer_info.get('customer_phone'):
        return jsonify({'error': 'customer_name and customer_phone are required'}), 400
    
    db = get_db_session()
    try:
        from src.rag_knowledge_base.services.crm_client_service import CRMClientService
        from src.rag_knowledge_base.services.payment_service import PaymentService
        
        cart_service = CartService(db=db)
        cart = cart_service.get_active_cart(phone_number)
        
        if not cart:
            return jsonify({'error': 'No active cart found'}), 404
        
        # Checkout cart
        order = cart_service.checkout_cart(cart.id, customer_info)
        
        if not order:
            return jsonify({'error': 'Failed to create order'}), 400
        
        # Post to CRM
        crm_client = CRMClientService()
        order_dict = order.to_dict(include_items=True)
        order_items = order_dict.get('items', [])
        
        task = crm_client.create_order_task(order=order_dict, order_items=order_items)
        
        if task:
            order.crm_task_id = task.get('id')
            order.status = 'SentToCrm'
            db.commit()
        
        # Create payment link
        payment_service = PaymentService(db=db)
        payment = payment_service.create_payment_link(order.id)
        
        result = {
            'order': order.to_dict(include_items=True),
            'crm_task_id': task.get('id') if task else None,
            'payment_url': payment.payment_url if payment else None
        }
        
        return jsonify(result), 201
    except Exception as e:
        logger.error(f"Error during checkout: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


def register_cart_routes(app):
    """Register cart routes with Flask app"""
    app.register_blueprint(cart_bp)
    logger.info("Cart API routes registered")


