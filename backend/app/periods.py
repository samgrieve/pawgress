"""Timezone-aware period boundaries.

This module is the *only* place allowed to work out what "today", "this week"
or "this month" mean. Routers and services ask it for UTC instants and then
query with plain `>= start AND < end` comparisons.

Why it matters: the household timezone is Europe/London, so two days a year are
23 or 25 hours long. Anything that computes a day boundary by adding 24 hours,
or by string-matching a date column, silently miscounts on those days. Building
the boundary in local wall time and *then* converting to UTC is the only
approach that stays correct across the transitions.

All datetimes crossing this module's boundary are timezone-aware. Naive
datetimes are rejected rather than guessed at.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

#: Named periods accepted by the stats API.
PERIODS = ("today", "week", "month", "all")


def get_tz(name: str) -> ZoneInfo:
    return ZoneInfo(name)


def utcnow() -> datetime:
    """Current instant, timezone-aware in UTC."""
    return datetime.now(UTC)


def ensure_aware(dt: datetime) -> datetime:
    """Return `dt` as an aware UTC datetime, rejecting naive input."""
    if dt.tzinfo is None:
        raise ValueError("naive datetime passed to periods; timestamps must be timezone-aware")
    return dt.astimezone(UTC)


def local_now(tz: ZoneInfo) -> datetime:
    return datetime.now(UTC).astimezone(tz)


def to_local(dt: datetime, tz: ZoneInfo) -> datetime:
    return ensure_aware(dt).astimezone(tz)


def local_date_of(dt: datetime, tz: ZoneInfo) -> date:
    """The local calendar date an instant falls on."""
    return to_local(dt, tz).date()


def local_midnight(d: date, tz: ZoneInfo) -> datetime:
    """The UTC instant at which local calendar date `d` begins.

    Handles the two awkward cases:

    * **Ambiguous** (clocks go back over midnight) — `fold=0` picks the first,
      earlier occurrence, which is genuinely when the day started.
    * **Non-existent** (clocks go forward over midnight; happens in e.g.
      America/Santiago, not London, but the app is configurable) — we walk
      forward in one-minute steps to the first wall time that actually exists.
    """
    candidate = datetime.combine(d, time.min, tzinfo=tz)
    if _exists(candidate):
        return candidate.astimezone(UTC)

    for minutes in range(1, 24 * 60):
        shifted = candidate + timedelta(minutes=minutes)
        if shifted.date() != d:
            break
        if _exists(shifted):
            return shifted.astimezone(UTC)
    # Should be unreachable for any real timezone.
    return candidate.astimezone(UTC)


def _exists(dt: datetime) -> bool:
    """True when this wall-clock time actually occurs in its timezone."""
    return dt.astimezone(UTC).astimezone(dt.tzinfo) == dt


def day_bounds(d: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """UTC half-open interval `[start, end)` covering local date `d`."""
    return local_midnight(d, tz), local_midnight(d + timedelta(days=1), tz)


def week_bounds(d: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """UTC interval for the Monday-start week containing local date `d`."""
    monday = d - timedelta(days=d.weekday())
    return local_midnight(monday, tz), local_midnight(monday + timedelta(days=7), tz)


def month_bounds(d: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """UTC interval for the calendar month containing local date `d`."""
    first = d.replace(day=1)
    next_first = (
        date(first.year + 1, 1, 1) if first.month == 12 else date(first.year, first.month + 1, 1)
    )
    return local_midnight(first, tz), local_midnight(next_first, tz)


def period_bounds(
    period: str, tz: ZoneInfo, now: datetime | None = None
) -> tuple[datetime | None, datetime | None]:
    """Bounds for a named period. `"all"` returns `(None, None)` — unbounded."""
    today = local_date_of(now or utcnow(), tz)
    if period == "today":
        return day_bounds(today, tz)
    if period == "week":
        return week_bounds(today, tz)
    if period == "month":
        return month_bounds(today, tz)
    if period == "all":
        return None, None
    raise ValueError(f"unknown period {period!r}; expected one of {PERIODS}")


def meal_for(dt: datetime, tz: ZoneInfo, cutoff_hour: int) -> str:
    """Classify a feed as morning or evening from its *local* time of day."""
    return "morning" if to_local(dt, tz).hour < cutoff_hour else "evening"


def parse_hhmm(value: str) -> time:
    """Parse a `HH:MM` setting into a time, with a clear error if malformed."""
    try:
        hours, _, minutes = value.partition(":")
        return time(hour=int(hours), minute=int(minutes))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"expected a HH:MM time, got {value!r}") from exc
