"""
WhatsApp LLM Order Extraction Service

Handles LLM-based order extraction from free-form text messages.
"""
import sys
from pathlib import Path
import logging
import json
from typing import Dict, List, Any, Optional

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.rag_knowledge_base.services.llm_service import create_default_service

logger = logging.getLogger(__name__)


class WhatsAppLLMOrderService:
    """Service for extracting orders from free-form text using LLM"""
    
    def __init__(self):
        """Initialize the LLM order service"""
        self.llm_service = create_default_service()
        logger.info("WhatsAppLLMOrderService initialized")
    
    def format_menu_for_llm(self, menu_items: List[Dict[str, Any]], language: str = 'en') -> str:
        """
        Format menu items for LLM context.
        
        Args:
            menu_items: List of menu item dictionaries
            language: Language code ('en' or 'ar')
        
        Returns:
            Formatted menu string for LLM
        """
        if not menu_items:
            return "No menu items available."
        
        # Group by category
        categories = {}
        for item in menu_items:
            cat_id = item.get('category_id')
            cat_name = item.get('category_name', 'Other')
            if cat_id not in categories:
                categories[cat_id] = {
                    'name': cat_name,
                    'items': []
                }
            categories[cat_id]['items'].append(item)
        
        # Format menu
        menu_text = "MENU ITEMS:\n\n"
        for cat_id, cat_data in categories.items():
            menu_text += f"=== {cat_data['name']} ===\n"
            for item in cat_data['items']:
                name = item.get('name', item.get('name_en', ''))
                price = item.get('price', 0)
                description = item.get('description', item.get('description_en', ''))
                item_id = item.get('id')
                
                menu_text += f"- {name} (ID: {item_id}) - ${price:.2f}"
                if description:
                    menu_text += f"\n  {description}"
                menu_text += "\n"
            menu_text += "\n"
        
        return menu_text
    
    def extract_order_from_text(
        self,
        user_text: str,
        menu_items: List[Dict[str, Any]],
        previous_order: Optional[List[Dict[str, Any]]] = None,
        language: str = 'en'
    ) -> Dict[str, Any]:
        """
        Extract order items from free-form text using LLM.
        
        Args:
            user_text: User's free-form order text
            menu_items: List of available menu items
            previous_order: Optional previous order to edit
            language: Language code ('en' or 'ar')
        
        Returns:
            Dictionary with:
                - items: List of {menu_item_id, quantity, item_name, price}
                - total: Total amount
                - confidence: Confidence score (0-1)
                - message: Human-readable order summary
        """
        try:
            # Format menu for LLM
            menu_text = self.format_menu_for_llm(menu_items, language)
            
            # Build system prompt
            system_prompt = """You are an order extraction assistant for a restaurant. 
Your task is to extract order items from customer messages and match them to menu items.

CRITICAL: DO NOT EXTRACT ORDERS FROM QUESTIONS!
- If the message is asking a question (e.g., "what is the difference", "what's in", "does it contain", "tell me about", "what is", "how is"), return empty items: {"items": [], "total": 0, "confidence": 0, "message": "This appears to be a question, not an order"}
- Only extract orders when the user is clearly placing an order (mentioning quantities like "2 burgers", "1 pizza", "3 colas", "i want", "give me", "i'll take")
- If the message contains quantities and item names (even if not perfectly formatted), extract it as an order
- Be flexible with item names - match variations like "cola" to "Coca-Cola", "burger" to "Classic Burger", etc.

CRITICAL RULES FOR QUANTITIES AND ITEM TYPES:
1. When user says a quantity without specifying item type (e.g., "2 burgers", "3 pizzas"), ALWAYS use the SAME item type for ALL quantities
   - Example: "2 burgers" → 2x Classic Burger (NOT 1x Classic Burger + 1x Cheeseburger)
   - Example: "3 pizzas" → 3x Margherita Pizza (NOT different pizza types)
   - Default to the most common/basic item in that category (usually the first one or the one with "Classic" in the name)

2. Only use DIFFERENT item types when the user explicitly mentions different types:
   - Example: "1 classic burger and 1 cheeseburger" → 1x Classic Burger + 1x Cheeseburger ✓
   - Example: "2 burgers" → 2x Classic Burger (same type) ✓

3. Match items by name (be flexible with variations, abbreviations, and typos)

4. Extract quantities correctly:
   - "2 burgers" = 2 of the SAME burger type
   - "1 burger and 1 cheeseburger" = 1 of each type
   - Default to 1 if quantity not specified

5. Return ONLY valid JSON in this exact format:
{
    "items": [
        {"menu_item_id": <id>, "quantity": <number>, "item_name": "<name>", "price": <price>}
    ],
    "total": <total_amount>,
    "confidence": <0.0-1.0>,
    "message": "<human-readable summary>"
}

6. If an item cannot be matched to the menu, exclude it from the order

7. If previous_order is provided, treat the user_text as modifications to that order

8. For edits: add new items, remove items mentioned for removal, update quantities

9. confidence should reflect how certain you are about the matches (0.0 = uncertain, 1.0 = very certain)

REMEMBER: 
- When user says "2 X" without specifying type, it means 2 of the SAME X, not 2 different types of X!
- If the message is a QUESTION, return empty items - do NOT extract an order!
"""
            
            # Build user prompt
            user_prompt = f"""Menu:
{menu_text}

Customer message: "{user_text}"

EXAMPLES OF VALID ORDERS (extract these):
- "2 burgers" → Extract 2x Classic Burger (same type)
- "2 burgers and 3 colas" → Extract 2x Classic Burger + 3x Cola
- "1 classic burger and 1 cheeseburger" → Extract 1x Classic Burger + 1x Cheeseburger
- "3 pizzas" → Extract 3x Margherita Pizza (same type)
- "i want 2 burgers" → Extract 2x Classic Burger
- "give me 1 burger and 2 colas" → Extract 1x Classic Burger + 2x Cola

EXAMPLES OF QUESTIONS (return empty items):
- "what is the difference between classic burger and cheeseburger" → Return empty items (this is a question)
- "what's in the burger" → Return empty items (this is a question)
- "does pizza contain gluten" → Return empty items (this is a question)

IMPORTANT RULES:
1. When quantity is specified without item type, use the SAME item type for all quantities!
2. Match item names flexibly: "cola" → "Coca-Cola", "burger" → "Classic Burger", "pizza" → "Margherita Pizza"
3. If the message contains numbers + item names, it's likely an order - extract it!
4. Only return empty items if it's CLEARLY a question (starts with "what", "how", "does", "is", etc. AND asks about information)
"""
            
            if previous_order:
                prev_items = ", ".join([f"{item.get('quantity', 1)}x {item.get('item_name', 'item')}" for item in previous_order])
                user_prompt += f"\nPrevious order: {prev_items}\n"
                user_prompt += "The customer wants to modify this order. Extract the updated order.\n"
            
            user_prompt += "\nExtract the order and return ONLY valid JSON (no markdown, no code blocks, just the JSON object)."
            
            # Call LLM
            logger.info(f"Calling LLM to extract order from: {user_text[:100]}")
            response = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.2,  # Low temperature for consistent extraction
                max_tokens=1000
            )
            
            # Parse JSON response
            # Try to extract JSON from response (might be wrapped in markdown)
            response = response.strip()
            if response.startswith("```"):
                # Remove markdown code blocks
                response = response.split("```")[1]
                if response.startswith("json"):
                    response = response[4:]
                response = response.strip()
            elif response.startswith("```json"):
                response = response[7:].strip()
                if response.endswith("```"):
                    response = response[:-3].strip()
            
            # Parse JSON
            try:
                order_data = json.loads(response)
            except json.JSONDecodeError:
                # Try to find JSON object in response
                import re
                json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', response, re.DOTALL)
                if json_match:
                    order_data = json.loads(json_match.group())
                else:
                    raise ValueError("Could not parse JSON from LLM response")
            
            # Validate and normalize response
            if not isinstance(order_data, dict):
                raise ValueError("LLM response is not a dictionary")
            
            items = order_data.get('items', [])
            if not isinstance(items, list):
                raise ValueError("Items must be a list")
            
            # Validate each item
            validated_items = []
            total = 0.0
            for item in items:
                if not isinstance(item, dict):
                    continue
                
                menu_item_id = item.get('menu_item_id')
                quantity = int(item.get('quantity', 1))
                item_name = item.get('item_name', '')
                price = float(item.get('price', 0))
                
                if menu_item_id and quantity > 0:
                    validated_items.append({
                        'menu_item_id': menu_item_id,
                        'quantity': quantity,
                        'item_name': item_name,
                        'price': price
                    })
                    total += price * quantity
            
            order_data['items'] = validated_items
            order_data['total'] = total
            order_data['confidence'] = float(order_data.get('confidence', 0.5))
            
            logger.info(f"Extracted order: {len(validated_items)} items, total: ${total:.2f}, confidence: {order_data['confidence']:.2f}")
            
            return order_data
            
        except Exception as e:
            logger.error(f"Error extracting order from text: {e}", exc_info=True)
            return {
                'items': [],
                'total': 0.0,
                'confidence': 0.0,
                'message': f"Sorry, I couldn't understand your order. Please try again or use the menu options.",
                'error': str(e)
            }
    
    def format_order_summary(self, order_data: Dict[str, Any], language: str = 'en') -> str:
        """
        Format order data as a human-readable summary.
        
        Args:
            order_data: Order data from extract_order_from_text
            language: Language code ('en' or 'ar')
        
        Returns:
            Formatted order summary string
        """
        items = order_data.get('items', [])
        total = order_data.get('total', 0.0)
        
        if not items:
            if language == 'ar':
                return "لا توجد عناصر في الطلب."
            return "No items in order."
        
        if language == 'ar':
            summary = "📋 طلبك:\n\n"
            for item in items:
                qty = item.get('quantity', 1)
                name = item.get('item_name', '')
                price = item.get('price', 0)
                subtotal = qty * price
                summary += f"• {qty}x {name} - ${subtotal:.2f}\n"
            summary += f"\n💰 الإجمالي: ${total:.2f}"
        else:
            summary = "📋 Your Order:\n\n"
            for item in items:
                qty = item.get('quantity', 1)
                name = item.get('item_name', '')
                price = item.get('price', 0)
                subtotal = qty * price
                summary += f"• {qty}x {name} - ${subtotal:.2f}\n"
            summary += f"\n💰 Total: ${total:.2f}"
        
        return summary


