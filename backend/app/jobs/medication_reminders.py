"""Nudges for a medication whose scheduled time has just passed.

Unlike the once-a-day evening reminder, a medication can have several
schedule times a day, so this runs on a short interval (see
`jobs/scheduler.py`) rather than a daily cron. There is no `JobRun`
idempotency ledger: whether to nag is decided by checking `MedicationDose`
itself, closer in spirit to `walk_watchdog` than to `send_evening_reminder`.
A restart mid-window just re-checks the same condition rather than risking a
duplicate.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select

from ..db import get_settings, session_scope
from ..models import Medication, MedicationDose
from ..periods import get_tz, local_date_of, local_midnight, parse_hhmm, utcnow
from ..services import messages
from ..services.announce import announce

logger = logging.getLogger(__name__)

#: How long past a scheduled time a reminder is still worth sending. Older
#: than this and the dose is simply logged as missed rather than nagged about.
REMINDER_WINDOW = timedelta(hours=2)


def _link(base_url: str) -> str | None:
    base = (base_url or "").rstrip("/")
    return f"{base}/health" if base else None


def check_medication_doses() -> None:
    with session_scope() as session:
        settings = get_settings(session)
        tz = get_tz(settings.timezone)
        now = utcnow()
        today = local_date_of(now, tz)

        medications = list(
            session.scalars(select(Medication).where(Medication.is_active.is_(True)))
        )
        for medication in medications:
            if medication.start_date > today:
                continue
            if medication.end_date is not None and medication.end_date < today:
                continue

            for time_str in medication.schedule_times or []:
                scheduled_at = local_midnight(today, tz) + _offset(time_str)
                if scheduled_at > now or now - scheduled_at > REMINDER_WINDOW:
                    continue

                already_given = session.scalar(
                    select(MedicationDose.id)
                    .where(MedicationDose.medication_id == medication.id)
                    .where(MedicationDose.occurred_at >= scheduled_at)
                    .limit(1)
                )
                if already_given is not None:
                    continue

                announce(
                    [
                        messages.medication_due(
                            medication.pet.name,
                            medication.name,
                            medication.dosage,
                            time_str,
                            _link(settings.public_base_url),
                        )
                    ]
                )


def _offset(time_str: str) -> timedelta:
    parsed = parse_hhmm(time_str)
    return timedelta(hours=parsed.hour, minutes=parsed.minute)
