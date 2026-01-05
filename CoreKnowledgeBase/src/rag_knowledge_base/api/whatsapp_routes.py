"""
WhatsApp Webhook Routes

Handles incoming WhatsApp messages and webhook verification.
Supports two modes:
- "direct": Pass messages directly to AI service (like web UI)
- "flow": Use node-based flow system with menus and navigation
"""
import sys
from pathlib import Path
import json
import logging

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from flask import request, jsonify
import requests
from typing import Optional
from config.config import WHATSAPP_CONFIG, OPENAI_API_KEY, WEB_SEARCH_ENABLED, GPT5_MINI_ENABLED
from src.rag_knowledge_base.services.whatsapp_bot_service import WhatsAppBotService
from src.rag_knowledge_base.services.whatsapp_intent_resolver import WhatsAppIntentResolver
from src.rag_knowledge_base.services.whatsapp_message_sender import WhatsAppMessageSender
from src.rag_knowledge_base.services.whatsapp_direct_service import WhatsAppDirectService
from src.rag_knowledge_base.services.llm_service import create_default_service
from src.rag_knowledge_base.query_layer.rag_processor import RAGProcessor

logger = logging.getLogger(__name__)


def transcribe_whatsapp_audio(audio_id: str, phone_number: str) -> Optional[str]:
    """
    Transcribe WhatsApp audio message using OpenAI Whisper API.
    
    Args:
        audio_id: WhatsApp media ID for the audio file
        phone_number: User's phone number (for logging)
    
    Returns:
        Transcribed text or None if transcription fails
    """
    try:
        # Get audio URL from WhatsApp API
        access_token = WHATSAPP_CONFIG.get("access_token")
        phone_number_id = WHATSAPP_CONFIG.get("phone_number_id")
        api_base_url = WHATSAPP_CONFIG.get("api_base_url", "https://graph.facebook.com/v20.0")
        
        if not access_token or not phone_number_id:
            logger.error("WhatsApp access token or phone number ID not configured")
            return None
        
        # Get media URL
        media_url = f"{api_base_url}/{audio_id}"
        headers = {
            "Authorization": f"Bearer {access_token}"
        }
        
        logger.info(f"Fetching audio media from WhatsApp API: {media_url}")
        media_response = requests.get(media_url, headers=headers, timeout=30)
        
        if media_response.status_code != 200:
            logger.error(f"Failed to fetch audio media: {media_response.status_code} - {media_response.text}")
            return None
        
        media_data = media_response.json()
        audio_url = media_data.get("url")
        
        if not audio_url:
            logger.error("No URL in media response")
            return None
        
        # Download audio file
        logger.info(f"Downloading audio file from: {audio_url}")
        audio_response = requests.get(audio_url, headers=headers, timeout=30)
        
        if audio_response.status_code != 200:
            logger.error(f"Failed to download audio: {audio_response.status_code}")
            return None
        
        # Save to temporary file
        import tempfile
        import os
        with tempfile.NamedTemporaryFile(delete=False, suffix='.ogg') as temp_file:
            temp_file.write(audio_response.content)
            temp_file_path = temp_file.name
        
        try:
            # Transcribe using OpenAI Whisper
            from openai import OpenAI
            client = OpenAI(api_key=OPENAI_API_KEY)
            
            logger.info(f"Transcribing audio file: {temp_file_path}")
            with open(temp_file_path, 'rb') as audio_file:
                transcript = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    language=None  # Auto-detect language
                )
            
            transcribed_text = transcript.text.strip()
            logger.info(f"Successfully transcribed audio from {phone_number}: {transcribed_text[:100]}")
            return transcribed_text
            
        finally:
            # Clean up temporary file
            try:
                os.unlink(temp_file_path)
            except Exception as e:
                logger.warning(f"Failed to delete temp file {temp_file_path}: {e}")
        
    except Exception as e:
        logger.error(f"Error transcribing audio from {phone_number}: {e}", exc_info=True)
        return None


def register_whatsapp_routes(app, rag_processor: RAGProcessor = None):
    """
    Register WhatsApp webhook routes with the Flask app.

    Args:
        app: Flask application instance
        rag_processor: Optional RAG processor for answering questions
    """
    # Check which mode we're running in
    message_mode = WHATSAPP_CONFIG.get("message_mode", "flow").lower()
    logger.info(f"WhatsApp message mode: {message_mode}")

    # Initialize services based on mode
    message_sender = WhatsAppMessageSender()
    direct_service = None
    bot_service = None

    if message_mode == "direct":
        # Direct mode: Initialize OptimizedReasoningAgentService
        try:
            from src.rag_knowledge_base.services.optimized_reasoning_agent_service import OptimizedReasoningAgentService

            reasoning_agent = OptimizedReasoningAgentService(
                llm_service=rag_processor.llm_service if rag_processor else create_default_service(),
                embedding_service=rag_processor.embedding_service if rag_processor else None,
                vector_store=rag_processor.vector_store if rag_processor else None,
                enable_web_search=WEB_SEARCH_ENABLED,
                enable_gpt5=GPT5_MINI_ENABLED
            )
            direct_service = WhatsAppDirectService(
                reasoning_agent=reasoning_agent,
                message_sender=message_sender
            )
            logger.info("WhatsApp DIRECT mode initialized - messages go directly to AI service")
        except Exception as e:
            logger.error(f"Failed to initialize direct mode, falling back to flow mode: {e}")
            message_mode = "flow"

    if message_mode == "flow":
        # Flow mode: Initialize traditional bot service
        llm_service = create_default_service()
        intent_resolver = WhatsAppIntentResolver(llm_service)
        bot_service = WhatsAppBotService(
            intent_resolver=intent_resolver,
            message_sender=message_sender,
            rag_processor=rag_processor
        )
        logger.info("WhatsApp FLOW mode initialized - using node-based flow system")

    # Helper function to process message with appropriate service
    def process_message(phone: str, text: str, meta: dict):
        if direct_service:
            return direct_service.handle_message(phone, text, meta)
        elif bot_service:
            return bot_service.handle_incoming_message(phone, text, meta)
        else:
            logger.error("No message handler available!")
            return {"success": False, "error": "No handler"}

    @app.route('/webhooks/whatsapp', methods=['GET', 'POST'])
    @app.route('/api/whatsapp/webhook', methods=['GET', 'POST'])  # Alias for Facebook's expected URL
    def whatsapp_webhook():
        """
        WhatsApp webhook endpoint for receiving messages and verification.
        
        GET: Verification endpoint (Meta calls this with hub.mode, hub.verify_token, hub.challenge)
        POST: Receive incoming messages
        """
        if request.method == 'GET':
            # WhatsApp webhook verification
            verify_token = request.args.get('hub.verify_token')
            challenge = request.args.get('hub.challenge')
            mode = request.args.get('hub.mode')
            
            logger.info(f"WhatsApp webhook verification request: mode={mode}, verify_token={verify_token}")
            
            # Verify the token matches our configured token
            expected_token = WHATSAPP_CONFIG.get("verify_token")
            
            if not expected_token:
                logger.error("WHATSAPP_VERIFY_TOKEN not configured")
                return jsonify({"error": "Webhook verification token not configured"}), 500
            
            if mode == 'subscribe' and verify_token == expected_token:
                logger.info("WhatsApp webhook verification successful")
                # Return the challenge to complete verification
                return challenge, 200
            else:
                logger.warning(f"WhatsApp webhook verification failed: token mismatch or invalid mode")
                return jsonify({"error": "Verification failed"}), 403
        
        elif request.method == 'POST':
            # Handle incoming WhatsApp messages
            try:
                payload = request.get_json()
                
                if not payload:
                    logger.warning("Empty payload received from WhatsApp")
                    return jsonify({"status": "ok"}), 200
                
                logger.info(f"WhatsApp webhook payload received: {json.dumps(payload, indent=2)}")
                
                # Parse WhatsApp webhook payload structure
                # WhatsApp sends: { "object": "whatsapp_business_account", "entry": [...] }
                if payload.get('object') != 'whatsapp_business_account':
                    logger.warning(f"Unexpected webhook object: {payload.get('object')}")
                    return jsonify({"status": "ok"}), 200
                
                # Process each entry
                entries = payload.get('entry', [])
                for entry in entries:
                    changes = entry.get('changes', [])
                    for change in changes:
                        value = change.get('value', {})
                        
                        # Handle messages
                        messages = value.get('messages', [])
                        for message in messages:
                            # Extract message details
                            from_number = message.get('from')  # Phone number
                            message_id = message.get('id')
                            message_type = message.get('type')
                            
                            # Mark message as read immediately to show typing/activity indicator
                            if message_id:
                                try:
                                    message_sender.mark_message_as_read(message_id)
                                    logger.debug(f"Marked message {message_id} as read")
                                except Exception as e:
                                    logger.warning(f"Failed to mark message as read: {e}")

                            # Handle text messages
                            if message_type == 'text':
                                message_text = message.get('text', {}).get('body', '')

                                logger.info(f"Processing WhatsApp text message from {from_number}: {message_text[:100]}")

                                # Handle the message via appropriate service (direct or flow)
                                result = process_message(
                                    from_number,
                                    message_text,
                                    {
                                        'message_id': message_id,
                                        'message_type': message_type,
                                        'webhook_payload': message
                                    }
                                )

                                if result.get('success'):
                                    logger.info(f"Successfully processed message from {from_number}")
                                else:
                                    logger.error(f"Error processing message from {from_number}: {result.get('error')}")
                            
                            # Handle interactive messages (button clicks and list selections)
                            elif message_type == 'interactive':
                                interactive = message.get('interactive', {})
                                interactive_type = interactive.get('type')

                                # Extract the selected option ID or title
                                if interactive_type == 'button_reply':
                                    # In direct mode, use the button title (human readable)
                                    # In flow mode, use the button id (command key)
                                    if direct_service:
                                        message_text = interactive.get('button_reply', {}).get('title', '')
                                    else:
                                        message_text = interactive.get('button_reply', {}).get('id', '')
                                elif interactive_type == 'list_reply':
                                    if direct_service:
                                        message_text = interactive.get('list_reply', {}).get('title', '')
                                    else:
                                        message_text = interactive.get('list_reply', {}).get('id', '')
                                else:
                                    logger.warning(f"Unknown interactive type: {interactive_type}")
                                    message_text = ''

                                if message_text:
                                    logger.info(f"Processing WhatsApp interactive message from {from_number}: {interactive_type} -> {message_text}")

                                    # Handle the message via appropriate service
                                    result = process_message(
                                        from_number,
                                        message_text,
                                        {
                                            'message_id': message_id,
                                            'message_type': message_type,
                                            'interactive_type': interactive_type,
                                            'webhook_payload': message
                                        }
                                    )

                                    if result.get('success'):
                                        logger.info(f"Successfully processed interactive message from {from_number}")
                                    else:
                                        logger.error(f"Error processing interactive message from {from_number}: {result.get('error')}")
                                else:
                                    logger.warning(f"Could not extract option ID from interactive message: {interactive}")
                            
                            elif message_type == 'audio':
                                # Handle voice messages - transcribe and process as text
                                logger.info(f"Received audio message from {from_number}")
                                audio_id = message.get('audio', {}).get('id')

                                if audio_id:
                                    # Transcribe audio using OpenAI Whisper
                                    transcribed_text = transcribe_whatsapp_audio(audio_id, from_number)

                                    if transcribed_text:
                                        logger.info(f"Transcribed audio from {from_number}: {transcribed_text[:100]}")

                                        # Process transcribed text via appropriate service
                                        result = process_message(
                                            from_number,
                                            transcribed_text,
                                            {
                                                'message_id': message_id,
                                                'message_type': message_type,
                                                'audio_id': audio_id,
                                                'transcribed': True,
                                                'webhook_payload': message
                                            }
                                        )

                                        if result.get('success'):
                                            logger.info(f"Successfully processed transcribed audio from {from_number}")
                                        else:
                                            logger.error(f"Error processing transcribed audio from {from_number}: {result.get('error')}")
                                    else:
                                        logger.warning(f"Failed to transcribe audio from {from_number}")
                                        # Send error message
                                        error_msg = "Sorry, I couldn't understand the voice message. Please try typing your message or send the voice message again."
                                        message_sender.send_text_message(from_number, error_msg)
                                else:
                                    logger.warning(f"No audio ID found in audio message from {from_number}")
                            
                            elif message_type in ['image', 'video', 'document']:
                                # For now, just acknowledge non-text messages
                                logger.info(f"Received non-text message type: {message_type} from {from_number}")
                                # Could send a message like "I can only process text messages right now"
                                pass
                            else:
                                logger.info(f"Unsupported message type: {message_type} from {from_number}")
                        
                        # Handle status updates (message delivery status, etc.)
                        statuses = value.get('statuses', [])
                        for status in statuses:
                            logger.debug(f"Message status update: {status}")
                
                # Always return 200 OK quickly
                return jsonify({"status": "ok"}), 200
                
            except Exception as e:
                logger.error(f"Error processing WhatsApp webhook: {e}", exc_info=True)
                # Still return 200 to avoid WhatsApp retrying
                return jsonify({"status": "error", "message": str(e)}), 200
    
    # API endpoint to get WhatsApp configuration (for frontend to check mode)
    @app.route('/api/whatsapp/config', methods=['GET'])
    def get_whatsapp_config():
        """
        Get WhatsApp configuration settings.

        Returns the current WhatsApp message mode so the frontend
        can show/hide WhatsApp flow management pages accordingly.
        """
        return jsonify({
            "message_mode": WHATSAPP_CONFIG.get("message_mode", "flow"),
            "description": {
                "direct": "Messages are sent directly to AI service (like web UI)",
                "flow": "Messages are processed through node-based flow system"
            }
        }), 200

    logger.info("WhatsApp webhook routes registered")


