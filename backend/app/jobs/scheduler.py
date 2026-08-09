"""Background job scheduling.

All cron jobs run in the *household* timezone, not the container's, so the
evening reminder fires at 19:00 local through both GMT and BST rather than
drifting by an hour twice a year.

Schedules are rebuilt from the database whenever the relevant settings change
(see `routers.settings.refresh_schedule`), so changing a reminder time takes
effect immediately instead of at the next restart.
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler

from ..db import get_settings, session_scope
from ..periods import get_tz

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def get_scheduler() -> BackgroundScheduler | None:
    return _scheduler


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.start()
    reschedule()
    logger.info("scheduler started")


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is None:
        return
    _scheduler.shutdown(wait=False)
    _scheduler = None


def reschedule() -> None:
    """Rebuild every job from current settings."""
    if _scheduler is None:
        return
    _scheduler.remove_all_jobs()
    with session_scope() as session:
        settings = get_settings(session)
        tz = get_tz(settings.timezone)
        _register_jobs(_scheduler, settings, tz)


def _register_jobs(scheduler: BackgroundScheduler, settings, tz) -> None:
    """Attach the job set. Populated as features land."""
    from ..periods import parse_hhmm
    from .medication_reminders import check_medication_doses
    from .reminders import send_evening_reminder, send_weekly_summary
    from .walk_watchdog import run_walk_watchdog

    # The watchdog is time-sensitive but cheap: one indexed query a minute.
    scheduler.add_job(
        run_walk_watchdog,
        trigger="interval",
        minutes=1,
        id="walk_watchdog",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )

    # Medications can have several schedule times a day, so this runs on an
    # interval rather than a once-daily cron like the reminders below.
    scheduler.add_job(
        check_medication_doses,
        trigger="interval",
        minutes=30,
        id="medication_reminders",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )

    if settings.evening_reminder_enabled:
        reminder_at = parse_hhmm(settings.evening_reminder_time)
        scheduler.add_job(
            send_evening_reminder,
            trigger="cron",
            hour=reminder_at.hour,
            minute=reminder_at.minute,
            timezone=tz,
            id="evening_reminder",
            misfire_grace_time=3600,
            replace_existing=True,
        )

    if settings.weekly_summary_enabled:
        summary_at = parse_hhmm(settings.weekly_summary_time)
        scheduler.add_job(
            send_weekly_summary,
            trigger="cron",
            day_of_week=settings.weekly_summary_weekday,
            hour=summary_at.hour,
            minute=summary_at.minute,
            timezone=tz,
            id="weekly_summary",
            misfire_grace_time=3600,
            replace_existing=True,
        )
