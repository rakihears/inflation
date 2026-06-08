"""
database.py — SQLite database interface for raw and validated economic data.

Provides a structured database layer for the macro intelligence platform,
defining schemas for raw series, validated series, active quality anomalies,
and synchronization manifests.
"""

import sqlite3
import os
import json
import datetime
from typing import List, Dict, Any, Optional

DB_FILE_NAME = "economy.db"

def get_db_path(data_dir: Optional[str] = None) -> str:
    if data_dir is None:
        # Resolve path relative to this script
        base = os.path.dirname(os.path.abspath(__file__))
        data_dir = os.path.join(base, "data")
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, DB_FILE_NAME)

class EconomyDatabase:
    """Interface to SQLite database holding raw and validated economic metrics."""
    
    def __init__(self, data_dir: Optional[str] = None):
        self.db_path = get_db_path(data_dir)
        self.init_db()

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self):
        """Initialise database tables if they do not exist."""
        with self.get_connection() as conn:
            # 1. Raw Series table (Data Lake)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS raw_series (
                    series_id TEXT,
                    country TEXT,
                    year INTEGER,
                    value REAL,
                    source TEXT,
                    fetched_at TEXT,
                    PRIMARY KEY (series_id, country, year)
                )
            """)
            
            # 2. Validated Series table (Analytics DB)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS validated_series (
                    series_id TEXT,
                    country TEXT,
                    year INTEGER,
                    value REAL,
                    source TEXT,
                    validation_status TEXT,
                    validated_at TEXT,
                    PRIMARY KEY (series_id, country, year)
                )
            """)
            
            # 3. Quality Anomalies table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS anomalies (
                    series_id TEXT,
                    country TEXT,
                    year INTEGER,
                    value REAL,
                    issue_type TEXT,
                    details TEXT,
                    detected_at TEXT,
                    PRIMARY KEY (series_id, country, year, issue_type)
                )
            """)
            
            # 4. Synchronization Manifest table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sync_manifest (
                    dataset_name TEXT PRIMARY KEY,
                    last_synced TEXT,
                    data_hash TEXT,
                    record_count INTEGER,
                    status TEXT
                )
            """)
            conn.commit()

    def insert_raw_records(self, series_id: str, country: str, records: list[dict], source: str):
        """Insert records into raw_series. Records format: [{'Year': 2024, 'Value': 5.4}, ...]"""
        now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with self.get_connection() as conn:
            for rec in records:
                year = rec.get("Year")
                # Handle both 'Value' and 'Rate' or key mappings
                val = rec.get("Value") if rec.get("Value") is not None else rec.get("Rate")
                if val is None:
                    val = rec.get("InflationRate") or rec.get("PriceINR_gram") or rec.get("AvgPriceUSD_oz") or rec.get("PriceUSD_oz")
                
                if year is not None and val is not None:
                    conn.execute("""
                        INSERT INTO raw_series (series_id, country, year, value, source, fetched_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT(series_id, country, year) DO UPDATE SET
                            value = excluded.value,
                            source = excluded.source,
                            fetched_at = excluded.fetched_at
                    """, (series_id, country, int(year), float(val), source, now_str))
            conn.commit()

    def insert_validated_records(self, series_id: str, country: str, records: list[dict], source: str, status: str = "valid"):
        """Insert validated metrics into validated_series."""
        now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with self.get_connection() as conn:
            for rec in records:
                year = rec.get("Year")
                val = rec.get("Value") if rec.get("Value") is not None else rec.get("Rate")
                if val is None:
                    val = rec.get("InflationRate") or rec.get("PriceINR_gram") or rec.get("AvgPriceUSD_oz") or rec.get("PriceUSD_oz")
                
                if year is not None and val is not None:
                    conn.execute("""
                        INSERT INTO validated_series (series_id, country, year, value, source, validation_status, validated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(series_id, country, year) DO UPDATE SET
                            value = excluded.value,
                            source = excluded.source,
                            validation_status = excluded.validation_status,
                            validated_at = excluded.validated_at
                    """, (series_id, country, int(year), float(val), source, status, now_str))
            conn.commit()

    def add_anomaly(self, series_id: str, country: str, year: int, value: float, issue_type: str, details: str):
        """Log a validation anomaly."""
        now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO anomalies (series_id, country, year, value, issue_type, details, detected_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(series_id, country, year, issue_type) DO UPDATE SET
                    value = excluded.value,
                    details = excluded.details,
                    detected_at = excluded.detected_at
            """, (series_id, country, year, value, issue_type, details, now_str))
            conn.commit()

    def clear_anomalies(self, series_id: str, country: str):
        """Clear anomalies for a specific series/country before re-validation."""
        with self.get_connection() as conn:
            conn.execute("DELETE FROM anomalies WHERE series_id = ? AND country = ?", (series_id, country))
            conn.commit()

    def update_sync_manifest(self, dataset_name: str, records_count: int, data_hash: str, status: str = "success"):
        """Update manifest for dataset syncing."""
        now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO sync_manifest (dataset_name, last_synced, data_hash, record_count, status)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(dataset_name) DO UPDATE SET
                    last_synced = excluded.last_synced,
                    data_hash = excluded.data_hash,
                    record_count = excluded.record_count,
                    status = excluded.status
            """, (dataset_name, now_str, data_hash, records_count, status))
            conn.commit()

    def get_raw_series(self, series_id: str, country: str) -> list[dict]:
        """Fetch raw series data."""
        with self.get_connection() as conn:
            cursor = conn.execute("""
                SELECT year as Year, value as Value, source, fetched_at
                FROM raw_series
                WHERE series_id = ? AND country = ?
                ORDER BY year DESC
            """, (series_id, country))
            return [dict(row) for row in cursor.fetchall()]

    def get_validated_series(self, series_id: str, country: str) -> list[dict]:
        """Fetch validated series data."""
        with self.get_connection() as conn:
            cursor = conn.execute("""
                SELECT year as Year, value as Value, source, validation_status, validated_at
                FROM validated_series
                WHERE series_id = ? AND country = ?
                ORDER BY year DESC
            """, (series_id, country))
            return [dict(row) for row in cursor.fetchall()]

    def get_anomalies(self) -> list[dict]:
        """Fetch all logged data anomalies."""
        with self.get_connection() as conn:
            cursor = conn.execute("""
                SELECT series_id, country, year, value, issue_type, details, detected_at
                FROM anomalies
                ORDER BY detected_at DESC
            """)
            return [dict(row) for row in cursor.fetchall()]

    def get_manifest(self) -> list[dict]:
        """Fetch synchronization manifest."""
        with self.get_connection() as conn:
            cursor = conn.execute("""
                SELECT dataset_name, last_synced, data_hash, record_count, status
                FROM sync_manifest
            """)
            return [dict(row) for row in cursor.fetchall()]

if __name__ == "__main__":
    db = EconomyDatabase()
    print("Database initialised at:", db.db_path)
