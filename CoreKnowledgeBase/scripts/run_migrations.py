#!/usr/bin/env python
"""
Migration runner script for database setup
This script provides an easy way to run database migrations
"""
import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

from alembic.config import Config
from alembic import command
from src.rag_knowledge_base.auth.database import get_db_manager


def run_migrations():
    """Run all pending migrations"""
    print("🔄 Running database migrations...")
    
    # Check if PostgreSQL connection string is set
    db_url = os.getenv('POSTGRES_CONNECTION_STRING')
    if not db_url:
        print("❌ Error: POSTGRES_CONNECTION_STRING not found in environment variables")
        print("   Please set it in your .env file")
        print("   Example: POSTGRES_CONNECTION_STRING=postgresql://user:password@localhost:5432/dbname")
        sys.exit(1)
    
    print(f"📊 Using database: {db_url.split('@')[-1] if '@' in db_url else db_url}")
    
    # Create Alembic config
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option('sqlalchemy.url', db_url)
    
    try:
        # Run migrations to head
        command.upgrade(alembic_cfg, "head")
        print("✅ Migrations completed successfully!")
        
        # Show current version
        from alembic.script import ScriptDirectory
        from alembic.runtime.migration import MigrationContext
        from sqlalchemy import create_engine
        
        engine = create_engine(db_url)
        with engine.connect() as conn:
            context = MigrationContext.configure(conn)
            current_rev = context.get_current_revision()
            
            script = ScriptDirectory.from_config(alembic_cfg)
            head_rev = script.get_current_head()
            
            print(f"📌 Current database version: {current_rev or 'None'}")
            print(f"📌 Latest available version: {head_rev}")
            
    except Exception as e:
        print(f"❌ Migration failed: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def create_migration(message: str):
    """Create a new migration"""
    print(f"📝 Creating new migration: {message}")
    
    db_url = os.getenv('POSTGRES_CONNECTION_STRING')
    if not db_url:
        print("❌ Error: POSTGRES_CONNECTION_STRING not found in environment variables")
        sys.exit(1)
    
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option('sqlalchemy.url', db_url)
    
    try:
        command.revision(alembic_cfg, message=message, autogenerate=True)
        print("✅ Migration created successfully!")
    except Exception as e:
        print(f"❌ Failed to create migration: {str(e)}")
        sys.exit(1)


def show_current():
    """Show current migration version"""
    db_url = os.getenv('POSTGRES_CONNECTION_STRING')
    if not db_url:
        print("❌ Error: POSTGRES_CONNECTION_STRING not found in environment variables")
        sys.exit(1)
    
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option('sqlalchemy.url', db_url)
    
    try:
        command.current(alembic_cfg)
    except Exception as e:
        print(f"❌ Failed to get current version: {str(e)}")
        sys.exit(1)


def show_history():
    """Show migration history"""
    alembic_cfg = Config("alembic.ini")
    
    try:
        command.history(alembic_cfg)
    except Exception as e:
        print(f"❌ Failed to get history: {str(e)}")
        sys.exit(1)


def downgrade(revision: str = "-1"):
    """Downgrade to a previous migration"""
    print(f"⬇️  Downgrading to: {revision}")
    
    db_url = os.getenv('POSTGRES_CONNECTION_STRING')
    if not db_url:
        print("❌ Error: POSTGRES_CONNECTION_STRING not found in environment variables")
        sys.exit(1)
    
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option('sqlalchemy.url', db_url)
    
    try:
        command.downgrade(alembic_cfg, revision)
        print("✅ Downgrade completed!")
    except Exception as e:
        print(f"❌ Downgrade failed: {str(e)}")
        sys.exit(1)


def create_admin_user():
    """Create an initial admin user"""
    from src.rag_knowledge_base.auth.auth_service import AuthService
    
    print("👤 Creating admin user...")
    
    username = input("Enter admin username (default: admin): ").strip() or "admin"
    email = input("Enter admin email (default: admin@example.com): ").strip() or "admin@example.com"
    password = input("Enter admin password (default: admin123): ").strip() or "admin123"
    
    auth_service = AuthService()
    # Pass 'admin' as string directly (lowercase to match database enum)
    user, error = auth_service.create_user(username, email, password, 'admin')
    
    if error:
        print(f"❌ Failed to create admin user: {error}")
        sys.exit(1)
    
    print(f"✅ Admin user created successfully!")
    print(f"   Username: {user.username}")
    print(f"   Email: {user.email}")
    print(f"   Role: {user.role}")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Database migration management')
    parser.add_argument(
        'command',
        choices=['migrate', 'create', 'current', 'history', 'downgrade', 'create-admin'],
        help='Command to execute'
    )
    parser.add_argument(
        '--message', '-m',
        help='Migration message (for create command)',
        default=None
    )
    parser.add_argument(
        '--revision', '-r',
        help='Revision to downgrade to (for downgrade command)',
        default='-1'
    )
    
    args = parser.parse_args()
    
    if args.command == 'migrate':
        run_migrations()
    elif args.command == 'create':
        if not args.message:
            print("❌ Error: --message is required for create command")
            sys.exit(1)
        create_migration(args.message)
    elif args.command == 'current':
        show_current()
    elif args.command == 'history':
        show_history()
    elif args.command == 'downgrade':
        downgrade(args.revision)
    elif args.command == 'create-admin':
        create_admin_user()

