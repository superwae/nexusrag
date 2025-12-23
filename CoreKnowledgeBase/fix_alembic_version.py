"""Fix alembic version to match current migration chain"""
import os
from sqlalchemy import create_engine, text

# Get the database connection
engine = create_engine(os.getenv('POSTGRES_CONNECTION_STRING'))

# Update the alembic version to the last known good version before the timestamp migration
# We'll set it to the version right before the one we need to run
target_version = '0902060f78e0'  # The version before ffce1bbc7675

with engine.connect() as conn:
    # Start transaction
    trans = conn.begin()
    try:
        # Check current version
        result = conn.execute(text('SELECT version_num FROM alembic_version'))
        current = result.scalar()
        print(f'Current alembic version: {current}')

        # Update to target version
        conn.execute(text(f"UPDATE alembic_version SET version_num = '{target_version}'"))
        trans.commit()
        print(f'Updated alembic version to: {target_version}')
        print('You can now run: python -m alembic upgrade head')
    except Exception as e:
        trans.rollback()
        print(f'Error: {e}')
        raise
