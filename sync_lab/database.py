from __future__ import annotations

from contextlib import contextmanager
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Iterator


DEFAULT_DATA_DIR = Path(
    os.environ.get("CUSTOMER360_DATA_DIR", Path(tempfile.gettempdir()) / "customer360-sync-lab")
)


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def open_db(path: Path) -> Iterator[sqlite3.Connection]:
    conn = connect(path)
    try:
        yield conn
    finally:
        conn.close()


def source_paths(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Path]:
    return {
        "crm": data_dir / "crm.db",
        "billing": data_dir / "billing.db",
        "support": data_dir / "support.db",
    }


def warehouse_path(data_dir: Path = DEFAULT_DATA_DIR) -> Path:
    return data_dir / "warehouse.db"


def init_crm(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS contacts (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            phone TEXT,
            lifecycle_status TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            deleted_at TEXT
        )
        """
    )
    conn.commit()


def init_billing(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS accounts (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            plan TEXT NOT NULL,
            mrr_cents INTEGER NOT NULL,
            account_status TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            deleted_at TEXT
        )
        """
    )
    conn.commit()


def init_support(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tickets_summary (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            open_ticket_count INTEGER NOT NULL,
            last_ticket_at TEXT,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


def init_warehouse(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS customers (
            email TEXT PRIMARY KEY,
            full_name TEXT,
            phone TEXT,
            lifecycle_status TEXT,
            plan TEXT,
            mrr_cents INTEGER DEFAULT 0,
            billing_status TEXT,
            open_ticket_count INTEGER DEFAULT 0,
            last_ticket_at TEXT,
            customer_health TEXT NOT NULL DEFAULT 'unknown',
            crm_deleted_at TEXT,
            billing_deleted_at TEXT,
            crm_updated_at TEXT,
            billing_updated_at TEXT,
            support_updated_at TEXT,
            first_seen_at TEXT NOT NULL,
            last_synced_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sync_state (
            source TEXT PRIMARY KEY,
            watermark TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sync_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            records_seen INTEGER NOT NULL DEFAULT 0,
            records_upserted INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            message TEXT
        );

        CREATE TABLE IF NOT EXISTS source_record_map (
            source TEXT NOT NULL,
            source_id TEXT NOT NULL,
            email TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            PRIMARY KEY (source, source_id),
            FOREIGN KEY (email) REFERENCES customers(email)
        );

        CREATE TABLE IF NOT EXISTS field_conflicts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            field_name TEXT NOT NULL,
            source_a TEXT NOT NULL,
            value_a TEXT,
            source_b TEXT NOT NULL,
            value_b TEXT,
            detected_at TEXT NOT NULL,
            resolved_at TEXT
        );

        CREATE TABLE IF NOT EXISTS dead_letters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            source_id TEXT,
            payload TEXT NOT NULL,
            error TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
