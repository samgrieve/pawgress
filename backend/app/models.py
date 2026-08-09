"""Database models.

Two principles run through this schema, both learned from the Home Assistant
version this replaces:

1. **Events are the source of truth.** There are no stored counters and no
   stored "current record holder". Totals, leaderboards, records and streaks
   are all derived from immutable rows at read time, so nothing can silently
   revert to a default on restart.

2. **Attribution lives in a join table.** Every walker on a walk gets a row in
   `walk_participants`, so personal stats credit "also" walkers by
   construction rather than by remembering to increment a second counter.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

FEED_SOURCES = ("kiosk", "nfc", "api", "manual", "import")
MEALS = ("morning", "evening")
POTTY_KINDS = ("pee", "poo", "both")
HEALTH_NOTE_KINDS = ("symptom", "vet", "behaviour", "incident", "other")
MEDICATION_DOSE_STATUSES = ("given", "skipped", "missed")
PHOTO_ATTACHABLE_TYPES = ("medication", "medication_dose")
#: Purina Faecal Scoring System — 1 (hard pellets) to 7 (watery). The dog
#: equivalent of the Bristol scale, and the one a vet will recognise when you
#: hand them nine days of history.
STOOL_SCALE_MIN = 1
STOOL_SCALE_MAX = 7
#: Pounds per kilogram. Weights are stored in kg and converted for display
#: only, so `weight_unit` can be changed without rewriting a single row.
LB_PER_KG = 2.2046226218487757


class UTCDateTime(TypeDecorator):
    """Stores aware datetimes as naive UTC, returns them aware.

    SQLite has no timezone type. Rather than leave naive datetimes floating
    around the codebase — where "is this local or UTC?" becomes a guessing game
    — every datetime is aware at the Python boundary and converted here.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("refusing to store a naive datetime; pass an aware one")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC)


def _now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON}


class HouseholdSettings(Base):
    """Single-row table (id == 1) holding all household configuration."""

    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)

    household_name: Mapped[str] = mapped_column(String(120), default="Our Household")
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/London")

    # Feeds
    feed_cutoff_hour: Mapped[int] = mapped_column(Integer, default=14)

    # Walk watchdog (all minutes)
    walk_checkin_after_mins: Mapped[int] = mapped_column(Integer, default=90)
    walk_checkin_repeat_mins: Mapped[int] = mapped_column(Integer, default=60)
    walk_autoclose_grace_mins: Mapped[int] = mapped_column(Integer, default=30)
    walk_estimated_duration_mins: Mapped[int] = mapped_column(Integer, default=20)

    # Reminders
    daily_walk_target: Mapped[int] = mapped_column(Integer, default=2)
    evening_reminder_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    evening_reminder_time: Mapped[str] = mapped_column(String(5), default="19:00")
    weekly_summary_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    weekly_summary_weekday: Mapped[int] = mapped_column(Integer, default=6)  # Mon=0 … Sun=6
    weekly_summary_time: Mapped[str] = mapped_column(String(5), default="19:30")

    # Milestones
    walking_pace_kmh: Mapped[float] = mapped_column(Float, default=5.0)

    # Health
    #: Display only. Weights are always stored in kilograms — see
    #: `Weight.value_kg` — so flipping this never rewrites history.
    weight_unit: Mapped[str] = mapped_column(String(4), default="kg")

    # Notifications and integration
    notify_channel: Mapped[str] = mapped_column(String(32), default="null")
    notify_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    event_webhook_url: Mapped[str] = mapped_column(String(500), default="")
    public_base_url: Mapped[str] = mapped_column(String(500), default="")

    # Immich (photo attachment sync)
    immich_base_url: Mapped[str] = mapped_column(String(500), default="")
    immich_api_key: Mapped[str] = mapped_column(String(255), default="")
    #: Resolved/cached album UUID. Looked up (or created) by `immich_album_name`
    #: the first time a photo syncs, then reused — a plain string like
    #: `event_webhook_url`, not a foreign key, since the album lives in Immich.
    immich_album_id: Mapped[str] = mapped_column(String(64), default="")
    immich_album_name: Mapped[str] = mapped_column(String(120), default="Pawgress")

    # Access
    app_password_hash: Mapped[str | None] = mapped_column(String(255), default=None)
    iframe_ancestors: Mapped[str] = mapped_column(String(500), default="")

    setup_complete: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, onupdate=_now)


class Pet(Base):
    __tablename__ = "pets"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    species: Mapped[str] = mapped_column(String(40), default="dog")
    emoji: Mapped[str] = mapped_column(String(16), default="🐾")
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


class Person(Base):
    """A family member.

    Never hard-deleted — deactivated instead, so historical feeds and walks
    keep a real name against them.
    """

    __tablename__ = "people"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    colour: Mapped[str] = mapped_column(String(20), default="#4f8cff")
    emoji: Mapped[str] = mapped_column(String(16), default="")
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


class Feed(Base):
    __tablename__ = "feeds"
    __table_args__ = (CheckConstraint("meal IN ('morning','evening')", name="ck_feeds_meal"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id"), index=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    #: Frozen at write time from the local clock, so changing the cutoff later
    #: never rewrites history.
    meal: Mapped[str] = mapped_column(String(10))
    note: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(16), default="api")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    edited_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)

    pet: Mapped[Pet] = relationship(lazy="joined")
    person: Mapped[Person] = relationship(lazy="joined")


class PottyEvent(Base):
    """One trip outside (or, regrettably, not outside).

    Shaped on `Feed` — a single instant, logged with one tap — with two
    departures that both come from what the row is *for*:

    * `person_id` is nullable. A feed records who did a chore; a potty records
      something the dog did. Asking "who?" would double the taps and buy
      nothing, so it stays off the leaderboard and off the required path.
    * There is no once-a-day duplicate guard. A dog wees many times a day; the
      only suspicious repeat is one a few seconds later, which the service
      layer catches instead.
    """

    __tablename__ = "potty_events"
    __table_args__ = (
        CheckConstraint("kind IN ('pee','poo','both')", name="ck_potty_events_kind"),
        CheckConstraint(
            "consistency IS NULL OR (consistency BETWEEN 1 AND 7)",
            name="ck_potty_events_consistency",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    #: Who logged it, when anyone bothered to say. See the class docstring.
    person_id: Mapped[int | None] = mapped_column(ForeignKey("people.id"), default=None, index=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    kind: Mapped[str] = mapped_column(String(8))
    #: Purina score 1–7. Only meaningful when `kind` involves a poo, which the
    #: schema layer enforces.
    consistency: Mapped[int | None] = mapped_column(Integer, default=None)
    #: Indoors. The number house-training actually turns on, and the one a
    #: "is this getting better?" question is answered with.
    was_accident: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(16), default="api")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    edited_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)

    pet: Mapped[Pet] = relationship(lazy="joined")
    person: Mapped[Person | None] = relationship(lazy="joined")


class Weight(Base):
    """A weigh-in."""

    __tablename__ = "weights"

    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    person_id: Mapped[int | None] = mapped_column(ForeignKey("people.id"), default=None, index=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    #: Always kilograms, whatever the household displays. One canonical unit is
    #: the same trick `Feed.meal` uses: store the settled fact, derive the
    #: presentation, and a settings change can never rewrite history.
    value_kg: Mapped[float] = mapped_column(Float)
    note: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(16), default="api")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    edited_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)

    pet: Mapped[Pet] = relationship(lazy="joined")
    person: Mapped[Person | None] = relationship(lazy="joined")


class HealthNote(Base):
    """Anything worth writing down: a symptom, a vet visit, behaviour, an incident.

    The feature exists for one sentence — "it's been like this for nine days" —
    which is why `resolved_at` is here and why the note is a first-class row
    rather than a `note` string hung off something else.
    """

    __tablename__ = "health_notes"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('symptom','vet','behaviour','incident','other')",
            name="ck_health_notes_kind",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    person_id: Mapped[int | None] = mapped_column(ForeignKey("people.id"), default=None, index=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    body: Mapped[str] = mapped_column(Text)
    #: NULL means it is still going. How long for is a subtraction, not a
    #: stored number.
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None, index=True)
    source: Mapped[str] = mapped_column(String(16), default="api")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    edited_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)

    pet: Mapped[Pet] = relationship(lazy="joined")
    person: Mapped[Person | None] = relationship(lazy="joined")
    tags: Mapped[list[HealthTag]] = relationship(
        secondary="health_note_tags", back_populates="notes", lazy="selectin"
    )


class HealthTag(Base):
    """A tag's canonical spelling.

    The vocabulary is grown from use: a row appears the first time someone
    types the word and is pruned when the last note using it goes. What is
    stored is only the spelling, because "which words has this household used"
    can't be recovered from anywhere else. How *many* notes carry a tag is a
    `GROUP BY`, never a column.
    """

    __tablename__ = "health_tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    #: Lowercased and hyphenated, so "Left Ear" and "left-ear" are one tag
    #: rather than two near-duplicates nobody notices for a year.
    slug: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    #: As first typed, for display.
    label: Mapped[str] = mapped_column(String(48))
    #: Seeded starter tags. Offered as chips on the note form and kept even at
    #: zero notes, so the form is never blank on a fresh install.
    is_suggested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)

    notes: Mapped[list[HealthNote]] = relationship(
        secondary="health_note_tags", back_populates="tags"
    )


class HealthNoteTag(Base):
    __tablename__ = "health_note_tags"

    note_id: Mapped[int] = mapped_column(
        ForeignKey("health_notes.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(
        ForeignKey("health_tags.id", ondelete="CASCADE"), primary_key=True
    )


class Medication(Base):
    """A recurring medication rule: what, how much, and when.

    Separate from `MedicationDose` for the same reason a recipe is separate
    from a meal log: "what does Buddy take" and "did we give the 8am dose
    today" are different questions with different lifecycles.
    """

    __tablename__ = "medications"

    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    dosage: Mapped[str] = mapped_column(String(80), default="")
    instructions: Mapped[str] = mapped_column(Text, default="")
    #: Local "HH:MM" times a reminder should fire. Empty = as-needed, no
    #: reminder.
    schedule_times: Mapped[dict[str, Any]] = mapped_column(JSON, default=list)
    start_date: Mapped[date] = mapped_column(Date)
    #: NULL means ongoing — the same "still open" trick `HealthNote.resolved_at`
    #: uses.
    end_date: Mapped[date | None] = mapped_column(Date, default=None)
    prescribing_vet: Mapped[str] = mapped_column(String(120), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    edited_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)

    pet: Mapped[Pet] = relationship(lazy="joined")


class MedicationDose(Base):
    """One administration event — given, skipped, or missed."""

    __tablename__ = "medication_doses"
    __table_args__ = (
        CheckConstraint(
            "status IN ('given','skipped','missed')", name="ck_medication_doses_status"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    medication_id: Mapped[int] = mapped_column(
        ForeignKey("medications.id", ondelete="CASCADE"), index=True
    )
    #: Denormalized like `Feed.pet_id` — queryable without a join to
    #: `medications`.
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    person_id: Mapped[int | None] = mapped_column(ForeignKey("people.id"), default=None, index=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    status: Mapped[str] = mapped_column(String(8), default="given")
    note: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(16), default="api")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    edited_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)

    medication: Mapped[Medication] = relationship(lazy="joined")
    pet: Mapped[Pet] = relationship(lazy="joined")
    person: Mapped[Person | None] = relationship(lazy="joined")


class Photo(Base):
    """A photo attached to a medication or a dose.

    `attachable_type`/`attachable_id` is a plain polymorphic pair rather than a
    foreign key — a `Photo` can point at any tracked thing, so there is no
    single table to reference. The service layer that deletes a `Medication`
    or `MedicationDose` is responsible for deleting its photos too.

    Local disk is the photo's source of truth (`filename`, under the configured
    uploads directory); the `immich_*` columns are best-effort sync state, set
    once a background push to the household's Immich album succeeds.
    """

    __tablename__ = "photos"
    __table_args__ = (
        CheckConstraint(
            "attachable_type IN ('medication','medication_dose')", name="ck_photos_attachable_type"
        ),
        Index("ix_photos_attachable", "attachable_type", "attachable_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    attachable_type: Mapped[str] = mapped_column(String(24), index=True)
    attachable_id: Mapped[int] = mapped_column(Integer, index=True)
    #: Generated (uuid4 hex + extension), never the client's original filename.
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(80))
    size_bytes: Mapped[int] = mapped_column(Integer)
    person_id: Mapped[int | None] = mapped_column(ForeignKey("people.id"), default=None)
    immich_asset_id: Mapped[str | None] = mapped_column(String(64), default=None)
    immich_synced_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    immich_sync_error: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(16), default="api")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)

    pet: Mapped[Pet] = relationship(lazy="joined")
    person: Mapped[Person | None] = relationship(lazy="joined")


class Walk(Base):
    __tablename__ = "walks"

    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    #: NULL means the walk is still in progress.
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None, index=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, default=None)
    #: True when the walk was auto-closed without anyone tapping "end".
    is_estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    #: Estimated walks must never be able to set a "longest walk" record.
    #: Stored rather than derived so a manual correction can flip it back on.
    counts_for_records: Mapped[bool] = mapped_column(Boolean, default=True)
    source: Mapped[str] = mapped_column(String(16), default="api")
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    edited_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)

    pet: Mapped[Pet] = relationship(lazy="joined")
    participants: Mapped[list[WalkParticipant]] = relationship(
        back_populates="walk", cascade="all, delete-orphan", lazy="selectin"
    )
    checkins: Mapped[list[WalkCheckin]] = relationship(
        back_populates="walk", cascade="all, delete-orphan", lazy="selectin"
    )


class WalkParticipant(Base):
    """Who walked. One row per walker; exactly one has `is_primary`."""

    __tablename__ = "walk_participants"

    walk_id: Mapped[int] = mapped_column(
        ForeignKey("walks.id", ondelete="CASCADE"), primary_key=True
    )
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id"), primary_key=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)

    walk: Mapped[Walk] = relationship(back_populates="participants")
    person: Mapped[Person] = relationship(lazy="joined")


class WalkCheckin(Base):
    """A "is the dog still out?" prompt and its response.

    `next_check_at` is the deadline: pass it with `confirmed_at` still NULL and
    the watchdog auto-closes the walk.
    """

    __tablename__ = "walk_checkins"

    id: Mapped[int] = mapped_column(primary_key=True)
    walk_id: Mapped[int] = mapped_column(ForeignKey("walks.id", ondelete="CASCADE"), index=True)
    prompted_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    next_check_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    confirmed_by_person_id: Mapped[int | None] = mapped_column(
        ForeignKey("people.id"), default=None
    )
    #: Unguessable token backing a no-login confirm link, so the prompt works
    #: from any push channel rather than only from HA actionable buttons.
    confirm_token: Mapped[str] = mapped_column(String(64), unique=True, index=True)

    walk: Mapped[Walk] = relationship(back_populates="checkins")


class Milestone(Base):
    """A distance landmark, reached via cumulative walking minutes."""

    __tablename__ = "milestones"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True)
    label: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    distance_km: Mapped[float] = mapped_column(Float)
    #: How this distance was established. Kept because a previous guess was
    #: wrong by nearly half, and a number without a provenance note is a guess.
    source: Mapped[str] = mapped_column(String(255), default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class MilestoneAchievement(Base):
    __tablename__ = "milestone_achievements"
    __table_args__ = (UniqueConstraint("milestone_id", "pet_id", name="uq_milestone_achievement"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    milestone_id: Mapped[int] = mapped_column(
        ForeignKey("milestones.id", ondelete="CASCADE"), index=True
    )
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    achieved_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    total_minutes_at_time: Mapped[int] = mapped_column(Integer)
    triggered_by_person_id: Mapped[int | None] = mapped_column(
        ForeignKey("people.id"), default=None
    )

    milestone: Mapped[Milestone] = relationship(lazy="joined")


class NotificationLog(Base):
    __tablename__ = "notification_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(48), index=True)
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(String(32))
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str] = mapped_column(Text, default="")
    sent_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, index=True)


class JobRun(Base):
    """Idempotency ledger for once-a-day jobs.

    A container restart must not re-send the weekly summary, so each job
    records the local date it ran for and refuses to run twice.
    """

    __tablename__ = "job_runs"
    __table_args__ = (UniqueConstraint("job_key", "local_date", name="uq_job_run"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    job_key: Mapped[str] = mapped_column(String(48), index=True)
    local_date: Mapped[date] = mapped_column(Date)
    ran_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
