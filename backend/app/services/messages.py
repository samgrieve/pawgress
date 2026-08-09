"""Notification copy.

Kept in one module so the family's tone stays consistent and can be reworded
without touching any logic. The brief is specific about tone in two places:
record notifications should be competitive ("think you can beat it?"), and the
evening nudge must not nag when the dog is already out.
"""

from __future__ import annotations

from .notify.base import Action, Notification


def join_names(names: list[str]) -> str:
    """ "Sam", "Sam and Libbie", "Sam, Libbie and Cormac"."""
    clean = [name for name in names if name]
    if not clean:
        return "Someone"
    if len(clean) == 1:
        return clean[0]
    return f"{', '.join(clean[:-1])} and {clean[-1]}"


def format_duration(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} min"
    hours, remainder = divmod(minutes, 60)
    if remainder == 0:
        return f"{hours}h"
    return f"{hours}h {remainder}m"


def walk_started(pet: str, walkers: list[str], url: str | None = None) -> Notification:
    who = join_names(walkers)
    verb = "is" if len(walkers) == 1 else "are"
    return Notification(
        kind="walk.started",
        title=f"🐾 {pet} is out",
        body=f"{who} {verb} walking {pet}.",
        url=url,
    )


def walk_ended(
    pet: str,
    walkers: list[str],
    minutes: int,
    walks_today: int,
    estimated: bool = False,
    url: str | None = None,
) -> Notification:
    who = join_names(walkers)
    verb = "is" if len(walkers) == 1 else "are"
    duration = format_duration(minutes)
    suffix = " (estimated)" if estimated else ""
    tally = "1st walk today" if walks_today == 1 else f"{walks_today} walks today"
    return Notification(
        kind="walk.ended",
        title=f"✅ {pet} is home",
        body=f"{who} {verb} back after {duration}{suffix}. That's {tally}.",
        url=url,
    )


def walk_checkin(pet: str, minutes: int, confirm_url: str) -> Notification:
    return Notification(
        kind="walk.checkin",
        title=f"🕐 Is {pet} still out?",
        body=(
            f"{pet}'s walk has been going for {format_duration(minutes)} and nobody has "
            "tapped to end it. Tap to confirm the walk is still going, or end it in the app."
        ),
        url=confirm_url,
        actions=[Action(title="Yes, still walking", url=confirm_url)],
    )


def walk_auto_closed(pet: str, minutes: int, url: str | None = None) -> Notification:
    return Notification(
        kind="walk.auto_closed",
        title=f"🤔 {pet}'s walk was closed automatically",
        body=(
            f"Nobody tapped to end it, so it's been logged as an estimated "
            f"{format_duration(minutes)}. It won't count towards any records — "
            "you can correct the time in the app's history."
        ),
        url=url,
    )


def record_broken(
    pet: str,
    walkers: list[str],
    minutes: int,
    previous_minutes: int | None,
    previous_holders: list[str],
    url: str | None = None,
) -> Notification:
    who = join_names(walkers)
    if previous_minutes:
        previous = (
            f"The old record was {format_duration(previous_minutes)} "
            f"by {join_names(previous_holders)}."
        )
    else:
        previous = "That's the first one on the board."
    return Notification(
        kind="walk.record",
        title="🏆 New longest walk!",
        body=(
            f"{who} just set a new all-time record with {pet}: "
            f"{format_duration(minutes)}. {previous} Think you can beat it?"
        ),
        url=url,
    )


def milestone_crossed(
    pet: str,
    person: str | None,
    label: str,
    description: str,
    total_km: float,
    url: str | None = None,
) -> Notification:
    credit = f"{person} tipped it over" if person else "You've tipped it over"
    detail = f" {description}" if description else ""
    return Notification(
        kind="milestone.crossed",
        title=f"🎉 Milestone: {label}",
        body=(f"{credit} — {pet} has now been walked {total_km:,.0f} km in total.{detail}"),
        url=url,
    )


def evening_reminder(
    pet: str,
    walks_today: int,
    target: int,
    walk_in_progress: bool,
    walkers: list[str],
    url: str | None = None,
) -> Notification:
    if walk_in_progress:
        # Deliberately not a nag: someone is already out in the cold doing it.
        who = join_names(walkers)
        return Notification(
            kind="reminder.evening",
            title=f"🌙 {pet} is out right now",
            body=f"{who} got there first — {pet} is on a walk as we speak. Good effort.",
            url=url,
        )

    if walks_today == 0:
        body = f"{pet} hasn't been walked at all today. Any takers?"
    else:
        remaining = max(0, target - walks_today)
        walk_word = "walk" if walks_today == 1 else "walks"
        more = "one more" if remaining == 1 else f"{remaining} more"
        body = f"{pet} has had {walks_today} {walk_word} today — {more} to hit the target."
    return Notification(
        kind="reminder.evening",
        title=f"🐕 {pet} could do with a walk",
        body=body,
        url=url,
    )


def medication_due(
    pet: str, medication: str, dosage: str, time_label: str, url: str | None = None
) -> Notification:
    dose = f" ({dosage})" if dosage else ""
    return Notification(
        kind="reminder.medication",
        title=f"💊 {pet}'s {time_label} dose",
        body=f"Time for {pet}'s {medication}{dose}. Log it in the app once it's given.",
        url=url,
    )


def weekly_summary(
    pet: str,
    walks: int,
    minutes: int,
    feeds: int,
    streak: int,
    top_walker: str | None,
    top_feeder: str | None,
    url: str | None = None,
) -> Notification:
    lines = [
        f"{walks} walks · {format_duration(minutes)} · {feeds} feeds",
    ]
    if top_walker:
        lines.append(f"Top walker: {top_walker}")
    if top_feeder:
        lines.append(f"Top feeder: {top_feeder}")
    if streak:
        day_word = "day" if streak == 1 else "days"
        lines.append(f"Current streak: {streak} {day_word} 🔥")
    return Notification(
        kind="summary.weekly",
        title=f"📊 {pet}'s week",
        body="\n".join(lines),
        url=url,
    )
