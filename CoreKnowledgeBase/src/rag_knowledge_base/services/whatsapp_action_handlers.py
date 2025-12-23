"""
WhatsApp Action Handlers

Handles execution of actions triggered by WhatsApp flow options.
Each action handler receives session context and parameters.
"""
import logging
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.auth.models import WhatsAppSession, Order
from src.rag_knowledge_base.services.cart_service import CartService
from src.rag_knowledge_base.services.crm_client_service import CRMClientService
from src.rag_knowledge_base.services.payment_service import PaymentService

logger = logging.getLogger(__name__)


class WhatsAppActionHandlers:
    """Handlers for WhatsApp flow actions"""
    
    def __init__(self, db: Optional[Session] = None):
        """
        Initialize action handlers
        
        Args:
            db: Optional database session
        """
        self.db = db or get_db_session()
        self.cart_service = CartService(db=self.db)
        self.crm_client = CRMClientService()
        self.payment_service = PaymentService(db=self.db)
    
    def handle_add_to_cart(
        self,
        session: WhatsAppSession,
        context: Dict[str, Any],
        params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Handle ADD_TO_CART action
        
        Args:
            session: WhatsApp session
            context: Session context
            params: Action parameters (menu_item_id, quantity)
        
        Returns:
            Result dictionary with success status and message
        """
        try:
            menu_item_id = params.get('menu_item_id')
            quantity = params.get('quantity', 1)
            
            if not menu_item_id:
                return {
                    'success': False,
                    'error': 'menu_item_id is required'
                }
            
            # Get or create active cart
            cart = self.cart_service.get_or_create_active_cart(
                phone_number=session.phone_number,
                language=session.language or 'en'
            )
            
            # Add item to cart
            cart_item = self.cart_service.add_item_to_cart(
                cart_id=cart.id,
                menu_item_id=int(menu_item_id),
                quantity=int(quantity)
            )
            
            if cart_item:
                language = session.language or 'en'
                if language == 'ar':
                    message = f'تمت إضافة {quantity}x {cart_item.item_name} إلى السلة'
                else:
                    message = f'Added {quantity}x {cart_item.item_name} to cart'
                
                return {
                    'success': True,
                    'message': message,
                    'cart_id': cart.id,
                    'cart_item_id': cart_item.id,
                    'continue_to_next_node': True  # Continue to next node after showing message
                }
            else:
                return {
                    'success': False,
                    'error': 'Failed to add item to cart'
                }
        except Exception as e:
            logger.error(f"Error in handle_add_to_cart: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e)
            }
    
    def handle_show_cart(
        self,
        session: WhatsAppSession,
        context: Dict[str, Any],
        params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Handle SHOW_CART action
        
        Args:
            session: WhatsApp session
            context: Session context
            params: Action parameters (empty)
        
        Returns:
            Result dictionary with cart data
        """
        try:
            cart = self.cart_service.get_active_cart(session.phone_number)
            
            if not cart:
                return {
                    'success': True,
                    'message': 'Your cart is empty',
                    'cart': None,
                    'item_count': 0
                }
            
            cart_data = self.cart_service.get_cart_with_items(cart.id)
            
            if not cart_data or not cart_data.get('items'):
                return {
                    'success': True,
                    'message': 'Your cart is empty',
                    'cart': cart_data,
                    'item_count': 0
                }
            
            # Format cart message (shorter to avoid truncation)
            items = cart_data['items']
            total = cart_data.get('total_amount', 0)
            language = session.language or 'en'
            
            if language == 'ar':
                message_lines = ['🛒 سلة التسوق:\n']
                for idx, item in enumerate(items, 1):
                    # Short format: item name and total only
                    message_lines.append(
                        f"{idx}. {item['item_name']} x{item['quantity']} = ${item['subtotal']:.2f}"
                    )
                message_lines.append(f"\nالمجموع: ${total:.2f}")
            else:
                message_lines = ['🛒 Your Cart:\n']
                for idx, item in enumerate(items, 1):
                    # Short format: item name and total only
                    message_lines.append(
                        f"{idx}. {item['item_name']} x{item['quantity']} = ${item['subtotal']:.2f}"
                    )
                message_lines.append(f"\nTotal: ${total:.2f}")
            
            message = '\n'.join(message_lines)
            
            # Store cart items in context for cart management node
            context['cart_items'] = items
            context['cart_total'] = total
            
            # Return next_node_id to show cart management node
            return {
                'success': True,
                'message': message,
                'cart': cart_data,
                'item_count': len(items),
                'next_node_key': 'CART_MANAGEMENT',  # Navigate to cart management node
                'continue_to_next_node': True
            }
        except Exception as e:
            logger.error(f"Error in handle_show_cart: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e)
            }
    
    def handle_remove_from_cart(
        self,
        session: WhatsAppSession,
        context: Dict[str, Any],
        params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Handle REMOVE_FROM_CART action
        
        Args:
            session: WhatsApp session
            context: Session context
            params: Action parameters (cart_item_id)
        
        Returns:
            Result dictionary with success status
        """
        try:
            cart_item_id = params.get('cart_item_id')
            
            if not cart_item_id:
                return {
                    'success': False,
                    'error': 'cart_item_id is required'
                }
            
            cart = self.cart_service.get_active_cart(session.phone_number)
            if not cart:
                return {
                    'success': False,
                    'error': 'No active cart found'
                }
            
            success = self.cart_service.remove_item_from_cart(
                cart_id=cart.id,
                cart_item_id=int(cart_item_id)
            )
            
            if success:
                return {
                    'success': True,
                    'message': 'Item removed from cart'
                }
            else:
                return {
                    'success': False,
                    'error': 'Failed to remove item from cart'
                }
        except Exception as e:
            logger.error(f"Error in handle_remove_from_cart: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e)
            }
    
    def handle_checkout(
        self,
        session: WhatsAppSession,
        context: Dict[str, Any],
        params: Dict[str, Any],
        is_finalize: bool = False
    ) -> Dict[str, Any]:
        """
        Handle CHECKOUT action
        
        Args:
            session: WhatsApp session
            context: Session context (should contain customer_info)
            params: Action parameters (empty, customer_info comes from context)
            is_finalize: If True, this is FINALIZE_CHECKOUT and should use existing customer_info
        
        Returns:
            Result dictionary with order data
        """
        try:
            cart = self.cart_service.get_active_cart(session.phone_number)
            if not cart:
                return {
                    'success': False,
                    'error': 'No active cart found'
                }
            
            # Only clear customer_info at the start of INITIAL checkout (not FINALIZE_CHECKOUT)
            # FINALIZE_CHECKOUT should use the already collected customer_info
            if not is_finalize and 'customer_info' in context:
                context.pop('customer_info', None)
                # Update session context - but don't refresh here, let the caller handle it
                if hasattr(session, 'context'):
                    session.context = context
                    from sqlalchemy.orm.attributes import flag_modified
                    flag_modified(session, "context")
                    # Don't commit or refresh here - the session is from a different db session
                    # The caller will handle the commit and refresh
            
            # Get customer info from context or params
            customer_info = context.get('customer_info') or params.get('customer_info', {})
            
            # Check what info we have and what we need
            needs_name = not customer_info.get('customer_name')
            needs_phone = not customer_info.get('customer_phone')
            needs_address = not customer_info.get('customer_address')
            
            if needs_name:
                return {
                    'success': True,  # Success - will navigate to info collection
                    'needs_customer_info': True,
                    'next_node_key': 'CHECKOUT_NAME',
                    'continue_to_next_node': True
                }
            elif needs_phone:
                return {
                    'success': True,  # Success - will navigate to info collection
                    'needs_customer_info': True,
                    'next_node_key': 'CHECKOUT_PHONE',
                    'continue_to_next_node': True
                }
            elif needs_address:
                return {
                    'success': True,  # Success - will navigate to info collection
                    'needs_customer_info': True,
                    'next_node_key': 'CHECKOUT_ADDRESS',
                    'continue_to_next_node': True
                }
            
            # Map customer_address to customer_location for order creation
            # The context uses 'customer_address' but Order model uses 'customer_location'
            order_customer_info = customer_info.copy()
            if 'customer_address' in order_customer_info and 'customer_location' not in order_customer_info:
                order_customer_info['customer_location'] = order_customer_info.pop('customer_address')
            
            # Checkout cart - create order
            order = self.cart_service.checkout_cart(
                cart_id=cart.id,
                customer_info=order_customer_info
            )
            
            if not order:
                return {
                    'success': False,
                    'error': 'Failed to create order'
                }
            
            # Post to CRM
            crm_result = self.handle_post_to_crm(order.id, session)
            
            # Clear cart items after successful checkout (cart is already deactivated)
            # This allows user to start a new order
            from src.rag_knowledge_base.auth.models import CartItem
            cart_items = self.cart_service.db.query(CartItem).filter(
                CartItem.cart_id == cart.id
            ).all()
            for item in cart_items:
                self.cart_service.db.delete(item)
            self.cart_service.db.commit()
            
            language = session.language or 'en'
            if language == 'ar':
                message = f'شكراً لك! تم استلام طلبك.\n\nرقم الطلب: #{order.id}'
                if crm_result.get('crm_task_id'):
                    message += f'\nتم إرسال الطلب إلى CRM'
            else:
                message = f'Thank you! We have received your order.\n\nOrder Number: #{order.id}'
                if crm_result.get('crm_task_id'):
                    message += f'\nOrder sent to CRM'
            
            return {
                'success': True,
                'message': message,
                'order_id': order.id,
                'order': order.to_dict(),
                'crm_task_id': crm_result.get('crm_task_id'),
                'next_node_key': 'ORDER_CONFIRMATION',
                'continue_to_next_node': True
            }
        except Exception as e:
            logger.error(f"Error in handle_checkout: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e)
            }
    
    def handle_post_to_crm(
        self,
        order_id: int,
        session: WhatsAppSession
    ) -> Dict[str, Any]:
        """
        Handle POST_CART_TO_CRM action
        
        Steps:
        1. Find or create contact in CRM
        2. Create task linked to contact
        3. Create payment link
        4. (TESTING ONLY) Simulate payment and create deal - REMOVE THIS LATER
        
        Args:
            order_id: Order ID
            session: WhatsApp session
        
        Returns:
            Result dictionary with CRM task data
        """
        try:
            # Get order with items
            order = self.db.query(Order).filter(Order.id == order_id).first()
            if not order:
                return {
                    'success': False,
                    'error': f'Order {order_id} not found'
                }
            
            # Get order items
            order_items = [item.to_dict() for item in order.items]
            order_dict = order.to_dict(include_items=True)
            
            # STEP 1: Find or create contact in CRM
            customer_name = order.customer_name
            customer_phone = order.customer_phone
            customer_location = order.customer_location
            
            logger.info(f"Finding or creating contact for: {customer_name} ({customer_phone})")
            contact = self.crm_client.find_or_create_contact(
                customer_name=customer_name,
                customer_phone=customer_phone,
                customer_location=customer_location
            )
            
            if not contact:
                logger.error(f"Failed to find or create contact in CRM for order {order_id}. Customer: {customer_name} ({customer_phone})")
                logger.error("This will prevent task and deal creation. Check CRM logs for email validation errors.")
                return {
                    'success': False,
                    'error': 'Failed to create/find contact in CRM - check email format and CRM logs'
                }
            
            contact_id = contact.get('id')
            logger.info(f"Contact ready: {contact_id}")
            
            # STEP 2: Create CRM task linked to contact
            task = self.crm_client.create_order_task(
                order=order_dict,
                order_items=order_items,
                contact_id=contact_id  # Link task to contact
            )
            
            if not task:
                return {
                    'success': False,
                    'error': 'Failed to create CRM task'
                }
            
            task_id = task.get('id')
            
            # Update order with CRM task ID
            order.crm_task_id = task_id
            order.status = 'SentToCrm'
            self.db.commit()
            
            # STEP 3: Create payment link
            payment = self.payment_service.create_payment_link(order_id=order.id)
            
            # ========================================================================
            # TESTING ONLY - REMOVE THIS BLOCK WHEN REAL PAYMENT WEBHOOK IS READY
            # ========================================================================
            # This simulates payment success for testing purposes.
            # In production, this will be handled by the Mamopay webhook handler.
            # TO DISABLE: Set ENABLE_TEST_PAYMENT_SIMULATION to False or comment out
            
            ENABLE_TEST_PAYMENT_SIMULATION = True  # Set to False to disable auto-deal creation
            
            if ENABLE_TEST_PAYMENT_SIMULATION:
                logger.warning("⚠️  TESTING MODE: Simulating payment success and creating deal automatically")
                
                # Simulate payment success
                if payment:
                    payment.status = 'Paid'
                    order.status = 'Paid'
                    self.db.commit()
                
                # Create deal (represents the order as a completed sale)
                deal_name = f"Order #{order.id} - {customer_name}"
                deal_description = f"Order #{order.id} placed via WhatsApp\n\n"
                deal_description += f"Customer: {customer_name}\n"
                deal_description += f"Phone: {customer_phone}\n"
                if customer_location:
                    deal_description += f"Location: {customer_location}\n"
                deal_description += f"Total: ${float(order.total_amount):.2f}\n\n"
                deal_description += "Order Items:\n"
                for item in order_items:
                    deal_description += f"- {item.get('item_name')} x{item.get('quantity')} @ ${item.get('unit_price'):.2f} = ${item.get('subtotal'):.2f}\n"
                
                deal_notes = f"RAG_ORDER_ID: {order.id}\n"
                deal_notes += f"Payment: Mamopay (TESTING - Simulated)\n"
                if order.customer_notes:
                    deal_notes += f"\nCustomer Notes: {order.customer_notes}"
                
                deal_amount = float(order.total_amount)
                logger.info(f"Creating deal: {deal_name} with amount ${deal_amount:.2f} for contact {contact_id}")
                
                deal = self.crm_client.create_deal(
                    name=deal_name,
                    amount=deal_amount,
                    contact_id=contact_id,
                    stage='closed_won',  # Order = completed sale
                    description=deal_description,
                    notes=deal_notes
                )
                
                if deal:
                    deal_id = deal.get('id')
                    logger.info(f"✅ TESTING: Created deal {deal_id} for order {order.id} with amount ${deal_amount:.2f}")
                    
                    # Update task to link to deal
                    # Note: Task update would need to be done via CRM API if supported
                    # For now, the deal exists and is linked to contact
                    
                    # Update contact to customer status
                    self.crm_client.update_contact_lifecycle(
                        contact_id=contact_id,
                        lifecycle_stage='customer',
                        status='CUSTOMER'
                    )
                    
                    return {
                        'success': True,
                        'message': f'Order posted to CRM (Task: {task_id}, Deal: {deal_id})',
                        'crm_task_id': task_id,
                        'crm_deal_id': deal_id,
                        'crm_contact_id': contact_id,
                        'payment_url': payment.payment_url if payment else None,
                        'testing_note': '⚠️ Payment simulated - deal created automatically (TESTING ONLY)'
                    }
                else:
                    logger.error("Failed to create deal in testing mode")
            # ========================================================================
            # END OF TESTING BLOCK
            # ========================================================================
            
            return {
                'success': True,
                'message': f'Order posted to CRM (Task: {task_id})',
                'crm_task_id': task_id,
                'crm_contact_id': contact_id,
                'payment_url': payment.payment_url if payment else None
            }
        except Exception as e:
            logger.error(f"Error in handle_post_to_crm: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e)
            }

