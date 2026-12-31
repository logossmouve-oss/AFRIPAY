# Persistent core — implementation notes

## Current scope

This branch introduces SQLAlchemy 2 models, a request-scoped session factory,
Alembic configuration, and a PostgreSQL 16 service for local development.
The existing HTTP endpoints still use the in-memory sandbox store. They are
intentionally not switched to database writes until migrations and repository
services have been generated and tested.

## Local setup

Copy `.env.example` to `.env`, choose a local-only PostgreSQL password, then:

```bash
docker compose up -d db
python -m pip install -e ".[test]"
alembic revision --autogenerate -m "initial persistent schema"
```

Review the generated migration before applying it:

```bash
alembic upgrade head
```

Check the schema:

```bash
alembic current
```

## Model invariants

- Monetary amounts are integer minor units; do not use floating point.
- Idempotency is unique per merchant and key, with a canonical request hash.
- Ledger journals have immutable entries by application policy.
- A ledger posting service must validate equal debit and credit totals per
  journal and currency inside the same database transaction.
- A payment's ledger journal is unique, preventing duplicate posting.
- Outbox records are written in the same transaction as the business event.

A database-level deferred constraint trigger for journal balancing and
append-only permissions are still required before production use. The model
layer alone does not make the ledger production-safe.

## Important

Do not expose PostgreSQL on a public interface. Do not use the default local
credentials in shared or production environments. Real payment funds and
settlement remain the responsibility of a regulated bank or payment provider.
