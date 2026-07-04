from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from sync_lab.database import open_db, warehouse_path
from sync_lab.sample_data import init_all, mutate_source
from sync_lab.sync_engine import run_sync


class SyncEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        init_all(self.data_dir, reset=True)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_initial_sync_builds_customer_360(self) -> None:
        results = run_sync(self.data_dir)

        self.assertEqual([result["source"] for result in results], ["crm", "billing", "support"])
        self.assertEqual(sum(result["records_seen"] for result in results), 13)

        with open_db(warehouse_path(self.data_dir)) as conn:
            count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
            alex = conn.execute(
                "SELECT full_name, plan, customer_health FROM customers WHERE email = ?",
                ("alex.jordan@example.com",),
            ).fetchone()

        self.assertEqual(count, 5)
        self.assertEqual(dict(alex), {"full_name": "Alex Jordan", "plan": "pro", "customer_health": "healthy"})

    def test_incremental_sync_is_idempotent(self) -> None:
        run_sync(self.data_dir)
        second_run = run_sync(self.data_dir)

        self.assertTrue(all(result["records_seen"] == 0 for result in second_run))

        with open_db(warehouse_path(self.data_dir)) as conn:
            count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
            map_count = conn.execute("SELECT COUNT(*) FROM source_record_map").fetchone()[0]

        self.assertEqual(count, 5)
        self.assertEqual(map_count, 13)

    def test_incremental_mutation_updates_changed_record(self) -> None:
        run_sync(self.data_dir)
        mutate_source(self.data_dir, "plan_upgrade")
        results = run_sync(self.data_dir)

        billing_result = next(result for result in results if result["source"] == "billing")
        self.assertEqual(billing_result["records_seen"], 1)

        with open_db(warehouse_path(self.data_dir)) as conn:
            alex = conn.execute(
                "SELECT plan, mrr_cents FROM customers WHERE email = ?",
                ("alex.jordan@example.com",),
            ).fetchone()

        self.assertEqual(dict(alex), {"plan": "enterprise", "mrr_cents": 249900})

    def test_status_conflict_is_recorded(self) -> None:
        run_sync(self.data_dir)
        mutate_source(self.data_dir, "billing_past_due")
        run_sync(self.data_dir)

        with open_db(warehouse_path(self.data_dir)) as conn:
            customer = conn.execute(
                "SELECT customer_health FROM customers WHERE email = ?",
                ("priya.shah@example.com",),
            ).fetchone()
            conflict = conn.execute(
                """
                SELECT field_name, value_a, value_b
                FROM field_conflicts
                WHERE email = ?
                """,
                ("priya.shah@example.com",),
            ).fetchone()

        self.assertEqual(customer["customer_health"], "review")
        self.assertEqual(dict(conflict), {"field_name": "status", "value_a": "active", "value_b": "past_due"})


if __name__ == "__main__":
    unittest.main()
