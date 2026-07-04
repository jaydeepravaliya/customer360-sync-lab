# Interview Panel Explanation

Use this guide to explain the Customer360 Sync Lab project to a director, manager, or technical interviewer.

## 30-Second Pitch

I built a Customer 360 data synchronization project where customer data comes from three separate systems: CRM, Billing, and Support. Each system has its own schema, so my sync engine extracts changed records, normalizes them into one customer model, and loads them into a warehouse.

I included incremental sync using watermarks, idempotent upserts, conflict detection, soft deletes, audit logs, and tests. The goal was to simulate the kind of cross-system data integration companies use when they need reliable customer data across departments.

## How To Explain It To A Director

Focus on business value.

The business problem is that customer data is often spread across multiple systems. Sales may have one version, Billing another, and Support another. This project creates a single trusted customer view by syncing those systems into a central warehouse.

That helps teams answer questions like:

- Who are our active customers?
- Who is at risk?
- Who has billing issues?
- Who needs support attention?

I designed it with reliability in mind. It does not reload everything every time; it only syncs changed records. It tracks each sync run, records failures, and flags conflicts instead of silently overwriting important data.

## How To Explain It To A Manager

Focus on implementation and ownership.

I separated the project into source systems, a sync engine, and a warehouse. The sync engine reads each source based on its last successful watermark. Then it maps source-specific fields into a canonical customer record and performs upserts, so running the job multiple times does not create duplicates.

The system responsibilities are:

- CRM owns identity and lifecycle status.
- Billing owns plan, revenue, and account status.
- Support owns ticket activity.
- The warehouse stores the combined customer profile.
- `sync_state` stores watermarks.
- `sync_runs` stores job history.
- `field_conflicts` stores disagreements between systems.

The tests validate initial load, incremental sync, idempotency, and conflict handling.

## Demo Flow

You can say:

First I initialize the mock systems. Then I run the sync and show the combined customer table. After that, I simulate a billing plan upgrade and a past-due billing status. When I run sync again, only Billing has changed records. The warehouse updates the customer plan and marks the past-due customer for review because CRM says active but Billing says past due.

Example commands:

```bash
python -m sync_lab init --reset
python -m sync_lab run
python -m sync_lab show
python -m sync_lab mutate --scenario plan_upgrade
python -m sync_lab mutate --scenario billing_past_due
python -m sync_lab run
python -m sync_lab audit
```

## Strong Interview Line

The main thing I wanted to demonstrate is that data synchronization is not just moving rows. It requires thinking about ownership, change tracking, idempotency, conflict resolution, observability, and recovery.

## If They Ask Why SQLite

I used SQLite so the project is easy to run locally and review on GitHub. But the same design can be applied to APIs, PostgreSQL, cloud warehouses, or message queues. SQLite is just the stand-in for real source systems.

## If They Ask What I Would Improve

In a production version, I would add API pagination, retry logic, better identity resolution, schema migrations, metrics, alerting, and maybe a message queue for near-real-time sync.

## One-Minute Version To Memorize

I created a Customer 360 synchronization project to demonstrate hands-on data integration. It takes customer data from three systems: CRM, Billing, and Support. Since each source has a different schema, I built a sync engine that extracts changed records, normalizes them, and upserts them into a central warehouse.

I used source-specific watermarks for incremental sync, so it only processes new or updated records. I also added conflict detection, audit logs, dead-letter handling, and tests. For example, if CRM says a customer is active but Billing says past due, the system does not hide that conflict. It records it and marks the customer for review.

This project helped me practice the real challenges of data synchronization: data ownership, consistency, idempotency, and observability.

