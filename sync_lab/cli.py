from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable

from .database import DEFAULT_DATA_DIR, open_db, warehouse_path
from .sample_data import init_all, mutate_source
from .sync_engine import run_sync


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Customer360 data synchronization lab")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)

    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="create and seed source systems")
    init_parser.add_argument("--reset", action="store_true", help="delete existing demo data first")

    run_parser = subparsers.add_parser("run", help="run incremental synchronization")
    run_parser.add_argument("--source", choices=["crm", "billing", "support"], help="sync one source only")
    run_parser.add_argument("--json", action="store_true", help="print machine-readable results")

    show_parser = subparsers.add_parser("show", help="show warehouse customers")
    show_parser.add_argument("--json", action="store_true", help="print machine-readable rows")

    mutate_parser = subparsers.add_parser("mutate", help="simulate source-system changes")
    mutate_parser.add_argument(
        "--scenario",
        choices=["plan_upgrade", "billing_past_due", "new_crm_contact", "crm_soft_delete"],
        default="plan_upgrade",
    )

    subparsers.add_parser("audit", help="show recent sync runs and conflicts")

    args = parser.parse_args(argv)

    if args.command == "init":
        init_all(args.data_dir, reset=args.reset)
        print(f"Initialized demo systems under {args.data_dir}")
        return 0

    if args.command == "run":
        results = run_sync(args.data_dir, only_source=args.source)
        if args.json:
            print(json.dumps(results, indent=2))
        else:
            _print_table(results, ["source", "records_seen", "records_upserted", "status"])
        return 0

    if args.command == "show":
        rows = _load_customers(args.data_dir)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            _print_table(
                rows,
                [
                    "email",
                    "full_name",
                    "lifecycle_status",
                    "plan",
                    "billing_status",
                    "open_ticket_count",
                    "customer_health",
                ],
            )
        return 0

    if args.command == "mutate":
        print(mutate_source(args.data_dir, args.scenario))
        return 0

    if args.command == "audit":
        _print_audit(args.data_dir)
        return 0

    parser.error(f"Unknown command {args.command}")
    return 2


def _load_customers(data_dir: Path) -> list[dict[str, object]]:
    with open_db(warehouse_path(data_dir)) as conn:
        rows = conn.execute(
            """
            SELECT email, full_name, lifecycle_status, plan, billing_status,
                   open_ticket_count, customer_health
            FROM customers
            ORDER BY email
            """
        ).fetchall()
        return [dict(row) for row in rows]


def _print_audit(data_dir: Path) -> None:
    with open_db(warehouse_path(data_dir)) as conn:
        runs = conn.execute(
            """
            SELECT id, source, status, records_seen, records_upserted, started_at, finished_at
            FROM sync_runs
            ORDER BY id DESC
            LIMIT 10
            """
        ).fetchall()
        conflicts = conn.execute(
            """
            SELECT email, field_name, source_a, value_a, source_b, value_b, detected_at
            FROM field_conflicts
            WHERE resolved_at IS NULL
            ORDER BY id DESC
            """
        ).fetchall()

    print("Recent sync runs")
    _print_table([dict(row) for row in runs], ["id", "source", "status", "records_seen", "records_upserted"])
    print()
    print("Open conflicts")
    _print_table([dict(row) for row in conflicts], ["email", "field_name", "source_a", "value_a", "source_b", "value_b"])


def _print_table(rows: Iterable[dict[str, object]], columns: list[str]) -> None:
    rows = list(rows)
    if not rows:
        print("(no rows)")
        return

    widths = {
        column: max(len(column), *(len(str(row.get(column, ""))) for row in rows))
        for column in columns
    }
    header = " | ".join(column.ljust(widths[column]) for column in columns)
    divider = "-+-".join("-" * widths[column] for column in columns)
    print(header)
    print(divider)
    for row in rows:
        print(" | ".join(str(row.get(column, "")).ljust(widths[column]) for column in columns))
