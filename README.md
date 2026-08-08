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
    binary_sensor:
      - name: Bruce on a walk
        value_template: "{{ value_json.walk_in_progress }}"
```

### 5. React to events immediately

Polling is fine for dashboards but too slow for automations. Set an **Event
webhook URL** in Settings and Pawgress POSTs `walk.started`, `walk.ended` and
`feed.logged` as they happen:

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
walk was an estimate.

---

## Importing existing history

Start fresh or bring your numbers with you. Two CSV shapes:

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
pytest                                    # 76 tests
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
    stats.py            Every aggregate, queried not cached
    milestones.py       Distance bands and crossing detection
    notify/             Pluggable notification channels
  jobs/
    walk_watchdog.py    The check-in / auto-close state machine
    reminders.py        Evening nudge and weekly summary
frontend/src/routes/    Kiosk, NFC pages, Stats, History, Settings, Setup
```

Two rules shape the backend:

1. **Nothing is stored that can be derived.** There are no counters. Totals,
   leaderboards, records and streaks are queries over immutable feed and walk
   rows, so nothing can drift out of sync or reset to a default.
2. **Local time is worked out in one place.** `periods.py` builds boundaries in
   local wall time and converts to UTC, so the 23- and 25-hour days either side
   of a daylight-saving change count correctly. Everything else stores and
   compares UTC.

---

## Licence

MIT.
