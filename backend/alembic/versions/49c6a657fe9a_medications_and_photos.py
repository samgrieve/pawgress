"""medications and photos

Adds medication tracking (`medications`, `medication_doses`) and generic photo
attachments (`photos`), plus the Immich sync fields on `settings`.

`settings` columns get `server_default`s for the same reason `weight_unit`
did in the previous migration: an existing install already has its one
settings row, and a NOT NULL column with no default cannot be added to it.

Revision ID: 49c6a657fe9a
Revises: f99077ad9e19
Create Date: 2026-08-09 10:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

import app.models
from alembic import op

revision: str = "49c6a657fe9a"
down_revision: str | None = "f99077ad9e19"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "medications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("pet_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("dosage", sa.String(length=80), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("schedule_times", sa.JSON(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("prescribing_vet", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("edited_at", app.models.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(["pet_id"], ["pets.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("medications", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_medications_pet_id"), ["pet_id"], unique=False)

    op.create_table(
        "medication_doses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("medication_id", sa.Integer(), nullable=False),
        sa.Column("pet_id", sa.Integer(), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=True),
        sa.Column("occurred_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("created_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("edited_at", app.models.UTCDateTime(), nullable=True),
        sa.CheckConstraint(
            "status IN ('given','skipped','missed')", name="ck_medication_doses_status"
        ),
        sa.ForeignKeyConstraint(["medication_id"], ["medications.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["person_id"], ["people.id"]),
        sa.ForeignKeyConstraint(["pet_id"], ["pets.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("medication_doses", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_medication_doses_medication_id"), ["medication_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_medication_doses_occurred_at"), ["occurred_at"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_medication_doses_person_id"), ["person_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_medication_doses_pet_id"), ["pet_id"], unique=False)

    op.create_table(
        "photos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("pet_id", sa.Integer(), nullable=False),
        sa.Column("attachable_type", sa.String(length=24), nullable=False),
        sa.Column("attachable_id", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=80), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=True),
        sa.Column("immich_asset_id", sa.String(length=64), nullable=True),
        sa.Column("immich_synced_at", app.models.UTCDateTime(), nullable=True),
        sa.Column("immich_sync_error", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("created_at", app.models.UTCDateTime(), nullable=False),
        sa.CheckConstraint(
            "attachable_type IN ('medication','medication_dose')",
            name="ck_photos_attachable_type",
        ),
        sa.ForeignKeyConstraint(["person_id"], ["people.id"]),
        sa.ForeignKeyConstraint(["pet_id"], ["pets.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("photos", schema=None) as batch_op:
        batch_op.create_index(
            "ix_photos_attachable", ["attachable_type", "attachable_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_photos_attachable_id"), ["attachable_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_photos_attachable_type"), ["attachable_type"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_photos_pet_id"), ["pet_id"], unique=False)

    with op.batch_alter_table("settings", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("immich_base_url", sa.String(length=500), nullable=False, server_default="")
        )
        batch_op.add_column(
            sa.Column("immich_api_key", sa.String(length=255), nullable=False, server_default="")
        )
        batch_op.add_column(
            sa.Column("immich_album_id", sa.String(length=64), nullable=False, server_default="")
        )
        batch_op.add_column(
            sa.Column(
                "immich_album_name",
                sa.String(length=120),
                nullable=False,
                server_default="Pawgress",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("settings", schema=None) as batch_op:
        batch_op.drop_column("immich_album_name")
        batch_op.drop_column("immich_album_id")
        batch_op.drop_column("immich_api_key")
        batch_op.drop_column("immich_base_url")

    with op.batch_alter_table("photos", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_photos_pet_id"))
        batch_op.drop_index(batch_op.f("ix_photos_attachable_type"))
        batch_op.drop_index(batch_op.f("ix_photos_attachable_id"))
        batch_op.drop_index("ix_photos_attachable")
    op.drop_table("photos")

    with op.batch_alter_table("medication_doses", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_medication_doses_pet_id"))
        batch_op.drop_index(batch_op.f("ix_medication_doses_person_id"))
        batch_op.drop_index(batch_op.f("ix_medication_doses_occurred_at"))
        batch_op.drop_index(batch_op.f("ix_medication_doses_medication_id"))
    op.drop_table("medication_doses")

    with op.batch_alter_table("medications", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_medications_pet_id"))
    op.drop_table("medications")
