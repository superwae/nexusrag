"""
Complete Template Migration Script

This script:
1. Deletes all existing templates from PostgreSQL
2. Fetches all templates from Azure Blob Storage
3. Downloads content and generates better AI summaries
4. Inserts templates into PostgreSQL
5. Ingests templates into vector index (Qdrant)
6. Generates comprehensive templates list
"""

import sys
from pathlib import Path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import os
from datetime import datetime
from azure.storage.blob import BlobServiceClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv

load_dotenv()

from src.rag_knowledge_base.templates.template_model import Template
from src.rag_knowledge_base.services.llm_service import create_default_service
from src.rag_knowledge_base.services.embedding_service import EmbeddingService
from src.rag_knowledge_base.data_access.database_vector_store import DatabaseVectorStore


class CompleteTemplateMigration:
    """Complete template migration with vector indexing"""

    def __init__(self):
        # PostgreSQL
        postgres_url = os.getenv('POSTGRES_CONNECTION_STRING')
        self.engine = create_engine(postgres_url)
        Session = sessionmaker(bind=self.engine)
        self.session = Session()

        # Azure Blob Storage
        account_name = os.getenv('AZURE_STORAGE_ACCOUNT_NAME')
        account_key = os.getenv('AZURE_STORAGE_ACCOUNT_KEY')
        container_name = os.getenv('AZURE_STORAGE_CONTAINER_NAME', 'search-templates')

        connection_string = f"DefaultEndpointsProtocol=https;AccountName={account_name};AccountKey={account_key};EndpointSuffix=core.windows.net"
        blob_service = BlobServiceClient.from_connection_string(connection_string)
        self.container_client = blob_service.get_container_client(container_name)

        # Services
        self.llm_service = create_default_service()
        self.embedding_service = EmbeddingService()
        self.vector_store = DatabaseVectorStore()

        print(f"✓ Connected to PostgreSQL")
        print(f"✓ Connected to Azure Blob Storage")
        print(f"✓ Initialized LLM, Embedding, and Vector Store services")

    def delete_all_templates(self):
        """Delete all existing templates from PostgreSQL"""
        print("\n🗑️  Deleting all existing templates from database...")

        count = self.session.query(Template).count()
        print(f"   Found {count} existing templates")

        self.session.query(Template).delete()
        self.session.commit()

        print(f"✓ Deleted all {count} templates")

    def fetch_and_process_templates(self):
        """Fetch templates from Azure and process with better summaries"""
        print("\n📥 Fetching templates from Azure Blob Storage...")

        blob_list = list(self.container_client.list_blobs())
        total = len(blob_list)
        print(f"Found {total} template files")

        templates_data = []

        for i, blob in enumerate(blob_list, 1):
            try:
                print(f"\n[{i}/{total}] Processing: {blob.name}")

                # Download blob
                blob_client = self.container_client.get_blob_client(blob.name)
                blob_data = blob_client.download_blob()
                content_bytes = blob_data.readall()

                # Try to decode as text
                try:
                    content_text = content_bytes.decode('utf-8')
                    # Clean HTML tags for better summary
                    import re
                    clean_text = re.sub(r'<[^>]+>', ' ', content_text)
                    clean_text = re.sub(r'\s+', ' ', clean_text).strip()
                    content_preview = clean_text[:2000]  # First 2000 chars
                except:
                    content_text = None
                    content_preview = None

                # Extract template info
                template_name = blob.name.rsplit('.', 1)[0]
                file_type = blob.name.split('.')[-1].lower()
                blob_url = blob_client.url

                # Generate better summary
                print(f"   Generating enhanced AI summary...")
                summary = self._generate_enhanced_summary(
                    template_name=template_name,
                    content_preview=content_preview,
                    file_type=file_type
                )

                template_data = {
                    'name': template_name,
                    'file_name': blob.name,
                    'url': blob_url,
                    'summary': summary,
                    'content': content_text,
                    'file_type': file_type,
                    'file_size': blob.size
                }

                templates_data.append(template_data)
                print(f"   ✓ Processed successfully")

            except Exception as e:
                print(f"   ❌ Error: {e}")
                continue

        print(f"\n✓ Processed {len(templates_data)} templates")
        return templates_data

    def _generate_enhanced_summary(self, template_name, content_preview, file_type):
        """Generate enhanced AI summary with more detail"""
        try:
            if content_preview and len(content_preview) > 100:
                # Detailed summary with content
                prompt = f"""Analyze this template and create a comprehensive 3-4 sentence summary.

Template Name: {template_name}
File Type: {file_type.upper()}

Content Preview:
{content_preview[:1500]}

Instructions:
1. Explain what this template is for (its purpose)
2. Describe the key sections or components it includes
3. Mention who would use it and in what situations
4. Keep it professional and informative

Provide the summary:"""

                summary = self.llm_service.generate_response(
                    system_prompt="You are a professional document analyst specializing in business templates. Create detailed, informative summaries that help users understand exactly what each template is for and how to use it.",
                    user_prompt=prompt,
                    temperature=0.3,
                    max_tokens=200
                )
            else:
                # Basic summary without content
                prompt = f"""Create a professional 2-sentence summary for this template.

Template Name: {template_name}
File Type: {file_type.upper()}

Describe what this template is used for and who would use it."""

                summary = self.llm_service.generate_response(
                    system_prompt="You are a professional document analyst. Create clear, concise template descriptions.",
                    user_prompt=prompt,
                    temperature=0.3,
                    max_tokens=100
                )

            return summary.strip()

        except Exception as e:
            print(f"      ⚠️  Summary generation failed: {e}")
            return f"A {file_type.upper()} template for {template_name.replace('_', ' ').lower()}."

    def insert_templates_to_postgres(self, templates_data):
        """Insert templates into PostgreSQL"""
        print("\n💾 Inserting templates into PostgreSQL...")

        inserted = 0

        for template_data in templates_data:
            try:
                template = Template(
                    template_name=template_data['name'],
                    url=template_data['url'],
                    description=template_data['summary'],
                    version="1.0"
                )

                self.session.add(template)
                self.session.commit()
                inserted += 1

                print(f"   ✓ Inserted: {template_data['name']}")

            except Exception as e:
                print(f"   ❌ Error inserting {template_data['name']}: {e}")
                self.session.rollback()

        print(f"\n✓ Inserted {inserted} templates into PostgreSQL")
        return inserted

    def ingest_to_vector_index(self, templates_data):
        """Ingest templates into vector index (Qdrant)"""
        print("\n🔍 Ingesting templates into vector index...")

        texts = []
        embeddings = []
        metadata = []

        for template_data in templates_data:
            try:
                # Create comprehensive text for embedding
                embedding_text = f"""Template: {template_data['name']}

Type: {template_data['file_type'].upper()}

Description: {template_data['summary']}

File: {template_data['file_name']}
"""

                # Add content preview if available
                if template_data.get('content'):
                    content_preview = template_data['content'][:500]
                    embedding_text += f"\nContent Preview: {content_preview}"

                # Generate embedding
                print(f"   Generating embedding for: {template_data['name']}")
                embedding = self.embedding_service.generate_embedding(embedding_text)

                texts.append(embedding_text)
                embeddings.append(embedding)
                metadata.append({
                    'source': template_data['file_name'],
                    'type': 'template',
                    'template_name': template_data['name'],
                    'file_type': template_data['file_type'],
                    'url': template_data['url'],
                    'chunk_id': len(texts)
                })

            except Exception as e:
                print(f"   ⚠️  Error processing {template_data['name']}: {e}")
                continue

        # Add to vector store
        if texts:
            print(f"\n   Adding {len(texts)} template embeddings to vector store...")
            try:
                added = self.vector_store.add_documents(texts, embeddings, metadata)
                print(f"✓ Added {added} templates to vector index")
            except Exception as e:
                print(f"❌ Error adding to vector store: {e}")
        else:
            print("⚠️  No templates to add to vector store")

    def list_all_templates(self):
        """Retrieve all templates from PostgreSQL"""
        print("\n📋 Retrieving all templates from database...")

        templates = self.session.query(Template).order_by(Template.template_name).all()
        print(f"✓ Retrieved {len(templates)} templates")

        return templates

    def print_templates_list(self, templates):
        """Print formatted templates list"""
        print("\n" + "="*100)
        print("📚 COMPLETE TEMPLATES LIST")
        print("="*100)

        for i, template in enumerate(templates, 1):
            print(f"\n[{i}] {template.template_name}")
            print(f"    File: {template.url.split('/')[-1] if '/' in template.url else template.url}")
            print(f"    Description: {template.description}")
            print(f"    URL: {template.url}")

        print(f"\n{'='*100}")
        print(f"Total: {len(templates)} templates")
        print("="*100)

    def export_to_markdown(self, templates):
        """Export templates to markdown file"""
        print(f"\n📝 Exporting templates to TEMPLATES_LIST.md...")

        content = f"""# Templates Database - Complete List

**Total Templates:** {len(templates)}
**Last Updated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Status:** All templates migrated to PostgreSQL and Vector Index

---

## Templates Overview

This document contains all {len(templates)} templates available in the YOUMNA knowledge base system.
Each template has been:
- ✅ Stored in PostgreSQL database
- ✅ Indexed in Qdrant vector database
- ✅ Enhanced with AI-generated summaries
- ✅ Ready for semantic search and retrieval

---

"""

        # Group by category (inferred from name)
        categories = {
            'Travel & Itinerary': [],
            'Standard Operating Procedures (SOP)': [],
            'Meeting & Briefing': [],
            'Executive Assistant Tools': [],
            'Professional Development': [],
            'General Templates': []
        }

        for template in templates:
            name_lower = template.template_name.lower()

            if 'travel' in name_lower or 'itinerary' in name_lower or 'flight' in name_lower:
                categories['Travel & Itinerary'].append(template)
            elif 'sop' in name_lower or 'eod' in name_lower:
                categories['Standard Operating Procedures (SOP)'].append(template)
            elif 'meeting' in name_lower or 'briefing' in name_lower or 'call guide' in name_lower:
                categories['Meeting & Briefing'].append(template)
            elif 'ea ' in name_lower or 'executive' in name_lower or 'chatgpt' in name_lower or 'calendar' in name_lower:
                categories['Executive Assistant Tools'].append(template)
            elif 'bio' in name_lower or 'conference' in name_lower:
                categories['Professional Development'].append(template)
            else:
                categories['General Templates'].append(template)

        # Write each category
        for category, templates_list in categories.items():
            if not templates_list:
                continue

            content += f"\n## {category}\n\n"
            content += f"**Count:** {len(templates_list)} templates\n\n"

            for i, template in enumerate(templates_list, 1):
                content += f"### {i}. {template.template_name}\n\n"
                content += f"**Description:**\n{template.description}\n\n"
                content += f"**Details:**\n"
                content += f"- **File URL:** {template.url}\n"
                content += f"- **Version:** {template.version or 'N/A'}\n"
                content += f"- **Type:** Template Document\n"
                content += f"\n---\n\n"

        content += f"\n## Summary Statistics\n\n"
        content += f"- **Total Templates:** {len(templates)}\n"
        content += f"- **Categories:** {sum(1 for cat_list in categories.values() if cat_list)}\n"
        content += f"- **Storage:** PostgreSQL + Qdrant Vector Database\n"
        content += f"- **Searchable:** Yes (Semantic + Keyword Search)\n"
        content += f"\n---\n\n"
        content += f"*Generated by YOUMNA Template Migration System*\n"

        # Write to file
        output_path = project_root / "TEMPLATES_LIST.md"
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)

        print(f"✓ Exported to {output_path}")

    def close(self):
        """Close database session"""
        self.session.close()
        print("\n✓ Database session closed")


def main():
    """Main migration function"""
    print("\n" + "="*100)
    print("🚀 COMPLETE TEMPLATE MIGRATION")
    print("="*100)

    try:
        migrator = CompleteTemplateMigration()

        # Step 1: Delete all existing templates
        migrator.delete_all_templates()

        # Step 2: Fetch and process templates
        templates_data = migrator.fetch_and_process_templates()

        if not templates_data:
            print("\n⚠️  No templates found!")
            return

        # Step 3: Insert into PostgreSQL
        migrator.insert_templates_to_postgres(templates_data)

        # Step 4: Ingest into vector index
        migrator.ingest_to_vector_index(templates_data)

        # Step 5: List all templates
        all_templates = migrator.list_all_templates()
        migrator.print_templates_list(all_templates)

        # Step 6: Export to markdown
        migrator.export_to_markdown(all_templates)

        migrator.close()

        print("\n" + "="*100)
        print("✅ COMPLETE MIGRATION FINISHED SUCCESSFULLY!")
        print("="*100)
        print(f"\n📊 Summary:")
        print(f"   - Templates in PostgreSQL: {len(all_templates)}")
        print(f"   - Templates in Vector Index: {len(templates_data)}")
        print(f"   - Documentation: TEMPLATES_LIST.md")
        print("\n" + "="*100)

    except Exception as e:
        print(f"\n❌ Migration failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
