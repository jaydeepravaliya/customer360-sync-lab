# Interview Guide

## One-Minute Pitch

I built a data synchronization project that integrates customer information from three independent systems into a customer 360 warehouse. It demonstrates incremental sync, idempotent upserts, source-specific watermarks, conflict detection, soft deletes, and sync auditability. I used separate SQLite databases to represent different systems so I could focus on integration behavior without needing paid external services.

## Concepts Demonstrated

- **Data integration:** CRM, Billing, and Support use different schemas but feed one canonical customer model.
- **Data synchronization:** each run processes only records changed since the previous successful run.
- **Idempotency:** rerunning a sync does not duplicate customer records.
- **Conflict handling:** when source systems disagree on customer status, the warehouse marks the record for review and writes a conflict row.
- **Lineage:** `source_record_map` shows which source records contributed to each customer.
- **Observability:** `sync_runs` and `dead_letters` provide an operational trail.

## Demo Flow

```bash
python -m sync_lab init --reset
python -m sync_lab run
python -m sync_lab show
python -m sync_lab mutate --scenario plan_upgrade
python -m sync_lab mutate --scenario billing_past_due
python -m sync_lab run
python -m sync_lab audit
```

## Strong Interview Talking Points

- I separated extraction, normalization, and loading so each source system can evolve independently.
- I update watermarks only after a source sync completes, which avoids acknowledging records that were not safely processed.
- I use upserts keyed by email as a business identifier. In production I would prefer a durable customer ID or an identity-resolution layer.
- I store conflicts instead of overwriting blindly because data synchronization often needs human review or explicit business rules.
- I included tests for initial load, incremental updates, idempotency, and conflict detection.

## Tradeoffs

- SQLite keeps the demo easy to run, but real systems would likely use APIs, queues, or managed databases.
- The watermark uses `updated_at`; production systems should handle identical timestamps with a secondary cursor.
- Email is convenient for a demo, but production identity matching is more complex.

