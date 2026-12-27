"""initial schema

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.create_table(
        "dataset_meta",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("reference_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("semester_start", sa.Date(), nullable=False),
        sa.Column("semester_end", sa.Date(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_dataset_meta_single_row"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "employers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("sector", sa.String(length=60), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "students",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("programme", sa.String(length=60), nullable=False),
        sa.Column("graduation_year", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=80), nullable=False),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "coordinator",
                "reviewer",
                name="ck_users_role",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
    )
    op.create_table(
        "drives",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("employer_id", sa.Integer(), nullable=False),
        sa.Column("role_title", sa.String(length=120), nullable=False),
        sa.Column("drive_date", sa.Date(), nullable=False),
        sa.Column("application_deadline", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["employer_id"],
            ["employers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index(op.f("ix_drives_drive_date"), "drives", ["drive_date"], unique=False)
    op.create_index(op.f("ix_drives_employer_id"), "drives", ["employer_id"], unique=False)
    op.create_table(
        "import_batches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("file_name", sa.String(length=160), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("saved_rows", sa.Integer(), nullable=False),
        sa.Column("duplicate_rows", sa.Integer(), nullable=False),
        sa.Column("invalid_rows", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "total_rows = saved_rows + duplicate_rows + invalid_rows", name="ck_import_reconciles"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_table(
        "user_sessions",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("csrf_token", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_index(op.f("ix_user_sessions_user_id"), "user_sessions", ["user_id"], unique=False)
    op.create_table(
        "applications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("drive_id", sa.Integer(), nullable=False),
        sa.Column(
            "stage",
            sa.Enum(
                "submitted",
                "verified",
                "shortlisted",
                "interview",
                "offered",
                "rejected",
                "withdrawn",
                name="ck_applications_stage",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column(
            "review_state",
            sa.Enum(
                "pending",
                "needs_correction",
                "verified",
                "closed",
                name="ck_applications_review_state",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column(
            "channel",
            sa.Enum(
                "portal",
                "department",
                "coordinator",
                name="ck_applications_channel",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("queue_entered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.String(length=300), nullable=True),
        sa.Column("reviewer_id", sa.Integer(), nullable=True),
        sa.Column("import_batch_id", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(review_state = 'pending') = (queue_entered_at IS NOT NULL) AND (queue_entered_at IS NULL) = (review_due_at IS NULL)",
            name="ck_application_queue_clock",
        ),
        sa.CheckConstraint(
            "(stage = 'submitted' AND review_state IN ('pending', 'needs_correction')) OR (stage = 'withdrawn' AND review_state IN ('verified', 'closed')) OR (stage NOT IN ('submitted', 'withdrawn') AND review_state = 'verified')",
            name="ck_application_stage_review_state",
        ),
        sa.ForeignKeyConstraint(
            ["drive_id"],
            ["drives.id"],
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["import_batches.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id", "drive_id", name="uq_application_student_drive"),
    )
    op.create_index(
        "ix_applications_drive_stage", "applications", ["drive_id", "stage"], unique=False
    )
    op.create_index(
        "ix_applications_queue",
        "applications",
        ["review_due_at"],
        unique=False,
        postgresql_where=sa.text("review_state = 'pending'"),
    )
    op.create_index(
        op.f("ix_applications_reviewer_id"), "applications", ["reviewer_id"], unique=False
    )
    op.create_index(
        op.f("ix_applications_submitted_at"), "applications", ["submitted_at"], unique=False
    )
    op.create_table(
        "application_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column(
            "event_type",
            sa.Enum(
                "submitted",
                "queued",
                "verified",
                "returned",
                "resubmitted",
                "stage_changed",
                name="ck_application_events_event_type",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column(
            "from_stage",
            sa.Enum(
                "submitted",
                "verified",
                "shortlisted",
                "interview",
                "offered",
                "rejected",
                "withdrawn",
                name="ck_application_events_from_stage",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=True,
        ),
        sa.Column(
            "to_stage",
            sa.Enum(
                "submitted",
                "verified",
                "shortlisted",
                "interview",
                "offered",
                "rejected",
                "withdrawn",
                name="ck_application_events_to_stage",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column(
            "review_state",
            sa.Enum(
                "pending",
                "needs_correction",
                "verified",
                "closed",
                name="ck_application_events_review_state",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "turnaround_hours", sa.Numeric(precision=9, scale=4, asdecimal=False), nullable=True
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_events_application", "application_events", ["application_id"], unique=False)
    op.create_index(
        "ix_events_stage_time", "application_events", ["to_stage", "occurred_at"], unique=False
    )
    op.create_index(
        "ix_events_type_time", "application_events", ["event_type", "occurred_at"], unique=False
    )
    op.create_index(
        "uq_events_stage_entered",
        "application_events",
        ["application_id", "to_stage"],
        unique=True,
        postgresql_where=sa.text("event_type IN ('submitted', 'verified', 'stage_changed')"),
    )


def downgrade() -> None:

    op.drop_index(
        "uq_events_stage_entered",
        table_name="application_events",
        postgresql_where=sa.text("event_type IN ('submitted', 'verified', 'stage_changed')"),
    )
    op.drop_index("ix_events_type_time", table_name="application_events")
    op.drop_index("ix_events_stage_time", table_name="application_events")
    op.drop_index("ix_events_application", table_name="application_events")
    op.drop_table("application_events")
    op.drop_index(op.f("ix_applications_submitted_at"), table_name="applications")
    op.drop_index(op.f("ix_applications_reviewer_id"), table_name="applications")
    op.drop_index(
        "ix_applications_queue",
        table_name="applications",
        postgresql_where=sa.text("review_state = 'pending'"),
    )
    op.drop_index("ix_applications_drive_stage", table_name="applications")
    op.drop_table("applications")
    op.drop_index(op.f("ix_user_sessions_user_id"), table_name="user_sessions")
    op.drop_table("user_sessions")
    op.drop_table("import_batches")
    op.drop_index(op.f("ix_drives_employer_id"), table_name="drives")
    op.drop_index(op.f("ix_drives_drive_date"), table_name="drives")
    op.drop_table("drives")
    op.drop_table("users")
    op.drop_table("students")
    op.drop_table("employers")
    op.drop_table("dataset_meta")
