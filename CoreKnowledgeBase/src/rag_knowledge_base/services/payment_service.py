"""
Payment Service for WhatsApp Ordering Flow

Handles payment link generation (placeholder for Mamopay integration).
Currently generates placeholder URLs. Will be replaced with real Mamopay API integration.
"""
import os
import logging
from typing import Optional, Dict, Any
from urllib.parse import urlencode
from sqlalchemy.orm import Session

from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.auth.models import Payment, Order

logger = logging.getLogger(__name__)


class PaymentService:
    """Service for managing payment links"""
    
    def __init__(self, db: Optional[Session] = None):
        """
        Initialize PaymentService
        
        Args:
            db: Optional database session. If not provided, will create one per operation.
        """
        self.db = db
        
        # Load Mamopay configuration from environment
        self.mamopay_api_key = os.getenv('MAMOPAY_API_KEY', 'placeholder_key')
        self.mamopay_merchant_id = os.getenv('MAMOPAY_MERCHANT_ID', 'placeholder_merchant')
        self.mamopay_return_url = os.getenv('MAMOPAY_RETURN_URL', 'http://localhost:5000/payment/return')
        
        # Base URL for Mamopay (placeholder - will be replaced with real API URL)
        self.mamopay_base_url = os.getenv('MAMOPAY_BASE_URL', 'https://api.mamopay.com')
    
    def create_payment_link(self, order_id: int) -> Optional[Payment]:
        """
        Create a payment link for an order
        
        Args:
            order_id: Order ID
        
        Returns:
            Payment object or None if failed
        """
        db = self.db or get_db_session()
        try:
            # Get order
            order = db.query(Order).filter(Order.id == order_id).first()
            if not order:
                logger.error(f"Order {order_id} not found")
                return None
            
            # Check if payment already exists
            existing_payment = db.query(Payment).filter(
                Payment.order_id == order_id
            ).first()
            
            if existing_payment:
                logger.info(f"Payment already exists for order {order_id}")
                return existing_payment
            
            # Generate payment URL (placeholder implementation)
            payment_url = self._generate_mamopay_url(order)
            
            # Create payment record
            payment = Payment(
                order_id=order_id,
                provider='Mamopay',
                payment_url=payment_url,
                status='Pending'
            )
            db.add(payment)
            db.commit()
            db.refresh(payment)
            
            logger.info(f"Created payment link for order {order_id}")
            return payment
        except Exception as e:
            db.rollback()
            logger.error(f"Error creating payment link: {e}", exc_info=True)
            return None
        finally:
            if not self.db:
                db.close()
    
    def _generate_mamopay_url(self, order: Order) -> str:
        """
        Generate Mamopay payment URL (placeholder implementation)
        
        This is a placeholder that generates a synthetic URL.
        When real Mamopay API documentation is available, this method
        should be replaced with actual API calls.
        
        Args:
            order: Order object
        
        Returns:
            Payment URL string
        """
        # Placeholder implementation - generates a URL structure
        # In production, this would make an API call to Mamopay
        
        params = {
            'merchant_id': self.mamopay_merchant_id,
            'order_id': str(order.id),
            'amount': str(float(order.total_amount)),
            'currency': 'USD',  # Default currency
            'return_url': self.mamopay_return_url,
            'customer_name': order.customer_name,
            'customer_phone': order.customer_phone
        }
        
        # For now, generate a placeholder URL
        # TODO: Replace with actual Mamopay API call
        # Example: POST to https://api.mamopay.com/v1/payments
        # Response will contain payment_url
        
        base_url = f"{self.mamopay_base_url}/pay"
        query_string = urlencode(params)
        payment_url = f"{base_url}?{query_string}"
        
        logger.warning(
            f"Generated placeholder Mamopay URL for order {order.id}. "
            f"Replace _generate_mamopay_url() with real API integration."
        )
        
        return payment_url
    
    def update_payment_status(
        self,
        payment_id: int,
        status: str
    ) -> Optional[Payment]:
        """
        Update payment status
        
        Args:
            payment_id: Payment ID
            status: New status ('Pending', 'Paid', 'Failed')
        
        Returns:
            Updated Payment object or None if failed
        """
        db = self.db or get_db_session()
        try:
            payment = db.query(Payment).filter(Payment.id == payment_id).first()
            if not payment:
                logger.error(f"Payment {payment_id} not found")
                return None
            
            payment.status = status
            db.commit()
            db.refresh(payment)
            
            logger.info(f"Updated payment {payment_id} status to {status}")
            return payment
        except Exception as e:
            db.rollback()
            logger.error(f"Error updating payment status: {e}", exc_info=True)
            return None
        finally:
            if not self.db:
                db.close()
    
    def get_payment_by_order_id(self, order_id: int) -> Optional[Payment]:
        """
        Get payment for an order
        
        Args:
            order_id: Order ID
        
        Returns:
            Payment object or None if not found
        """
        db = self.db or get_db_session()
        try:
            payment = db.query(Payment).filter(Payment.order_id == order_id).first()
            return payment
        except Exception as e:
            logger.error(f"Error getting payment: {e}", exc_info=True)
            return None
        finally:
            if not self.db:
                db.close()


