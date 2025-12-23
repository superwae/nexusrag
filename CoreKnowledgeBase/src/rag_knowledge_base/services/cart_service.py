"""
Cart Service for WhatsApp Ordering Flow

Manages shopping carts and cart items for WhatsApp users.
Handles cart creation, item addition/removal, and checkout.
"""
import logging
from typing import Optional, Dict, Any, List
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import and_

from src.rag_knowledge_base.auth.database import get_db_session
from src.rag_knowledge_base.auth.models import (
    Cart, CartItem, Order, OrderItem, MenuItem
)

logger = logging.getLogger(__name__)


class CartService:
    """Service for managing shopping carts"""
    
    def __init__(self, db: Optional[Session] = None):
        """
        Initialize CartService
        
        Args:
            db: Optional database session. If not provided, will create one per operation.
        """
        self.db = db
    
    def get_or_create_active_cart(self, phone_number: str, language: str = 'en') -> Cart:
        """
        Get or create an active cart for a user
        
        Args:
            phone_number: WhatsApp phone number (user identifier)
            language: User's preferred language ("ar" or "en")
        
        Returns:
            Active Cart object
        """
        db = self.db or get_db_session()
        try:
            # Find active cart for this user
            cart = db.query(Cart).filter(
                and_(
                    Cart.user_identifier == phone_number,
                    Cart.is_active == True
                )
            ).first()
            
            if not cart:
                # Create new active cart
                cart = Cart(
                    user_identifier=phone_number,
                    is_active=True,
                    language=language
                )
                db.add(cart)
                db.commit()
                db.refresh(cart)
                logger.info(f"Created new active cart for {phone_number}")
            elif cart.language != language:
                # Update language if changed
                cart.language = language
                db.commit()
                db.refresh(cart)
            
            return cart
        except Exception as e:
            db.rollback()
            logger.error(f"Error getting/creating active cart for {phone_number}: {e}", exc_info=True)
            raise
        finally:
            if not self.db:
                db.close()
    
    def get_active_cart(self, phone_number: str) -> Optional[Cart]:
        """
        Get the active cart for a user (if exists)
        
        Args:
            phone_number: WhatsApp phone number
        
        Returns:
            Active Cart object or None if not found
        """
        db = self.db or get_db_session()
        try:
            cart = db.query(Cart).filter(
                and_(
                    Cart.user_identifier == phone_number,
                    Cart.is_active == True
                )
            ).first()
            return cart
        except Exception as e:
            logger.error(f"Error getting active cart for {phone_number}: {e}", exc_info=True)
            return None
        finally:
            if not self.db:
                db.close()
    
    def add_item_to_cart(
        self,
        cart_id: int,
        menu_item_id: int,
        quantity: int = 1
    ) -> Optional[CartItem]:
        """
        Add an item to the cart
        
        Args:
            cart_id: Cart ID
            menu_item_id: Menu item ID
            quantity: Quantity to add
        
        Returns:
            CartItem object or None if failed
        """
        db = self.db or get_db_session()
        try:
            # Verify cart exists and is active
            cart = db.query(Cart).filter(Cart.id == cart_id).first()
            if not cart:
                logger.error(f"Cart {cart_id} not found")
                return None
            if not cart.is_active:
                logger.error(f"Cart {cart_id} is not active")
                return None
            
            # Get menu item
            menu_item = db.query(MenuItem).filter(MenuItem.id == menu_item_id).first()
            if not menu_item:
                logger.error(f"Menu item {menu_item_id} not found")
                return None
            if not menu_item.is_available:
                logger.error(f"Menu item {menu_item_id} is not available")
                return None
            
            # Check if item already in cart
            existing_item = db.query(CartItem).filter(
                and_(
                    CartItem.cart_id == cart_id,
                    CartItem.menu_item_id == menu_item_id
                )
            ).first()
            
            if existing_item:
                # Update quantity
                existing_item.quantity += quantity
                db.commit()
                db.refresh(existing_item)
                logger.info(f"Updated quantity for cart item {existing_item.id}")
                return existing_item
            else:
                # Create new cart item
                # Get item name in cart's language
                item_name = menu_item.name_ar if cart.language == 'ar' else menu_item.name_en
                description = menu_item.description_ar if cart.language == 'ar' else menu_item.description_en
                
                cart_item = CartItem(
                    cart_id=cart_id,
                    menu_item_id=menu_item_id,
                    quantity=quantity,
                    unit_price=menu_item.price,
                    item_name=item_name,
                    description=description
                )
                db.add(cart_item)
                db.commit()
                db.refresh(cart_item)
                logger.info(f"Added item {menu_item_id} to cart {cart_id}")
                return cart_item
        except Exception as e:
            db.rollback()
            logger.error(f"Error adding item to cart: {e}", exc_info=True)
            return None
        finally:
            if not self.db:
                db.close()
    
    def get_cart_item(self, cart_id: int, cart_item_id: int) -> Optional[CartItem]:
        """
        Get a cart item by ID
        
        Args:
            cart_id: Cart ID
            cart_item_id: Cart item ID
        
        Returns:
            CartItem object or None if not found
        """
        db = self.db or get_db_session()
        try:
            cart_item = db.query(CartItem).filter(
                and_(
                    CartItem.id == cart_item_id,
                    CartItem.cart_id == cart_id
                )
            ).first()
            return cart_item
        except Exception as e:
            logger.error(f"Error getting cart item: {e}", exc_info=True)
            return None
        finally:
            if not self.db:
                db.close()
    
    def remove_item_from_cart(self, cart_id: int, cart_item_id: int) -> bool:
        """
        Remove an item from the cart
        
        Args:
            cart_id: Cart ID
            cart_item_id: Cart item ID to remove
        
        Returns:
            True if successful, False otherwise
        """
        db = self.db or get_db_session()
        try:
            cart_item = db.query(CartItem).filter(
                and_(
                    CartItem.id == cart_item_id,
                    CartItem.cart_id == cart_id
                )
            ).first()
            
            if not cart_item:
                logger.error(f"Cart item {cart_item_id} not found in cart {cart_id}")
                return False
            
            db.delete(cart_item)
            db.commit()
            logger.info(f"Removed cart item {cart_item_id} from cart {cart_id}")
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error removing item from cart: {e}", exc_info=True)
            return False
        finally:
            if not self.db:
                db.close()
    
    def update_cart_item_quantity(
        self,
        cart_id: int,
        cart_item_id: int,
        quantity: int
    ) -> Optional[CartItem]:
        """
        Update the quantity of a cart item
        
        Args:
            cart_id: Cart ID
            cart_item_id: Cart item ID
            quantity: New quantity (must be > 0)
        
        Returns:
            Updated CartItem object or None if failed
        """
        if quantity <= 0:
            # If quantity is 0 or negative, remove the item
            self.remove_item_from_cart(cart_id, cart_item_id)
            return None
        
        db = self.db or get_db_session()
        try:
            cart_item = db.query(CartItem).filter(
                and_(
                    CartItem.id == cart_item_id,
                    CartItem.cart_id == cart_id
                )
            ).first()
            
            if not cart_item:
                logger.error(f"Cart item {cart_item_id} not found in cart {cart_id}")
                return None
            
            cart_item.quantity = quantity
            db.commit()
            db.refresh(cart_item)
            logger.info(f"Updated cart item {cart_item_id} quantity to {quantity}")
            return cart_item
        except Exception as e:
            db.rollback()
            logger.error(f"Error updating cart item quantity: {e}", exc_info=True)
            return None
        finally:
            if not self.db:
                db.close()
    
    def get_cart_with_items(self, cart_id: int) -> Optional[Dict[str, Any]]:
        """
        Get cart with all items and calculated totals
        
        Args:
            cart_id: Cart ID
        
        Returns:
            Dictionary with cart data and items, or None if not found
        """
        db = self.db or get_db_session()
        try:
            cart = db.query(Cart).filter(Cart.id == cart_id).first()
            if not cart:
                return None
            
            cart_dict = cart.to_dict(include_items=True)
            return cart_dict
        except Exception as e:
            logger.error(f"Error getting cart with items: {e}", exc_info=True)
            return None
        finally:
            if not self.db:
                db.close()
    
    def checkout_cart(
        self,
        cart_id: int,
        customer_info: Dict[str, Any]
    ) -> Optional[Order]:
        """
        Checkout a cart: create order, deactivate cart, create order items
        
        Args:
            cart_id: Cart ID
            customer_info: Dictionary with customer_name, customer_phone, customer_location, customer_notes
        
        Returns:
            Created Order object or None if failed
        """
        db = self.db or get_db_session()
        try:
            # Get cart with items
            cart = db.query(Cart).filter(Cart.id == cart_id).first()
            if not cart:
                logger.error(f"Cart {cart_id} not found")
                return None
            
            if not cart.is_active:
                logger.error(f"Cart {cart_id} is not active")
                return None
            
            # Get cart items
            cart_items = db.query(CartItem).filter(CartItem.cart_id == cart_id).all()
            if not cart_items:
                logger.error(f"Cart {cart_id} has no items")
                return None
            
            # Calculate total
            total_amount = sum(
                float(item.unit_price * item.quantity) for item in cart_items
            )
            
            # Create order
            order = Order(
                cart_id=cart_id,
                customer_name=customer_info.get('customer_name', ''),
                customer_phone=customer_info.get('customer_phone', ''),
                customer_location=customer_info.get('customer_location'),
                customer_notes=customer_info.get('customer_notes'),
                total_amount=Decimal(str(total_amount)),
                status='Pending'
            )
            db.add(order)
            db.flush()  # Flush to get order.id
            
            # Create order items
            for cart_item in cart_items:
                order_item = OrderItem(
                    order_id=order.id,
                    menu_item_id=cart_item.menu_item_id,
                    quantity=cart_item.quantity,
                    unit_price=cart_item.unit_price,
                    item_name=cart_item.item_name,
                    description=cart_item.description,
                    subtotal=cart_item.unit_price * cart_item.quantity
                )
                db.add(order_item)
            
            # Deactivate cart
            cart.is_active = False
            
            db.commit()
            db.refresh(order)
            logger.info(f"Created order {order.id} from cart {cart_id}")
            return order
        except Exception as e:
            db.rollback()
            logger.error(f"Error checking out cart: {e}", exc_info=True)
            return None
        finally:
            if not self.db:
                db.close()
    
    def get_cart_item_count(self, cart_id: int) -> int:
        """
        Get the total number of items in a cart
        
        Args:
            cart_id: Cart ID
        
        Returns:
            Total quantity of all items in cart
        """
        db = self.db or get_db_session()
        try:
            cart_items = db.query(CartItem).filter(CartItem.cart_id == cart_id).all()
            return sum(item.quantity for item in cart_items)
        except Exception as e:
            logger.error(f"Error getting cart item count: {e}", exc_info=True)
            return 0
        finally:
            if not self.db:
                db.close()

