/**
 * The kitchen screen.
 *
 * Everything the family does day to day happens here, and all of it without a
 * keyboard: tap a name to log a feed, tap to start a walk, tap to end it.
 * Status is readable across the room, and the walk flow is at most three taps
 * (who → anyone else → go), with the "anyone else" step skippable.
 */

import { useState } from "react";

import { useStatus } from "../api/StatusProvider";
import { api, ApiError } from "../api/client";
import type { Person, PottyEvent, PottyKind } from "../api/types";
import { PersonGrid } from "../components/PersonGrid";
import { POTTY_KINDS, PottyEditor } from "../components/PottyEditor";
import { WalkTimer } from "../components/WalkTimer";
import { useToast } from "../components/Toast";
import { formatClock, formatDuration, formatRelative, joinNames } from "../lib/format";

type Mode = "idle" | "choose-walker" | "choose-others";

const kindIcon = (kind: PottyKind | null) =>
  POTTY_KINDS.find((option) => option.value === kind)?.icon ?? "🚽";

export function Kiosk() {
  const { status, refresh } = useStatus();
  const toast = useToast();
  const [mode, setMode] = useState<Mode>("idle");
  const [primary, setPrimary] = useState<Person | null>(null);
  const [others, setOthers] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  //: Applies to the next potty tap only, then clears itself. An accident is
  //: two taps and everything else stays at one, which is the right way round.
  const [indoors, setIndoors] = useState(false);
  const [detailFor, setDetailFor] = useState<PottyEvent | null>(null);

  if (!status) return null;

  const pet = status.pets[0];
  const petName = pet?.name ?? "your pet";
  const walk = status.current_walk;

  const reset = () => {
    setMode("idle");
    setPrimary(null);
    setOthers([]);
  };

  const logFeed = async (person: Person, confirm = false) => {
    setBusy(true);
    try {
      const feed = await api.logFeed({ person_id: person.id, source: "kiosk", confirm });
      toast(`${person.name} fed ${petName} — ${feed.meal} meal logged`);
      await refresh();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setBusy(false);
        if (window.confirm(err.message)) await logFeed(person, true);
        return;
      }
      toast(err instanceof Error ? err.message : "Could not log that feed", "error");
    } finally {
      setBusy(false);
    }
  };

  /**
   * One tap writes the row. No sheet, no "who?", no Save — the confirmation
   * toast is where it gets undone or filled in, so the fast path stays fast
   * and the detail is still reachable.
   */
  const logPotty = async (kind: PottyKind, confirm = false) => {
    const wasAccident = indoors;
    setBusy(true);
    try {
      const event = await api.logPotty({
        kind,
        was_accident: wasAccident,
        source: "kiosk",
        confirm,
      });
      setIndoors(false);
      const label = POTTY_KINDS.find((option) => option.value === kind)?.label ?? kind;
      toast(
        `${label} logged ${formatClock(event.occurred_at, status.timezone)}` +
          (wasAccident ? " · indoors" : ""),
        "success",
        [
          { label: "Undo", onClick: () => void undoPotty(event) },
          { label: "Add detail", onClick: () => setDetailFor(event) },
        ],
      );
      await refresh();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setBusy(false);
        if (window.confirm(err.message)) await logPotty(kind, true);
        return;
      }
      toast(err instanceof Error ? err.message : "Could not log that", "error");
    } finally {
      setBusy(false);
    }
  };

  const undoPotty = async (event: PottyEvent) => {
    try {
      await api.deletePotty(event.id);
      toast("Undone");
      await refresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not undo that", "error");
    }
  };

  const startWalk = async () => {
    if (!primary) return;
    setBusy(true);
    try {
      await api.startWalk({
        person_id: primary.id,
        also_person_ids: others,
        source: "kiosk",
      });
      const names = [primary.name, ...others.map((id) => nameOf(id))];
      toast(`${joinNames(names)} out with ${petName}. Have fun!`);
      reset();
      await refresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not start the walk", "error");
    } finally {
      setBusy(false);
    }
  };

  const endWalk = async () => {
    setBusy(true);
    try {
      const finished = await api.endWalk();
      toast(`Welcome back! ${formatDuration(finished.duration_mins)} logged.`);
      await refresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not end the walk", "error");
    } finally {
      setBusy(false);
    }
  };

  const nameOf = (id: number) =>
    status.people.find((person) => person.id === id)?.name ?? "someone";

  const toggleOther = (person: Person) =>
    setOthers((current) =>
      current.includes(person.id)
        ? current.filter((id) => id !== person.id)
        : [...current, person.id],
    );

  return (
    <>
      <div className="page-head">
        <h1>
          {pet?.emoji ?? "🐾"} {petName}
        </h1>
        <span className="muted">{formatClock(status.local_time, status.timezone)}</span>
      </div>

      {walk ? (
        <div className="card walk-live">
          <div className="card__title">
            <span>
              <span className="pulse" />
              Out on a walk
            </span>
            <span>{joinNames(status.walkers_out)}</span>
          </div>
          <WalkTimer startedAt={walk.started_at} />
          <p className="muted" style={{ marginTop: 4 }}>
            Left at {formatClock(walk.started_at, status.timezone)}
          </p>
          <button
            type="button"
            className="btn btn--success btn--huge"
            style={{ marginTop: 14 }}
            disabled={busy}
            onClick={endWalk}
          >
            End walk
          </button>
        </div>
      ) : (
        <div className="card">
          {mode === "idle" && (
            <button
              type="button"
              className="btn btn--primary btn--huge"
              disabled={busy || status.people.length === 0}
              onClick={() => setMode("choose-walker")}
            >
              🦮 Start a walk
            </button>
          )}

          {mode === "choose-walker" && (
            <>
              <div className="card__title">
                <span>Who's taking {petName}?</span>
                <button type="button" className="btn btn--ghost btn--small" onClick={reset}>
                  Cancel
                </button>
              </div>
              <PersonGrid
                people={status.people}
                onSelect={(person) => {
                  setPrimary(person);
                  setMode("choose-others");
                }}
                disabled={busy}
              />
            </>
          )}

          {mode === "choose-others" && primary && (
            <>
              <div className="card__title">
                <span>Anyone going with {primary.name}?</span>
                <button type="button" className="btn btn--ghost btn--small" onClick={reset}>
                  Cancel
                </button>
              </div>
              {/* Multi-select: everyone tapped gets full credit for the walk,
                  not just the person who started it. */}
              <PersonGrid
                people={status.people}
                selected={others}
                exclude={[primary.id]}
                onSelect={toggleOther}
                disabled={busy}
              />
              <button
                type="button"
                className="btn btn--primary btn--huge"
                style={{ marginTop: 14 }}
                disabled={busy}
                onClick={startWalk}
              >
                {others.length === 0
                  ? `Just ${primary.name} — go!`
                  : `Go! (${others.length + 1} walkers)`}
              </button>
            </>
          )}
        </div>
      )}

      <div className="card">
        <div className="card__title">
          <span>Log a feed</span>
          <span>
            {status.fed_morning.at ? "🌅 done" : "🌅 —"} · {status.fed_evening.at ? "🌙 done" : "🌙 —"}
          </span>
        </div>
        <PersonGrid people={status.people} onSelect={logFeed} disabled={busy} />
      </div>

      <div className="card">
        <div className="card__title">
          <span>Potty</span>
          <span>
            {status.last_potty.at
              ? `last ${kindIcon(status.last_potty.kind)} ${formatClock(
                  status.last_potty.at,
                  status.timezone,
                )}`
              : "nothing logged yet"}
          </span>
        </div>
        <div className="btn-row">
          {POTTY_KINDS.map((option) => (
            <button
              key={option.value}
              type="button"
              className="btn btn--big btn--tile"
              disabled={busy}
              onClick={() => logPotty(option.value)}
            >
              {option.icon} {option.label}
            </button>
          ))}
        </div>
        <div className="chips" style={{ marginTop: 10 }}>
          <button
            type="button"
            className="chip chip--danger"
            aria-pressed={indoors}
            disabled={busy}
            onClick={() => setIndoors(!indoors)}
          >
            ⚠️ Indoors accident
          </button>
          <span className="faint" style={{ alignSelf: "center", fontSize: "0.9rem" }}>
            {status.potty_today} today
            {status.accidents_today > 0 && ` · ${status.accidents_today} indoors`}
            {status.last_potty.at && ` · ${formatRelative(status.last_potty.at)}`}
          </span>
        </div>
        {detailFor && (
          <PottyEditor
            event={detailFor}
            people={status.people}
            timezone={status.timezone}
            onCancel={() => setDetailFor(null)}
            onSaved={() => {
              setDetailFor(null);
              void refresh();
            }}
          />
        )}
      </div>

      <div className="card">
        <div className="card__title">
          <span>Today</span>
          {status.streak_days > 0 && <span>🔥 {status.streak_days}-day streak</span>}
        </div>
        <div className="status">
          <div className="stat">
            <div className="stat__value">
              {status.walks_today}
              <span className="faint" style={{ fontSize: "1rem" }}>
                /{status.daily_walk_target}
              </span>
            </div>
            <div className="stat__label">Walks</div>
          </div>
          <div className="stat">
            <div className="stat__value">{status.walk_minutes_today}</div>
            <div className="stat__label">Minutes walked</div>
          </div>
          <div className="stat">
            <div className="stat__value">
              {status.fed_morning.at ? formatClock(status.fed_morning.at, status.timezone) : "—"}
            </div>
            <div className="stat__label">
              Morning Feed{" "}
              {status.fed_morning.person_name ? `· ${status.fed_morning.person_name}` : ""}
            </div>
          </div>
          <div className="stat">
            <div className="stat__value">
              {status.fed_evening.at ? formatClock(status.fed_evening.at, status.timezone) : "—"}
            </div>
            <div className="stat__label">
              Evening Feed{" "}
              {status.fed_evening.person_name ? `· ${status.fed_evening.person_name}` : ""}
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
