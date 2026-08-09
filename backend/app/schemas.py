"""Request and response models.

Response models are deliberately explicit rather than ORM passthroughs: the
kiosk, the NFC pages and Home Assistant all consume these, so the shapes are a
contract worth stating.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

#: Placeholder returned in place of stored secrets. Sending it back unchanged
#: means "keep what you already have", so the admin UI never has to re-enter a
#: token just to change a URL.
SECRET_MASK = "••••••••"
SECRET_HINTS = ("token", "password", "secret", "key")

Period = Literal["today", "week", "month", "all"]
Source = Literal["kiosk", "nfc", "api", "manual", "import"]
PottyKind = Literal["pee", "poo", "both"]
HealthNoteKind = Literal["symptom", "vet", "behaviour", "incident", "other"]
WeightUnit = Literal["kg", "lb"]
MedicationDoseStatus = Literal["given", "skipped", "missed"]
PhotoAttachableType = Literal["medication", "medication_dose"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------
# People and pets
# --------------------------------------------------------------------------


class PersonIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=80)]
    colour: str = "#4f8cff"
    emoji: str = ""
    display_order: int = 0
    is_active: bool = True


class PersonUpdate(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    colour: str | None = None
    emoji: str | None = None
    display_order: int | None = None
    is_active: bool | None = None


class PersonOut(ORMModel):
    id: int
    name: str
    colour: str
    emoji: str
    display_order: int
    is_active: bool


class PetIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=80)]
    species: str = "dog"
    emoji: str = "🐾"
    display_order: int = 0
    is_active: bool = True


class PetUpdate(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    species: str | None = None
    emoji: str | None = None
    display_order: int | None = None
    is_active: bool | None = None


class PetOut(ORMModel):
    id: int
    name: str
    species: str
    emoji: str
    display_order: int
    is_active: bool


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------


class SettingsOut(ORMModel):
    household_name: str
    timezone: str
    feed_cutoff_hour: int
    walk_checkin_after_mins: int
    walk_checkin_repeat_mins: int
    walk_autoclose_grace_mins: int
    walk_estimated_duration_mins: int
    daily_walk_target: int
    evening_reminder_enabled: bool
    evening_reminder_time: str
    weekly_summary_enabled: bool
    weekly_summary_weekday: int
    weekly_summary_time: str
    walking_pace_kmh: float
    weight_unit: WeightUnit
    notify_channel: str
    notify_config: dict[str, Any]
    event_webhook_url: str
    public_base_url: str
    iframe_ancestors: str
    immich_base_url: str
    immich_api_key: str
    immich_album_id: str
    immich_album_name: str
    setup_complete: bool
    #: Derived, never the hash itself.
    password_set: bool = False


class SettingsUpdate(BaseModel):
    household_name: str | None = None
    timezone: str | None = None
    feed_cutoff_hour: Annotated[int, Field(ge=0, le=23)] | None = None
    walk_checkin_after_mins: Annotated[int, Field(ge=5, le=1440)] | None = None
    walk_checkin_repeat_mins: Annotated[int, Field(ge=5, le=1440)] | None = None
    walk_autoclose_grace_mins: Annotated[int, Field(ge=1, le=1440)] | None = None
    walk_estimated_duration_mins: Annotated[int, Field(ge=1, le=600)] | None = None
    daily_walk_target: Annotated[int, Field(ge=0, le=20)] | None = None
    evening_reminder_enabled: bool | None = None
    evening_reminder_time: str | None = None
    weekly_summary_enabled: bool | None = None
    weekly_summary_weekday: Annotated[int, Field(ge=0, le=6)] | None = None
    weekly_summary_time: str | None = None
    walking_pace_kmh: Annotated[float, Field(gt=0, le=20)] | None = None
    weight_unit: WeightUnit | None = None
    notify_channel: str | None = None
    notify_config: dict[str, Any] | None = None
    event_webhook_url: str | None = None
    public_base_url: str | None = None
    iframe_ancestors: str | None = None
    immich_base_url: str | None = None
    immich_api_key: str | None = None
    immich_album_name: str | None = None

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return value
        from zoneinfo import ZoneInfoNotFoundError

        from .periods import get_tz

        try:
            get_tz(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown timezone {value!r}") from exc
        return value

    @field_validator("evening_reminder_time", "weekly_summary_time")
    @classmethod
    def _valid_time(cls, value: str | None) -> str | None:
        if value is None:
            return value
        from .periods import parse_hhmm

        parsed = parse_hhmm(value)
        return f"{parsed.hour:02d}:{parsed.minute:02d}"


class SetupIn(BaseModel):
    """First-run wizard payload."""

    household_name: Annotated[str, Field(min_length=1, max_length=120)]
    timezone: str = "Europe/London"
    pets: Annotated[list[PetIn], Field(min_length=1)]
    people: Annotated[list[PersonIn], Field(min_length=1)]
    seed_milestones: bool = True

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        from zoneinfo import ZoneInfoNotFoundError

        from .periods import get_tz

        try:
            get_tz(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown timezone {value!r}") from exc
        return value


class PasswordIn(BaseModel):
    #: Empty string clears the password and disables the gate.
    password: str


# --------------------------------------------------------------------------
# Feeds
# --------------------------------------------------------------------------


class FeedIn(BaseModel):
    person_id: int
    pet_id: int | None = None
    #: Omit for "now". Supplied when backfilling a missed entry.
    occurred_at: datetime | None = None
    note: str = ""
    source: Source = "api"
    #: Set once the caller has re-prompted the user and they still want to log it.
    confirm: bool = False


class FeedUpdate(BaseModel):
    person_id: int | None = None
    occurred_at: datetime | None = None
    note: str | None = None


class FeedOut(ORMModel):
    id: int
    pet_id: int
    pet_name: str
    person_id: int
    person_name: str
    occurred_at: datetime
    meal: str
    note: str
    source: str
    edited_at: datetime | None


# --------------------------------------------------------------------------
# Walks
# --------------------------------------------------------------------------


class WalkStartIn(BaseModel):
    person_id: int
    #: Additional walkers. All of them get full credit in personal stats.
    also_person_ids: list[int] = Field(default_factory=list)
    pet_id: int | None = None
    started_at: datetime | None = None
    source: Source = "api"
    note: str = ""


class WalkEndIn(BaseModel):
    ended_at: datetime | None = None


class WalkManualIn(BaseModel):
    """A complete historical walk, entered after the fact."""

    person_id: int
    also_person_ids: list[int] = Field(default_factory=list)
    pet_id: int | None = None
    started_at: datetime
    ended_at: datetime
    note: str = ""
    is_estimated: bool = False


class WalkUpdate(BaseModel):
    person_id: int | None = None
    also_person_ids: list[int] | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    note: str | None = None
    #: Correcting an auto-closed walk to a real duration flips this back on and
    #: makes it record-eligible again.
    is_estimated: bool | None = None


class WalkerOut(BaseModel):
    person_id: int
    name: str
    colour: str
    emoji: str
    is_primary: bool


class WalkOut(ORMModel):
    id: int
    pet_id: int
    pet_name: str
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int | None
    duration_mins: int | None
    is_estimated: bool
    counts_for_records: bool
    in_progress: bool
    walkers: list[WalkerOut]
    note: str
    source: str
    edited_at: datetime | None


# --------------------------------------------------------------------------
# Potty
# --------------------------------------------------------------------------


class PottyIn(BaseModel):
    kind: PottyKind
    pet_id: int | None = None
    #: Optional by design: a one-tap kiosk log has nobody to attribute.
    person_id: int | None = None
    #: Omit for "now". Supplied when backfilling a missed entry.
    occurred_at: datetime | None = None
    #: Purina faecal score, 1–7.
    consistency: Annotated[int, Field(ge=1, le=7)] | None = None
    was_accident: bool = False
    note: str = ""
    source: Source = "api"
    #: Set once the caller has re-prompted about a suspected double tap.
    confirm: bool = False

    @model_validator(mode="after")
    def _consistency_needs_a_poo(self) -> PottyIn:
        if self.consistency is not None and self.kind == "pee":
            raise ValueError("consistency only applies to a poo")
        return self


class PottyUpdate(BaseModel):
    kind: PottyKind | None = None
    person_id: int | None = None
    occurred_at: datetime | None = None
    consistency: Annotated[int, Field(ge=1, le=7)] | None = None
    was_accident: bool | None = None
    note: str | None = None


class PottyOut(ORMModel):
    id: int
    pet_id: int
    pet_name: str
    person_id: int | None
    person_name: str | None
    occurred_at: datetime
    kind: PottyKind
    consistency: int | None
    was_accident: bool
    note: str
    source: str
    edited_at: datetime | None


class PottyDayOut(BaseModel):
    """One local day's tally, for the 14-day strip on the health page."""

    local_date: date
    pees: int
    poos: int
    accidents: int


class PottySummaryOut(BaseModel):
    """All derived at read time — nothing here is stored."""

    days: list[PottyDayOut]
    total: int
    accidents: int
    per_day: float


# --------------------------------------------------------------------------
# Weight and health
# --------------------------------------------------------------------------


class WeightIn(BaseModel):
    #: Kilograms. The frontend converts from the household's display unit.
    value_kg: Annotated[float, Field(gt=0, le=200)]
    pet_id: int | None = None
    person_id: int | None = None
    occurred_at: datetime | None = None
    note: str = ""
    source: Source = "api"


class WeightUpdate(BaseModel):
    value_kg: Annotated[float, Field(gt=0, le=200)] | None = None
    person_id: int | None = None
    occurred_at: datetime | None = None
    note: str | None = None


class WeightOut(ORMModel):
    id: int
    pet_id: int
    pet_name: str
    person_id: int | None
    person_name: str | None
    occurred_at: datetime
    value_kg: float
    note: str
    source: str
    edited_at: datetime | None


class WeightPointOut(BaseModel):
    occurred_at: datetime
    value_kg: float


class WeightSeriesOut(BaseModel):
    """A weigh-in history and the two comparisons anyone actually asks for.

    Points are returned raw rather than bucketed: weigh-ins are days or weeks
    apart, so the readings *are* the series.
    """

    points: list[WeightPointOut]
    latest: WeightPointOut | None = None
    #: Against the reading before it.
    change_kg: float | None = None
    #: Against the nearest reading at least 30 days older, which is the
    #: comparison that spots a slow drift.
    change_kg_30d: float | None = None
    unit: WeightUnit = "kg"


class HealthNoteIn(BaseModel):
    kind: HealthNoteKind
    body: Annotated[str, Field(min_length=1)]
    pet_id: int | None = None
    person_id: int | None = None
    occurred_at: datetime | None = None
    #: Raw labels as typed. The service slugs them and gets-or-creates.
    tags: list[str] = Field(default_factory=list)
    resolved_at: datetime | None = None
    source: Source = "api"


class HealthNoteUpdate(BaseModel):
    kind: HealthNoteKind | None = None
    body: Annotated[str, Field(min_length=1)] | None = None
    person_id: int | None = None
    occurred_at: datetime | None = None
    tags: list[str] | None = None
    resolved_at: datetime | None = None
    #: `resolved_at: null` is indistinguishable from "not supplied" in a PATCH,
    #: so reopening a note is an explicit flag rather than a null.
    reopen: bool = False


class HealthNoteOut(ORMModel):
    id: int
    pet_id: int
    pet_name: str
    person_id: int | None
    person_name: str | None
    occurred_at: datetime
    kind: HealthNoteKind
    body: str
    tags: list[str]
    resolved_at: datetime | None
    source: str
    edited_at: datetime | None


class HealthTagOut(BaseModel):
    id: int
    slug: str
    label: str
    is_suggested: bool
    note_count: int


class HealthTagUpdate(BaseModel):
    #: Renaming onto an existing tag merges the two.
    label: Annotated[str, Field(min_length=1, max_length=48)]


# --------------------------------------------------------------------------
# Medications and photos
# --------------------------------------------------------------------------


class MedicationIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=120)]
    pet_id: int | None = None
    dosage: str = ""
    instructions: str = ""
    #: Local "HH:MM" times. Empty = as-needed, no reminder.
    schedule_times: list[str] = Field(default_factory=list)
    start_date: date | None = None
    end_date: date | None = None
    prescribing_vet: str = ""

    @field_validator("schedule_times")
    @classmethod
    def _valid_times(cls, value: list[str]) -> list[str]:
        from .periods import parse_hhmm

        return [f"{parse_hhmm(t).hour:02d}:{parse_hhmm(t).minute:02d}" for t in value]


class MedicationUpdate(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=120)] | None = None
    dosage: str | None = None
    instructions: str | None = None
    schedule_times: list[str] | None = None
    start_date: date | None = None
    end_date: date | None = None
    #: `end_date: null` is indistinguishable from "not supplied" in a PATCH, so
    #: reopening (making it ongoing again) is an explicit flag.
    reopen: bool = False
    prescribing_vet: str | None = None
    is_active: bool | None = None

    @field_validator("schedule_times")
    @classmethod
    def _valid_times(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        from .periods import parse_hhmm

        return [f"{parse_hhmm(t).hour:02d}:{parse_hhmm(t).minute:02d}" for t in value]


class MedicationOut(ORMModel):
    id: int
    pet_id: int
    pet_name: str
    name: str
    dosage: str
    instructions: str
    schedule_times: list[str]
    start_date: date
    end_date: date | None
    prescribing_vet: str
    is_active: bool
    edited_at: datetime | None


class MedicationDoseIn(BaseModel):
    person_id: int | None = None
    occurred_at: datetime | None = None
    status: MedicationDoseStatus = "given"
    note: str = ""
    source: Source = "api"


class MedicationDoseUpdate(BaseModel):
    person_id: int | None = None
    occurred_at: datetime | None = None
    status: MedicationDoseStatus | None = None
    note: str | None = None


class MedicationDoseOut(ORMModel):
    id: int
    medication_id: int
    medication_name: str
    pet_id: int
    person_id: int | None
    person_name: str | None
    occurred_at: datetime
    status: MedicationDoseStatus
    note: str
    source: str
    edited_at: datetime | None


class PhotoOut(ORMModel):
    id: int
    pet_id: int
    attachable_type: PhotoAttachableType
    attachable_id: int
    url: str
    content_type: str
    size_bytes: int
    person_id: int | None
    person_name: str | None
    #: True once the background push to Immich has succeeded.
    immich_synced: bool
    source: str
    created_at: datetime


# --------------------------------------------------------------------------
# Status (also consumed by Home Assistant REST sensors — keep stable)
# --------------------------------------------------------------------------


class LastFedOut(BaseModel):
    at: datetime | None = None
    person_name: str | None = None


class LastPottyOut(BaseModel):
    at: datetime | None = None
    kind: PottyKind | None = None
    person_name: str | None = None


class StatusOut(BaseModel):
    household_name: str
    timezone: str
    local_time: datetime
    pets: list[PetOut]
    people: list[PersonOut]
    walk_in_progress: bool
    current_walk: WalkOut | None
    walkers_out: list[str]
    walks_today: int
    walk_minutes_today: int
    feeds_today: int
    fed_morning: LastFedOut
    fed_evening: LastFedOut
    streak_days: int
    daily_walk_target: int
    setup_complete: bool
    # Added in 0.2. Appended rather than interleaved because HA REST sensors
    # read this shape — fields may be added, never renamed or removed.
    last_potty: LastPottyOut = Field(default_factory=LastPottyOut)
    potty_today: int = 0
    accidents_today: int = 0
    latest_weight: WeightPointOut | None = None
    weight_unit: WeightUnit = "kg"
    open_health_notes: int = 0


# --------------------------------------------------------------------------
# Stats
# --------------------------------------------------------------------------


class PersonStat(BaseModel):
    person_id: int
    name: str
    colour: str
    emoji: str
    walks: int
    walk_minutes: int
    feeds: int


class RecordOut(BaseModel):
    walk_id: int | None = None
    duration_mins: int | None = None
    holders: list[str] = Field(default_factory=list)
    achieved_on: datetime | None = None


class TotalsOut(BaseModel):
    walks: int
    walk_minutes: int
    feeds: int
    potty: int = 0
    accidents: int = 0


class MilestoneOut(ORMModel):
    id: int
    key: str
    label: str
    description: str
    distance_km: float
    source: str
    sort_order: int
    is_active: bool
    achieved: bool = False
    achieved_at: datetime | None = None
    achieved_by: str | None = None


class MilestoneIn(BaseModel):
    key: Annotated[str, Field(min_length=1, max_length=80)]
    label: Annotated[str, Field(min_length=1, max_length=160)]
    description: str = ""
    distance_km: Annotated[float, Field(gt=0)]
    source: str = ""
    sort_order: int = 0
    is_active: bool = True


class MilestoneUpdate(BaseModel):
    label: str | None = None
    description: str | None = None
    distance_km: Annotated[float, Field(gt=0)] | None = None
    source: str | None = None
    sort_order: int | None = None
    is_active: bool | None = None


class MilestoneProgress(BaseModel):
    total_minutes: int
    total_km: float
    pace_kmh: float
    reached: MilestoneOut | None = None
    next: MilestoneOut | None = None
    km_to_next: float | None = None
    percent_to_next: float | None = None


class StatsOut(BaseModel):
    period: Period
    starts_at: datetime | None
    ends_at: datetime | None
    totals: TotalsOut
    per_person: list[PersonStat]
    longest_walk_week: RecordOut
    longest_walk_all_time: RecordOut
    streak_days: int
    all_time: TotalsOut
    milestones: MilestoneProgress


def mask_secrets(config: dict[str, Any]) -> dict[str, Any]:
    """Replace secret-looking values so the admin UI never receives a token."""
    masked: dict[str, Any] = {}
    for key, value in config.items():
        if isinstance(value, str) and value and any(hint in key.lower() for hint in SECRET_HINTS):
            masked[key] = SECRET_MASK
        else:
            masked[key] = value
    return masked


def unmask_secrets(incoming: dict[str, Any], existing: dict[str, Any]) -> dict[str, Any]:
    """Restore values the client sent back still masked."""
    merged = dict(incoming)
    for key, value in incoming.items():
        if value == SECRET_MASK:
            if key in existing:
                merged[key] = existing[key]
            else:
                merged.pop(key, None)
    return merged
