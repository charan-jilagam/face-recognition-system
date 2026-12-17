"""check-out, location trail, leave requests, email

Revision ID: 0002
Revises: 0001
"""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _id():
    return sa.Column("id", sa.Integer(), primary_key=True)


def _user():
    return sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.add_column("users", sa.Column("location_consent_at", sa.DateTime()))
    for name, kind in (("check_out_at", sa.DateTime()), ("check_out_latitude", sa.Float()),
                       ("check_out_longitude", sa.Float()), ("check_out_distance_m", sa.Float())):
        op.add_column("attendance", sa.Column(name, kind))
    op.add_column("attendance_settings",
                  sa.Column("track_employee_location", sa.Boolean(), nullable=False, server_default="1"))

    op.create_table(
        "location_pings", _id(),
        sa.Column("attendance_id", sa.Integer(), sa.ForeignKey("attendance.id", ondelete="CASCADE"), nullable=False),
        sa.Column("at", sa.DateTime(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("accuracy_m", sa.Float(), nullable=False),
        sa.Column("distance_m", sa.Float()),
        sa.Column("inside", sa.Boolean()),
    )
    op.create_index("ix_location_pings_attendance_id", "location_pings", ["attendance_id"])
    op.create_index("ix_location_pings_at", "location_pings", ["at"])

    op.create_table(
        "leave_requests", _id(), _user(),
        sa.Column("leave_type", sa.String(20), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime()),
        sa.Column("decided_by", sa.Integer()),
        sa.Column("decision_note", sa.String(500), nullable=False),
    )
    for column in ("user_id", "start_date", "end_date", "status"):
        op.create_index(f"ix_leave_requests_{column}", "leave_requests", [column])

    op.create_table(
        "email_otps", _id(), _user(),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("used_at", sa.DateTime()),
    )
    op.create_index("ix_email_otps_user_id", "email_otps", ["user_id"])

    op.create_table(
        "email_log", _id(),
        sa.Column("at", sa.DateTime(), nullable=False),
        sa.Column("recipient", sa.String(254), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("error", sa.String(300), nullable=False),
    )
    op.create_index("ix_email_log_at", "email_log", ["at"])


def downgrade() -> None:
    for table in ("email_log", "email_otps", "leave_requests", "location_pings"):
        op.drop_table(table)
    with op.batch_alter_table("attendance_settings") as batch:
        batch.drop_column("track_employee_location")
    with op.batch_alter_table("attendance") as batch:
        for name in ("check_out_at", "check_out_latitude", "check_out_longitude", "check_out_distance_m"):
            batch.drop_column(name)
    with op.batch_alter_table("users") as batch:
        batch.drop_column("location_consent_at")
