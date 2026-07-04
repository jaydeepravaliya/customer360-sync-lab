# Architecture Notes

## Problem

Many companies keep customer data in multiple operational systems. A CRM may know contact details, Billing may know plan and revenue state, and Support may know service risk. These systems rarely share the same schema or update cadence.

This project demonstrates a practical synchronization approach:

1. Read changed records from every source system.
2. Normalize each source record into a canonical customer event.
3. Upsert the customer warehouse by a stable business key.
4. Record watermarks only after a source sync succeeds.
5. Capture conflicts and failed records for review.

## Source Systems

| System | Owns | Example source fields |
| --- | --- | --- |
| CRM | identity and lifecycle | first_name, last_name, phone, lifecycle_status |
| Billing | commercial state | plan, mrr_cents, account_status |
| Support | service state | open_ticket_count, last_ticket_at |

## Warehouse Tables

| Table | Purpose |
| --- | --- |
| customers | canonical customer 360 record |
| sync_state | per-source incremental watermarks |
| sync_runs | audit trail of every sync run |
| source_record_map | lineage from source records to warehouse customers |
| field_conflicts | disagreements that need review |
| dead_letters | records that could not be processed safely |

## Sync Guarantees

- The sync is idempotent: running the same sync twice does not create duplicates.
- Watermarks are source-specific: CRM, Billing, and Support can succeed or fail independently.
- Warehouse writes use upserts: existing customers are updated and new customers are inserted.
- Conflicts are explicit: the system does not silently hide meaningful disagreement.

## Production-Grade Improvements

For a real deployment, add:

- API pagination and backoff retries
- high-watermark tie-breakers for identical timestamps
- secrets management
- structured logging and metrics
- alerting on dead letters and repeated failures
- schema migration tooling
- personally identifiable information controls

