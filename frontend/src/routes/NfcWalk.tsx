/**
 * The NFC sticker by the lead hook.
 *
 * One sticker, two behaviours: with no walk in progress it starts one, and
 * with a walk running it offers to end it and nothing else. Whoever taps on
 * the way back doesn't get asked who they are — the walk already knows.
 */

import { useState } from "react";

import { useStatus } from "../api/StatusProvider";
import { api } from "../api/client";
import type { Person } from "../api/types";
import { PersonGrid } from "../components/PersonGrid";
import { WalkTimer } from "../components/WalkTimer";
import { formatDuration, joinNames } from "../lib/format";

type Done = { kind: "started"; names: string[] } | { kind: "ended"; minutes: number | null };

export function NfcWalk() {
  const { status, refresh } = useStatus();
  const [primary, setPrimary] = useState<Person | null>(null);
  const [others, setOthers] = useState<number[]>([]);
  const [done, setDone] = useState<Done | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!status) return null;
  const petName = status.pets[0]?.name ?? "your pet";
  const walk = status.current_walk;

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      void refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const startWalk = () =>
    run(async () => {
      if (!primary) return;
      await api.startWalk({ person_id: primary.id, also_person_ids: others, source: "nfc" });
      const names = [
        primary.name,
        ...others.map((id) => status.people.find((p) => p.id === id)?.name ?? "someone"),
      ];
      setDone({ kind: "started", names });
    });

  const endWalk = () =>
    run(async () => {
      const finished = await api.endWalk();
      setDone({ kind: "ended", minutes: finished.duration_mins });
    });

  if (done?.kind === "started") {
    return (
      <div className="solo">
        <div className="card center">
          <div className="solo__done">🦮</div>
          <h1>Off you go</h1>
          <p className="muted">
            {joinNames(done.names)} out with {petName}. Tap the tag again when you're back.
          </p>
        </div>
      </div>
    );
  }

  if (done?.kind === "ended") {
    return (
      <div className="solo">
        <div className="card center">
          <div className="solo__done">🏡</div>
          <h1>Welcome back</h1>
          <p className="muted">{formatDuration(done.minutes)} logged. Good dog.</p>
        </div>
      </div>
    );
  }

  if (walk) {
    return (
      <div className="solo">
        <div className="card walk-live center">
          <div className="card__title" style={{ justifyContent: "center" }}>
            <span>
              <span className="pulse" />
              {joinNames(status.walkers_out)} out with {petName}
            </span>
          </div>
          <WalkTimer startedAt={walk.started_at} />
          {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
          <button
            type="button"
            className="btn btn--success btn--huge"
            style={{ marginTop: 18 }}
            disabled={busy}
            onClick={endWalk}
          >
            End walk
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="solo">
      <div className="card">
        {!primary ? (
          <>
            <h1 style={{ marginBottom: 12 }}>Who's walking {petName}?</h1>
            {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
            <PersonGrid people={status.people} onSelect={setPrimary} disabled={busy} />
          </>
        ) : (
          <>
            <h1 style={{ marginBottom: 12 }}>Anyone with {primary.name}?</h1>
            <PersonGrid
              people={status.people}
              selected={others}
              exclude={[primary.id]}
              onSelect={(person) =>
                setOthers((current) =>
                  current.includes(person.id)
                    ? current.filter((id) => id !== person.id)
                    : [...current, person.id],
                )
              }
              disabled={busy}
            />
            {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
            <button
              type="button"
              className="btn btn--primary btn--huge"
              style={{ marginTop: 16 }}
              disabled={busy}
              onClick={startWalk}
            >
              Start walk
            </button>
            <button
              type="button"
              className="btn btn--ghost btn--big"
              style={{ marginTop: 8 }}
              onClick={() => {
                setPrimary(null);
                setOthers([]);
              }}
            >
              Back
            </button>
          </>
        )}
      </div>
    </div>
  );
}
