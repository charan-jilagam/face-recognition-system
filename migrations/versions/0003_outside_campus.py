"""attendance from outside campus, with retake

Revision ID: 0003
Revises: 0002
"""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name, kind, default in (("outside_campus", sa.Boolean(), "0"), ("check_out_outside", sa.Boolean(), "0"),
                                ("retake_count", sa.Integer(), "0")):
        op.add_column("attendance", sa.Column(name, kind, nullable=False, server_default=default))
    op.create_index("ix_attendance_outside_campus", "attendance", ["outside_campus"])
    op.add_column("attendance_settings",
                  sa.Column("allow_outside_campus", sa.Boolean(), nullable=False, server_default="1"))


def downgrade() -> None:
    op.drop_index("ix_attendance_outside_campus", "attendance")
    with op.batch_alter_table("attendance") as batch:
        for name in ("outside_campus", "check_out_outside", "retake_count"):
            batch.drop_column(name)
    with op.batch_alter_table("attendance_settings") as batch:
        batch.drop_column("allow_outside_campus")
