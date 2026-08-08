"""Command-line tools.

Run inside the container:

    docker exec -it pawgress pawgress <command>

Two jobs neither the API nor the UI is the right place for: bulk-importing
history from a previous system, and looking up real routed walking distances
for point-to-point milestones (which needs outbound network access the app
itself never requires).
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx
from sqlalchemy import select

from .db import get_settings, session_scope
from .models import POTTY_KINDS, Milestone, Person, Pet
from .periods import ensure_aware, get_tz, meal_for
from .services.feeds import log_feed
from .services.milestones import seed_default_milestones
from .services.potty import log_potty
from .services.walks import create_manual_walk
from .services.weights import log_weight

#: Public OSRM instance with a walking profile. Overridable for self-hosters.
DEFAULT_ROUTER = "https://routing.openstreetmap.de/routed-foot"
DEFAULT_GEOCODER = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "pawgress-cli/0.1 (self-hosted pet care tracker)"


def _parse_time(value: str) -> datetime:
    """Accept ISO 8601, treating a bare timestamp as UTC."""
    text = value.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return ensure_aware(parsed)


def _person_by_name(session, name: str) -> Person:
    person = session.scalars(select(Person).where(Person.name == name.strip())).first()
    if person is None:
        raise SystemExit(f"No person named {name!r}. Add them in the app first.")
    return person


def _default_pet(session) -> Pet:
    pet = session.scalars(select(Pet).order_by(Pet.display_order, Pet.name)).first()
    if pet is None:
        raise SystemExit("No pets configured yet — finish setup in the app first.")
    return pet


# --------------------------------------------------------------------------
# import
# --------------------------------------------------------------------------


def import_feeds(path: Path, dry_run: bool) -> int:
    """Columns: occurred_at, person, note (optional).

    `meal` is derived from the local clock, exactly as a live feed would be.
    """
    count = 0
    with session_scope() as session, path.open(encoding="utf-8") as handle:
        settings = get_settings(session)
        pet = _default_pet(session)
        for row in csv.DictReader(handle):
            when = _parse_time(row["occurred_at"])
            person = _person_by_name(session, row["person"])
            if dry_run:
                meal = meal_for(when, get_tz(settings.timezone), settings.feed_cutoff_hour)
                print(f"  feed  {when.isoformat()}  {person.name:10s} {meal}")
            else:
                log_feed(
                    session,
                    settings,
                    pet_id=pet.id,
                    person_id=person.id,
                    occurred_at=when,
                    note=row.get("note", "") or "",
                    source="import",
                )
            count += 1
    return count


def import_walks(path: Path, dry_run: bool) -> int:
    """Columns: started_at, ended_at, people (semicolon-separated), note, is_estimated.

    The first name in `people` is the primary walker; every name listed gets
    full credit, which is the whole point of the join table.
    """
    count = 0
    with session_scope() as session, path.open(encoding="utf-8") as handle:
        pet = _default_pet(session)
        for row in csv.DictReader(handle):
            started = _parse_time(row["started_at"])
            ended = _parse_time(row["ended_at"])
            names = [name.strip() for name in row["people"].split(";") if name.strip()]
            if not names:
                raise SystemExit(f"Row starting {row['started_at']} has no walkers listed.")
            people = [_person_by_name(session, name) for name in names]
            estimated = str(row.get("is_estimated", "")).strip().lower() in {"1", "true", "yes"}

            if dry_run:
                minutes = int((ended - started).total_seconds() // 60)
                flag = " (estimated)" if estimated else ""
                print(f"  walk  {started.isoformat()}  {minutes:4d} min  {', '.join(names)}{flag}")
            else:
                create_manual_walk(
                    session,
                    pet_id=pet.id,
                    person_id=people[0].id,
                    also_person_ids=[person.id for person in people[1:]],
                    started_at=started,
                    ended_at=ended,
                    note=row.get("note", "") or "",
                    is_estimated=estimated,
                )
            count += 1
    return count


def import_potty(path: Path, dry_run: bool) -> int:
    """Columns: occurred_at, kind, consistency, was_accident, person, note.

    Only `occurred_at` and `kind` are required. `confirm` is always on: a bulk
    import of real history is not a double tap, and the guard would reject
    every genuine pair of close-together trips.
    """
    count = 0
    with session_scope() as session, path.open(encoding="utf-8") as handle:
        settings = get_settings(session)
        pet = _default_pet(session)
        for row in csv.DictReader(handle):
            when = _parse_time(row["occurred_at"])
            kind = (row.get("kind") or "").strip().lower()
            if kind not in POTTY_KINDS:
                raise SystemExit(
                    f"Row at {row['occurred_at']} has kind {kind!r}; expected one of "
                    f"{', '.join(POTTY_KINDS)}."
                )
            name = (row.get("person") or "").strip()
            person = _person_by_name(session, name) if name else None
            raw_score = (row.get("consistency") or "").strip()
            consistency = int(raw_score) if raw_score else None
            accident = str(row.get("was_accident", "")).strip().lower() in {"1", "true", "yes"}

            if dry_run:
                extra = f" {consistency}/7" if consistency else ""
                flag = " (indoors)" if accident else ""
                print(f"  potty {when.isoformat()}  {kind:5s}{extra}{flag}")
            else:
                log_potty(
                    session,
                    settings,
                    pet_id=pet.id,
                    kind=kind,
                    person_id=person.id if person else None,
                    occurred_at=when,
                    consistency=consistency,
                    was_accident=accident,
                    note=row.get("note", "") or "",
                    source="import",
                    confirm=True,
                )
            count += 1
    return count


def import_weights(path: Path, dry_run: bool) -> int:
    """Columns: occurred_at, value_kg, person (optional), note (optional).

    Kilograms, always — the same rule the rest of the app follows. A vet's
    history in pounds needs converting before import rather than after.
    """
    count = 0
    with session_scope() as session, path.open(encoding="utf-8") as handle:
        pet = _default_pet(session)
        for row in csv.DictReader(handle):
            when = _parse_time(row["occurred_at"])
            value = float(row["value_kg"])
            if value <= 0:
                raise SystemExit(f"Row at {row['occurred_at']} has a weight of {value}.")
            name = (row.get("person") or "").strip()
            person = _person_by_name(session, name) if name else None

            if dry_run:
                print(f"  weight {when.isoformat()}  {value:6.2f} kg")
            else:
                log_weight(
                    session,
                    pet_id=pet.id,
                    value_kg=value,
                    person_id=person.id if person else None,
                    occurred_at=when,
                    note=row.get("note", "") or "",
                    source="import",
                )
            count += 1
    return count


# --------------------------------------------------------------------------
# milestones-route
# --------------------------------------------------------------------------


def geocode(place: str, geocoder: str) -> tuple[float, float]:
    response = httpx.get(
        geocoder,
        params={"q": place, "format": "json", "limit": 1},
        headers={"User-Agent": USER_AGENT},
        timeout=30.0,
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        raise SystemExit(f"Could not find a place called {place!r}.")
    return float(results[0]["lat"]), float(results[0]["lon"])


def route_distance_km(
    origin: tuple[float, float], destination: tuple[float, float], router: str
) -> float:
    url = (
        f"{router.rstrip('/')}/route/v1/foot/"
        f"{origin[1]},{origin[0]};{destination[1]},{destination[0]}"
    )
    response = httpx.get(url, params={"overview": "false"}, timeout=60.0)
    response.raise_for_status()
    payload = response.json()
    if payload.get("code") != "Ok" or not payload.get("routes"):
        reason = payload.get("message", payload.get("code"))
        raise SystemExit(
            f"The router could not find a walking route: {reason}. "
            "Routes crossing water often fail — try a mainland start point, or add the "
            "milestone by hand in Admin."
        )
    return payload["routes"][0]["distance"] / 1000.0


def add_routed_milestone(args) -> None:
    """Create a milestone from a real routed walking distance.

    The distance and its provenance are recorded together: a landmark number
    without a source is a guess, and this feature has been bitten by one before.
    """
    origin = geocode(args.origin, args.geocoder)
    destination = geocode(args.destination, args.geocoder)
    distance = route_distance_km(origin, destination, args.router)
    today = datetime.now().date().isoformat()

    label = args.label or f"As far as {args.destination}"
    key = args.key or f"route-{args.destination.lower().replace(' ', '-').replace(',', '')}"
    source = (
        f"Routed walking distance {args.origin} -> {args.destination} "
        f"({distance:.1f} km) via OSRM foot profile at {args.router}, looked up {today}."
    )

    print(f"{label}: {distance:.1f} km")
    print(f"  {source}")
    if args.dry_run:
        return

    with session_scope() as session:
        if session.scalars(select(Milestone).where(Milestone.key == key)).first():
            raise SystemExit(f"A milestone with key {key!r} already exists.")
        highest = session.scalars(
            select(Milestone).order_by(Milestone.sort_order.desc()).limit(1)
        ).first()
        session.add(
            Milestone(
                key=key,
                label=label,
                description=args.description or "",
                distance_km=round(distance, 3),
                source=source,
                sort_order=(highest.sort_order + 1) if highest else 0,
            )
        )
    print("Added.")


# --------------------------------------------------------------------------
# entrypoint
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pawgress", description="Pawgress maintenance commands")
    sub = parser.add_subparsers(dest="command", required=True)

    seed = sub.add_parser("seed-milestones", help="Load the shipped milestone set")
    seed.set_defaults(func=lambda args: print(f"Seeded {_seed()} milestones."))

    importer = sub.add_parser("import", help="Bulk-import history from CSV")
    importer.add_argument("kind", choices=["feeds", "walks", "potty", "weights"])
    importer.add_argument("file", type=Path)
    importer.add_argument(
        "--dry-run", action="store_true", help="Show what would be imported, change nothing"
    )
    importer.set_defaults(func=_run_import)

    route = sub.add_parser(
        "milestones-route",
        help="Add a milestone from a real routed walking distance between two places",
    )
    route.add_argument("--from", dest="origin", required=True, help="e.g. 'Newport, Isle of Wight'")
    route.add_argument("--to", dest="destination", required=True, help="e.g. 'London'")
    route.add_argument("--label", help="Milestone title shown in the app")
    route.add_argument("--key", help="Stable identifier; defaults to one derived from --to")
    route.add_argument("--description", help="The fun bit of copy")
    route.add_argument("--router", default=DEFAULT_ROUTER)
    route.add_argument("--geocoder", default=DEFAULT_GEOCODER)
    route.add_argument("--dry-run", action="store_true", help="Look it up but don't save")
    route.set_defaults(func=add_routed_milestone)

    args = parser.parse_args(argv)
    args.func(args)
    return 0


def _seed() -> int:
    with session_scope() as session:
        return seed_default_milestones(session)


def _run_import(args) -> None:
    if not args.file.exists():
        raise SystemExit(f"No such file: {args.file}")
    importers = {
        "feeds": import_feeds,
        "walks": import_walks,
        "potty": import_potty,
        "weights": import_weights,
    }
    count = importers[args.kind](args.file, args.dry_run)
    verb = "Would import" if args.dry_run else "Imported"
    print(f"{verb} {count} {args.kind}.")


if __name__ == "__main__":
    sys.exit(main())
