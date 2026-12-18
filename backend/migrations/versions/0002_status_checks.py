"""Constrain role and lifecycle values to supported states."""

from alembic import op

revision = "0002_status_checks"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.create_check_constraint(
        "ck_user_role_valid", "users", "role IN ('ADMIN', 'STAFF')"
    )
    op.create_check_constraint(
        "ck_order_status_valid",
        "orders",
        "status IN ('PENDING', 'CONFIRMED', 'PAID', 'CANCELLED')",
    )
    op.create_check_constraint(
        "ck_payment_status_valid", "payments", "status IN ('SUCCEEDED', 'FAILED')"
    )


def downgrade():
    op.drop_constraint("ck_payment_status_valid", "payments", type_="check")
    op.drop_constraint("ck_order_status_valid", "orders", type_="check")
    op.drop_constraint("ck_user_role_valid", "users", type_="check")
