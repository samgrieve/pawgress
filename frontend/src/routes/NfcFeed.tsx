/**
 * The NFC sticker by the food bowl.
 *
 * Tap phone, tap name, done. One decision, no navigation, and a confirmation
 * big enough to read while still holding the bowl.
 */

import { useState } from "react";

import { useStatus } from "../api/StatusProvider";
import { api, ApiError } from "../api/client";
import type { Person } from "../api/types";
import { PersonGrid } from "../components/PersonGrid";
import { formatClock } from "../lib/format";

export function NfcFeed() {
  const { status, refresh } = useStatus();
  const [done, setDone] = useState<{ person: string; meal: string; at: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!status) return null;
  const petName = status.pets[0]?.name ?? "your pet";

  const logFeed = async (person: Person, confirm = false) => {
    setBusy(true);
    setError(null);
    try {
      const feed = await api.logFeed({ person_id: person.id, source: "nfc", confirm });
      setDone({ person: person.name, meal: feed.meal, at: feed.occurred_at });
      void refresh();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setBusy(false);
        if (window.confirm(err.message)) await logFeed(person, true);
        return;
      }
      setError(err instanceof Error ? err.message : "Could not log that feed");
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <div className="solo">
        <div className="card center">
          <div className="solo__done">🍽️</div>
          <h1>{petName} is fed</h1>
          <p className="muted">
            {done.meal === "morning" ? "Morning" : "Evening"} meal logged by {done.person} at{" "}
            {formatClock(done.at, status.timezone)}.
          </p>
          <button
            type="button"
            className="btn btn--ghost btn--big"
            style={{ marginTop: 16 }}
            onClick={() => setDone(null)}
          >
            Log another
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="solo">
      <div className="card">
        <h1 style={{ marginBottom: 4 }}>Who fed {petName}?</h1>
        <p className="muted" style={{ marginTop: 0, marginBottom: 16 }}>
          {status.fed_morning.at && status.fed_evening.at
            ? "Both meals are already logged today."
            : "Tap your name to log it."}
        </p>
        {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
        <PersonGrid people={status.people} onSelect={logFeed} disabled={busy} />
      </div>
    </div>
  );
}
