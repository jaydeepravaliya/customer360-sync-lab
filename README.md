# Customer360 Sync Lab

A hands-on data integration project that synchronizes customer data across mock CRM, Billing, and Support systems into a canonical customer 360 warehouse.

This project is intentionally small enough to explain in an interview, but it includes the patterns interviewers usually mean when they ask about "data integration" or "data synchronization across systems":

- incremental sync with per-source watermarks
- idempotent upserts
- schema normalization from different source models
- soft-delete handling
- conflict detection between systems
- sync run auditing and dead-letter capture
- automated tests and GitHub Actions CI

## Architecture

```mermaid
flowchart LR
    CRM[(CRM SQLite DB)] --> Sync[Sync Engine]
    Billing[(Billing SQLite DB)] --> Sync
    Support[(Support SQLite DB)] --> Sync
    Sync --> Warehouse[(Customer360 Warehouse)]
    Sync --> Audit[(sync_runs, field_conflicts, dead_letters)]
```

Each source system has its own schema and its own `updated_at` values. The sync engine reads only records changed since the last successful run, converts them into a canonical shape, and upserts them into the warehouse by customer email.

## Quick Start

Requires Python 3.10+ and no third-party packages.

```bash
python -m sync_lab init --reset
python -m sync_lab run
python -m sync_lab show
```

Simulate source-system changes and sync again:

```bash
python -m sync_lab mutate --scenario plan_upgrade
python -m sync_lab mutate --scenario billing_past_due
python -m sync_lab run
python -m sync_lab show
python -m sync_lab audit
```

Run tests:

```bash
python -m unittest
```

By default, the demo SQLite databases are created in your OS temp directory so the project runs reliably from cloud-synced folders such as OneDrive. To choose a location manually, pass `--data-dir` before the subcommand:

```bash
python -m sync_lab --data-dir .local-data init --reset
```

## What To Say In An Interview

"I built a customer data synchronization lab that integrates three independent source systems: CRM, Billing, and Support. Each source has a different schema, so the sync engine normalizes records into a shared customer 360 model. I implemented per-source watermarks for incremental sync, idempotent upserts so reruns do not duplicate data, conflict detection when systems disagree, soft-delete propagation, and audit tables for sync observability. I also added tests for initial load, idempotency, incremental updates, and conflict handling."

## Good Follow-Up Enhancements

- Replace one SQLite source with a real HTTP API.
- Add a message queue and process source changes asynchronously.
- Track source record versions to support replay.
- Add a dashboard for sync health and conflict review.
- Add contract tests for source-system payloads.
