"""
Flask API routes for the RAG application
The file has these endpoints:
1) /query : Handle RAG query requests (Protected)
2) /query-stream : Handle streaming RAG query requests (Protected)
3) /upload : Handle file upload and ingestion (Protected)
4) /health : API health check (Public)
5) /switch-database : Switch database at runtime (Protected - Admin only)
6) /database/status : Get current database status (Protected)
7) /database/clear-index : Delete all chunks from current database (Protected - Admin only)
8) /notion-reingest : Delete all Notion chunks and re-ingest from Notion (Protected - Admin only)
"""
import sys
from pathlib import Path
import traceback

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import os
import tempfile
import json
import datetime
from werkzeug.utils import secure_filename
from flask import request, jsonify, Response, stream_with_context, g
from src.rag_knowledge_base.query_layer.rag_processor import RAGProcessor
from src.rag_knowledge_base.ingestion_layer.notion_ingestion_service import NotionIngestionService
from src.rag_knowledge_base.utils.print_chunks import save_chunks_to_file
from src.rag_knowledge_base.auth.middleware import require_auth, require_role, rate_limit
from src.rag_knowledge_base.auth.models import Role
# Template checking removed - from scripts.questionClassifier import process_user_query
from src.rag_knowledge_base.api.webhook_routes import register_webhook_routes
from src.rag_knowledge_base.services.optimized_reasoning_agent_service import OptimizedReasoningAgentService
from config.config import WEB_SEARCH_ENABLED, GPT5_MINI_ENABLED
from services.direct_gpt_service import DirectGPTService
from src.rag_knowledge_base.api.conversation_routes import register_conversation_routes


def log_to_file_and_console(message: str, log_file: Path = None) -> None:
    """
    Log message to file only (not console)
    
    Args:
        message: The message to log
        log_file: Path to log file (defaults to project_root/query_logs.txt)
    """
    # Write to file only (overwrite mode)
    if log_file is None:
        log_file = project_root / 'query_logs.txt'
    try:
        with open(log_file, 'w', encoding='utf-8') as f:
            f.write(message + '\n')
    except Exception as e:
        print(f"⚠️ Warning: Could not write to log file: {e}")


def register_routes(app, rag_processor: RAGProcessor):
    """Register all API routes with the Flask app"""

    # Register webhook routes for real-time Notion updates
    register_webhook_routes(app, rag_processor)

    # Register conversation management routes
    
    register_conversation_routes(app)

    # Initialize OptimizedReasoningAgentService for RAG + GPT-5 mini reasoning
    try:
        reasoning_agent = OptimizedReasoningAgentService(
            llm_service=rag_processor.llm_service,
            embedding_service=rag_processor.embedding_service,
            vector_store=rag_processor.vector_store,
            enable_web_search=WEB_SEARCH_ENABLED,
            enable_gpt5=GPT5_MINI_ENABLED
        )
    except Exception as e:
        print(f"⚠️ Failed to initialize OptimizedReasoningAgentService: {e}")
        reasoning_agent = None
    
    @app.route('/query', methods=['POST'])
    @require_auth
    @rate_limit(custom_limits={'per_minute': 50, 'per_hour': 500})
    def handle_query():
        """Handle RAG query requests (Protected)"""
        import time
        from src.rag_knowledge_base.services.logging_service import LoggingService
        from src.rag_knowledge_base.auth.database import get_db_session
        
        start_time = time.time()
        data = request.json
        question = data.get('question')
        conversation_id = data.get('conversation_id')  # Optional - for multi-turn conversations

        # Sanitize conversation_id: convert 'undefined', 'null', empty string to None
        if conversation_id in ['undefined', 'null', '', None]:
            conversation_id = None
        elif conversation_id is not None:
            try:
                # Convert string UUID to UUID object
                from uuid import UUID
                conversation_id = UUID(conversation_id) if isinstance(conversation_id, str) else conversation_id
            except (ValueError, TypeError):
                conversation_id = None

        # Get user info
        current_user = g.current_user
        ip_address = request.headers.get('X-Forwarded-For', request.remote_addr)
        user_agent = request.headers.get('User-Agent', '')

        if not question:
            return jsonify({"error": "No question provided"}), 400

        # Initialize timing variables
        time_classification_ms = None
        time_retrieval_ms = None
        time_llm_response_ms = None
        error_message = None
        answer = None
        sources = []
        rewritten_query = None

        try:
            # Use OptimizedReasoningAgentService for intelligent RAG + GPT-5 mini reasoning
            if reasoning_agent is None:
                raise RuntimeError("OptimizedReasoningAgentService is not available")

            # AUTO-ENABLE conversation mode: always use conversations for context retention
            # If conversation_id is None, the handler will create a new one
            from src.rag_knowledge_base.api.conversation_query_handler import ConversationQueryHandler

            handler = ConversationQueryHandler()
            result, conversation_id, rewritten_query = handler.process_conversational_query(
                question=question,
                user_id=current_user.id,
                conversation_id=conversation_id,
                reasoning_agent=reasoning_agent
            )

            answer = result.get('answer', '')
            sources = result.get('sources', [])
            chunks_used = result.get('chunks_used', [])

            # Check if this is a template file request
            is_template_file = result.get('is_template_file', False)
            template_name = result.get('template_name')
            template_url = result.get('template_url')

            # Determine question_type based on result
            # 1. template - if is_template_file is True
            # 2. rag_question - if sources exist (from qdrant) and not a template
            # 3. reasoning_agent - if neither template nor RAG (web search, no answer, etc.)
            if is_template_file:
                question_type = "template"
            elif sources and len(sources) > 0 and any(s.get('source_type') != 'web' for s in sources):
                # Has sources from knowledge base (not just web)
                question_type = "rag_question"
            else:
                # No RAG sources or only web sources = reasoning agent path
                question_type = "reasoning_agent"

            # Calculate total time
            time_total_ms = int((time.time() - start_time) * 1000)

            # Get LLM info from result metadata
            model_used = result.get('model_used', 'gpt-4o')
            llm_provider = 'openai'
            vector_db = 'qdrant'

            # Log the query
            try:
                db = get_db_session()
                logging_service = LoggingService(db)
                logging_service.log_query(
                    user_id=current_user.id,
                    question=question,
                    answer=answer if not is_template_file else f"Template file: {template_name}",
                    question_type=question_type,
                    sources=sources,
                    chunks_used=chunks_used,
                    time_total_ms=time_total_ms,
                    llm_provider=llm_provider,
                    model_used=model_used,
                    vector_db_used=vector_db,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    is_template_response=is_template_file,
                    template_name=template_name if is_template_file else None
                )
            except Exception as log_error:
                print(f"⚠️ Error logging query: {str(log_error)}")

            # Return response with template metadata if applicable
            response_data = {
                "question": question,
                "answer": answer,
                "sources": sources
            }

            # Add conversation-specific fields if applicable
            if conversation_id is not None:
                response_data['conversation_id'] = str(conversation_id)  # Convert UUID to string
                if rewritten_query:
                    response_data['rewritten_query'] = rewritten_query

            # Add template-specific fields if this is a template file
            if is_template_file:
                response_data['is_template_file'] = True
                response_data['template_name'] = template_name
                response_data['template_url'] = template_url
                response_data['query_type'] = 'template_request'

            return jsonify(response_data)
        except Exception as e:
            error_message = str(e)
            time_total_ms = int((time.time() - start_time) * 1000)
            
            # Log the failed query
            try:
                db = get_db_session()
                logging_service = LoggingService(db)
                logging_service.log_query(
                    user_id=current_user.id,
                    question=question,
                    answer="[Error occurred]",
                    question_type="question",  # All RAG queries are "question" type
                    error_message=error_message,
                    time_total_ms=time_total_ms,
                    ip_address=ip_address,
                    user_agent=user_agent
                )
            except Exception as log_error:
                print(f"⚠️ Error logging failed query: {str(log_error)}")
            
            return jsonify({"error": error_message}), 500

    @app.route('/query-stream', methods=['POST'])
    @require_auth
    @rate_limit(custom_limits={'per_minute': 50, 'per_hour': 500})
    def handle_query_stream():
        """
        Handle streaming RAG query requests (Server-Sent Events) (Protected)

        Request body:
        {
            "question": "Your question here",
            "conversation_id": 123  // Optional - for multi-turn conversations
        }

        Note: Streaming with conversations saves messages after streaming completes.
        """
        import time
        from src.rag_knowledge_base.services.logging_service import LoggingService
        from src.rag_knowledge_base.auth.database import get_db_session

        data = request.json
        question = data.get('question')
        conversation_id = data.get('conversation_id')  # Optional for conversations

        # Sanitize conversation_id: convert 'undefined', 'null', empty string to None
        if conversation_id in ['undefined', 'null', '', None]:
            conversation_id = None
        elif conversation_id is not None:
            try:
                # Convert string UUID to UUID object
                from uuid import UUID
                original_value = conversation_id
                conversation_id = UUID(conversation_id) if isinstance(conversation_id, str) else conversation_id
                print(f"✓ [DEBUG] Successfully converted UUID: {repr(original_value)} -> {repr(conversation_id)} (type: {type(conversation_id).__name__})")
            except (ValueError, TypeError) as e:
                print(f"❌ [DEBUG] Failed to parse UUID: {repr(conversation_id)} - Error: {e}")
                conversation_id = None

        # Get user info
        current_user = g.current_user
        ip_address = request.headers.get('X-Forwarded-For', request.remote_addr)
        user_agent = request.headers.get('User-Agent', '')

        if not question:
            return jsonify({"error": "No question provided"}), 400

        def generate():
            """Generator function for streaming response - RAG + Reasoning Agent"""
            nonlocal conversation_id  # Allow modification of outer scope variable
            start_time = time.time()
            full_answer = ""
            error_message = None

            try:
                # Template checking removed - proceed directly to RAG flow
                # Otherwise, proceed with normal RAG flow
                # Step 1: Retrieval phase - use the same logic as process_query
                yield f"data: {json.dumps({'status': 'searching', 'message': 'Searching documents...'})}\n\n"

                # Use default prompt
                from src.rag_knowledge_base.utils.prompt_templates import get_prompt_config
                from config.config import DEFAULT_TOP_K
                
                # Use simplified question types: "question" for all RAG queries
                question_type = "question"  # All RAG queries are now "question" type
                prompt_config = get_prompt_config(question_type)  # Use question type for prompt selection
                n_results = DEFAULT_TOP_K

                # Generate embedding and search (track retrieval time)
                retrieval_start = time.time()
                embedding = rag_processor.embedding_service.generate_embedding(question)
                results = rag_processor.vector_store.search(
                    query_embedding=embedding,
                    top_k=n_results
                )
                # Filter results to only keep records with score >= 0.35 (35%) and take max 100
                results = [r for r in results if r.get('score', 0) >= 0.35][:100]
                time_retrieval_ms = int((time.time() - retrieval_start) * 1000)

                # Print retrieved chunks contents to file - using the reusable function
                chunks_file = project_root / 'retrieved_chunks.txt'
                save_chunks_to_file(chunks_file, results)

                # Prepare context and sources (same logic as RAGProcessor.process_query)
                context_chunks = []
                sources = []
                chunks_used = []

                for result in results:
                    text = result.get("text", "")
                    context_chunks.append(text)
                    
                    metadata = result.get("metadata", {})
                    source_info = {
                        "file": metadata.get("source", "Unknown"),
                        "similarity": f"{result.get('score', 0):.3f}",
                        "type": metadata.get("file_type", "")
                    }
                    sources.append(source_info)
                    
                    # Store chunks with full info for logging
                    chunks_used.append({
                        "text": text[:500],  # Truncate for storage
                        "source": metadata.get("source", "Unknown"),
                        "score": float(result.get('score', 0)) if isinstance(result.get('score'), (int, float)) else 0.0,
                        "file_type": metadata.get("file_type", ""),
                        "chunk_id": result.get('id') or metadata.get('chunk_id')
                    })

                context = "\n---\n".join(context_chunks)
                
                # Notify client about saved chunks
                yield f"data: {json.dumps({'status': 'chunks_saved', 'message': f'Retrieved {len(results)} chunks saved to {chunks_file}'})}\n\n"

                # Send sources first
                yield f"data: {json.dumps({'status': 'sources', 'sources': sources})}\n\n"

                # Step 2: Generate streaming answer using prompt config
                yield f"data: {json.dumps({'status': 'generating', 'message': 'Generating answer...'})}\n\n"

                # AUTO-CREATE conversation if not provided
                from src.rag_knowledge_base.auth.models import Conversation, ConversationMessage

                print(f"\n🔍 [DEBUG] Before conversation check:")
                print(f"  conversation_id = {repr(conversation_id)}")
                print(f"  conversation_id is None: {conversation_id is None}")

                if conversation_id is None:
                    print(f"\n{'🆕'*40}")
                    print(f"🆕 [DEBUG] conversation_id is None - CREATING NEW CONVERSATION")
                    print(f"{'🆕'*40}\n")
                    # Always create a new conversation when conversation_id is None
                    db = get_db_session()
                    try:
                        new_conversation = Conversation(
                            user_id=current_user.id,
                            title=None,  # Will be set from first message
                            is_active=True,
                            message_count=0
                        )
                        db.add(new_conversation)
                        db.commit()
                        db.refresh(new_conversation)
                        conversation_id = new_conversation.id
                        print(f"\n✨✨✨ NEW CONVERSATION CREATED ✨✨✨")
                        print(f"✨ Conversation ID: {conversation_id}")
                        print(f"✨ Conversation ID (string): {str(conversation_id)}")
                        print(f"✨ About to emit 'conversation_created' event")
                        print(f"✨✨✨✨✨✨✨✨✨✨✨✨✨✨✨✨✨✨✨✨✨✨\n")
                        yield f"data: {json.dumps({'status': 'conversation_created', 'conversation_id': str(conversation_id)})}\n\n"
                        print(f"✅ [DEBUG] Successfully emitted 'conversation_created' event\n")
                    finally:
                        db.close()
                else:
                    print(f"\n{'♻️ '*40}")
                    print(f"♻️  [DEBUG] conversation_id is NOT None - REUSING EXISTING")
                    print(f"♻️  Conversation ID: {conversation_id}")
                    print(f"{'♻️ '*40}\n")
                    yield f"data: {json.dumps({'status': 'conversation_reused', 'conversation_id': str(conversation_id)})}\n\n"
                    print(f"✅ [DEBUG] Successfully emitted 'conversation_reused' event\n")

                # Handle conversation context if conversation_id is provided
                conversation_context = None
                rewritten_query = question

                print(f"\n🔍 [DEBUG] Before conversation context retrieval:")
                print(f"  conversation_id = {repr(conversation_id)}")
                print(f"  Will retrieve context: {conversation_id is not None}")

                if conversation_id is not None:
                    print(f"📚 [DEBUG] Retrieving conversation context for: {conversation_id}")
                    from src.rag_knowledge_base.services.adaptive_memory_service import AdaptiveMemoryService
                    from src.rag_knowledge_base.services.query_rewriter_service import QueryRewriterService
                    from src.rag_knowledge_base.auth.models import Conversation, ConversationMessage

                    # Get conversation context using ADAPTIVE MEMORY
                    db = get_db_session()
                    try:
                        memory_service = AdaptiveMemoryService()
                        adaptive_result = memory_service.get_optimal_context(conversation_id, question, db)

                        conversation_context = adaptive_result["context"]
                        memory_metadata = adaptive_result["metadata"]

                        # DEBUG: Show what strategy was used
                        print(f"\n🧠 [DEBUG] Adaptive Memory Strategy:")
                        print(f"  Strategy: {adaptive_result['strategy']}")
                        print(f"  Message count: {memory_metadata['message_count']}")
                        print(f"  Token estimate: ~{memory_metadata['token_estimate']}")
                        print(f"  Reason: {memory_metadata['strategy_reason']}")

                        # Rewrite query if needed
                        conversation_history = []
                        messages = db.query(ConversationMessage).filter(
                            ConversationMessage.conversation_id == conversation_id
                        ).order_by(ConversationMessage.sequence_number).all()

                        for msg in messages:
                            conversation_history.append({
                                "role": msg.message_type,
                                "content": msg.content
                            })

                        # DEBUG: Log conversation history being used
                        print(f"\n[DEBUG] Query rewriting for: '{question}'")
                        print(f"[DEBUG] Conversation {conversation_id} has {len(messages)} messages")
                        print(f"[DEBUG] History being passed to rewriter:")
                        for i, msg in enumerate(conversation_history[-5:]):  # Show last 5
                            content_preview = msg['content'][:50].replace('\n', ' ')
                            print(f"[DEBUG]   [{i}] {msg['role']}: {content_preview}")

                        if conversation_history:
                            query_rewriter = QueryRewriterService()
                            rewritten_query = query_rewriter.rewrite_if_needed(question, conversation_history)
                            print(f"[DEBUG] Rewritten to: '{rewritten_query}'")
                            if rewritten_query != question:
                                print(f"📝 Query rewritten: '{question}' -> '{rewritten_query}'")
                                yield f"data: {json.dumps({'status': 'query_rewritten', 'original': question, 'rewritten': rewritten_query})}\n\n"
                    finally:
                        db.close()

                system_prompt = prompt_config["system"]
                user_prompt = f"Context:\n{context}\n\nQuestion: {rewritten_query}"

                # ============================================================
                # 📊 LOGGING: Final Query, Prompt, and Response
                # ============================================================
                timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                log_to_file_and_console(f"\n{'='*80}")
                log_to_file_and_console(f"📝 FINAL USER QUERY (after rewriting if applicable)")
                log_to_file_and_console(f"Timestamp: {timestamp}")
                log_to_file_and_console(f"User ID: {current_user.id}")
                log_to_file_and_console(f"{'='*80}")
                log_to_file_and_console(f"{rewritten_query}")
                log_to_file_and_console(f"{'='*80}\n")

                log_to_file_and_console(f"\n{'='*80}")
                log_to_file_and_console(f"📤 FINAL PROMPT SENT TO MODEL")
                log_to_file_and_console(f"{'='*80}")
                log_to_file_and_console(f"SYSTEM PROMPT:\n{system_prompt}")
                log_to_file_and_console(f"\nUSER PROMPT:\n{user_prompt}")
                log_to_file_and_console(f"{'='*80}\n")

                # Stream the LLM response (track LLM time)
                llm_start = time.time()
                for chunk in reasoning_agent.generate_response_stream(rewritten_query, conversation_context=conversation_context):
                    full_answer += chunk
                    yield f"data: {json.dumps({'status': 'streaming', 'chunk': chunk})}\n\n"

                time_llm_response_ms = int((time.time() - llm_start) * 1000)

                # ============================================================
                # 📥 LOGGING: Model Response
                # ============================================================
                log_to_file_and_console(f"\n{'='*80}")
                log_to_file_and_console(f"📥 RESPONSE RETURNED BY MODEL")
                log_to_file_and_console(f"Response Time: {time_llm_response_ms}ms")
                log_to_file_and_console(f"{'='*80}")
                log_to_file_and_console(f"{full_answer}")
                log_to_file_and_console(f"{'='*80}\n")

                # Send completion
                yield f"data: {json.dumps({'status': 'complete', 'full_answer': full_answer})}\n\n"

                # Determine question_type based on sources
                # If sources exist from qdrant, it's a rag_question, otherwise reasoning_agent
                if sources and len(sources) > 0:
                    question_type = "rag_question"
                else:
                    question_type = "reasoning_agent"

                # Save conversation messages if conversation_id is provided
                if conversation_id is not None:
                    try:
                        db = get_db_session()
                        try:
                            from src.rag_knowledge_base.auth.models import Conversation, ConversationMessage

                            # Get the conversation
                            conversation = db.query(Conversation).filter(
                                Conversation.id == conversation_id,
                                Conversation.user_id == current_user.id
                            ).first()

                            if conversation:
                                # Get next sequence number (use actual max from DB, not message_count)
                                from sqlalchemy import func
                                max_seq = db.query(func.max(ConversationMessage.sequence_number)).filter(
                                    ConversationMessage.conversation_id == conversation.id
                                ).scalar()
                                next_seq = (max_seq or 0) + 1

                                # Save user message
                                user_message = ConversationMessage(
                                    conversation_id=conversation.id,
                                    user_id=current_user.id,
                                    message_type="user",
                                    content=question,
                                    sequence_number=next_seq,
                                    rewritten_query=rewritten_query if rewritten_query != question else None
                                )
                                db.add(user_message)

                                # Save assistant message
                                assistant_message = ConversationMessage(
                                    conversation_id=conversation.id,
                                    user_id=current_user.id,
                                    message_type="assistant",
                                    content=full_answer,
                                    sequence_number=next_seq + 1,
                                    sources=sources,
                                    chunks_used=chunks_used,
                                    model_used="gpt-4.1-2025-04-14",
                                    llm_provider="openai"
                                )
                                db.add(assistant_message)

                                # Update conversation metadata
                                conversation.message_count += 2
                                conversation.update_last_message_time()

                                # Auto-generate title from first user message
                                if conversation.title is None and next_seq == 1:
                                    conversation.title = question[:50] + ("..." if len(question) > 50 else "")

                                db.commit()
                                print(f"💾 Saved messages to conversation {conversation.id}")
                                
                                # Update conversation summary using adaptive memory service
                                try:
                                    from src.rag_knowledge_base.services.adaptive_memory_service import AdaptiveMemoryService
                                    adaptive_memory = AdaptiveMemoryService()
                                    adaptive_memory.update_conversation_summary(
                                        conversation_id=conversation.id,
                                        new_user_message=question,
                                        new_assistant_message=full_answer,
                                        db_session=db
                                    )
                                    print(f"✓ Updated conversation summary for conversation {conversation.id}")
                                except Exception as summary_error:
                                    print(f"⚠️ Error updating conversation summary: {str(summary_error)}")
                            else:
                                print(f"⚠️ Conversation {conversation_id} not found")
                        finally:
                            db.close()
                    except Exception as save_error:
                        print(f"⚠️ Error saving conversation messages: {str(save_error)}")

                # Log the query
                time_total_ms = int((time.time() - start_time) * 1000)
                try:
                    db = get_db_session()
                    logging_service = LoggingService(db)
                    logging_service.log_query(
                        user_id=current_user.id,
                        question=question,
                        answer=full_answer,
                        question_type=question_type,
                        sources=sources,
                        chunks_used=chunks_used,
                        time_retrieval_ms=time_retrieval_ms,
                        time_llm_response_ms=time_llm_response_ms,
                        time_total_ms=time_total_ms,
                        llm_provider="openai",
                        model_used="gpt-4.1-2025-04-14",
                        vector_db_used="qdrant",
                        ip_address=ip_address,
                        user_agent=user_agent
                    )
                except Exception as log_error:
                    print(f"⚠️ Error logging query: {str(log_error)}")

            except Exception as e:
                error_message = str(e)
                yield f"data: {json.dumps({'status': 'error', 'error': error_message})}\n\n"

                # Log the failed query
                time_total_ms = int((time.time() - start_time) * 1000)
                try:
                    db = get_db_session()
                    logging_service = LoggingService(db)
                    logging_service.log_query(
                        user_id=current_user.id,
                        question=question,
                        answer="[Error occurred]",
                        question_type="reasoning_agent",
                        error_message=error_message,
                        time_total_ms=time_total_ms,
                        ip_address=ip_address,
                        user_agent=user_agent
                    )
                except Exception as log_error:
                    print(f"⚠️ Error logging failed query: {str(log_error)}")

        return Response(
            stream_with_context(generate()),
            mimetype='text/event-stream',
            headers={
                'Cache-Control': 'no-cache',
                'X-Accel-Buffering': 'no'
            }
        )
    
    @app.route('/upload', methods=['POST'])
    @require_auth
    @rate_limit(custom_limits={'per_minute': 10, 'per_hour': 50})
    def handle_upload():
        """Handle file upload and ingestion (Protected)"""
        try:
            # Check if files were uploaded
            if 'files' not in request.files:
                return jsonify({"error": "No files uploaded"}), 400
            
            files = request.files.getlist('files')
            if not files or all(f.filename == '' for f in files):
                return jsonify({"error": "No files selected"}), 400
            
            # Get the ingestion pipeline from the RAG processor
            # We'll need to access the services directly
            embedding_service = rag_processor.embedding_service
            vector_store = rag_processor.vector_store
            
            # Import here to avoid circular imports
            from src.rag_knowledge_base.ingestion_layer.ingestion_pipeline import DocumentIngestionPipeline
            pipeline = DocumentIngestionPipeline(embedding_service, vector_store)

            processed_files = []
            total_chunks = 0

            # Process each uploaded file
            for file in files:
                if file and file.filename:
                    # Secure the filename
                    filename = secure_filename(file.filename)

                    # Check if file type is supported
                    from src.rag_knowledge_base.utils.text_utils import is_supported_file
                    if not is_supported_file(filename):
                        continue
                    
                    # Save file temporarily
                    with tempfile.NamedTemporaryFile(delete=False, suffix=Path(filename).suffix) as tmp_file:
                        file.save(tmp_file.name)
                        
                        try:
                            # Process the single document
                            chunks_created = pipeline.process_single_document(tmp_file.name)
                            
                            if chunks_created > 0:
                                processed_files.append({
                                    "name": filename,
                                    "chunks": chunks_created
                                })
                                total_chunks += chunks_created
                        
                        finally:
                            # Clean up temporary file
                            try:
                                os.unlink(tmp_file.name)
                            except:
                                pass
            
            if not processed_files:
                return jsonify({"error": "No supported files were processed"}), 400
            
            return jsonify({
                "message": "Files uploaded and processed successfully",
                "total_files": len(processed_files),
                "total_chunks": total_chunks,
                "processed_files": processed_files
            })
            
        except Exception as e:
            return jsonify({"error": f"Error processing upload: {str(e)}"}), 500

    @app.route('/health', methods=['GET'])
    def health_check():
        """Health check endpoint"""
        return jsonify({"status": "healthy"})
    
    @app.route('/database/status', methods=['GET'])
    @require_auth
    def database_status():
        """Get current database status (Protected)"""
        try:
            # Get the ACTUAL current database from the vector_store instance
            # (not from config, which only reflects the startup database)
            current_db = getattr(rag_processor.vector_store, 'db_type', 'unknown')
            index_name = getattr(rag_processor.vector_store, 'index_name', 'tech-corps-docs')
            
            # Get stats from current database
            stats = rag_processor.vector_store.get_stats()
            
            return jsonify({
                "current_database": current_db,
                "index_name": index_name,
                "stats": stats or {},
                "available_databases": ["pinecone", "qdrant", "azure"]
            })
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"❌ Error in /database/status: {error_details}")
            return jsonify({
                "error": str(e),
                "current_database": "unknown",
                "index_name": "unknown",
                "stats": {},
                "available_databases": ["pinecone", "qdrant", "azure"]
            }), 200  # Return 200 with error info so UI still loads

    @app.route('/database/clear-index', methods=['POST'])
    @require_role([Role.ADMIN])
    def clear_index():
        """Delete all chunks/documents in the currently connected index and return status/counts (Admin only)"""
        # Delegate the clear operation to the active vector store implementation
        try:
            vector_store = rag_processor.vector_store
            if not hasattr(vector_store, 'clear_index'):
                return jsonify({"status": "error", "message": "clear_index not implemented on current vector store"}), 500

            result, status_code = vector_store.clear_index()
            return jsonify(result), status_code

        except Exception as e:
            error_details = traceback.format_exc()
            print(f"\u274c Error in /database/clear-index: {error_details}")
            return jsonify({
                "status": "error",
                "error": str(e)
            }), 500
    
    @app.route('/switch-database', methods=['POST'])
    @require_role([Role.ADMIN])
    def switch_database():
        """Switch to a different database at runtime (Admin only)"""
        try:
            data = request.json
            new_db = data.get('database')
            
            if not new_db:
                return jsonify({"error": "No database specified"}), 400
            
            # Validate database type
            valid_databases = ["pinecone", "qdrant", "azure"]
            if new_db.lower() not in valid_databases:
                return jsonify({
                    "error": f"Invalid database type: {new_db}",
                    "valid_options": valid_databases
                }), 400
            
            new_db = new_db.lower()
            current_db = rag_processor.vector_store.db_type
            
            # Check if already using this database
            if new_db == current_db:
                return jsonify({
                    "message": f"Already using {new_db}",
                    "database": new_db
                })
            
            # Create new vector store
            from src.rag_knowledge_base.data_access.database_vector_store import DatabaseVectorStore
            print(f"🔄 Switching from {current_db} to {new_db}...")
            
            new_vector_store = DatabaseVectorStore(db_type=new_db)
            
            # Get stats from new database
            new_stats = new_vector_store.get_stats()
            
            # Hot-swap the vector store in the RAG processor
            old_vector_store = rag_processor.vector_store
            rag_processor.vector_store = new_vector_store
            
            print(f"✅ Successfully switched to {new_db}")
            
            return jsonify({
                "message": f"Successfully switched to {new_db}",
                "previous_database": current_db,
                "current_database": new_db,
                "stats": new_stats,
                "note": "Database switched at runtime. No restart required!"
            })
            
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"❌ Error switching database: {error_details}")
            return jsonify({
                "error": f"Error switching database: {str(e)}",
                "details": "Check server logs for more information"
            }), 500
    
    @app.route('/notion-reingest', methods=['POST'])
    @require_role([Role.ADMIN])
    def notion_reingest():
        """Delete all Notion chunks and re-ingest from Notion (Admin only)"""
        try:
            # Attempt to parse JSON without raising on error
            data = request.get_json(silent=True)

            # If no JSON, try to use raw body (helpful for non-standard clients)
            if not data:
                raw = request.get_data(as_text=True)
                if raw:
                    try:
                        data = json.loads(raw)
                    except Exception:
                        # not valid JSON; leave data as None and proceed to other fallbacks
                        pass

            # Fallback to form data or query params
            if not data:
                if request.form:
                    data = request.form.to_dict(flat=True)
                elif request.values:
                    # includes args and form
                    data = request.values.to_dict(flat=True)
                else:
                    data = {}

            # Helpful debugging logs
            print("Received content-type:", request.content_type)
            print("Received raw body length:", len(request.get_data()))
            print("Parsed data:", data)

            # Extract parameters with safe defaults
            limit = data.get("limit")
            search_query = data.get("search_query")
            page_ids = data.get("page_ids")
            database_id = data.get("database_id")

            # Optionally coerce types (example)
            if isinstance(limit, str) and limit.isdigit():
                limit = int(limit)

            vector_store = rag_processor.vector_store
            embedding_service = rag_processor.embedding_service
            notion_service = NotionIngestionService()

            result, status_code = notion_service.reingest(
                embedding_service=embedding_service,
                vector_store=vector_store,
                limit=limit,
                search_query=search_query,
                page_ids=page_ids,
                database_id=database_id
            )
            # Defensive check: if service returned HTTP 200 but the payload indicates an error,
            # convert to 500 so the frontend doesn't mistakenly treat this as success.
            if status_code == 200:
                payload_status = (result or {}).get("status")
                if payload_status and payload_status != "success":
                    # If there are error details included, surface them
                    return jsonify({
                        "status": "error",
                        "message": result.get("message", "Re-ingestion completed with errors"),
                        "details": result.get("error_details", result)
                    }), 500

            return jsonify(result), status_code

        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f" Error in /notion-reingest: {error_details}")
            return jsonify({
                "status": "error",
                "message": f"Error during Notion re-ingestion: {str(e)}",
                "deleted_chunks": 0,
                "reingested_chunks": 0
            }), 500

    @app.route('/admin/config', methods=['GET'])
    @require_role([Role.ADMIN])
    def get_admin_config():
        """Get all configuration values for debugging (Admin only)"""
        try:
            # Use the admin config service
            from src.rag_knowledge_base.services.admin_config_service import get_admin_config_service
            admin_config_service = get_admin_config_service()
            
            # Get the configuration data
            config_data = admin_config_service.get_system_configuration()
            
            return jsonify({
                "status": "success",
                "message": "Configuration retrieved successfully",
                "config": config_data,
                "note": "Sensitive values are encrypted. Frontend uses hardcoded key for decryption."
            }), 200
            
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"❌ Error in /admin/config: {error_details}")
            return jsonify({
                "status": "error",
                "message": f"Failed to retrieve configuration: {str(e)}",
                "error_details": error_details
            }), 500

    @app.route('/convert-to-pdf', methods=['POST'])
    @require_auth
    @rate_limit(custom_limits={'per_minute': 10, 'per_hour': 100})
    def convert_html_to_pdf():
        """
        Convert HTML template to PDF (Protected)

        Request body:
        {
            "html_content": "HTML string to convert",
            "template_name": "Optional template name for metadata"
        }

        Returns:
        - PDF file as attachment
        """
        try:
            data = request.json
            html_content = data.get('html_content')
            template_name = data.get('template_name', 'template')

            if not html_content:
                return jsonify({"error": "No HTML content provided"}), 400

            # Import PDF service
            from src.rag_knowledge_base.services.pdf_generation_service import PDFGenerationService

            pdf_service = PDFGenerationService()

            # Generate PDF
            pdf_bytes = pdf_service.html_to_pdf(html_content, template_name)

            # Return PDF as downloadable file
            return Response(
                pdf_bytes,
                mimetype='application/pdf',
                headers={
                    'Content-Disposition': f'attachment; filename="{template_name}.pdf"',
                    'Content-Type': 'application/pdf',
                    'Content-Length': str(len(pdf_bytes))
                }
            )

        except Exception as e:
            import traceback
            traceback.print_exc()
            return jsonify({
                "error": f"Failed to generate PDF: {str(e)}"
            }), 500

    # ============================================================
    # PUBLIC WIDGET ENDPOINT - No Authentication Required
    # ============================================================

    # Handle CORS preflight for widget endpoint
    @app.route('/widget/query', methods=['OPTIONS'])
    def widget_query_options():
        """Handle CORS preflight requests for widget endpoint"""
        response = jsonify({'status': 'ok'})
        response.headers['Access-Control-Allow-Origin'] = '*'
        response.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        response.headers['Access-Control-Max-Age'] = '3600'
        return response, 200

    @app.route('/widget/query', methods=['POST'])
    def handle_widget_query():
        """
        Handle RAG query requests from embedded widget (Public - No Auth)

        This endpoint is designed for the embeddable chatbot widget.
        No authentication or rate limiting required for public access.

        Request body:
        {
            "question": "User's question",
            "conversation_id": "optional-uuid"  // For multi-turn conversations
        }
        """
        import time

        start_time = time.time()
        data = request.json
        question = data.get('question')
        conversation_id = data.get('conversation_id')

        # Sanitize conversation_id
        if conversation_id in ['undefined', 'null', '', None]:
            conversation_id = None

        ip_address = request.headers.get('X-Forwarded-For', request.remote_addr)

        if not question:
            return jsonify({"error": "No question provided"}), 400

        # Limit question length for public endpoint
        if len(question) > 1000:
            return jsonify({"error": "Question too long. Maximum 1000 characters."}), 400

        try:
            # Use the same reasoning_agent that the normal site uses (it works!)
            # Just collect the streamed response into a full answer
            if reasoning_agent is None:
                raise RuntimeError("RAG service is not available")

            # Use reasoning agent's generate_response_stream (same as normal site)
            # but collect all chunks into a single response
            answer = ""
            for chunk in reasoning_agent.generate_response_stream(question, conversation_context=None):
                answer += chunk

            # Calculate response time
            time_total_ms = int((time.time() - start_time) * 1000)

            # Get sources from the reasoning agent's last retrieval (simplified for widget)
            # For now, return empty sources since we're using the full reasoning agent
            sources = []

            response = jsonify({
                "question": question,
                "answer": answer,
                "sources": sources[:5],  # Limit sources for widget
                "response_time_ms": time_total_ms
            })
            # Add CORS headers for widget
            response.headers['Access-Control-Allow-Origin'] = '*'
            return response

        except Exception as e:
            print(f"❌ Widget query error: {str(e)}")
            error_response = jsonify({"error": "Sorry, I encountered an error. Please try again."})
            error_response.headers['Access-Control-Allow-Origin'] = '*'
            return error_response, 500
