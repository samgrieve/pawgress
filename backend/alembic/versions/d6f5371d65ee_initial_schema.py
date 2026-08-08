"""Initial schema.

Revision ID: d6f5371d65ee
Revises:
Create Date: 2026-08-08 17:38:57.482981
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

import app.models
from alembic import op

revision: str = "d6f5371d65ee"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "job_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_key", sa.String(length=48), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("ran_at", app.models.UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_key", "local_date", name="uq_job_run"),
    )
    with op.batch_alter_table("job_runs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_job_runs_job_key"), ["job_key"], unique=False)

    op.create_table(
        "milestones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("label", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("distance_km", sa.Float(), nullable=False),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key"),
    )
    op.create_table(
        "notification_log",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=48), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error", sa.Text(), nullable=False),
        sa.Column("sent_at", app.models.UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("notification_log", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_notification_log_kind"), ["kind"], unique=False)
        batch_op.create_index(batch_op.f("ix_notification_log_sent_at"), ["sent_at"], unique=False)

    op.create_table(
        "people",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("colour", sa.String(length=20), nullable=False),
        sa.Column("emoji", sa.String(length=16), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", app.models.UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "pets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("species", sa.String(length=40), nullable=False),
        sa.Column("emoji", sa.String(length=16), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", app.models.UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("household_name", sa.String(length=120), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("feed_cutoff_hour", sa.Integer(), nullable=False),
        sa.Column("walk_checkin_after_mins", sa.Integer(), nullable=False),
        sa.Column("walk_checkin_repeat_mins", sa.Integer(), nullable=False),
        sa.Column("walk_autoclose_grace_mins", sa.Integer(), nullable=False),
        sa.Column("walk_estimated_duration_mins", sa.Integer(), nullable=False),
        sa.Column("daily_walk_target", sa.Integer(), nullable=False),
        sa.Column("evening_reminder_enabled", sa.Boolean(), nullable=False),
        sa.Column("evening_reminder_time", sa.String(length=5), nullable=False),
        sa.Column("weekly_summary_enabled", sa.Boolean(), nullable=False),
        sa.Column("weekly_summary_weekday", sa.Integer(), nullable=False),
        sa.Column("weekly_summary_time", sa.String(length=5), nullable=False),
        sa.Column("walking_pace_kmh", sa.Float(), nullable=False),
        sa.Column("notify_channel", sa.String(length=32), nullable=False),
        sa.Column("notify_config", sa.JSON(), nullable=False),
        sa.Column("event_webhook_url", sa.String(length=500), nullable=False),
        sa.Column("public_base_url", sa.String(length=500), nullable=False),
        sa.Column("app_password_hash", sa.String(length=255), nullable=True),
        sa.Column("iframe_ancestors", sa.String(length=500), nullable=False),
        sa.Column("setup_complete", sa.Boolean(), nullable=False),
        sa.Column("created_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("updated_at", app.models.UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "feeds",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("pet_id", sa.Integer(), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("occurred_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("meal", sa.String(length=10), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("created_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("edited_at", app.models.UTCDateTime(), nullable=True),
        sa.CheckConstraint("meal IN ('morning','evening')", name="ck_feeds_meal"),
        sa.ForeignKeyConstraint(
            ["person_id"],
            ["people.id"],
        ),
        sa.ForeignKeyConstraint(
            ["pet_id"],
            ["pets.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("feeds", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_feeds_occurred_at"), ["occurred_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_feeds_person_id"), ["person_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_feeds_pet_id"), ["pet_id"], unique=False)

    op.create_table(
        "milestone_achievements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("milestone_id", sa.Integer(), nullable=False),
        sa.Column("pet_id", sa.Integer(), nullable=False),
        sa.Column("achieved_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("total_minutes_at_time", sa.Integer(), nullable=False),
        sa.Column("triggered_by_person_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["milestone_id"], ["milestones.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["pet_id"],
            ["pets.id"],
        ),
        sa.ForeignKeyConstraint(
            ["triggered_by_person_id"],
            ["people.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("milestone_id", "pet_id", name="uq_milestone_achievement"),
    )
    with op.batch_alter_table("milestone_achievements", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_milestone_achievements_milestone_id"), ["milestone_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_milestone_achievements_pet_id"), ["pet_id"], unique=False
        )

    op.create_table(
        "walks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("pet_id", sa.Integer(), nullable=False),
        sa.Column("started_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("ended_at", app.models.UTCDateTime(), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("is_estimated", sa.Boolean(), nullable=False),
        sa.Column("counts_for_records", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("edited_at", app.models.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["pet_id"],
            ["pets.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("walks", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_walks_ended_at"), ["ended_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_walks_pet_id"), ["pet_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_walks_started_at"), ["started_at"], unique=False)

    op.create_table(
        "walk_checkins",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("walk_id", sa.Integer(), nullable=False),
        sa.Column("prompted_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("next_check_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("confirmed_at", app.models.UTCDateTime(), nullable=True),
        sa.Column("confirmed_by_person_id", sa.Integer(), nullable=True),
        sa.Column("confirm_token", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["confirmed_by_person_id"],
            ["people.id"],
        ),
        sa.ForeignKeyConstraint(["walk_id"], ["walks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("walk_checkins", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_walk_checkins_confirm_token"), ["confirm_token"], unique=True
        )
        batch_op.create_index(
            batch_op.f("ix_walk_checkins_next_check_at"), ["next_check_at"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_walk_checkins_walk_id"), ["walk_id"], unique=False)

    op.create_table(
        "walk_participants",
        sa.Column("walk_id", sa.Integer(), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["person_id"],
            ["people.id"],
        ),
        sa.ForeignKeyConstraint(["walk_id"], ["walks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("walk_id", "person_id"),
    )


def downgrade() -> None:
    op.drop_table("walk_participants")
    with op.batch_alter_table("walk_checkins", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_walk_checkins_walk_id"))
        batch_op.drop_index(batch_op.f("ix_walk_checkins_next_check_at"))
        batch_op.drop_index(batch_op.f("ix_walk_checkins_confirm_token"))

    op.drop_table("walk_checkins")
    with op.batch_alter_table("walks", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_walks_started_at"))
        batch_op.drop_index(batch_op.f("ix_walks_pet_id"))
        batch_op.drop_index(batch_op.f("ix_walks_ended_at"))

    op.drop_table("walks")
    with op.batch_alter_table("milestone_achievements", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_milestone_achievements_pet_id"))
        batch_op.drop_index(batch_op.f("ix_milestone_achievements_milestone_id"))

    op.drop_table("milestone_achievements")
    with op.batch_alter_table("feeds", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_feeds_pet_id"))
        batch_op.drop_index(batch_op.f("ix_feeds_person_id"))
        batch_op.drop_index(batch_op.f("ix_feeds_occurred_at"))

    op.drop_table("feeds")
    op.drop_table("settings")
    op.drop_table("pets")
    op.drop_table("people")
    with op.batch_alter_table("notification_log", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_notification_log_sent_at"))
        batch_op.drop_index(batch_op.f("ix_notification_log_kind"))

    op.drop_table("notification_log")
    op.drop_table("milestones")
    with op.batch_alter_table("job_runs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_job_runs_job_key"))

    op.drop_table("job_runs")
