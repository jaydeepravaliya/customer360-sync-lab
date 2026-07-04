from __future__ import annotations

import sqlite3
from pathlib import Path

from .clock import seed_time, utc_now
from .database import (
    DEFAULT_DATA_DIR,
    init_billing,
    init_crm,
    init_support,
    init_warehouse,
    open_db,
    source_paths,
    warehouse_path,
)


def init_all(data_dir: Path = DEFAULT_DATA_DIR, reset: bool = False) -> None:
    paths = source_paths(data_dir)
    if reset:
        _clear_demo_databases(data_dir)

    with open_db(paths["crm"]) as conn:
        init_crm(conn)
        if _is_empty(conn, "contacts"):
            _seed_crm(conn)

    with open_db(paths["billing"]) as conn:
        init_billing(conn)
        if _is_empty(conn, "accounts"):
            _seed_billing(conn)

    with open_db(paths["support"]) as conn:
        init_support(conn)
        if _is_empty(conn, "tickets_summary"):
            _seed_support(conn)

    with open_db(warehouse_path(data_dir)) as conn:
        init_warehouse(conn)


def mutate_source(data_dir: Path = DEFAULT_DATA_DIR, scenario: str = "plan_upgrade") -> str:
    paths = source_paths(data_dir)
    now = utc_now()

    if scenario == "plan_upgrade":
        with open_db(paths["billing"]) as conn:
            conn.execute(
                """
                UPDATE accounts
                SET plan = 'enterprise', mrr_cents = 249900, updated_at = ?
                WHERE email = 'alex.jordan@example.com'
                """,
                (now,),
            )
            conn.commit()
        return "Billing upgraded alex.jordan@example.com to enterprise."

    if scenario == "billing_past_due":
        with open_db(paths["billing"]) as conn:
            conn.execute(
                """
                UPDATE accounts
                SET account_status = 'past_due', updated_at = ?
                WHERE email = 'priya.shah@example.com'
                """,
                (now,),
            )
            conn.commit()
        return "Billing marked priya.shah@example.com as past_due."

    if scenario == "new_crm_contact":
        with open_db(paths["crm"]) as conn:
            conn.execute(
                """
                INSERT INTO contacts (
                    id, email, first_name, last_name, phone,
                    lifecycle_status, updated_at, deleted_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
                ON CONFLICT(email) DO UPDATE SET
                    first_name = excluded.first_name,
                    last_name = excluded.last_name,
                    phone = excluded.phone,
                    lifecycle_status = excluded.lifecycle_status,
                    updated_at = excluded.updated_at,
                    deleted_at = NULL
                """,
                (
                    "crm_006",
                    "morgan.lee@example.com",
                    "Morgan",
                    "Lee",
                    "+1-555-0160",
                    "lead",
                    now,
                ),
            )
            conn.commit()
        return "CRM added morgan.lee@example.com as a new lead."

    if scenario == "crm_soft_delete":
        with open_db(paths["crm"]) as conn:
            conn.execute(
                """
                UPDATE contacts
                SET deleted_at = ?, updated_at = ?
                WHERE email = 'sam.rivera@example.com'
                """,
                (now, now),
            )
            conn.commit()
        return "CRM soft-deleted sam.rivera@example.com."

    valid = ", ".join(["plan_upgrade", "billing_past_due", "new_crm_contact", "crm_soft_delete"])
    raise ValueError(f"Unknown scenario '{scenario}'. Valid scenarios: {valid}")


def _clear_demo_databases(data_dir: Path) -> None:
    db_paths = [*source_paths(data_dir).values(), warehouse_path(data_dir)]
    suffixes = ["", "-journal", "-wal", "-shm"]
    for db_path in db_paths:
        for suffix in suffixes:
            path = Path(f"{db_path}{suffix}")
            if path.exists():
                path.unlink()


def _is_empty(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def _seed_crm(conn: sqlite3.Connection) -> None:
    rows = [
        ("crm_001", "alex.jordan@example.com", "Alex", "Jordan", "+1-555-0101", "active", seed_time(1), None),
        ("crm_002", "priya.shah@example.com", "Priya", "Shah", "+1-555-0102", "active", seed_time(2), None),
        ("crm_003", "sam.rivera@example.com", "Sam", "Rivera", "+1-555-0103", "active", seed_time(3), None),
        ("crm_004", "nora.chen@example.com", "Nora", "Chen", "+1-555-0104", "lead", seed_time(4), None),
        ("crm_005", "jamal.brooks@example.com", "Jamal", "Brooks", "+1-555-0105", "churned", seed_time(5), None),
    ]
    conn.executemany(
        """
        INSERT INTO contacts (
            id, email, first_name, last_name, phone,
            lifecycle_status, updated_at, deleted_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()


def _seed_billing(conn: sqlite3.Connection) -> None:
    rows = [
        ("bill_101", "alex.jordan@example.com", "pro", 49900, "active", seed_time(6), None),
        ("bill_102", "priya.shah@example.com", "team", 99900, "active", seed_time(7), None),
        ("bill_103", "sam.rivera@example.com", "starter", 9900, "active", seed_time(8), None),
        ("bill_104", "jamal.brooks@example.com", "starter", 0, "canceled", seed_time(9), seed_time(9)),
    ]
    conn.executemany(
        """
        INSERT INTO accounts (
            id, email, plan, mrr_cents, account_status,
            updated_at, deleted_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()


def _seed_support(conn: sqlite3.Connection) -> None:
    rows = [
        ("sup_201", "alex.jordan@example.com", 1, seed_time(10), seed_time(10)),
        ("sup_202", "priya.shah@example.com", 3, seed_time(11), seed_time(11)),
        ("sup_203", "sam.rivera@example.com", 0, None, seed_time(12)),
        ("sup_204", "nora.chen@example.com", 2, seed_time(13), seed_time(13)),
    ]
    conn.executemany(
        """
        INSERT INTO tickets_summary (
            id, email, open_ticket_count, last_ticket_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
