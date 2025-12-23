"""
Payment Webhook Routes - Mamopay Integration

Handles incoming payment webhooks from Mamopay to update order status and create deals in CRM.

TODO: Configure Mamopay webhook endpoint when API keys are available.
Mamopay webhook documentation: [Will be added when Mamopay keys are configured]
"""
import os
import logging
from flask import Blueprint, request, jsonify
from datetime import datetime

from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.auth.models import Order, Payment
from src.rag_knowledge_base.services.crm_client_service import CRMClientService

logger = logging.getLogger(__name__)

payment_webhook_bp = Blueprint('payment_webhook', __name__, url_prefix='/api/payment/webhook')


def handle_payment_webhook(payment_data: dict) -> dict:
    """
    Handle payment webhook from Mamopay
    
    This function will be called when:
    1. Payment is confirmed (status: 'paid')
    2. Payment fails (status: 'failed')
    3. Payment is cancelled (status: 'cancelled')
    
    Args:
        payment_data: Webhook payload from Mamopay
            Expected fields (TBD - will be documented when Mamopay keys are available):
            - order_id: Order ID
            - payment_id: Payment ID
            - status: Payment status ('paid', 'failed', 'cancelled')
            - amount: Payment amount
            - transaction_id: Transaction ID from Mamopay
            - timestamp: Payment timestamp
    
    Returns:
        Result dictionary with success status
    """
    db = get_db_session()
    crm_client = CRMClientService()
    
    try:
        # Extract payment information from webhook
        # TODO: Update these field names based on actual Mamopay webhook format
        order_id = payment_data.get('order_id')
        payment_status = payment_data.get('status', '').lower()
        transaction_id = payment_data.get('transaction_id')
        
        if not order_id:
            logger.error("Payment webhook missing order_id")
            return {'success': False, 'error': 'Missing order_id'}
        
        # Get order
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            logger.error(f"Order {order_id} not found for payment webhook")
            return {'success': False, 'error': f'Order {order_id} not found'}
        
        # Get payment record
        payment = db.query(Payment).filter(Payment.order_id == order_id).first()
        if not payment:
            logger.error(f"Payment record not found for order {order_id}")
            return {'success': False, 'error': 'Payment record not found'}
        
        # Update payment status
        payment.status = 'Paid' if payment_status == 'paid' else payment_status.capitalize()
        payment.updated_at = datetime.utcnow()
        
        # Update order status
        if payment_status == 'paid':
            order.status = 'Paid'
            
            # ========================================================================
            # CREATE DEAL IN CRM (This is what will happen when payment is confirmed)
            # ========================================================================
            
            # Find contact (should already exist from order creation)
            contact = crm_client.find_contact_by_phone(order.customer_phone)
            
            if contact:
                contact_id = contact.get('id')
                
                # Get order items
                order_items = [item.to_dict() for item in order.items]
                
                # Create deal (represents the order as a completed sale)
                deal_name = f"Order #{order.id} - {order.customer_name}"
                
                deal_description = f"Order #{order.id} placed via WhatsApp\n\n"
                deal_description += f"Customer: {order.customer_name}\n"
                deal_description += f"Phone: {order.customer_phone}\n"
                if order.customer_location:
                    deal_description += f"Location: {order.customer_location}\n"
                deal_description += f"Total: ${float(order.total_amount):.2f}\n\n"
                deal_description += "Order Items:\n"
                for item in order_items:
                    deal_description += f"- {item.get('item_name')} x{item.get('quantity')} @ ${item.get('unit_price'):.2f} = ${item.get('subtotal'):.2f}\n"
                
                deal_notes = f"RAG_ORDER_ID: {order.id}\n"
                deal_notes += f"Payment: Mamopay\n"
                deal_notes += f"Transaction ID: {transaction_id}\n"
                if order.customer_notes:
                    deal_notes += f"\nCustomer Notes: {order.customer_notes}"
                
                deal = crm_client.create_deal(
                    name=deal_name,
                    amount=float(order.total_amount),
                    contact_id=contact_id,
                    stage='closed_won',  # Order = completed sale
                    description=deal_description,
                    notes=deal_notes
                )
                
                if deal:
                    deal_id = deal.get('id')
                    logger.info(f"✅ Created deal {deal_id} for order {order.id} after payment confirmation")
                    
                    # Update contact to customer status
                    crm_client.update_contact_lifecycle(
                        contact_id=contact_id,
                        lifecycle_stage='customer',
                        status='CUSTOMER'
                    )
                    
                    # Update task to link to deal (if task exists)
                    if order.crm_task_id:
                        # Note: Task update via API if supported
                        # For now, deal is created and linked to contact
                        pass
            
            db.commit()
            
            return {
                'success': True,
                'message': f'Payment confirmed for order {order_id}',
                'order_id': order_id,
                'deal_id': deal.get('id') if deal else None
            }
        else:
            # Payment failed or cancelled
            db.commit()
            return {
                'success': True,
                'message': f'Payment {payment_status} for order {order_id}',
                'order_id': order_id
            }
    
    except Exception as e:
        db.rollback()
        logger.error(f"Error handling payment webhook: {e}", exc_info=True)
        return {'success': False, 'error': str(e)}
    finally:
        db.close()


@payment_webhook_bp.route('/mamopay', methods=['POST'])
def mamopay_webhook():
    """
    Handle Mamopay payment webhook
    
    This endpoint will receive payment status updates from Mamopay.
    
    TODO: 
    1. Configure webhook URL in Mamopay dashboard: {your_domain}/api/payment/webhook/mamopay
    2. Add signature verification (HMAC) based on Mamopay documentation
    3. Update handle_payment_webhook() with actual webhook payload structure
    
    Security:
    - Should verify webhook signature to ensure request is from Mamopay
    - Should validate payment data before processing
    
    Returns:
        JSON response for Mamopay
    """
    try:
        payload = request.get_json()
        
        if not payload:
            logger.warning("Empty payload received from Mamopay webhook")
            return jsonify({'status': 'error', 'message': 'Empty payload'}), 400
        
        logger.info(f"Mamopay webhook received: {payload}")
        
        # TODO: Verify webhook signature
        # signature = request.headers.get('X-Mamopay-Signature')
        # if not verify_mamopay_signature(payload, signature):
        #     return jsonify({'status': 'error', 'message': 'Invalid signature'}), 401
        
        # Process payment webhook
        result = handle_payment_webhook(payload)
        
        if result.get('success'):
            return jsonify({'status': 'ok', 'message': result.get('message')}), 200
        else:
            logger.error(f"Payment webhook processing failed: {result.get('error')}")
            return jsonify({'status': 'error', 'message': result.get('error')}), 400
    
    except Exception as e:
        logger.error(f"Error processing Mamopay webhook: {e}", exc_info=True)
        return jsonify({'status': 'error', 'message': str(e)}), 500


def verify_mamopay_signature(payload: dict, signature: str) -> bool:
    """
    Verify Mamopay webhook signature
    
    TODO: Implement based on Mamopay webhook security documentation
    This typically involves:
    1. Creating HMAC hash of payload
    2. Comparing with signature from headers
    3. Using webhook secret key from environment
    
    Args:
        payload: Webhook payload
        signature: Signature from request headers
    
    Returns:
        True if signature is valid, False otherwise
    """
    # TODO: Implement signature verification when Mamopay documentation is available
    webhook_secret = os.getenv('MAMOPAY_WEBHOOK_SECRET')
    
    if not webhook_secret:
        logger.warning("MAMOPAY_WEBHOOK_SECRET not configured - signature verification disabled")
        return True  # Allow in development, should be False in production
    
    # TODO: Implement actual signature verification
    # Example (will vary based on Mamopay's implementation):
    # import hmac
    # import hashlib
    # expected_signature = hmac.new(
    #     webhook_secret.encode(),
    #     json.dumps(payload).encode(),
    #     hashlib.sha256
    # ).hexdigest()
    # return hmac.compare_digest(signature, expected_signature)
    
    return True  # Placeholder - always return True for now


