# WhatsApp LLM-Based Flow

This document describes the new LLM-based flow for WhatsApp ordering, which allows customers to place orders using free-form text instead of navigating through menu options.

## Overview

The WhatsApp bot now supports two modes:
1. **Traditional Flow** (default): Menu-based navigation with buttons/options
2. **LLM Flow**: Free-form text ordering with AI-powered order extraction

## Configuration

Set the environment variable `WHATSAPP_LLM_MODE` to switch between modes:

```bash
# Traditional menu-based flow (default)
WHATSAPP_LLM_MODE=traditional

# LLM-based free-form ordering
WHATSAPP_LLM_MODE=llm
```

## LLM Flow Behavior

### 1. Welcome Message
When a user sends their first message (e.g., "hey", "hi", "hello"), they receive a welcome message with options:
- **Menu** - View full menu
- **Contact Us** - Contact information
- **Location** - Restaurant location

### 2. Menu Display
When the user selects "Menu" or types "menu", the bot:
- Sends the **complete menu** in one message (all categories and items)
- Prompts the user to write their order freely

### 3. Order Extraction
The user can write their order in natural language, for example:
- "2 burgers and 3 colas"
- "1 large pizza"
- "3 shawarma"

The system uses ChatGPT to:
- Extract menu items from the text
- Match items to the menu (handles variations, typos, abbreviations)
- Extract quantities
- Calculate totals

### 4. Order Confirmation
After extraction, the bot shows:
- A formatted order summary
- Options to:
  - **Confirm** - Proceed with order
  - **Edit** - Modify the order
  - **Cancel** - Cancel and start over

### 5. Order Processing
When confirmed:
- Items are added to the cart
- The system proceeds with the existing checkout flow
- Order is sent to CRM as usual

## Voice Message Support

The system now supports **voice messages**:
- Voice messages are automatically transcribed using OpenAI Whisper
- Transcribed text is processed as a regular text message
- Works seamlessly with the LLM flow

## Technical Details

### Files Modified/Created

1. **config/config.py**
   - Added `WHATSAPP_LLM_MODE` environment variable

2. **src/rag_knowledge_base/services/whatsapp_llm_order_service.py** (NEW)
   - LLM-based order extraction service
   - Formats menu for LLM context
   - Extracts orders from free-form text

3. **src/rag_knowledge_base/services/whatsapp_bot_service.py**
   - Added `_handle_llm_flow()` method
   - Added LLM flow state management
   - Integrated with existing cart/order system

4. **src/rag_knowledge_base/api/whatsapp_routes.py**
   - Added voice message transcription support
   - Integrated with OpenAI Whisper API

### LLM Flow States

The system uses session context to track flow state:
- `welcome` - Initial welcome message
- `menu_sent` - Menu has been sent, waiting for order
- `waiting_for_order` - Waiting for user's free-form order text
- `order_confirmation` - Showing order summary, waiting for confirm/edit/cancel

### Order Extraction

The order extraction uses a structured prompt that:
- Provides the full menu as context
- Instructs the LLM to extract items, quantities, and prices
- Returns structured JSON with order details
- Handles previous orders for editing

## Usage Example

**User:** "hey"
**Bot:** "Hello! 👋 How can I help you today? 1️⃣ Menu 2️⃣ Contact Us 3️⃣ Location"

**User:** "menu"
**Bot:** [Sends full menu] "📝 Write your order now..."

**User:** "2 burgers and 3 colas"
**Bot:** "📋 Your Order: • 2x Burger - $20.00 • 3x Cola - $9.00 💰 Total: $29.00 ✅ Is this correct? Type: Yes/Confirm, Edit, or Cancel"

**User:** "yes"
**Bot:** "Order confirmed! Processing..." [Proceeds to checkout]

## Customization

### Contact Information
Edit `_handle_llm_contact()` in `whatsapp_bot_service.py` to customize contact details.

### Location Information
Edit `_handle_llm_location()` in `whatsapp_bot_service.py` to customize location details.

### Welcome Message
Edit `_handle_llm_welcome()` in `whatsapp_bot_service.py` to customize the welcome message.

### Order Extraction Prompt
Edit the system prompt in `whatsapp_llm_order_service.py` `extract_order_from_text()` method to customize order extraction behavior.

## Requirements

- OpenAI API key configured (for LLM order extraction and Whisper transcription)
- WhatsApp Business API access token configured
- Menu items must be seeded in the database

## Notes

- The LLM flow maintains compatibility with the existing cart and order system
- Voice messages require OpenAI Whisper API access
- The system handles both English and Arabic (based on session language)
- Low confidence extractions will prompt the user to try again


