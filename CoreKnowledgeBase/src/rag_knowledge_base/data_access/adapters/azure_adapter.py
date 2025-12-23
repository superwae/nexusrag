"""
Azure Data Explorer (ADX/Kusto) adapter implementation.
Wraps Azure Kusto client to conform to VectorDatabaseAdapter interface.
"""

import json
import time
from typing import List, Dict, Any, Optional
from azure.kusto.data import KustoClient, KustoConnectionStringBuilder
from azure.kusto.ingest import QueuedIngestClient, KustoStreamingIngestClient
from azure.kusto.ingest.ingestion_properties import IngestionProperties, DataFormat
from azure.identity import DefaultAzureCredential
from .base import VectorDatabaseAdapter


class AzureAdapter(VectorDatabaseAdapter):
    """Adapter for Azure Data Explorer (Kusto) vector database."""

    def __init__(self, config: Dict[str, Any]):
        """Initialize Azure Kusto client with configuration."""
        self.cluster_uri = config.get("cluster_uri")
        self.ingest_uri = config.get("ingest_uri")
        self.database_name = config.get("database_name", "VectorDB")
        self.table_name = config.get("table_name", "tech_corps_docs")

        # Use Azure CLI credentials (from az login)
        self.credential = DefaultAzureCredential()

        # Initialize Kusto clients
        try:
            # Create connection string using AAD (Azure Active Directory) authentication
            kcsb = KustoConnectionStringBuilder.with_azure_token_credential(
                self.cluster_uri,
                self.credential
            )

            self.client = KustoClient(kcsb)

            # Initialize ingest client for data ingestion
            kcsb_ingest = KustoConnectionStringBuilder.with_azure_token_credential(
                self.ingest_uri,
                self.credential
            )

            self.ingest_client = QueuedIngestClient(kcsb_ingest)

            # Also initialize streaming ingest client for immediate ingestion
            self.streaming_client = KustoStreamingIngestClient(kcsb)

            print(f"[OK] Connected to Azure Data Explorer cluster: {self.cluster_uri}")

            # Check if database exists
            self._check_or_create_database()

        except Exception as e:
            print(f"[ERROR] Failed to connect to Azure Data Explorer: {e}")
            raise

    def _check_or_create_database(self):
        """Check if database exists, create if it doesn't."""
        try:
            # Check if database exists
            query = ".show databases"
            response = self.client.execute("", query)

            databases = [row["DatabaseName"] for row in response.primary_results[0]]

            if self.database_name not in databases:
                print(f"[INFO] Database '{self.database_name}' not found. It will be created on first use.")
            else:
                print(f"[OK] Database '{self.database_name}' exists")

        except Exception as e:
            print(f"[WARNING] Could not check database: {e}")

    def create_index(self, name: str, dimension: int, metric: str = "cosine") -> bool:
        """Create a new database and table in Azure Data Explorer."""
        try:
            # Create database if it doesn't exist
            create_db_command = f".create database {self.database_name} ifnotexists"
            print(f"Creating database: {self.database_name}")

            try:
                self.client.execute("", create_db_command)
                print(f"✓ Database '{self.database_name}' created/verified")
            except Exception as e:
                if "already exists" not in str(e).lower():
                    print(f"Database creation note: {e}")

            time.sleep(2)  # Wait for database to be ready

            # Drop existing table if exists
            drop_table_command = f".drop table {name} ifexists"
            try:
                self.client.execute(self.database_name, drop_table_command)
                print(f"Dropped existing table: {name}")
                time.sleep(2)
            except:
                pass

            # Create table with schema for vector storage
            # Columns: id (string), values (dynamic - JSON array), metadata (dynamic - JSON object)
            create_table_command = f".create table {name} (id: string, values: dynamic, metadata: dynamic, ingestion_time: datetime)"

            self.client.execute(self.database_name, create_table_command)
            print(f"✓ Created table '{name}' with vector schema")

            # Create a function for cosine similarity search using optimized series operations
            create_function_command = ".create-or-alter function CosineSimilarity(vec1:dynamic, vec2:dynamic) { let dot = series_dot_product(vec1, vec2); let mag1 = sqrt(series_dot_product(vec1, vec1)); let mag2 = sqrt(series_dot_product(vec2, vec2)); dot / (mag1 * mag2) }"

            self.client.execute(self.database_name, create_function_command)
            print(f"✓ Created cosine similarity function")

            self.table_name = name
            return True

        except Exception as e:
            print(f"Error creating table in ADX: {e}")
            import traceback
            traceback.print_exc()
            return False

    def delete_index(self, name: str) -> bool:
        """Delete a table from Azure Data Explorer."""
        try:
            drop_command = f".drop table {name} ifexists"
            self.client.execute(self.database_name, drop_command)
            print(f"Deleted ADX table: {name}")
            return True
        except Exception as e:
            print(f"Error deleting ADX table: {e}")
            return False

    def upsert_vectors(self, vectors: List[Dict[str, Any]]) -> bool:
        """Insert or update vectors in Azure Data Explorer."""
        try:
            # Prepare data for ingestion
            # ADX expects data in JSON format
            ingestion_data = []
            for vec in vectors:
                record = {
                    "id": vec["id"],
                    "values": vec["values"],  # Will be stored as dynamic (JSON array)
                    "metadata": vec.get("metadata", {}),  # Will be stored as dynamic (JSON object)
                    "ingestion_time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                }
                ingestion_data.append(record)

            # Convert to JSON string (one record per line - NDJSON format)
            json_data = "\n".join([json.dumps(record) for record in ingestion_data])

            # Create ingestion properties
            ingestion_props = IngestionProperties(
                database=self.database_name,
                table=self.table_name,
                data_format=DataFormat.JSON
            )

            # Use streaming ingestion for immediate results
            from io import StringIO
            data_stream = StringIO(json_data)

            try:
                # Try streaming ingestion first (immediate, no queue)
                self.streaming_client.ingest_from_stream(
                    data_stream,
                    ingestion_properties=ingestion_props
                )
                print(f"✓ Ingested {len(vectors)} vectors to ADX (streaming)")
                return True
            except Exception as stream_error:
                # Fall back to queued ingestion
                print(f"  Streaming failed, using queued ingestion: {stream_error}")
                data_stream = StringIO(json_data)
                self.ingest_client.ingest_from_stream(
                    data_stream,
                    ingestion_properties=ingestion_props
                )
                print(f"✓ Queued {len(vectors)} vectors for ingestion to ADX")
                print(f"  Note: ADX ingestion is asynchronous. Data will appear shortly.")
                return True

        except Exception as e:
            print(f"Error upserting vectors to ADX: {e}")
            import traceback
            traceback.print_exc()
            return False

    def query(self,
              vector: List[float],
              top_k: int = 10,
              include_metadata: bool = True,
              filter: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Query Azure Data Explorer for similar vectors using cosine similarity."""
        try:
            # Convert query vector to dynamic array format for KQL
            vector_str = json.dumps(vector)

            # Build KQL query for vector similarity search
            # Using cosine similarity function we created
            query = f"""
            {self.table_name}
            | extend similarity = CosineSimilarity(values, dynamic({vector_str}))
            | top {top_k} by similarity desc
            | project id, similarity, metadata
            """

            # Add filter conditions if provided
            if filter:
                filter_conditions = []
                for key, value in filter.items():
                    if isinstance(value, str):
                        filter_conditions.append(f"metadata.{key} == '{value}'")
                    else:
                        filter_conditions.append(f"metadata.{key} == {value}")

                if filter_conditions:
                    filter_clause = " and ".join(filter_conditions)
                    # Insert where clause before extend
                    query = query.replace("| extend", f"| where {filter_clause}\n| extend")

            # Execute query
            response = self.client.execute(self.database_name, query)

            # Format results to match Pinecone format
            matches = []
            for row in response.primary_results[0]:
                match = {
                    "id": row["id"],
                    "score": float(row["similarity"]),
                    "metadata": row["metadata"] if include_metadata else {}
                }
                matches.append(match)

            return {"matches": matches}

        except Exception as e:
            print(f"Error querying ADX: {e}")
            import traceback
            traceback.print_exc()
            return {"matches": []}

    def get_stats(self) -> Dict[str, Any]:
        """Get Azure Data Explorer table statistics."""
        try:
            # Query to get row count and other stats
            query = f"""
            {self.table_name}
            | summarize
                total_vector_count = count(),
                latest_ingestion = max(ingestion_time)
            """

            response = self.client.execute(self.database_name, query)

            stats = {
                "total_vector_count": 0,
                "latest_ingestion": None
            }

            for row in response.primary_results[0]:
                stats["total_vector_count"] = row["total_vector_count"]
                stats["latest_ingestion"] = str(row["latest_ingestion"]) if row["latest_ingestion"] else None

            # Try to get dimension from first record
            try:
                dim_query = f"{self.table_name} | take 1 | project dimension = array_length(values)"
                dim_response = self.client.execute(self.database_name, dim_query)
                for row in dim_response.primary_results[0]:
                    stats["dimension"] = row["dimension"]
            except:
                pass

            return stats

        except Exception as e:
            print(f"Error getting ADX stats: {e}")
            return {"total_vector_count": 0}

    def describe_index_stats(self) -> Dict[str, Any]:
        """Get detailed index statistics (for compatibility)."""
        return self.get_stats()
    
    def delete_by_filter(self, filter: Dict[str, Any]) -> int:
        """Delete vectors matching the given filter."""
        try:
            # Get current stats to calculate deleted count
            stats_before = self.get_stats()
            count_before = stats_before.get('total_vector_count', 0)
            
            # Build KQL delete query with filter
            if filter:
                filter_conditions = []
                for key, value in filter.items():
                    if isinstance(value, str):
                        filter_conditions.append(f"metadata.{key} == '{value}'")
                    else:
                        filter_conditions.append(f"metadata.{key} == {value}")
                
                if filter_conditions:
                    filter_clause = " and ".join(filter_conditions)
                    delete_query = f"""
                    .delete table {self.table_name} records <|
                    {self.table_name}
                    | where {filter_clause}
                    """
                    
                    # Execute delete query
                    self.client.execute(self.database_name, delete_query)
                    
                    # Wait a bit for deletion to propagate
                    time.sleep(3)
                    
                    # Get stats after deletion
                    stats_after = self.get_stats()
                    count_after = stats_after.get('total_vector_count', 0)
                    
                    deleted_count = count_before - count_after
                    return max(0, deleted_count)  # Ensure non-negative
            
            return 0
            
        except Exception as e:
            print(f"Error deleting vectors from ADX: {e}")
            return 0
