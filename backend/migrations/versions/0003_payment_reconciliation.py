"""Support scoped idempotency and payment timeout reconciliation.

Revision ID: 0003_payment_reconciliation
Revises: 0002_status_checks
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_payment_reconciliation"
down_revision = "0002_status_checks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_payment_status_valid", "payments", type_="check")
    op.drop_constraint("payments_idempotency_key_key", "payments", type_="unique")
    op.add_column("payments", sa.Column("idempotency_scope", sa.String(80), nullable=True))
    op.add_column("payments", sa.Column("request_hash", sa.String(64), nullable=True))
    op.add_column("payments", sa.Column("gateway_result", sa.String(20), nullable=True))
    op.add_column("payments", sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE payments SET idempotency_scope = 'legacy'")
    op.alter_column("payments", "idempotency_scope", nullable=False)
    op.create_unique_constraint("uq_payment_scope_key", "payments", ["idempotency_scope", "idempotency_key"])
    op.create_check_constraint(
        "ck_payment_status_valid", "payments", "status IN ('PENDING', 'SUCCEEDED', 'FAILED')"
    )


def downgrade() -> None:
    op.drop_constraint("ck_payment_status_valid", "payments", type_="check")
    op.drop_constraint("uq_payment_scope_key", "payments", type_="unique")
    op.create_unique_constraint("payments_idempotency_key_key", "payments", ["idempotency_key"])
    op.drop_column("payments", "reconciled_at")
    op.drop_column("payments", "gateway_result")
    op.drop_column("payments", "request_hash")
    op.drop_column("payments", "idempotency_scope")
    op.create_check_constraint(
        "ck_payment_status_valid", "payments", "status IN ('SUCCEEDED', 'FAILED')"
    )
