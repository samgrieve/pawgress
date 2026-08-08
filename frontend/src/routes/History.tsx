/**
 * History, corrections and backfill.
 *
 * Two jobs: show what happened, and let someone fix it. Fixing matters more
 * than it sounds — this is where an auto-closed walk gets its real times back
 * (which restores its record eligibility), and where a day the app was down
 * gets filled in after the fact.
 */

import { useCallback, useEffect, useState } from "react";

import { useStatus } from "../api/StatusProvider";
import { api } from "../api/client";
import type { Feed, Person, Walk } from "../api/types";
import { PersonGrid } from "../components/PersonGrid";
import { useToast } from "../components/Toast";
import {
  formatClock,
  formatDate,
  formatDuration,
  fromLocalInputValue,
  joinNames,
  toLocalInputValue,
} from "../lib/format";

type Entry =
  | { kind: "walk"; at: string; walk: Walk }
  | { kind: "feed"; at: string; feed: Feed };

type Editing =
  | { kind: "walk"; walk: Walk }
  | { kind: "feed"; feed: Feed }
  | { kind: "new-walk" }
  | { kind: "new-feed" }
  | null;

export function History() {
  const { status, refresh } = useStatus();
  const toast = useToast();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [editing, setEditing] = useState<Editing>(null);
  const [loading, setLoading] = useState(true);

  const timezone = status?.timezone;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [walks, feeds] = await Promise.all([api.walks(100), api.feeds(100)]);
      const merged: Entry[] = [
        ...walks.map((walk) => ({ kind: "walk" as const, at: walk.started_at, walk })),
        ...feeds.map((feed) => ({ kind: "feed" as const, at: feed.occurred_at, feed })),
      ];
      merged.sort((a, b) => new Date(b.at).getTime() - new Date(a.at).getTime());
      setEntries(merged);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not load history", "error");
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void load();
  }, [load]);

  const afterChange = async () => {
    setEditing(null);
    await Promise.all([load(), refresh()]);
  };

  if (!status) return null;

  // Group by local day so the list reads as a diary rather than a log file.
  const days = new Map<string, Entry[]>();
  for (const entry of entries) {
    const key = formatDate(entry.at, timezone);
    days.set(key, [...(days.get(key) ?? []), entry]);
  }

  return (
    <>
      <div className="page-head">
        <h1>History</h1>
      </div>

      <div className="card">
        <div className="card__title">
          <span>Missed something?</span>
        </div>
        <div className="btn-row">
          <button type="button" className="btn" onClick={() => setEditing({ kind: "new-feed" })}>
            + Add a feed
          </button>
          <button type="button" className="btn" onClick={() => setEditing({ kind: "new-walk" })}>
            + Add a walk
          </button>
        </div>
      </div>

      {editing?.kind === "new-feed" && (
        <FeedEditor
          people={status.people}
          timezone={timezone}
          onCancel={() => setEditing(null)}
          onSaved={afterChange}
        />
      )}
      {editing?.kind === "new-walk" && (
        <WalkEditor
          people={status.people}
          timezone={timezone}
          onCancel={() => setEditing(null)}
          onSaved={afterChange}
        />
      )}

      {loading && <p className="muted">Loading…</p>}
      {!loading && entries.length === 0 && (
        <p className="muted">Nothing logged yet. Go and walk the dog.</p>
      )}

      {[...days.entries()].map(([day, dayEntries]) => (
        <div className="card" key={day}>
          <div className="card__title">
            <span>{day}</span>
          </div>
          <div className="list">
            {dayEntries.map((entry) =>
              entry.kind === "walk" ? (
                <div key={`walk-${entry.walk.id}`}>
                  <button
                    type="button"
                    className="row"
                    style={{ width: "100%", border: 0, textAlign: "left", cursor: "pointer" }}
                    onClick={() =>
                      setEditing(
                        editing?.kind === "walk" && editing.walk.id === entry.walk.id
                          ? null
                          : { kind: "walk", walk: entry.walk },
                      )
                    }
                  >
                    <span aria-hidden="true">🦮</span>
                    <div className="row__main">
                      <div className="row__title">
                        {joinNames(entry.walk.walkers.map((walker) => walker.name))}
                        {entry.walk.is_estimated && (
                          <span className="badge badge--estimate" style={{ marginLeft: 8 }}>
                            ≈ estimated
                          </span>
                        )}
                        {entry.walk.in_progress && (
                          <span className="badge badge--live" style={{ marginLeft: 8 }}>
                            in progress
                          </span>
                        )}
                      </div>
                      <div className="row__sub">
                        {formatClock(entry.walk.started_at, timezone)}
                        {entry.walk.ended_at
                          ? ` – ${formatClock(entry.walk.ended_at, timezone)}`
                          : ""}
                        {entry.walk.edited_at ? " · edited" : ""}
                      </div>
                    </div>
                    <span className="row__value">{formatDuration(entry.walk.duration_mins)}</span>
                  </button>
                  {editing?.kind === "walk" && editing.walk.id === entry.walk.id && (
                    <WalkEditor
                      walk={editing.walk}
                      people={status.people}
                      timezone={timezone}
                      onCancel={() => setEditing(null)}
                      onSaved={afterChange}
                    />
                  )}
                </div>
              ) : (
                <div key={`feed-${entry.feed.id}`}>
                  <button
                    type="button"
                    className="row"
                    style={{ width: "100%", border: 0, textAlign: "left", cursor: "pointer" }}
                    onClick={() =>
                      setEditing(
                        editing?.kind === "feed" && editing.feed.id === entry.feed.id
                          ? null
                          : { kind: "feed", feed: entry.feed },
                      )
                    }
                  >
                    <span aria-hidden="true">
                      {entry.feed.meal === "morning" ? "🌅" : "🌙"}
                    </span>
                    <div className="row__main">
                      <div className="row__title">{entry.feed.person_name} fed them</div>
                      <div className="row__sub">
                        {entry.feed.meal} · {formatClock(entry.feed.occurred_at, timezone)}
                        {entry.feed.edited_at ? " · edited" : ""}
                      </div>
                    </div>
                  </button>
                  {editing?.kind === "feed" && editing.feed.id === entry.feed.id && (
                    <FeedEditor
                      feed={editing.feed}
                      people={status.people}
                      timezone={timezone}
                      onCancel={() => setEditing(null)}
                      onSaved={afterChange}
                    />
                  )}
                </div>
              ),
            )}
          </div>
        </div>
      ))}
    </>
  );
}

function nowLocalInput(timezone?: string) {
  return toLocalInputValue(new Date().toISOString(), timezone);
}

function FeedEditor({
  feed,
  people,
  timezone,
  onCancel,
  onSaved,
}: {
  feed?: Feed;
  people: Person[];
  timezone?: string;
  onCancel: () => void;
  onSaved: () => void;
}) {
  const toast = useToast();
  const [personId, setPersonId] = useState(feed?.person_id ?? people[0]?.id ?? 0);
  const [when, setWhen] = useState(
    feed ? toLocalInputValue(feed.occurred_at, timezone) : nowLocalInput(timezone),
  );
  const [busy, setBusy] = useState(false);

  const save = async () => {
    setBusy(true);
    try {
      const occurredAt = fromLocalInputValue(when, timezone);
      if (feed) await api.updateFeed(feed.id, { person_id: personId, occurred_at: occurredAt });
      else
        await api.logFeed({ person_id: personId, occurred_at: occurredAt, source: "manual" });
      toast(feed ? "Feed updated" : "Feed added");
      onSaved();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not save", "error");
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!feed) return;
    setBusy(true);
    try {
      await api.deleteFeed(feed.id);
      toast("Feed deleted");
      onSaved();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not delete", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card" style={{ marginTop: 8 }}>
      <div className="field">
        <span className="field__label">Who fed them</span>
        <PersonGrid
          people={people}
          selected={[personId]}
          onSelect={(person) => setPersonId(person.id)}
        />
      </div>
      <div className="field">
        <label className="field__label" htmlFor="feed-when">
          When
        </label>
        <input
          id="feed-when"
          className="input"
          type="datetime-local"
          value={when}
          onChange={(event) => setWhen(event.target.value)}
        />
        <span className="field__hint">
          Morning or evening is worked out from this time, in {timezone}.
        </span>
      </div>
      <div className="btn-row">
        <button type="button" className="btn btn--primary" disabled={busy} onClick={save}>
          Save
        </button>
        <button type="button" className="btn btn--ghost" onClick={onCancel}>
          Cancel
        </button>
        {feed && (
          <button type="button" className="btn btn--danger" disabled={busy} onClick={remove}>
            Delete
          </button>
        )}
      </div>
    </div>
  );
}

function WalkEditor({
  walk,
  people,
  timezone,
  onCancel,
  onSaved,
}: {
  walk?: Walk;
  people: Person[];
  timezone?: string;
  onCancel: () => void;
  onSaved: () => void;
}) {
  const toast = useToast();
  const [walkerIds, setWalkerIds] = useState<number[]>(
    walk ? walk.walkers.map((walker) => walker.person_id) : people[0] ? [people[0].id] : [],
  );
  const [startedAt, setStartedAt] = useState(
    walk ? toLocalInputValue(walk.started_at, timezone) : nowLocalInput(timezone),
  );
  const [endedAt, setEndedAt] = useState(
    walk?.ended_at ? toLocalInputValue(walk.ended_at, timezone) : nowLocalInput(timezone),
  );
  const [isEstimated, setIsEstimated] = useState(walk?.is_estimated ?? false);
  const [busy, setBusy] = useState(false);

  const toggleWalker = (person: Person) =>
    setWalkerIds((current) =>
      current.includes(person.id)
        ? current.filter((id) => id !== person.id)
        : [...current, person.id],
    );

  const save = async () => {
    if (walkerIds.length === 0) {
      toast("Pick at least one walker", "error");
      return;
    }
    setBusy(true);
    try {
      const body = {
        person_id: walkerIds[0],
        also_person_ids: walkerIds.slice(1),
        started_at: fromLocalInputValue(startedAt, timezone),
        ended_at: fromLocalInputValue(endedAt, timezone),
      };
      if (walk) {
        await api.updateWalk(walk.id, { ...body, is_estimated: isEstimated });
        toast(
          walk.is_estimated && !isEstimated
            ? "Corrected — this walk can set records again"
            : "Walk updated",
        );
      } else {
        await api.createManualWalk(body);
        toast("Walk added");
      }
      onSaved();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not save", "error");
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!walk) return;
    setBusy(true);
    try {
      await api.deleteWalk(walk.id);
      toast("Walk deleted");
      onSaved();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not delete", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card" style={{ marginTop: 8 }}>
      <div className="field">
        <span className="field__label">Who walked (tap all of them)</span>
        <PersonGrid people={people} selected={walkerIds} onSelect={toggleWalker} />
      </div>
      <div className="grid-2">
        <div className="field">
          <label className="field__label" htmlFor="walk-start">
            Started
          </label>
          <input
            id="walk-start"
            className="input"
            type="datetime-local"
            value={startedAt}
            onChange={(event) => setStartedAt(event.target.value)}
          />
        </div>
        <div className="field">
          <label className="field__label" htmlFor="walk-end">
            Ended
          </label>
          <input
            id="walk-end"
            className="input"
            type="datetime-local"
            value={endedAt}
            onChange={(event) => setEndedAt(event.target.value)}
          />
        </div>
      </div>

      {walk && (
        <label className="switch">
          <input
            type="checkbox"
            checked={isEstimated}
            onChange={(event) => setIsEstimated(event.target.checked)}
          />
          <span>
            This duration is an estimate
            <br />
            <span className="field__hint">
              Estimates can't set records. Untick after correcting an auto-closed walk to its
              real times.
            </span>
          </span>
        </label>
      )}

      <div className="btn-row">
        <button type="button" className="btn btn--primary" disabled={busy} onClick={save}>
          Save
        </button>
        <button type="button" className="btn btn--ghost" onClick={onCancel}>
          Cancel
        </button>
        {walk && (
          <button type="button" className="btn btn--danger" disabled={busy} onClick={remove}>
            Delete
          </button>
        )}
      </div>
    </div>
  );
}
