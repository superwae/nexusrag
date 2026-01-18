"""
Modular RAG Application
Flask API server with multi-database support
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from flask import Flask, send_from_directory
from flask_cors import CORS

from config.config import (
    validate_config, CURRENT_DATABASE, APP_CONFIG, INDEX_NAME, CORS_CONFIG,
    OPENAI_API_KEY, PINECONE_API_KEY, DEFAULT_LLM_PROVIDER,
    ENHANCED_RAG_ENABLED, HYBRID_SEARCH_ENABLED, RERANKING_ENABLED, DEDUPLICATION_ENABLED,
    BASE_CHUNKS_PER_SOURCE, MAX_DYNAMIC_CHUNKS_PER_SOURCE,
    CHUNK_SCORE_WINDOW, CHUNK_DISTANCE_WINDOW
)
from src.rag_knowledge_base.services.embedding_service import EmbeddingService
from src.rag_knowledge_base.services.llm_service import create_default_service
from src.rag_knowledge_base.ingestion_layer.startup_ingestion_service import AppStartupIngestionService
from src.rag_knowledge_base.data_access.database_vector_store import DatabaseVectorStore
from src.rag_knowledge_base.query_layer.rag_processor import RAGProcessor
from src.rag_knowledge_base.api.routes import register_routes
from src.rag_knowledge_base.api.web_interface import get_home_page_html
from src.rag_knowledge_base.auth.routes import register_auth_routes
from src.rag_knowledge_base.auth.database import get_db_manager
import os

# Enhanced RAG services (optional imports)
try:
    from src.rag_knowledge_base.services.bm25_search_service import BM25SearchService
    from src.rag_knowledge_base.services.hybrid_retrieval_service import HybridRetrievalService
    from src.rag_knowledge_base.services.semantic_reranker_service import SemanticRerankerService
    from src.rag_knowledge_base.services.chunk_deduplication_service import ChunkDeduplicationService
    from src.rag_knowledge_base.services.exact_source_service import ExactSourceService
    ENHANCED_SERVICES_AVAILABLE = True
except ImportError as e:
    print(f"⚠️  Enhanced RAG services not available: {e}")
    ENHANCED_SERVICES_AVAILABLE = False

def create_app():
    """Create and configure the Flask application"""

    # Get absolute path to UI folder
    ui_folder = str(Path(__file__).parent.parent / 'ui')
    print(f"📁 UI folder: {ui_folder}")

    # Verify UI files exist
    ui_path = Path(ui_folder)
    if not ui_path.exists():
        print(f"❌ ERROR: UI folder not found at {ui_folder}")
        sys.exit(1)
    if not (ui_path / 'index.html').exists():
        print(f"❌ ERROR: index.html not found in {ui_folder}")
        sys.exit(1)
    print(f"✓ UI files found: index.html, styles.css, app.js")

    # Initialize Flask app with static files from ui/ folder
    app = Flask(__name__, static_folder=ui_folder, static_url_path='/static')
    
    # Enable werkzeug request logging to see ALL requests
    import logging
    werkzeug_logger = logging.getLogger('werkzeug')
    werkzeug_logger.setLevel(logging.INFO)
    
    # Add a before_request hook to log ALL incoming requests
    @app.before_request
    def log_request_info():
        from flask import request  # Import request here
        print(f"\n{'='*80}")
        print(f"🌐 INCOMING REQUEST (werkzeug)")
        print(f"   Method: {request.method}")
        print(f"   Path: {request.path}")
        print(f"   URL: {request.url}")
        print(f"   Remote: {request.remote_addr}")
        print(f"{'='*80}")
        import sys
        sys.stdout.flush()

    # Configure CORS for external frontends
    # This allows your separate frontend to communicate with the API
    CORS(app, 
         origins=CORS_CONFIG['origins'],
         methods=CORS_CONFIG['methods'],
         allow_headers=CORS_CONFIG['allow_headers'],
         supports_credentials=CORS_CONFIG['supports_credentials'],
         max_age=CORS_CONFIG['max_age'])
    
    print("🌐 CORS enabled for cross-origin requests")
    if CORS_CONFIG['origins'] == "*":
        print("⚠️  CORS: Allowing all origins (development mode)")
    else:
        print(f"✓ CORS: Restricted to {CORS_CONFIG['origins']}")

    # Serve widget files from static folder
    static_folder = str(Path(__file__).parent.parent / 'static')

    @app.route('/widget/<path:filename>')
    def serve_widget(filename):
        """Serve widget files (JavaScript, CSS) for embedding"""
        return send_from_directory(os.path.join(static_folder, 'widget'), filename)
    
    # Validate configuration
    print("\n🔍 Validating configuration...")
    if not validate_config():
        print("❌ Configuration validation failed. Please check your .env file.")
        sys.exit(1)
    
    print(f"✓ Configuration valid")
    print(f"✓ Using database: {CURRENT_DATABASE.upper()}")
    print(f"✓ Index/Collection: {INDEX_NAME}\n")
    
    # Initialize authentication database
    print("🔐 Initializing authentication system...")
    try:
        # Check if PostgreSQL connection is configured
        postgres_url = os.getenv('POSTGRES_CONNECTION_STRING')
        if postgres_url:
            auth_db_manager = get_db_manager()
            print(f"✓ Auth database connected: {postgres_url.split('@')[-1] if '@' in postgres_url else 'configured'}")
            
            # Note: Tables will be created by running migrations (python run_migrations.py migrate)
            # Uncomment the line below ONLY if you want to auto-create tables without migrations
            # auth_db_manager.create_tables()
            
            # Cleanup expired tokens on startup
            try:
                from src.rag_knowledge_base.auth.auth_service import AuthService
                auth_service = AuthService()
                token_count, _ = auth_service.cleanup_all_expired_tokens()
                invitation_count, _ = auth_service.mark_expired_invitations()
                if token_count > 0 or invitation_count > 0:
                    print(f"✓ Cleanup: Removed {token_count} expired token(s), {invitation_count} expired invitation(s)")
            except Exception as cleanup_error:
                print(f"⚠️  Note: Could not cleanup expired tokens: {cleanup_error}")
        else:
            print("⚠️  Warning: POSTGRES_CONNECTION_STRING not set in .env")
            print("   Authentication will not work. Please configure PostgreSQL and run migrations.")
            print("   See ENV_TEMPLATE.md for required environment variables.")
    except Exception as e:
        print(f"⚠️  Warning: Could not connect to auth database: {e}")
        print("   Authentication endpoints will be registered but may not work.")
        print("   Please configure PostgreSQL in .env and run: python run_migrations.py migrate")
    
    print("")
    
    # Initialize services
    print("🚀 Initializing services...")
    try:
        embedding_service = EmbeddingService()
        print("✓ Embedding service initialized")
        
        llm_service = create_default_service()
        print(f"✓ LLM service initialized (using {DEFAULT_LLM_PROVIDER} provider)")
        
        vector_store = DatabaseVectorStore()
        print(f"✓ Vector store initialized ({CURRENT_DATABASE})")
        
        # Get database stats
        stats = vector_store.get_stats()
        if stats:
            total_vectors = stats.get('total_vector_count', 0)
            print(f"✓ Database contains {total_vectors} vectors")
        else:
            print("⚠️  Could not retrieve database statistics")
        
    except Exception as e:
        print(f"❌ Error initializing services: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    # Initialize RAG processor with optional enhanced services
    print("🔧 Initializing RAG processor...")

    # Initialize enhanced RAG services if enabled
    bm25_service = None
    hybrid_service = None
    reranker_service = None
    dedup_service = None
    exact_source_service = None

    if ENHANCED_RAG_ENABLED and ENHANCED_SERVICES_AVAILABLE:
        print("🚀 Enhanced RAG mode enabled - initializing advanced services...")

        try:
            # 1. BM25 Search Service
            if HYBRID_SEARCH_ENABLED:
                print("   [1/5] Initializing BM25 search service...")
                bm25_service = BM25SearchService(vector_store)
                print("   ✓ BM25 search ready")

            # 2. Hybrid Retrieval Service
            if HYBRID_SEARCH_ENABLED and bm25_service:
                print("   [2/5] Initializing hybrid retrieval service...")
                hybrid_service = HybridRetrievalService(
                    vector_store=vector_store,
                    bm25_service=bm25_service,
                    embedding_service=embedding_service
                )
                print("   ✓ Hybrid retrieval ready")

            # 3. Semantic Reranker Service
            if RERANKING_ENABLED:
                print("   [3/5] Initializing semantic reranker...")
                reranker_service = SemanticRerankerService()
                print("   ✓ Semantic reranker ready")

            # 4. Chunk Deduplication Service
            if DEDUPLICATION_ENABLED:
                print("   [4/5] Initializing deduplication service...")
                dedup_service = ChunkDeduplicationService(embedding_service)
                print("   ✓ Deduplication service ready")

            # 5. Exact Source Preservation Service
            print("   [5/5] Initializing exact source service...")
            exact_source_service = ExactSourceService(
                llm_service,
                vector_store=vector_store,
                base_chunks_per_source=BASE_CHUNKS_PER_SOURCE,
                max_chunks_per_source=MAX_DYNAMIC_CHUNKS_PER_SOURCE,
                score_window=CHUNK_SCORE_WINDOW,
                distance_window=CHUNK_DISTANCE_WINDOW
            )
            print("   ✓ Exact source service ready")

            print("✓ All enhanced RAG services initialized\n")

        except Exception as e:
            print(f"⚠️  Error initializing enhanced services: {e}")
            print("   Falling back to standard RAG mode")
            import traceback
            traceback.print_exc()
            # Reset services to None for standard mode
            bm25_service = None
            hybrid_service = None
            reranker_service = None
            dedup_service = None
            exact_source_service = None
    else:
        if not ENHANCED_RAG_ENABLED:
            print("ℹ️  Enhanced RAG disabled in configuration")
        elif not ENHANCED_SERVICES_AVAILABLE:
            print("ℹ️  Enhanced RAG services not available")
        print("ℹ️  Using standard RAG mode\n")

    # Create RAG processor with all services
    rag_processor = RAGProcessor(
        embedding_service=embedding_service,
        llm_service=llm_service,
        vector_store=vector_store,
        bm25_service=bm25_service,
        hybrid_service=hybrid_service,
        reranker_service=reranker_service,
        dedup_service=dedup_service,
        exact_source_service=exact_source_service
    )
    print("✓ RAG processor ready\n")

    # Initialize template cache for classification
    print("📋 Initializing template cache for classification...")
    try:
        from scripts.questionClassifier import initialize_template_cache
        template_count = initialize_template_cache()
        print(f"✓ Template cache ready ({template_count} templates)\n")
    except Exception as e:
        print(f"⚠️  Warning: Could not initialize template cache: {e}")
        print("   Template classification may be slower (will fetch on first use)\n")

    # Home page route - register BEFORE other routes to ensure it takes precedence
    @app.route('/')
    def home():
        """Serve the main web interface"""
        try:
            html = get_home_page_html()
            from flask import make_response
            response = make_response(html)
            response.headers['Content-Type'] = 'text/html; charset=utf-8'
            return response
        except Exception as e:
            print(f"❌ Error serving home page: {e}")
            import traceback
            traceback.print_exc()
            return f"<h1>Error loading UI</h1><pre>{str(e)}</pre>", 500

    # Register authentication routes
    print("🔐 Registering authentication routes...")
    register_auth_routes(app)

    # Register API routes
    register_routes(app, rag_processor)

    # Register logging routes
    print("📊 Registering logging routes...")
    from src.rag_knowledge_base.api.logs_routes import register_log_routes
    register_log_routes(app)

    # Register template management routes
    print("📄 Registering template management routes...")
    from src.rag_knowledge_base.templates.template_routes import template_bp
    app.register_blueprint(template_bp)
    
    # Register WhatsApp webhook routes
    print("📱 Registering WhatsApp webhook routes...")
    from src.rag_knowledge_base.api.whatsapp_routes import register_whatsapp_routes
    register_whatsapp_routes(app, rag_processor)
    
    # Register WhatsApp admin API routes
    print("📱 Registering WhatsApp admin API routes...")
    from src.rag_knowledge_base.api.whatsapp_admin_routes import register_whatsapp_admin_routes
    register_whatsapp_admin_routes(app)
    
    # Register cart API routes
    print("🛒 Registering cart API routes...")
    from src.rag_knowledge_base.api.cart_routes import register_cart_routes
    register_cart_routes(app)
    
    # Register payment webhook routes (for Mamopay integration)
    print("💳 Registering payment webhook routes...")
    from src.rag_knowledge_base.api.payment_webhook_routes import payment_webhook_bp
    app.register_blueprint(payment_webhook_bp)

    # Log registered routes
    print("\n📋 Registered routes:")
    for rule in app.url_map.iter_rules():
        methods_str = ', '.join(sorted(rule.methods - {'HEAD', 'OPTIONS'}))
        print(f"   [{methods_str:12}] {rule.rule}")

    return app


def main():
    """Main entry point"""
    print(f"\n{'='*60}")
    print(f"🤖 RAG Application - Modular Architecture")
    print(f"{'='*60}\n")
    
    # Create app
    app = create_app()
    
    # Start server
    print(f"{'='*60}")
    print("🌐 Starting Flask server...")
    print(f"{'='*60}\n")
    print(f"📍 Web Interface: http://{APP_CONFIG['host']}:{APP_CONFIG['port']}")
    print(f"📍 API Endpoint:  http://{APP_CONFIG['host']}:{APP_CONFIG['port']}/query")
    print(f"\n✨ Features:")
    print(f"  - 🔐 JWT Authentication & Authorization")
    print(f"  - 🚦 Per-user rate limiting")
    print(f"  - 🗄️  Multi-database support (Pinecone, Qdrant, Azure)")
    print(f"  - 📊 Currently using: {CURRENT_DATABASE.upper()}")
    print(f"  - 🤖 Dynamic prompts (SQL, Code, Q&A, Explain)")
    print(f"  - 📎 Source attribution with similarity scores")
    print(f"  - 📤 File upload support")
    print(f"\n🔐 Authentication Endpoints:")
    print(f"  - POST /auth/register - Register new user")
    print(f"  - POST /auth/login - User login")
    print(f"  - POST /auth/refresh - Refresh access token")
    print(f"  - GET  /auth/me - Get current user info")
    print(f"\n⚙️  Setup Instructions:")
    postgres_url = os.getenv('POSTGRES_CONNECTION_STRING')
    if not postgres_url:
        print(f"  1. Configure PostgreSQL in .env (see ENV_TEMPLATE.md)")
        print(f"  2. Run migrations: python run_migrations.py migrate")
        print(f"  3. Create admin user: python run_migrations.py create-admin")
    else:
        print(f"  1. ✓ PostgreSQL configured")
        print(f"  2. Run migrations: python run_migrations.py migrate")
        print(f"  3. Create admin user: python run_migrations.py create-admin")
    print(f"\n💡 TIP: Open the web interface in your browser!")
    print(f"{'='*60}\n")
    
    try:
        app.run(
            host=APP_CONFIG['host'],
            port=APP_CONFIG['port'],
            debug=APP_CONFIG['debug'],
            use_reloader=False  # Disable reloader to avoid double initialization
        )
    except Exception as e:
        print(f"\n❌ Error starting server: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
