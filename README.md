# Pawgress

A self-hosted webapp for tracking pet care — who fed them, who walked them, for
how long, and who's winning.

Built to replace a Home Assistant setup made of ~50 helpers and a pile of
automations, so it's opinionated about the things that setup got wrong: every
walker on a walk gets credit, walks nobody remembered to end don't wreck your
stats, records can't silently reset, and the evening reminder doesn't nag you
while you're outside walking the dog.

Nothing is hardcoded to one household. Pets, people, timings, reminders and
milestones are all configured in the app.

---

## Quick start

```bash
docker run -d --name pawgress \
  -p 8080:8080 \
  -v pawgress-data:/data \
  -e TZ=Europe/London \
  ghcr.io/samgrieve/pawgress:latest
```

Open `http://localhost:8080`, and the setup wizard asks for your household
name, timezone, pet and the people who look after them. That's it.

Or with Compose — see [`docker-compose.example.yml`](docker-compose.example.yml).

**The only thing worth backing up is `/data`**, which holds the SQLite
database. Upgrading is `docker pull` and restart; migrations run automatically.

---

## What it does

### Feeds
Tap a name, done. Morning or evening is decided from your local clock (cutoff
configurable, default 14:00) and frozen on the record, so changing the cutoff
later never rewrites history.

### Walks
Start a walk, pick who's going, add anyone else coming along, and end it with
one tap when you're back. Every walker listed gets full credit in their own
stats — not just whoever started it.

### Walks nobody ends
The failure mode that ruins pet trackers: someone starts a walk, gets home, and
forgets to tap again. Logging the true elapsed time would give you a nine-hour
"walk" that destroys every average and sets an unbeatable fake record.

Instead, after 90 minutes Pawgress asks the family whether the dog is still out:

- **Someone confirms** → it's a real walk. It asks again in an hour, as many
  times as needed, and when you finally tap to end it the *actual* duration is
  recorded and stays eligible for records.
- **Nobody answers within 30 minutes** → the walk is closed at an estimated 20
  minutes, flagged `≈ estimated` everywhere it appears, and permanently barred
  from setting records.

An auto-closed walk can be corrected in **History** — give it the real times,
untick "estimate", and it becomes record-eligible again. All four numbers are
configurable in Settings.

### Potty
Tap 💧, 💩 or both and it's logged — no name to pick, no form, no Save. The
confirmation that appears offers **Undo** and **Add detail**, so correcting a
mis-tap or adding a stool score is one more tap and skipping both is none.

Tapping the same thing twice within 90 seconds asks whether you meant it, since
that's almost always a tablet that didn't look like it responded. A genuine
second trip five minutes later is never questioned.

There's an **indoors accident** toggle that applies to the next tap and then
clears itself: the ordinary case stays one tap, an accident is two, and
accidents are counted separately so you can watch house-training actually
working. Detail worth adding later includes a **Purina faecal score** (1–7, the
scale a vet recognises), who noticed, and a note.

### Weight and health
**Weight** is a number and a date, drawn as a trend on the Health tab with the
change since the last weigh-in and over the last 30 days. Weights are always
stored in kilograms; pounds is a display setting, so switching it never
rewrites a recorded number.

**Notes and incidents** are for everything else worth writing down — a symptom,
a vet visit, behaviour, a one-off incident. Each note is **open until you
resolve it**, and an open note shows a running day count, because the useful
answer to "how long has this been going on?" is "nine days" rather than "a
while, I think".

**Tags** link related notes over time. Ten common ones ship as one-tap chips;
anything else can be typed and autocompletes from what the household has used
before. `Left Ear`, `left ear` and `left-ear` are one tag rather than three, and
if `limp` and `limping` both end up in the list, renaming one onto the other in
Settings merges them.

The Health tab also carries a 14-day potty strip, so a week where the numbers
change is visible rather than something you notice in hindsight.

### Stats
Per-person leaderboards for today, week, month and all time. Longest walk this
week and ever, with who holds it. A consecutive-day walk streak. Distance
milestones with progress to the next one.

### Milestones
Cumulative walking minutes are converted to distance at your assumed pace
(default 5 km/h) and measured against real landmarks — a marathon, the Isle of
Wight Coastal Path, the Pennine Way, Land's End to John o' Groats.

**Every shipped milestone records where its distance came from**, because a
landmark distance without a source is a guess. They're all either exact by
definition or published lengths of real waymarked routes. None are estimated,
and none are straight-line distances dressed up as walking distances.

To add point-to-point milestones with genuine routed walking distances:

```bash
docker exec -it pawgress pawgress milestones-route \
  --from "Newport, Isle of Wight" --to "London" \
  --label "As far as London" \
  --description "That's a long way to go for a wee."
```

It geocodes both places, asks a routing API for a real walking route, and
records the API and lookup date as the source. Add `--dry-run` to look without
saving. Milestones are also fully editable in Settings.

### Notifications
The whole family gets told when a walk starts and ends, when a record falls
(with the old record, for needling purposes), when a milestone is crossed, if
the day is short on walks, and a weekly summary.

Channels: **Home Assistant** (default), **ntfy**, **Pushover**, or a **generic
webhook**. There's a *Send a test notification* button in Settings, and every
attempt is logged so a misconfiguration is visible rather than mysterious.

---

## Home Assistant

Pawgress is designed to sit alongside HA rather than replace it.

### 1. Keep the family's existing push notifications

Settings → Notifications → **Home Assistant**. Two ways:

**Webhook (recommended — no token stored in Pawgress).** Add an automation in
HA:

```yaml
alias: Pawgress notifications
triggers:
  - trigger: webhook
    webhook_id: pawgress_notify
    allowed_methods: [POST]
    local_only: true
actions:
  - action: notify.notify
    data:
      title: "{{ trigger.json.title }}"
      message: "{{ trigger.json.message }}"
      data:
        url: "{{ trigger.json.url }}"
```

Then set the webhook URL in Pawgress to
`http://homeassistant.local:8123/api/webhook/pawgress_notify`.

**Direct.** Give Pawgress your HA URL and a long-lived access token, and it
calls `notify.notify` itself. Set *Service* to something like
`notify/mobile_app_sams_phone` to target one device.

> Set **Public address of this app** in Settings either way — it's what makes
> links inside notifications work, including the "still walking?" confirm link.

### 2. Embed the UI in a dashboard

Set **Allowed iframe origins** in Settings to your HA address (e.g.
`https://homeassistant.local:8123`), then add a card:

```yaml
type: iframe
url: http://pawgress.local:8080/
aspect_ratio: 100%
```

Without that setting the browser will refuse to frame the app.

### 3. NFC tags

Point the tags straight at the app — no HA involvement needed:

| Tag location | URL |
| --- | --- |
| Food bowl | `http://pawgress.local:8080/nfc/feed` |
| Lead hook | `http://pawgress.local:8080/nfc/walk` |
| Back door | `http://pawgress.local:8080/nfc/potty` |

The walk tag is smart: first tap starts a walk (asking who, plus anyone else
coming), second tap ends it with no further questions.

### 4. Mirror state into HA entities

Pawgress exposes a stable JSON endpoint at `/api/status` that stays reachable
even when a household password is set, so no credential is needed in HA:

```yaml
rest:
  - resource: http://pawgress.local:8080/api/status
    scan_interval: 60
    sensor:
      - name: Bruce walks today
        value_template: "{{ value_json.walks_today }}"
      - name: Bruce walk minutes today
        unit_of_measurement: min
        value_template: "{{ value_json.walk_minutes_today }}"
      - name: Bruce streak
        unit_of_measurement: days
        value_template: "{{ value_json.streak_days }}"
      - name: Bruce last fed
        device_class: timestamp
        value_template: "{{ value_json.fed_evening.at or value_json.fed_morning.at }}"
      - name: Bruce weight
        unit_of_measurement: kg
        value_template: "{{ value_json.latest_weight.value_kg if value_json.latest_weight }}"
      - name: Bruce potty today
        value_template: "{{ value_json.potty_today }}"
      - name: Bruce accidents today
        value_template: "{{ value_json.accidents_today }}"
    binary_sensor:
      - name: Bruce on a walk
        value_template: "{{ value_json.walk_in_progress }}"
```

### 5. React to events immediately

Polling is fine for dashboards but too slow for automations. Set an **Event
webhook URL** in Settings and Pawgress POSTs `walk.started`, `walk.ended`,
`feed.logged`, `potty.logged`, `weight.logged` and `health_note.logged` as they
happen:

```yaml
alias: Porch light when the dog goes out
triggers:
  - trigger: webhook
    webhook_id: pawgress_events
    allowed_methods: [POST]
    local_only: true
conditions:
  - "{{ trigger.json.event == 'walk.started' }}"
actions:
  - action: light.turn_on
    target:
      entity_id: light.porch
```

Payloads include the pet, the walkers, timestamps, duration and whether the
walk was an estimate. A `potty.logged` payload carries the kind and whether it
happened indoors, which is enough to nag the family about accidents without
Pawgress having an opinion on how.

---

## Importing existing history

Start fresh or bring your numbers with you. Four CSV shapes:

```csv
# feeds.csv
occurred_at,person,note
2026-07-08T07:30:00+01:00,Sam,
2026-07-08T18:15:00+01:00,Libbie,extra biscuit
```

```csv
# walks.csv — first name is the primary walker; all of them get credit
started_at,ended_at,people,note,is_estimated
2026-07-08T07:00:00+01:00,2026-07-08T07:45:00+01:00,Sam;Cormac,,false
2026-07-08T17:00:00+01:00,2026-07-08T17:20:00+01:00,Lizzie,,true
```

```csv
# potty.csv — only occurred_at and kind are required
occurred_at,kind,consistency,was_accident,person,note
2026-07-08T07:05:00+01:00,poo,4,false,Sam,
2026-07-08T21:40:00+01:00,pee,,true,,in the hall
```

```csv
# weights.csv — kilograms, always. Convert before importing, not after.
occurred_at,value_kg,person,note
2026-01-05T09:00:00+00:00,10.9,,puppy weigh-in
2026-07-08T09:00:00+01:00,12.4,Sam,at the vet
```

```bash
docker cp walks.csv pawgress:/tmp/
docker exec -it pawgress pawgress import walks /tmp/walks.csv --dry-run
docker exec -it pawgress pawgress import walks /tmp/walks.csv
```

Add the people first, in Settings — the import matches them by name.

---

## Access

There's no login by design: on a home network, making someone type a password
before they can say they fed the dog is friction for nothing. Who did what is
recorded by tapping a name.

If you expose Pawgress beyond your LAN, set a **household password** in
Settings. It gates the whole app; `/api/status`, `/healthz` and the walk
confirm link stay open. Tick *Trust this device* on the kitchen tablet once and
it never asks again.

---

## Configuration

Everything meaningful lives in the app's Settings screen. Only these are
environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `PAWGRESS_DATA_DIR` | `/data` | Where the SQLite database lives |
| `PAWGRESS_PORT` | `8080` | Listen port |
| `PAWGRESS_LOG_LEVEL` | `INFO` | Log verbosity |
| `TZ` | container default | Log timestamps only — the app's timezone is set in Settings |

---

## Roadmap

Everything here is a spec rather than a promise, and a section moves out into
[What it does](#what-it-does) once it ships. It's written down because a
feature that only exists as a vague intention gets designed badly in a hurry
later, and because the two rules in
[How it's put together](#how-its-put-together) — nothing stored that can be
derived, local time decided in one place — are much easier to hold to if the
shape of a feature is agreed before anyone opens an editor.

Phases are build order, not release dates.

| Feature | Phase | |
| --- | --- | --- |
| [Medication tracking](#medication-tracking) | 0.2 | Doses due, doses given, doses missed |
| [Photo attachments](#photo-attachments) | 0.2 | A picture against a walk or a groom |
| [Vet appointments](#vet-appointments) | 0.3 | Scheduled, reminded, exportable to a calendar |
| [Grooming](#grooming) | 0.3 | Logging, next-due tracking, and booking |
| [Supply tracking](#supply-tracking) | 0.3 | Tells you the food runs out on Thursday |
| [GPS walk routes](#gps-walk-routes) | 0.4+ | Measured distance instead of assumed pace |
| [Achievement badges](#achievement-badges) | 0.4+ | Milestones that aren't about distance |
| [Digest notifications](#digest-notifications) | 0.4+ | One message a day instead of six |
| [Per-pet goals](#per-pet-goals) | 0.4+ | A target, and a bar showing progress to it |
| [PWA and offline queue](#pwa-and-offline-queue) | 0.4+ | Taps that survive a wifi blip |
| [iOS app](#ios-app) | 0.5 | Records the walk properly, in your pocket, offline |
| [Walk scoring](#walk-scoring) | 0.5 | Distance, regularity, and credit for going somewhere new |

### Medication tracking

**Data.** A `medications` table holding the schedule (pet, name, dose,
times of day, weekday mask, active) and an immutable `medication_doses` table
recording what actually happened — medication, person, `occurred_at`, status
(`given` / `skipped`), note. The schedule is configuration; the doses are
events, and only the doses count.

**API.** `/api/medications` CRUD, `POST /api/medications/{id}/doses`.

**Notifications.** A scheduled job dispatches `medication.due` with a confirm
link, reusing the token pattern behind the walk check-in so it can be answered
from the notification without logging in. It claims each run in `job_runs`
keyed on the medication and the local date, so a container restart at teatime
can't nag the family twice for the same tablet.

### Photo attachments

**Data.** An `attachments` table (parent type, parent id, filename, mime, size)
with the files themselves under `/data/attachments/<yyyy>/<mm>/` — inside
`/data`, so *"the only thing worth backing up is `/data`"* stays true.

**API.** Multipart `POST /api/attachments`, served back through a route that
respects the household password.

**UI.** Thumbnails in History, and an optional camera capture on the walk-end
screen.

### Vet appointments

**Data.** An `appointments` table — pet, kind, provider, `starts_at`,
duration, location, cost, notes, status (`scheduled` / `attended` /
`cancelled`).

**API.** `/api/appointments` CRUD and
`GET /api/appointments/calendar.ics`.

**Notifications.** A reminder job at configurable lead times — a week before,
then the day before.

**Home Assistant.** The ICS feed is an open endpoint for the same reason
`/api/status` is: a calendar subscription that needs a credential is a calendar
subscription nobody sets up. Point HA's local calendar or a phone at it.

### Grooming

Three connected things, and worth being precise about which is which, because
"booking" is doing a lot of work in most apps that claim it.

**Logging.** A `grooming_events` table — pet, `occurred_at`, the services
performed (bath, full groom, nail clip, de-shed, teeth, ears), who did it
(either a `Person` for at-home or a free-text provider), cost, note, and an
optional photo. At-home grooming is a first-class case, not an afterthought:
nail clipping is the one that actually gets forgotten, and it happens on the
kitchen floor.

**Tracking.** A per-pet, per-service interval (`grooming_schedules`: pet,
service, `interval_days`). What's due is *derived* at read time from the last
matching event — there is no stored due date, so it can't drift, and correcting
a mis-dated groom in History immediately corrects what's next. A grooming card
on the kiosk shows next-due with days remaining; anything overdue turns up in
the digest.

**Booking.** Planning, not integration. A booked groom is an `appointments` row
with `kind = "grooming"`, so it inherits the reminder job and the ICS feed for
free. When a service falls due the notification carries a *Book it* link to a
prefilled appointment form, and a `tel:` link if the provider's number is
stored.

Marking an appointment attended offers to log the matching grooming event, so
the interval clock restarts from what happened rather than from what was
scheduled — the dog's nails don't care what the diary said.

> **Not planned:** integration with groomer or vet booking platforms. That
> needs a different API per provider and someone's account credentials sat in
> a SQLite file on a shelf, which is the opposite of what this app is.

### Supply tracking

**Data.** A `supplies` table — pet, name, kind (food, medication, litter,
treats), unit, current quantity, quantity per use, reorder threshold — plus a
log of restocks and corrections.

**How it works.** Feeds and medication doses decrement the stock; a daily job
projects the run-out date and notifies when it crosses the threshold.

This is the one feature that has to store a number it can't derive, and it's
worth saying why rather than quietly breaking the rule: how much food is in the
bin is a fact about the physical world, and no amount of querying the event log
will tell you that someone tipped half a bag into the bird feeder. So it's
modelled honestly — a correctable stock level, with an audit trail of
adjustments, rather than a derived value pretending to be authoritative.

### GPS walk routes

**Data.** A `walk_trackpoints` table — walk, `recorded_at`, lat, lon, accuracy
— fed by `POST /api/walks/{id}/track`. The [iOS app](#ios-app) is the intended
source; the HA Companion app's device tracker stays an option for households
already running one.

**Why.** Milestones currently convert minutes to distance at an assumed pace,
which is fine until someone spends forty minutes standing in a field. A
measured route is a real number.

Each walk records *which* method produced its distance, and measured and
assumed distances are never silently added together — same discipline as
milestone provenance, for the same reason.

Maps render from OpenStreetMap tiles, which means requests leaving the LAN, so
it ships off by default.

### Achievement badges

Generalise `milestones` beyond distance: count-based (100 walks), streak-based
(30 consecutive days), time-based (out before six in the morning), and
participation (everyone in the household on the same walk).

Badges are evaluated by querying events, and only the *crossing* is stored —
exactly how distance milestones already work. Per-person as well as per-pet, so
there's something to win that isn't just the leaderboard.

### Digest notifications

Grow the existing weekly summary into a configurable daily, weekly or monthly
digest: leaderboard movement, records broken, badges earned, grooming and
medication overdue, appointments coming up, supplies running low.

The point is subtraction. Every feature above wants to send a notification, and
twelve features each interrupting the family independently is how a household
learns to swipe Pawgress away without reading it.

### Per-pet goals

**Data.** A `pet_goals` table — pet, metric (walks, walk minutes, potty),
period (daily or weekly), target.

**UI.** Progress bars on the kiosk and Stats, computed from the existing
aggregates in `services/stats.py` over the same period boundaries everything
else uses.

**Home Assistant.** Exposed on `/api/status`, so a gauge card takes about a
minute to add.

### PWA and offline queue

A web app manifest and a service worker that caches the shell and queues failed
writes in IndexedDB for replay.

The motivation is the wall tablet. It sits at the far end of the kitchen on the
edge of the wifi, and a tap that silently evaporates because the AP blipped is
worse than having no tracker at all — you think the dog's been fed. Queue the
write, show it as pending, replay it when the network returns.

This needs idempotency keys on the write endpoints first, or a replayed queue
will cheerfully log the same walk twice.

### iOS app

**Why.** The trackpoints above assume something is producing them, and nothing
in the house is. A Shortcut can fire when a walk starts but can't hold a
background location session for forty minutes; the wall tablet is in the
kitchen while the walk is two miles away. A measured route needs a thing in a
pocket that knows the walk is happening.

**What it is.** A SwiftUI app — Core Location, MapKit, a Live Activity —
pointed at your own instance. There's no account and nothing hosted; the base
URL is yours. It's a client rather than a product, and the web UI stays the
answer on any other phone.

**Tracking.** `CLLocationManager` with background updates, `activityType =
.fitness` and a five-metre distance filter, auto-pausing when the dog stops to
read the news. Elapsed time and distance show on the Lock Screen and in the
Dynamic Island, because a walk you have to unlock the phone to check is a walk
people stop bothering to start.

**Offline.** The important one. The entire track buffers on the device and
uploads as a single submission once the instance is reachable again — usually
the moment you're back on the house wifi. Nothing about this needs Pawgress
exposed to the internet, which is the only design that works for the
households it's for. Bulk submission wants the idempotency keys
[PWA and offline queue](#pwa-and-offline-queue) already asks for, so they get
built once and both features use them.

**Pairing.** A `devices` table — name, token hash, created, last seen — and a
QR code in Settings carrying the base URL and a one-time enrolment code.
Tokens are revocable per device, because a household password typed into a
phone once can't be taken back without changing it for everyone.

**Retention.** A configurable window after which raw trackpoints are dropped
and a walk keeps its distance and its route cells. A dog walked twice a day
for five years is a great many one-second fixes to carry around in a SQLite
file on a Raspberry Pi, and nobody re-reads the exact trace of a wet Tuesday.

**Also.** The one-tap feed, potty and walk controls from the kiosk, Home
Screen widgets, Siri and Shortcuts intents, and an optional one-way export of
finished walks to Apple Health as workouts.

**Distribution.** Source, plus TestFlight for people who'd rather not build
it. An App Store listing for a client that refuses to work without a server
you host yourself is a review conversation, not a feature.

> **Not planned:** push notifications through Apple. APNs needs a developer
> certificate and a push server, which is a cloud dependency bolted onto an
> app whose whole premise is not having one — and ntfy, Pushover and the HA
> companion app already deliver to iOS today. The app raises *local*
> notifications only: the walk check-in, and a nudge if you've left the house
> without starting one.

### Walk scoring

The leaderboard currently ranks people by minutes, which rewards holding a
lead for a long time and nothing else. Once a route is measured there's a
better question to ask: was the dog walked far enough, often enough, and
somewhere it hadn't been recently.

**Distance.** Points from measured kilometres, with a soft cap:

```
distance_points = 10 × min(km, 8) + 3 × max(0, km − 8)
```

Three kilometres is 30 points; twelve is 92 rather than 120, because a dog
needs a walk today more than it needs one enormous walk a fortnight ago. Walks
carrying an assumed distance score on the same scale but keep their method, so
leaderboards can be filtered to measured walks only — measured and assumed are
still never silently added together. Auto-closed estimates score nothing,
which is the rule `counts_for_records` already enforces.

**Freshness.** Trackpoints accurate to within fifty metres map onto geohash
cells at precision 8 — roughly 38 m by 19 m, fine enough to tell two parallel
streets apart and coarse enough that both pavements of one street are the same
place. Every cell a walk visits is weighted by how long it's been since that
pet was last in it:

| Last visited | Weight |
| --- | --- |
| Never | 1.0 |
| Over 90 days ago | 0.5 |
| 30 to 90 days ago | 0.25 |
| Within 30 days | 0.0 |

```
N           = Σ weights ÷ cells visited        # 0.0 to 1.0
freshness   = 1 + 0.5 × N                      # 1.0 to 1.5
walk_points = distance_points × freshness
```

Novelty is deliberately a *fraction* rather than a count, which is what stops
the obvious exploit: driving somewhere new, walking two hundred metres and
driving home earns 1.5× a very small number, and that is still a very small
number. The multiplier is for taking the dog somewhere different, not for
being a long way from the house.

**Regularity.** The streak multiplies the day rather than the walk, so
novelty and consistency can't compound into something silly:

```
streak_mult = 1 + 0.25 × min(streak_days, 28) ÷ 28    # 1.0 to 1.25
day_points  = Σ walk_points × streak_mult
week_bonus  = 50 when distinct walk-days this week ≥ target (default 6)
```

A streak means what it already means — `current_streak()` in
`services/stats.py`, including the rule that an empty today hasn't broken
anything yet. There is no second definition of a consecutive day.

**Credit.** Every participant scores the full walk rather than a share of it.
Splitting four ways would quietly punish a family for going out together,
which is the one behaviour least in need of discouraging.

**Data.** A `walk_cells` table — walk, cell — built from the trackpoints when
a walk is submitted, alongside `walks.distance_m` and the method that produced
it.

This is the second place the derive-everything rule bends, and like
[supply tracking](#supply-tracking) it's worth saying why rather than
pretending otherwise. Neither is a counter: the distance is a measurement that
records how it was measured, and the cells are an index. Both are rebuilt by
one function whenever a track changes, so trimming a bad tail off a walk in
History corrects the distance, the cells, and every score derived from them.
Summing a million lat/lon pairs on each Stats load is not a design.

Everything above them stays a query. Totals, leaderboards and badges are
computed from walks, participants and cells against the constants currently in
Settings, which means changing a constant re-scores history. That's the
intended trade: a formula that turns out to be wrong stays fixable, rather
than being baked into a stored total nobody can account for.

**UI.** Points beside minutes on the Stats leaderboards, and a breakdown on
each walk showing what it scored and why — distance, multiplier, streak. A
score nobody can explain is a score nobody trusts, and this family will audit
it.

Build order splits cleanly. Regularity needs no GPS at all and can ship
against the walks already recorded; distance and freshness follow the
trackpoints.

### Not planned

- **Third-party booking integrations.** Per-provider APIs and stored
  credentials, as above.
- **Cloud sync or a hosted version.** The whole point is that it runs on your
  own hardware and your dog's dinner isn't somebody else's uptime problem.
- **Multi-tenant accounts.** One household per instance. Two households is two
  containers, which is cheaper than the permissions model.
- **Social and sharing features.** The leaderboard is for four people who
  already live together and can needle each other in person.
- **Apple push notifications.** A certificate and a push server, as above, for
  a delivery path the existing channels already cover.
- **Scoring against other households.** As with the leaderboard — and the
  freshness multiplier only means anything measured against the routes your
  own dog has actually walked.

---

## Development

```bash
# Backend — http://localhost:8080
cd backend
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
PAWGRESS_DATA_DIR=./data .venv/bin/uvicorn app.main:app --reload --port 8080

# Frontend — http://localhost:5173, proxies /api to the backend
cd frontend
npm install && npm run dev
```

```bash
cd backend
pytest                                   # 116 tests
ruff check app tests && ruff format app tests
alembic revision --autogenerate -m "..."  # after changing models.py
```

API docs are at `/docs` when the app is running.

### How it's put together

```
backend/app/
  periods.py            Timezone-aware period boundaries — the only place
                        that decides what "today" or "this week" means
  models.py             SQLAlchemy models; events are the source of truth
  services/
    walks.py            Walk lifecycle, records, auto-close
    potty.py            One-tap logging and the double-tap guard
    weights.py          Weigh-ins and the trend series
    health.py           Notes, the open/resolved state, tag hygiene
    stats.py            Every aggregate, queried not cached
    milestones.py       Distance bands and crossing detection
    notify/             Pluggable notification channels
  jobs/
    walk_watchdog.py    The check-in / auto-close state machine
    reminders.py        Evening nudge and weekly summary
frontend/src/routes/    Kiosk, Health, NFC pages, Stats, History, Settings, Setup
```

Two rules shape the backend:

1. **Nothing is stored that can be derived.** There are no counters. Totals,
   leaderboards, records, streaks, potty tallies, weight trends and the count
   of notes carrying a tag are all queries over immutable rows, so nothing can
   drift out of sync or reset to a default.
2. **Local time is worked out in one place.** `periods.py` builds boundaries in
   local wall time and converts to UTC, so the 23- and 25-hour days either side
   of a daylight-saving change count correctly. Everything else stores and
   compares UTC.

---

## Licence

MIT.
