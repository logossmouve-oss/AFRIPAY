# Persistent core — implementation notes

## Current scope

This branch introduces SQLAlchemy 2 models, a request-scoped session factory, an Alembic environment, an initial reviewed schema migration, and a PostgreSQL 16 service for local development.

The existing HTTP endpoints still use the in-memory sandbox store. They are intentionally not switched to database writes until repository services, transaction boundaries, and persistence tests are implemented.

## Local setup

From the repository root:

```bash
cd africapay-infrastructure
cp .env.example .env
```

Set a local PostgreSQL password in `.env` and make the same password part of `AFRICAPAY_DATABASE_URL`. Then:

```bash
docker compose up -d db
python -m pip install -e ".[test]"
set -a
source .env
set +a
alembic upgrade head
alembic current
```

The database port is bound to localhost only. Do not expose it publicly.

## Model invariants

- Monetary amounts are integer minor units; do not use floating point.
- Idempotency is unique per merchant and key, with a canonical request hash.
- A payment can have at most one ledger journal.
- Ledger journals and entries are intended to be append-only at the application level; corrections must be represented by reversal journals.
- A ledger posting service must validate equal debit and credit totals per journal and currency inside the same database transaction.
- Outbox records must be written in the same transaction as the business event.

## Not production-ready yet

The migration creates the relational schema, but does not by itself enforce balanced journals at the database level. A deferred constraint trigger (or a carefully designed posting procedure), append-only database permissions, and tests for concurrent idempotency and posting are still required.

The API routes have not yet been migrated from the in-memory store to these tables. No real payment provider is connected. Real payment funds and settlement remain the responsibility of a regulated bank or payment provider.
