/**
 * A weigh-in.
 *
 * The input is in whatever unit the household displays; the conversion to
 * kilograms happens here, at the edge, so nothing downstream ever has to ask
 * what unit a number is in.
 */

import { useState } from "react";

import { api } from "../api/client";
import type { Person, Weight, WeightUnit } from "../api/types";
import { Modal } from "./Modal";
import { PersonGrid } from "./PersonGrid";
import { useToast } from "./Toast";
import {
  fromDisplayWeight,
  fromLocalInputValue,
  toDisplayWeight,
  toLocalInputValue,
} from "../lib/format";

export function WeightEditor({
  weight,
  people,
  unit,
  timezone,
  onCancel,
  onSaved,
}: {
  weight?: Weight;
  people: Person[];
  unit: WeightUnit;
  timezone?: string;
  onCancel: () => void;
  onSaved: () => void;
}) {
  const toast = useToast();
  const [value, setValue] = useState(
    weight ? toDisplayWeight(weight.value_kg, unit).toFixed(2).replace(/\.?0+$/, "") : "",
  );
  const [personId, setPersonId] = useState<number | null>(weight?.person_id ?? null);
  const [when, setWhen] = useState(
    toLocalInputValue(weight?.occurred_at ?? new Date().toISOString(), timezone),
  );
  const [note, setNote] = useState(weight?.note ?? "");
  const [busy, setBusy] = useState(false);

  const save = async () => {
    const entered = Number(value);
    if (!Number.isFinite(entered) || entered <= 0) {
      toast("Enter a weight first", "error");
      return;
    }
    setBusy(true);
    try {
      const body = {
        value_kg: Number(fromDisplayWeight(entered, unit).toFixed(4)),
        person_id: personId,
        occurred_at: fromLocalInputValue(when, timezone),
        note,
      };
      if (weight) await api.updateWeight(weight.id, body);
      else await api.logWeight({ ...body, source: "manual" });
      toast(weight ? "Weight updated" : "Weight logged");
      onSaved();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not save", "error");
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!weight) return;
    setBusy(true);
    try {
      await api.deleteWeight(weight.id);
      toast("Weight deleted");
      onSaved();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not delete", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={weight ? "Edit weight" : "Log weight"} onClose={onCancel}>
      <div className="grid-2">
        <div className="field">
          <label className="field__label" htmlFor="weight-value">
            Weight ({unit})
          </label>
          <input
            id="weight-value"
            className="input"
            type="number"
            inputMode="decimal"
            step="0.01"
            min="0"
            value={value}
            placeholder={unit === "lb" ? "27.3" : "12.4"}
            onChange={(e) => setValue(e.target.value)}
          />
        </div>
        <div className="field">
          <label className="field__label" htmlFor="weight-when">
            When
          </label>
          <input
            id="weight-when"
            className="input"
            type="datetime-local"
            value={when}
            onChange={(e) => setWhen(e.target.value)}
          />
        </div>
      </div>

      <div className="field">
        <label className="field__label" htmlFor="weight-note">
          Note
        </label>
        <input
          id="weight-note"
          className="input"
          value={note}
          placeholder="At the vet, after breakfast…"
          onChange={(e) => setNote(e.target.value)}
        />
      </div>

      <div className="field">
        <span className="field__label">Who weighed them (optional)</span>
        <PersonGrid
          people={people}
          selected={personId ? [personId] : []}
          onSelect={(person) => setPersonId(personId === person.id ? null : person.id)}
        />
      </div>

      <div className="btn-row">
        <button type="button" className="btn btn--primary" disabled={busy} onClick={save}>
          Save
        </button>
        <button type="button" className="btn btn--ghost" onClick={onCancel}>
          Cancel
        </button>
        {weight && (
          <button type="button" className="btn btn--danger" disabled={busy} onClick={remove}>
            Delete
          </button>
        )}
      </div>
    </Modal>
  );
}
