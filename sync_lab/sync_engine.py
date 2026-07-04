from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .clock import utc_now
from .database import DEFAULT_DATA_DIR, init_warehouse, open_db, source_paths, warehouse_path

INITIAL_WATERMARK = "1970-01-01T00:00:00+00:00"


@dataclass(frozen=True)
class CanonicalRecord:
    source: str
    source_id: str
    email: str
    updated_at: str
    payload: dict[str, Any]


def run_sync(data_dir: Path = DEFAULT_DATA_DIR, only_source: str | None = None) -> list[dict[str, Any]]:
    paths = source_paths(data_dir)
    warehouse = warehouse_path(data_dir)
    results: list[dict[str, Any]] = []

    sources = [only_source] if only_source else ["crm", "billing", "support"]
    for source in sources:
        if source not in paths:
            raise ValueError(f"Unknown source '{source}'")
        with open_db(paths[source]) as source_conn, open_db(warehouse) as warehouse_conn:
            init_warehouse(warehouse_conn)
            results.append(_sync_one_source(source, source_conn, warehouse_conn))

    return results


def _sync_one_source(
    source: str,
    source_conn: sqlite3.Connection,
    warehouse_conn: sqlite3.Connection,
) -> dict[str, Any]:
    started_at = utc_now()
    run_id = _create_run(warehouse_conn, source, started_at)
    records_seen = 0
    records_upserted = 0

    try:
        watermark = _get_watermark(warehouse_conn, source)
        records = _extract(source, source_conn, watermark)
        records_seen = len(records)

        with warehouse_conn:
            for record in records:
                try:
                    _upsert_customer(warehouse_conn, record)
                    records_upserted += 1
                except Exception as exc:  # noqa: BLE001 - dead letters should capture all bad source records
                    _write_dead_letter(warehouse_conn, record, exc)

            if records:
                next_watermark = max(record.updated_at for record in records)
                _set_watermark(warehouse_conn, source, next_watermark)

            _finish_run(
                warehouse_conn,
                run_id,
                status="success",
                records_seen=records_seen,
                records_upserted=records_upserted,
                message=None,
            )
    except Exception as exc:
        _finish_run(
            warehouse_conn,
            run_id,
            status="failed",
            records_seen=records_seen,
            records_upserted=records_upserted,
            message=str(exc),
        )
        raise

    return {
        "source": source,
        "records_seen": records_seen,
        "records_upserted": records_upserted,
        "status": "success",
    }


def _extract(source: str, conn: sqlite3.Connection, watermark: str) -> list[CanonicalRecord]:
    if source == "crm":
        rows = conn.execute(
            """
            SELECT id, email, first_name, last_name, phone,
                   lifecycle_status, updated_at, deleted_at
            FROM contacts
            WHERE updated_at > ?
            ORDER BY updated_at, id
            """,
            (watermark,),
        ).fetchall()
        return [
            CanonicalRecord(
                source="crm",
                source_id=row["id"],
                email=_normalize_email(row["email"]),
                updated_at=row["updated_at"],
                payload={
                    "full_name": f"{row['first_name']} {row['last_name']}",
                    "phone": row["phone"],
                    "lifecycle_status": row["lifecycle_status"],
                    "deleted_at": row["deleted_at"],
                },
            )
            for row in rows
        ]

    if source == "billing":
        rows = conn.execute(
            """
            SELECT id, email, plan, mrr_cents, account_status,
                   updated_at, deleted_at
            FROM accounts
            WHERE updated_at > ?
            ORDER BY updated_at, id
            """,
            (watermark,),
        ).fetchall()
        return [
            CanonicalRecord(
                source="billing",
                source_id=row["id"],
                email=_normalize_email(row["email"]),
                updated_at=row["updated_at"],
                payload={
                    "plan": row["plan"],
                    "mrr_cents": row["mrr_cents"],
                    "billing_status": row["account_status"],
                    "deleted_at": row["deleted_at"],
                },
            )
            for row in rows
        ]

    if source == "support":
        rows = conn.execute(
            """
            SELECT id, email, open_ticket_count, last_ticket_at, updated_at
            FROM tickets_summary
            WHERE updated_at > ?
            ORDER BY updated_at, id
            """,
            (watermark,),
        ).fetchall()
        return [
            CanonicalRecord(
                source="support",
                source_id=row["id"],
                email=_normalize_email(row["email"]),
                updated_at=row["updated_at"],
                payload={
                    "open_ticket_count": row["open_ticket_count"],
                    "last_ticket_at": row["last_ticket_at"],
                },
            )
            for row in rows
        ]

    raise ValueError(f"Unknown source '{source}'")


def _upsert_customer(conn: sqlite3.Connection, record: CanonicalRecord) -> None:
    if "@" not in record.email:
        raise ValueError(f"Invalid email: {record.email}")

    now = utc_now()
    conn.execute(
        """
        INSERT INTO customers (email, first_seen_at, last_synced_at)
        VALUES (?, ?, ?)
        ON CONFLICT(email) DO UPDATE SET last_synced_at = excluded.last_synced_at
        """,
        (record.email, now, now),
    )

    if record.source == "crm":
        conn.execute(
            """
            UPDATE customers
            SET full_name = ?,
                phone = ?,
                lifecycle_status = ?,
                crm_deleted_at = ?,
                crm_updated_at = ?,
                last_synced_at = ?
            WHERE email = ?
            """,
            (
                record.payload["full_name"],
                record.payload["phone"],
                record.payload["lifecycle_status"],
                record.payload["deleted_at"],
                record.updated_at,
                now,
                record.email,
            ),
        )

    elif record.source == "billing":
        conn.execute(
            """
            UPDATE customers
            SET plan = ?,
                mrr_cents = ?,
                billing_status = ?,
                billing_deleted_at = ?,
                billing_updated_at = ?,
                last_synced_at = ?
            WHERE email = ?
            """,
            (
                record.payload["plan"],
                record.payload["mrr_cents"],
                record.payload["billing_status"],
                record.payload["deleted_at"],
                record.updated_at,
                now,
                record.email,
            ),
        )

    elif record.source == "support":
        conn.execute(
            """
            UPDATE customers
            SET open_ticket_count = ?,
                last_ticket_at = ?,
                support_updated_at = ?,
                last_synced_at = ?
            WHERE email = ?
            """,
            (
                record.payload["open_ticket_count"],
                record.payload["last_ticket_at"],
                record.updated_at,
                now,
                record.email,
            ),
        )

    conn.execute(
        """
        INSERT INTO source_record_map (source, source_id, email, last_seen_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(source, source_id) DO UPDATE SET
            email = excluded.email,
            last_seen_at = excluded.last_seen_at
        """,
        (record.source, record.source_id, record.email, now),
    )

    _recalculate_customer_health(conn, record.email, now)


def _recalculate_customer_health(conn: sqlite3.Connection, email: str, detected_at: str) -> None:
    customer = conn.execute("SELECT * FROM customers WHERE email = ?", (email,)).fetchone()
    lifecycle_status = customer["lifecycle_status"]
    billing_status = customer["billing_status"]
    open_ticket_count = customer["open_ticket_count"] or 0

    health = "unknown"
    if customer["crm_deleted_at"] and customer["billing_deleted_at"]:
        health = "inactive"
    elif billing_status in {"past_due", "suspended"}:
        health = "review"
        _record_conflict(
            conn,
            email=email,
            field_name="status",
            source_a="crm.lifecycle_status",
            value_a=lifecycle_status,
            source_b="billing.account_status",
            value_b=billing_status,
            detected_at=detected_at,
        )
    elif lifecycle_status == "churned" or billing_status == "canceled":
        health = "inactive"
    elif open_ticket_count >= 3:
        health = "watch"
    elif lifecycle_status == "active" or billing_status == "active":
        health = "healthy"
    elif lifecycle_status == "lead":
        health = "prospect"

    conn.execute(
        "UPDATE customers SET customer_health = ?, last_synced_at = ? WHERE email = ?",
        (health, detected_at, email),
    )


def _record_conflict(
    conn: sqlite3.Connection,
    email: str,
    field_name: str,
    source_a: str,
    value_a: str | None,
    source_b: str,
    value_b: str | None,
    detected_at: str,
) -> None:
    existing = conn.execute(
        """
        SELECT id
        FROM field_conflicts
        WHERE email = ?
          AND field_name = ?
          AND source_a = ?
          AND COALESCE(value_a, '') = COALESCE(?, '')
          AND source_b = ?
          AND COALESCE(value_b, '') = COALESCE(?, '')
          AND resolved_at IS NULL
        """,
        (email, field_name, source_a, value_a, source_b, value_b),
    ).fetchone()

    if existing:
        return

    conn.execute(
        """
        INSERT INTO field_conflicts (
            email, field_name, source_a, value_a,
            source_b, value_b, detected_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (email, field_name, source_a, value_a, source_b, value_b, detected_at),
    )


def _get_watermark(conn: sqlite3.Connection, source: str) -> str:
    row = conn.execute("SELECT watermark FROM sync_state WHERE source = ?", (source,)).fetchone()
    return row["watermark"] if row else INITIAL_WATERMARK


def _set_watermark(conn: sqlite3.Connection, source: str, watermark: str) -> None:
    conn.execute(
        """
        INSERT INTO sync_state (source, watermark)
        VALUES (?, ?)
        ON CONFLICT(source) DO UPDATE SET watermark = excluded.watermark
        """,
        (source, watermark),
    )


def _create_run(conn: sqlite3.Connection, source: str, started_at: str) -> int:
    cursor = conn.execute(
        """
        INSERT INTO sync_runs (source, started_at, status)
        VALUES (?, ?, 'running')
        """,
        (source, started_at),
    )
    conn.commit()
    return int(cursor.lastrowid)


def _finish_run(
    conn: sqlite3.Connection,
    run_id: int,
    status: str,
    records_seen: int,
    records_upserted: int,
    message: str | None,
) -> None:
    conn.execute(
        """
        UPDATE sync_runs
        SET finished_at = ?,
            records_seen = ?,
            records_upserted = ?,
            status = ?,
            message = ?
        WHERE id = ?
        """,
        (utc_now(), records_seen, records_upserted, status, message, run_id),
    )
    conn.commit()


def _write_dead_letter(conn: sqlite3.Connection, record: CanonicalRecord, exc: Exception) -> None:
    conn.execute(
        """
        INSERT INTO dead_letters (source, source_id, payload, error, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            record.source,
            record.source_id,
            json.dumps({"email": record.email, **record.payload}, sort_keys=True),
            str(exc),
            utc_now(),
        ),
    )


def _normalize_email(email: str) -> str:
    return email.strip().lower()
