"""
WhatsApp Message Sender Service

Handles sending messages via WhatsApp Cloud API.
Reuses existing HTTP client patterns and error handling.
"""
import sys
from pathlib import Path
import logging
import json
import requests
from typing import Optional, Dict, Any

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from config.config import WHATSAPP_CONFIG

logger = logging.getLogger(__name__)


class WhatsAppMessageSender:
    """
    Service for sending messages via WhatsApp Cloud API.
    
    This service handles:
    - Sending text messages to WhatsApp users
    - Sending interactive messages (buttons and lists)
    - Error handling and logging
    - API authentication
    """
    
    def __init__(self):
        """Initialize the message sender with config."""
        self.phone_number_id = WHATSAPP_CONFIG.get("phone_number_id")
        self.access_token = WHATSAPP_CONFIG.get("access_token")
        self.api_base_url = WHATSAPP_CONFIG.get("api_base_url", "https://graph.facebook.com/v20.0")
        
        if not self.phone_number_id or not self.access_token:
            logger.warning(
                "WhatsApp credentials not configured. "
                "Set WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_ACCESS_TOKEN environment variables."
            )
    
    def send_text_message(
        self,
        to: str,
        text: str,
        options: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Send a text message via WhatsApp Cloud API.
        
        Args:
            to: Recipient phone number (with country code, e.g., "1234567890")
            text: Message text to send
            options: Optional additional parameters (e.g., preview_url, etc.)
        
        Returns:
            Dictionary with:
                - success: bool
                - message_id: WhatsApp message ID if successful
                - error: Error message if failed
        """
        if not self.phone_number_id or not self.access_token:
            error_msg = "WhatsApp credentials not configured"
            logger.error(error_msg)
            return {
                "success": False,
                "message_id": None,
                "error": error_msg
            }
        
        # Format phone number (remove + if present, ensure it's just digits)
        phone_number = to.replace("+", "").replace(" ", "").replace("-", "")
        
        # Build API URL
        url = f"{self.api_base_url}/{self.phone_number_id}/messages"
        
        # Build request payload
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": phone_number,
            "type": "text",
            "text": {
                "preview_url": options.get("preview_url", False) if options else False,
                "body": text
            }
        }
        
        # Add any additional options
        if options:
            for key, value in options.items():
                if key not in ["preview_url"]:  # Already handled
                    payload[key] = value
        
        # Headers
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        
        try:
            logger.info(f"Sending WhatsApp message to {phone_number}")
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            
            if response.status_code == 200:
                response_data = response.json()
                message_id = response_data.get("messages", [{}])[0].get("id")
                logger.info(f"Message sent successfully. Message ID: {message_id}")
                return {
                    "success": True,
                    "message_id": message_id,
                    "error": None
                }
            else:
                error_msg = f"WhatsApp API error: {response.status_code} - {response.text}"
                logger.error(error_msg)
                return {
                    "success": False,
                    "message_id": None,
                    "error": error_msg
                }
                
        except requests.exceptions.Timeout:
            error_msg = "WhatsApp API request timeout"
            logger.error(error_msg)
            return {
                "success": False,
                "message_id": None,
                "error": error_msg
            }
        except requests.exceptions.RequestException as e:
            error_msg = f"WhatsApp API request error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return {
                "success": False,
                "message_id": None,
                "error": error_msg
            }
        except Exception as e:
            error_msg = f"Unexpected error sending WhatsApp message: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return {
                "success": False,
                "message_id": None,
                "error": error_msg
            }
    
    def send_template_message(
        self,
        to: str,
        template_name: str,
        template_params: Optional[list] = None,
        language_code: str = "en"
    ) -> Dict[str, Any]:
        """
        Send a template message via WhatsApp Cloud API.
        
        Args:
            to: Recipient phone number
            template_name: Name of the approved template
            template_params: Optional list of parameters for the template
            language_code: Language code (default: "en")
        
        Returns:
            Dictionary with success, message_id, and error fields
        """
        if not self.phone_number_id or not self.access_token:
            error_msg = "WhatsApp credentials not configured"
            logger.error(error_msg)
            return {
                "success": False,
                "message_id": None,
                "error": error_msg
            }
        
        phone_number = to.replace("+", "").replace(" ", "").replace("-", "")
        url = f"{self.api_base_url}/{self.phone_number_id}/messages"
        
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": phone_number,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {
                    "code": language_code
                }
            }
        }
        
        if template_params:
            payload["template"]["components"] = [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": str(param)} for param in template_params
                    ]
                }
            ]
        
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        
        try:
            logger.info(f"Sending WhatsApp template message to {phone_number}")
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            
            if response.status_code == 200:
                response_data = response.json()
                message_id = response_data.get("messages", [{}])[0].get("id")
                logger.info(f"Template message sent successfully. Message ID: {message_id}")
                return {
                    "success": True,
                    "message_id": message_id,
                    "error": None
                }
            else:
                error_msg = f"WhatsApp API error: {response.status_code} - {response.text}"
                logger.error(error_msg)
                return {
                    "success": False,
                    "message_id": None,
                    "error": error_msg
                }
                
        except Exception as e:
            error_msg = f"Error sending WhatsApp template message: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return {
                "success": False,
                "message_id": None,
                "error": error_msg
            }
    
    def send_interactive_message(
        self,
        to: str,
        text: str,
        options: list,
        use_list: bool = False
    ) -> Dict[str, Any]:
        """
        Send an interactive message with buttons or a list via WhatsApp Cloud API.
        
        Args:
            to: Recipient phone number (with country code, e.g., "1234567890")
            text: Header text for the interactive message
            options: List of option dictionaries with 'id' and 'title' keys
                     For buttons: max 3 options, id should be command_key
                     For lists: max 10 options, id should be command_key
            use_list: If True, send as list message (4-10 options), else use buttons (1-3 options)
        
        Returns:
            Dictionary with:
                - success: bool
                - message_id: WhatsApp message ID if successful
                - error: Error message if failed
        """
        if not self.phone_number_id or not self.access_token:
            error_msg = "WhatsApp credentials not configured"
            logger.error(error_msg)
            return {
                "success": False,
                "message_id": None,
                "error": error_msg
            }
        
        # Validate options
        if use_list:
            if len(options) < 1 or len(options) > 10:
                error_msg = f"List messages require 1-10 options, got {len(options)}"
                logger.error(error_msg)
                return {
                    "success": False,
                    "message_id": None,
                    "error": error_msg
                }
        else:
            if len(options) < 1 or len(options) > 3:
                error_msg = f"Button messages require 1-3 options, got {len(options)}"
                logger.error(error_msg)
                return {
                    "success": False,
                    "message_id": None,
                    "error": error_msg
                }
        
        # Format phone number
        phone_number = to.replace("+", "").replace(" ", "").replace("-", "")
        url = f"{self.api_base_url}/{self.phone_number_id}/messages"
        
        # Build interactive payload
        if use_list:
            # List message format
            # Split text into header (max 60) and body (max 1024)
            if len(text) <= 60:
                # Short text - use as header, body can be generic
                header_text = text
                body_text = "Please select an option:"
            else:
                # Long text - first 60 chars as header, rest as body
                header_text = text[:57] + "..."
                body_text = text[60:1024] if len(text) > 60 else text
            
            list_sections = [{
                "title": "Select an option",
                "rows": [
                    {
                        "id": opt.get("id", str(i)),
                        "title": opt.get("title", f"Option {i+1}"),
                        "description": opt.get("description", "")[:72]  # Max 72 chars
                    }
                    for i, opt in enumerate(options)
                ]
            }]
            
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": phone_number,
                "type": "interactive",
                "interactive": {
                    "type": "list",
                    "header": {
                        "type": "text",
                        "text": header_text
                    },
                    "body": {
                        "text": body_text
                    },
                    "footer": {
                        "text": ""
                    },
                    "action": {
                        "button": "Select",
                        "sections": list_sections
                    }
                }
            }
        else:
            # Button message format
            buttons = [
                {
                    "type": "reply",
                    "reply": {
                        "id": opt.get("id", str(i)),
                        "title": opt.get("title", f"Option {i+1}")[:20]  # Max 20 chars
                    }
                }
                for i, opt in enumerate(options)
            ]
            
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": phone_number,
                "type": "interactive",
                "interactive": {
                    "type": "button",
                    "body": {
                        "text": text[:1024]  # Max 1024 chars for button body
                    },
                    "action": {
                        "buttons": buttons
                    }
                }
            }
        
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        
        try:
            logger.info(f"Sending WhatsApp interactive message ({'list' if use_list else 'button'}) to {phone_number} with {len(options)} options")
            logger.debug(f"Interactive message payload: {json.dumps(payload, indent=2)}")
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            
            if response.status_code == 200:
                response_data = response.json()
                message_id = response_data.get("messages", [{}])[0].get("id")
                logger.info(f"Interactive message sent successfully. Message ID: {message_id}")
                return {
                    "success": True,
                    "message_id": message_id,
                    "error": None
                }
            else:
                error_msg = f"WhatsApp API error: {response.status_code} - {response.text}"
                logger.error(error_msg)
                logger.error(f"Failed payload was: {json.dumps(payload, indent=2)}")
                return {
                    "success": False,
                    "message_id": None,
                    "error": error_msg
                }
                
        except requests.exceptions.Timeout:
            error_msg = "WhatsApp API request timeout"
            logger.error(error_msg)
            return {
                "success": False,
                "message_id": None,
                "error": error_msg
            }
        except requests.exceptions.RequestException as e:
            error_msg = f"WhatsApp API request error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return {
                "success": False,
                "message_id": None,
                "error": error_msg
            }
        except Exception as e:
            error_msg = f"Unexpected error sending WhatsApp interactive message: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return {
                "success": False,
                "message_id": None,
                "error": error_msg
            }
    
    def mark_message_as_read(
        self,
        message_id: str
    ) -> Dict[str, Any]:
        """
        Mark a message as read via WhatsApp Cloud API.

        This shows the user that their message has been read (blue checkmarks).

        Args:
            message_id: WhatsApp message ID to mark as read

        Returns:
            Dictionary with success and error fields
        """
        if not self.phone_number_id or not self.access_token:
            error_msg = "WhatsApp credentials not configured"
            logger.warning(error_msg)
            return {
                "success": False,
                "error": error_msg
            }

        url = f"{self.api_base_url}/{self.phone_number_id}/messages"

        payload = {
            "messaging_product": "whatsapp",
            "status": "read",
            "message_id": message_id
        }

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }

        try:
            response = requests.post(url, json=payload, headers=headers, timeout=5)

            if response.status_code == 200:
                logger.debug(f"Message {message_id} marked as read")
                return {
                    "success": True,
                    "error": None
                }
            else:
                logger.debug(f"Could not mark message as read (status: {response.status_code})")
                return {
                    "success": True,
                    "error": None
                }

        except Exception as e:
            logger.debug(f"Could not mark message as read: {str(e)}")
            return {
                "success": True,
                "error": None
            }

    def send_typing_indicator(
        self,
        to: str,
        message_id: str = None
    ) -> Dict[str, Any]:
        """
        Send a native typing indicator to show "typing..." in the user's chat.

        WhatsApp Cloud API supports native typing indicators that show "typing..."
        at the bottom of the chat. The indicator lasts up to 25 seconds or until
        a message is sent, whichever comes first.

        Args:
            to: Recipient phone number
            message_id: The message ID we're responding to (required)

        Returns:
            Dictionary with success and error fields
        """
        if not self.phone_number_id or not self.access_token:
            return {"success": False, "error": "WhatsApp credentials not configured"}

        if not message_id:
            logger.debug("No message_id provided for typing indicator")
            return {"success": False, "error": "No message_id provided"}

        phone_number = to.replace("+", "").replace(" ", "").replace("-", "")
        url = f"{self.api_base_url}/{self.phone_number_id}/messages"

        # Use native WhatsApp typing indicator
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": phone_number,
            "typing_indicator": {
                "type": "text"
            },
            "context": {
                "message_id": message_id
            }
        }

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }

        try:
            response = requests.post(url, json=payload, headers=headers, timeout=10)

            if response.status_code == 200:
                logger.info(f"Typing indicator sent to {phone_number}")
                return {"success": True, "error": None}
            else:
                logger.debug(f"Could not send typing indicator: {response.status_code} - {response.text}")
                return {"success": False, "error": f"API returned {response.status_code}"}

        except Exception as e:
            logger.debug(f"Could not send typing indicator: {str(e)}")
            return {"success": False, "error": str(e)}

    def remove_typing_indicator(
        self,
        to: str,
        message_id: str
    ) -> Dict[str, Any]:
        """
        Remove typing indicator - not needed with native WhatsApp typing.

        The native typing indicator automatically disappears when a message is sent,
        so this method is a no-op but kept for API compatibility.

        Args:
            to: Recipient phone number
            message_id: The message ID

        Returns:
            Dictionary with success (always True since nothing to do)
        """
        # Native typing indicator auto-clears when message is sent
        # No action needed
        return {"success": True, "error": None}

