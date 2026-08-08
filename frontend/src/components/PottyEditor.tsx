/**
 * The detail behind a one-tap potty log.
 *
 * Lives here rather than inside a route because three surfaces open it: the
 * kiosk ("Add detail" on the toast), History, and a correction after the fact.
 * Same inline-card shape as the feed and walk editors — no modal.
 */

import { useState } from "react";

import { api } from "../api/client";
import type { Person, PottyEvent, PottyKind } from "../api/types";
import { PersonGrid } from "./PersonGrid";
import { useToast } from "./Toast";
import { fromLocalInputValue, toLocalInputValue } from "../lib/format";

export const POTTY_KINDS: { value: PottyKind; label: string; icon: string }[] = [
  { value: "pee", label: "Pee", icon: "💧" },
  { value: "poo", label: "Poo", icon: "💩" },
  { value: "both", label: "Both", icon: "💧💩" },
];

/**
 * The Purina faecal scoring system — the one a vet recognises. Labelled, not
 * just numbered, because "4" means nothing to anyone at 7am.
 */
export const STOOL_SCALE: { value: number; label: string }[] = [
  { value: 1, label: "Hard pellets" },
  { value: 2, label: "Firm, segmented" },
  { value: 3, label: "Log, moist" },
  { value: 4, label: "Very moist log" },
  { value: 5, label: "Very moist, shapeless" },
  { value: 6, label: "Mushy piles" },
  { value: 7, label: "Watery" },
];

export function PottyEditor({
  event,
  people,
  timezone,
  onCancel,
  onSaved,
}: {
  event?: PottyEvent;
  people: Person[];
  timezone?: string;
  onCancel: () => void;
  onSaved: () => void;
}) {
  const toast = useToast();
  const [kind, setKind] = useState<PottyKind>(event?.kind ?? "pee");
  const [personId, setPersonId] = useState<number | null>(event?.person_id ?? null);
  const [when, setWhen] = useState(
    toLocalInputValue(event?.occurred_at ?? new Date().toISOString(), timezone),
  );
  const [consistency, setConsistency] = useState<number | null>(event?.consistency ?? null);
  const [wasAccident, setWasAccident] = useState(event?.was_accident ?? false);
  const [note, setNote] = useState(event?.note ?? "");
  const [busy, setBusy] = useState(false);

  const scoreable = kind !== "pee";

  const save = async () => {
    setBusy(true);
    try {
      const body = {
        kind,
        person_id: personId,
        occurred_at: fromLocalInputValue(when, timezone),
        // A pee has nothing to score; the backend drops it anyway, but sending
        // a stale number would make the form lie about what was saved.
        consistency: scoreable ? consistency : null,
        was_accident: wasAccident,
        note,
      };
      if (event) await api.updatePotty(event.id, body);
      else await api.logPotty({ ...body, source: "manual", confirm: true });
      toast(event ? "Updated" : "Added");
      onSaved();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not save", "error");
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!event) return;
    setBusy(true);
    try {
      await api.deletePotty(event.id);
      toast("Deleted");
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
        <span className="field__label">What was it</span>
        <div className="chips">
          {POTTY_KINDS.map((option) => (
            <button
              key={option.value}
              type="button"
              className="chip"
              aria-pressed={kind === option.value}
              onClick={() => setKind(option.value)}
            >
              {option.icon} {option.label}
            </button>
          ))}
        </div>
      </div>

      <div className="field">
        <label className="field__label" htmlFor="potty-when">
          When
        </label>
        <input
          id="potty-when"
          className="input"
          type="datetime-local"
          value={when}
          onChange={(e) => setWhen(e.target.value)}
        />
      </div>

      {scoreable && (
        <div className="field">
          <span className="field__label">Consistency</span>
          <div className="chips chips--scroll">
            {STOOL_SCALE.map((option) => (
              <button
                key={option.value}
                type="button"
                className="chip"
                title={option.label}
                aria-pressed={consistency === option.value}
                onClick={() =>
                  setConsistency(consistency === option.value ? null : option.value)
                }
              >
                {option.value}
              </button>
            ))}
          </div>
          <span className="field__hint">
            {consistency
              ? `${consistency} — ${STOOL_SCALE[consistency - 1].label}`
              : "Purina scale, 1 hard to 7 watery. Optional — tap again to clear."}
          </span>
        </div>
      )}

      <label className="switch">
        <input
          type="checkbox"
          checked={wasAccident}
          onChange={(e) => setWasAccident(e.target.checked)}
        />
        <span>
          It happened indoors
          <br />
          <span className="field__hint">Counted separately, so you can see accidents dropping.</span>
        </span>
      </label>

      <div className="field">
        <span className="field__label">Who noticed (optional)</span>
        <PersonGrid
          people={people}
          selected={personId ? [personId] : []}
          onSelect={(person) => setPersonId(personId === person.id ? null : person.id)}
        />
      </div>

      <div className="field">
        <label className="field__label" htmlFor="potty-note">
          Note
        </label>
        <input
          id="potty-note"
          className="input"
          value={note}
          placeholder="Anything worth remembering"
          onChange={(e) => setNote(e.target.value)}
        />
      </div>

      <div className="btn-row">
        <button type="button" className="btn btn--primary" disabled={busy} onClick={save}>
          Save
        </button>
        <button type="button" className="btn btn--ghost" onClick={onCancel}>
          Cancel
        </button>
        {event && (
          <button type="button" className="btn btn--danger" disabled={busy} onClick={remove}>
            Delete
          </button>
        )}
      </div>
    </div>
  );
}
