/**
 * The NFC sticker by the back door.
 *
 * Tap phone, tap what it was, done — one decision and no navigation, because
 * you are holding a door open with your foot. The accident toggle sits below
 * the three big buttons rather than in the flow, so the common case stays a
 * single tap.
 */

import { useState } from "react";

import { useStatus } from "../api/StatusProvider";
import { api, ApiError } from "../api/client";
import type { PottyKind } from "../api/types";
import { POTTY_KINDS } from "../components/PottyEditor";
import { formatClock } from "../lib/format";

export function NfcPotty() {
  const { status, refresh } = useStatus();
  const [done, setDone] = useState<{ label: string; at: string; indoors: boolean } | null>(null);
  const [indoors, setIndoors] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!status) return null;
  const petName = status.pets[0]?.name ?? "your pet";

  const log = async (kind: PottyKind, confirm = false) => {
    const wasAccident = indoors;
    setBusy(true);
    setError(null);
    try {
      const event = await api.logPotty({
        kind,
        was_accident: wasAccident,
        source: "nfc",
        confirm,
      });
      const label = POTTY_KINDS.find((option) => option.value === kind)?.label ?? kind;
      setDone({ label, at: event.occurred_at, indoors: wasAccident });
      setIndoors(false);
      void refresh();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setBusy(false);
        if (window.confirm(err.message)) await log(kind, true);
        return;
      }
      setError(err instanceof Error ? err.message : "Could not log that");
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <div className="solo">
        <div className="card center">
          <div className="solo__done">🐾</div>
          <h1>Logged</h1>
          <p className="muted">
            {done.label} for {petName} at {formatClock(done.at, status.timezone)}
            {done.indoors ? ", indoors" : ""}.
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
        <h1 style={{ marginBottom: 4 }}>What did {petName} do?</h1>
        <p className="muted" style={{ marginTop: 0, marginBottom: 16 }}>
          {status.potty_today > 0
            ? `${status.potty_today} logged today.`
            : "Nothing logged yet today."}
        </p>
        {error && <p style={{ color: "var(--danger)" }}>{error}</p>}

        {POTTY_KINDS.map((option) => (
          <button
            key={option.value}
            type="button"
            className="btn btn--primary btn--huge"
            style={{ marginBottom: 10 }}
            disabled={busy}
            onClick={() => log(option.value)}
          >
            {option.icon} {option.label}
          </button>
        ))}

        <div className="chips" style={{ marginTop: 6 }}>
          <button
            type="button"
            className="chip chip--danger"
            aria-pressed={indoors}
            disabled={busy}
            onClick={() => setIndoors(!indoors)}
          >
            ⚠️ It was indoors
          </button>
        </div>
      </div>
    </div>
  );
}
