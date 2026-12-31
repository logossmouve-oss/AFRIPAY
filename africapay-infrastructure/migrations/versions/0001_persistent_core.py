"""Create the AFRIPAY persistent core schema.

Revision ID: 0001_persistent_core
Revises:
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_persistent_core"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "merchants",
        sa.Column("id", sa.String(length=40), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("commission_bps", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "commission_bps >= 0 AND commission_bps <= 3000",
            name="ck_merchants_commission_bps",
        ),
    )

    op.create_table(
        "merchant_api_keys",
        sa.Column("id", sa.String(length=40), primary_key=True),
        sa.Column(
            "merchant_id",
            sa.String(length=40),
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key_prefix", sa.String(length=16), nullable=False, unique=True),
        sa.Column("key_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_merchant_api_keys_merchant_active",
        "merchant_api_keys",
        ["merchant_id", "revoked_at"],
    )

    op.create_table(
        "payments",
        sa.Column("id", sa.String(length=40), primary_key=True),
        sa.Column("merchant_id", sa.String(length=40), sa.ForeignKey("merchants.id"), nullable=False),
        sa.Column("order_reference", sa.String(length=128), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("payment_method", sa.String(length=32), nullable=False),
        sa.Column("commission", sa.BigInteger(), nullable=False),
        sa.Column("merchant_net", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("provider_reference", sa.String(length=128), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        sa.CheckConstraint(
            "commission >= 0 AND merchant_net >= 0",
            name="ck_payments_nonnegative_split",
        ),
        sa.UniqueConstraint(
            "merchant_id",
            "order_reference",
            name="uq_payments_merchant_order_reference",
        ),
    )
    op.create_index(
        "ix_payments_merchant_created",
        "payments",
        ["merchant_id", "created_at"],
    )
    op.create_index("ix_payments_status_created", "payments", ["status", "created_at"])

    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.String(length=40), primary_key=True),
        sa.Column(
            "merchant_id",
            sa.String(length=40),
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("payment_id", sa.String(length=40), sa.ForeignKey("payments.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("merchant_id", "key", name="uq_idempotency_merchant_key"),
    )

    op.create_table(
        "payment_events",
        sa.Column("id", sa.String(length=40), primary_key=True),
        sa.Column("merchant_id", sa.String(length=40), sa.ForeignKey("merchants.id"), nullable=False),
        sa.Column("payment_id", sa.String(length=40), sa.ForeignKey("payments.id"), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "ledger_accounts",
        sa.Column("id", sa.String(length=40), primary_key=True),
        sa.Column("merchant_id", sa.String(length=40), sa.ForeignKey("merchants.id"), nullable=True),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("account_type", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "merchant_id",
            "code",
            "currency",
            name="uq_ledger_account_owner_code_currency",
        ),
    )

    op.create_table(
        "ledger_journals",
        sa.Column("id", sa.String(length=40), primary_key=True),
        sa.Column(
            "payment_id",
            sa.String(length=40),
            sa.ForeignKey("payments.id"),
            nullable=True,
            unique=True,
        ),
        sa.Column("reference", sa.String(length=128), nullable=False, unique=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.String(length=40), primary_key=True),
        sa.Column(
            "journal_id",
            sa.String(length=40),
            sa.ForeignKey("ledger_journals.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.String(length=40),
            sa.ForeignKey("ledger_accounts.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("side", sa.String(length=6), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_ledger_entries_amount_positive"),
        sa.CheckConstraint("side IN ('DEBIT', 'CREDIT')", name="ck_ledger_entries_side"),
    )
    op.create_index("ix_ledger_entries_account", "ledger_entries", ["account_id", "id"])

    op.create_table(
        "outbox_messages",
        sa.Column("id", sa.String(length=40), primary_key=True),
        sa.Column("topic", sa.String(length=128), nullable=False),
        sa.Column("aggregate_id", sa.String(length=40), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_outbox_pending",
        "outbox_messages",
        ["published_at", "available_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_outbox_pending", table_name="outbox_messages")
    op.drop_table("outbox_messages")
    op.drop_index("ix_ledger_entries_account", table_name="ledger_entries")
    op.drop_table("ledger_entries")
    op.drop_table("ledger_journals")
    op.drop_table("ledger_accounts")
    op.drop_table("payment_events")
    op.drop_table("idempotency_records")
    op.drop_index("ix_payments_status_created", table_name="payments")
    op.drop_index("ix_payments_merchant_created", table_name="payments")
    op.drop_table("payments")
    op.drop_index("ix_merchant_api_keys_merchant_active", table_name="merchant_api_keys")
    op.drop_table("merchant_api_keys")
    op.drop_table("merchants")
