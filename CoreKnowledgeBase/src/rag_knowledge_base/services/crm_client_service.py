"""
CRM Client Service

Handles authentication and API calls to the CRM system.
Manages session-based authentication and creates tasks for orders.
"""
import os
import logging
import requests
from typing import Optional, Dict, Any
from urllib.parse import urljoin

logger = logging.getLogger(__name__)


class CRMClientService:
    """Service for interacting with the CRM API"""
    
    def __init__(self):
        """Initialize CRM client with credentials from environment"""
        self.base_url = os.getenv('CRM_BASE_URL', 'http://localhost:8080')
        self.username = os.getenv('CRM_USERNAME')
        self.password = os.getenv('CRM_PASSWORD')
        
        # Remove trailing slash from base_url
        self.base_url = self.base_url.rstrip('/')
        
        # Session for maintaining cookies
        self.session = requests.Session()
        self._authenticated = False
        
        if not self.username or not self.password:
            logger.warning("CRM credentials not configured. Set CRM_USERNAME and CRM_PASSWORD in environment.")
    
    def login(self) -> bool:
        """
        Authenticate with CRM and store session
        
        Returns:
            True if login successful, False otherwise
        """
        if not self.username or not self.password:
            logger.error("CRM credentials not configured")
            return False
        
        try:
            login_url = urljoin(self.base_url, '/api/auth/login')
            response = self.session.post(
                login_url,
                json={
                    'email': self.username,
                    'password': self.password
                },
                headers={'Content-Type': 'application/json'},
                timeout=10
            )
            
            if response.status_code == 200:
                self._authenticated = True
                logger.info("Successfully authenticated with CRM")
                return True
            else:
                logger.error(f"CRM login failed: {response.status_code} - {response.text}")
                self._authenticated = False
                return False
        except Exception as e:
            logger.error(f"Error during CRM login: {e}", exc_info=True)
            self._authenticated = False
            return False
    
    def ensure_authenticated(self) -> bool:
        """
        Ensure we're authenticated, login if needed
        
        Returns:
            True if authenticated, False otherwise
        """
        if self._authenticated:
            return True
        return self.login()
    
    def get_default_board_id(self) -> Optional[str]:
        """
        Get the default board ID for creating tasks
        
        Returns:
            Board ID string or None if not found
        """
        if not self.ensure_authenticated():
            return None
        
        try:
            boards_url = urljoin(self.base_url, '/api/boards')
            response = self.session.get(boards_url, timeout=10)
            
            if response.status_code == 200:
                boards = response.json()
                # Find default board
                for board in boards:
                    if board.get('is_default'):
                        return board.get('id')
                
                # If no default board, use first board
                if boards:
                    return boards[0].get('id')
                
                logger.warning("No boards found in CRM")
                return None
            else:
                logger.error(f"Failed to get boards: {response.status_code} - {response.text}")
                return None
        except Exception as e:
            logger.error(f"Error getting default board: {e}", exc_info=True)
            return None
    
    def get_task_statuses(self) -> Optional[list]:
        """
        Get all task statuses from CRM
        
        Returns:
            List of status dictionaries or None if failed
        """
        if not self.ensure_authenticated():
            return None
        
        try:
            statuses_url = urljoin(self.base_url, '/api/tasks/statuses')
            response = self.session.get(statuses_url, timeout=10)
            
            if response.status_code == 200:
                statuses = response.json()
                logger.info(f"Retrieved {len(statuses)} task statuses from CRM")
                return statuses
            else:
                logger.error(f"Failed to get task statuses: {response.status_code} - {response.text}")
                return None
        except Exception as e:
            logger.error(f"Error getting task statuses: {e}", exc_info=True)
            return None
    
    def get_received_status(self) -> Optional[str]:
        """
        Get the 'received' status name/ID from CRM
        
        Returns:
            Status name (string) or None if not found
        """
        statuses = self.get_task_statuses()
        if not statuses:
            # If we can't get statuses, default to 'received' string
            logger.warning("Could not retrieve task statuses, using 'received' as default")
            return 'received'
        
        # Look for 'received' status by name
        for status in statuses:
            if status.get('name') == 'received' or status.get('name') == 'Received':
                status_name = status.get('name')
                logger.info(f"Found 'received' status: {status_name}")
                return status_name
        
        # Status not found, but we'll still use 'received' as the string
        # The CRM should handle it or create it if needed
        logger.warning("'received' status not found in CRM, using 'received' as default")
        return 'received'
    
    def create_task(
        self,
        title: str,
        description: Optional[str] = None,
        board_id: Optional[str] = None,
        status: str = 'not_started',
        priority: str = 'medium',
        task_type: str = 'to_do',
        contact_id: Optional[str] = None,
        **kwargs
    ) -> Optional[Dict[str, Any]]:
        """
        Create a task in the CRM
        
        Args:
            title: Task title (required)
            description: Task description
            board_id: Board ID (will get default if not provided)
            status: Task status (default: 'not_started')
            priority: Task priority (default: 'medium')
            task_type: Task type (default: 'to_do')
            contact_id: Optional contact ID to associate
            **kwargs: Additional task fields
        
        Returns:
            Created task dictionary or None if failed
        """
        if not self.ensure_authenticated():
            logger.error("Not authenticated with CRM")
            return None
        
        # Get board_id if not provided
        if not board_id:
            board_id = self.get_default_board_id()
            if not board_id:
                logger.error("Could not get default board ID")
                return None
        
        try:
            tasks_url = urljoin(self.base_url, '/api/tasks')
            task_data = {
                'board_id': board_id,
                'title': title,
                'status': status,
                'priority': priority,
                'task_type': task_type
            }
            
            if description:
                task_data['description'] = description
            if contact_id:
                task_data['contact_id'] = contact_id
            
            # Add any additional fields
            task_data.update(kwargs)
            
            response = self.session.post(
                tasks_url,
                json=task_data,
                headers={'Content-Type': 'application/json'},
                timeout=10
            )
            
            if response.status_code == 201:
                task = response.json()
                logger.info(f"Created CRM task: {task.get('id')} - {title}")
                return task
            else:
                logger.error(f"Failed to create CRM task: {response.status_code} - {response.text}")
                return None
        except Exception as e:
            logger.error(f"Error creating CRM task: {e}", exc_info=True)
            return None
    
    def create_order_task(
        self,
        order: Dict[str, Any],
        order_items: list,
        contact_id: Optional[str] = None,
        deal_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Create a CRM task for an order
        
        Args:
            order: Order dictionary with customer info
            order_items: List of order items
            contact_id: Contact ID to link task to (optional)
            deal_id: Deal ID to link task to (optional)
        
        Returns:
            Created task dictionary or None if failed
        """
        # Build task title
        customer_name = order.get('customer_name', 'Customer')
        total_amount = order.get('total_amount', 0)
        title = f"Process Order #{order.get('id', '?')} - {customer_name}"
        
        # Build task description
        description_lines = [
            f"Order #{order.get('id', '?')}",
            f"Customer: {customer_name}",
            f"Phone: {order.get('customer_phone', 'N/A')}",
            f"Location: {order.get('customer_location', 'N/A')}",
            f"Total: ${total_amount:.2f}",
            "",
            "Order Items:"
        ]
        
        for item in order_items:
            item_name = item.get('item_name', 'Unknown')
            quantity = item.get('quantity', 0)
            unit_price = item.get('unit_price', 0)
            subtotal = item.get('subtotal', 0)
            description_lines.append(
                f"- {item_name} x{quantity} @ ${unit_price:.2f} = ${subtotal:.2f}"
            )
        
        if order.get('customer_notes'):
            description_lines.append("")
            description_lines.append(f"Notes: {order.get('customer_notes')}")
        
        # Add order reference
        description_lines.append("")
        description_lines.append(f"RAG_ORDER_ID: {order.get('id')}")
        
        description = "\n".join(description_lines)
        
        # Get 'received' status for the task
        received_status = self.get_received_status()
        
        # Create task with links and 'received' status
        task = self.create_task(
            title=title,
            description=description,
            task_type='to_do',
            status=received_status,  # Use 'received' status instead of 'not_started'
            priority='medium',
            contact_id=contact_id,
            deal_id=deal_id
        )
        
        return task
    
    def find_contact_by_phone(self, phone: str) -> Optional[Dict[str, Any]]:
        """
        Find a contact in CRM by phone number
        
        Args:
            phone: Phone number to search for
        
        Returns:
            Contact dictionary or None if not found
        """
        if not self.ensure_authenticated():
            logger.error("Not authenticated with CRM")
            return None
        
        try:
            # Search contacts by phone
            contacts_url = urljoin(self.base_url, '/api/contacts')
            response = self.session.get(
                contacts_url,
                params={'search': phone},
                timeout=10
            )
            
            if response.status_code == 200:
                contacts_data = response.json()
                contacts = contacts_data.get('contacts', contacts_data) if isinstance(contacts_data, dict) else contacts_data
                
                # Find contact with matching phone
                for contact in contacts:
                    if contact.get('phone') == phone:
                        logger.info(f"Found existing contact: {contact.get('id')} - {contact.get('first_name')} {contact.get('last_name')}")
                        return contact
                
                logger.info(f"No contact found with phone: {phone}")
                return None
            else:
                logger.error(f"Failed to search contacts: {response.status_code} - {response.text}")
                return None
        except Exception as e:
            logger.error(f"Error searching for contact: {e}", exc_info=True)
            return None
    
    def create_contact(
        self,
        first_name: str,
        last_name: str,
        phone: Optional[str] = None,
        email: Optional[str] = None,
        city: Optional[str] = None,
        lifecycle_stage: str = 'lead'
    ) -> Optional[Dict[str, Any]]:
        """
        Create a new contact in CRM
        
        Args:
            first_name: First name (required)
            last_name: Last name (required)
            phone: Phone number (optional)
            email: Email address (optional, but CRM requires it - use placeholder if not provided)
            city: City (optional)
            lifecycle_stage: Lifecycle stage (default: 'lead')
        
        Returns:
            Created contact dictionary or None if failed
        """
        if not self.ensure_authenticated():
            logger.error("Not authenticated with CRM")
            return None
        
        try:
            contacts_url = urljoin(self.base_url, '/api/contacts')
            
            # CRM requires email - use placeholder if not provided
            # Use example.com instead of .local (which is reserved/special-use and rejected by Pydantic)
            contact_email = email or f"noemail_{phone.replace('+', '').replace(' ', '').replace('-', '')}@example.com" if phone else "noemail@example.com"
            
            contact_data = {
                'first_name': first_name,
                'last_name': last_name,
                'email': contact_email,
                'phone': phone,
                'city': city,
                'lifecycle_stage': lifecycle_stage,
                'status': 'lead'
            }
            
            # Remove None values
            contact_data = {k: v for k, v in contact_data.items() if v is not None}
            
            response = self.session.post(
                contacts_url,
                json=contact_data,
                headers={'Content-Type': 'application/json'},
                timeout=10
            )
            
            if response.status_code == 201:
                contact = response.json()
                logger.info(f"Created CRM contact: {contact.get('id')} - {first_name} {last_name}")
                return contact
            else:
                logger.error(f"Failed to create CRM contact: {response.status_code} - {response.text}")
                return None
        except Exception as e:
            logger.error(f"Error creating CRM contact: {e}", exc_info=True)
            return None
    
    def find_or_create_contact(
        self,
        customer_name: str,
        customer_phone: str,
        customer_location: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Find existing contact by phone or create new one
        
        Args:
            customer_name: Customer full name (will be split into first/last)
            customer_phone: Customer phone number
            customer_location: Customer location/city (optional)
        
        Returns:
            Contact dictionary or None if failed
        """
        # Try to find existing contact
        contact = self.find_contact_by_phone(customer_phone)
        if contact:
            return contact
        
        # Parse customer name
        name_parts = customer_name.strip().split(' ', 1)
        first_name = name_parts[0] if name_parts else customer_name
        last_name = name_parts[1] if len(name_parts) > 1 else ''
        
        # Extract city from location if provided
        city = None
        if customer_location:
            # Simple extraction - location might be full address, try to get city
            location_parts = customer_location.split(',')
            city = location_parts[-1].strip() if location_parts else customer_location
        
        # Create new contact
        return self.create_contact(
            first_name=first_name,
            last_name=last_name,
            phone=customer_phone,
            city=city,
            lifecycle_stage='lead'
        )
    
    def create_deal(
        self,
        name: str,
        amount: float,
        contact_id: str,
        stage: str = 'closed_won',
        description: Optional[str] = None,
        notes: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Create a deal in CRM (represents an order)
        
        Args:
            name: Deal name (e.g., "Order #123 - Customer Name")
            amount: Deal amount (order total)
            contact_id: Contact ID to link the deal to
            stage: Deal stage (default: 'closed_won' for paid orders)
            description: Deal description (optional)
            notes: Additional notes (optional)
        
        Returns:
            Created deal dictionary or None if failed
        """
        if not self.ensure_authenticated():
            logger.error("Not authenticated with CRM")
            return None
        
        try:
            deals_url = urljoin(self.base_url, '/api/deals')
            deal_data = {
                'name': name,
                'amount': amount,
                'contact_id': contact_id,
                'stage': stage,
                'probability': 100.0 if stage == 'closed_won' else 0.0
            }
            
            if description:
                deal_data['description'] = description
            if notes:
                deal_data['notes'] = notes
            
            response = self.session.post(
                deals_url,
                json=deal_data,
                headers={'Content-Type': 'application/json'},
                timeout=10
            )
            
            if response.status_code == 201:
                deal = response.json()
                logger.info(f"Created CRM deal: {deal.get('id')} - {name} (${amount:.2f})")
                return deal
            else:
                logger.error(f"Failed to create CRM deal: {response.status_code} - {response.text}")
                return None
        except Exception as e:
            logger.error(f"Error creating CRM deal: {e}", exc_info=True)
            return None
    
    def update_contact_lifecycle(
        self,
        contact_id: str,
        lifecycle_stage: str = 'customer',
        status: str = 'CUSTOMER'
    ) -> bool:
        """
        Update contact lifecycle stage and status
        
        Args:
            contact_id: Contact ID
            lifecycle_stage: New lifecycle stage (default: 'customer')
            status: New status (default: 'CUSTOMER')
        
        Returns:
            True if successful, False otherwise
        """
        if not self.ensure_authenticated():
            logger.error("Not authenticated with CRM")
            return False
        
        try:
            contact_url = urljoin(self.base_url, f'/api/contacts/{contact_id}')
            
            update_data = {
                'lifecycle_stage': lifecycle_stage,
                'status': status
            }
            
            response = self.session.put(
                contact_url,
                json=update_data,
                headers={'Content-Type': 'application/json'},
                timeout=10
            )
            
            if response.status_code == 200:
                logger.info(f"Updated contact {contact_id} lifecycle to {lifecycle_stage}")
                return True
            else:
                logger.error(f"Failed to update contact: {response.status_code} - {response.text}")
                return False
        except Exception as e:
            logger.error(f"Error updating contact lifecycle: {e}", exc_info=True)
            return False
    
    def test_connection(self) -> bool:
        """
        Test connection to CRM (without authentication)
        
        Returns:
            True if CRM is reachable, False otherwise
        """
        try:
            # Try to reach a public endpoint or just check base URL
            response = requests.get(self.base_url, timeout=5)
            return response.status_code < 500  # Any response means server is up
        except Exception as e:
            logger.error(f"CRM connection test failed: {e}")
            return False


