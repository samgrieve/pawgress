/**
 * A medication's definition: what it is, how much, and when.
 *
 * Separate from logging a dose (see `Health.tsx`'s medications section) the
 * same way `Medication` is separate from `MedicationDose` on the backend —
 * this is the recurring rule, not an event.
 */

import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { Medication, Photo } from "../api/types";
import { Modal } from "./Modal";
import { PhotoUploader } from "./PhotoUploader";
import { useToast } from "./Toast";

export function MedicationEditor({
  medication,
  onCancel,
  onSaved,
}: {
  medication?: Medication;
  onCancel: () => void;
  onSaved: () => void;
}) {
  const toast = useToast();
  const [name, setName] = useState(medication?.name ?? "");
  const [dosage, setDosage] = useState(medication?.dosage ?? "");
  const [instructions, setInstructions] = useState(medication?.instructions ?? "");
  const [scheduleTimes, setScheduleTimes] = useState<string[]>(medication?.schedule_times ?? []);
  const [newTime, setNewTime] = useState("08:00");
  const [prescribingVet, setPrescribingVet] = useState(medication?.prescribing_vet ?? "");
  const [ongoing, setOngoing] = useState(medication?.end_date == null);
  const [endDate, setEndDate] = useState(medication?.end_date ?? "");
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [busy, setBusy] = useState(false);

  const loadPhotos = async () => {
    if (!medication) return;
    setPhotos(await api.photos("medication", medication.id));
  };

  useEffect(() => {
    void loadPhotos();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [medication?.id]);

  const addTime = () => {
    if (!newTime || scheduleTimes.includes(newTime)) return;
    setScheduleTimes([...scheduleTimes, newTime].sort());
  };

  const removeTime = (time: string) => setScheduleTimes(scheduleTimes.filter((t) => t !== time));

  const save = async () => {
    if (!name.trim()) {
      toast("Give it a name first", "error");
      return;
    }
    setBusy(true);
    try {
      if (medication) {
        const wasOngoing = medication.end_date == null;
        await api.updateMedication(medication.id, {
          name,
          dosage,
          instructions,
          schedule_times: scheduleTimes,
          prescribing_vet: prescribingVet,
          ...(ongoing && !wasOngoing ? { reopen: true } : {}),
          ...(!ongoing && endDate ? { end_date: endDate } : {}),
        });
      } else {
        await api.createMedication({
          name,
          dosage,
          instructions,
          schedule_times: scheduleTimes,
          prescribing_vet: prescribingVet,
          ...(!ongoing && endDate ? { end_date: endDate } : {}),
        });
      }
      toast(medication ? "Medication updated" : "Medication added");
      onSaved();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not save", "error");
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!medication) return;
    setBusy(true);
    try {
      await api.deleteMedication(medication.id);
      toast("Medication deleted");
      onSaved();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not delete", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={medication ? "Edit medication" : "Add medication"} onClose={onCancel}>
      <div className="field">
        <label className="field__label" htmlFor="med-name">
          Name
        </label>
        <input
          id="med-name"
          className="input"
          value={name}
          placeholder="Apoquel"
          onChange={(e) => setName(e.target.value)}
        />
      </div>

      <div className="grid-2">
        <div className="field">
          <label className="field__label" htmlFor="med-dosage">
            Dosage
          </label>
          <input
            id="med-dosage"
            className="input"
            value={dosage}
            placeholder="16mg"
            onChange={(e) => setDosage(e.target.value)}
          />
        </div>
        <div className="field">
          <label className="field__label" htmlFor="med-vet">
            Prescribing vet
          </label>
          <input
            id="med-vet"
            className="input"
            value={prescribingVet}
            onChange={(e) => setPrescribingVet(e.target.value)}
          />
        </div>
      </div>

      <div className="field">
        <label className="field__label" htmlFor="med-instructions">
          Instructions
        </label>
        <textarea
          id="med-instructions"
          className="input"
          rows={2}
          value={instructions}
          placeholder="With food, morning and evening"
          onChange={(e) => setInstructions(e.target.value)}
        />
      </div>

      <div className="field">
        <span className="field__label">Reminder times</span>
        {scheduleTimes.length > 0 && (
          <div className="chips" style={{ marginBottom: 8 }}>
            {scheduleTimes.map((time) => (
              <span className="tag" key={time}>
                {time}
                <button
                  type="button"
                  className="tag__remove"
                  aria-label={`Remove ${time}`}
                  onClick={() => removeTime(time)}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        )}
        <div className="btn-row">
          <input
            className="input"
            type="time"
            value={newTime}
            onChange={(e) => setNewTime(e.target.value)}
          />
          <button type="button" className="btn btn--small" onClick={addTime}>
            + Add time
          </button>
        </div>
        <span className="field__hint">
          Leave empty for an as-needed medication with no reminders.
        </span>
      </div>

      <label className="switch">
        <input type="checkbox" checked={ongoing} onChange={(e) => setOngoing(e.target.checked)} />
        <span>Ongoing</span>
      </label>
      {!ongoing && (
        <div className="field">
          <label className="field__label" htmlFor="med-end-date">
            End date
          </label>
          <input
            id="med-end-date"
            className="input"
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
          />
        </div>
      )}

      {medication && (
        <PhotoUploader
          attachableType="medication"
          attachableId={medication.id}
          petId={medication.pet_id}
          photos={photos}
          onChanged={loadPhotos}
        />
      )}

      <div className="btn-row">
        <button type="button" className="btn btn--primary" disabled={busy} onClick={save}>
          Save
        </button>
        <button type="button" className="btn btn--ghost" onClick={onCancel}>
          Cancel
        </button>
        {medication && (
          <button type="button" className="btn btn--danger" disabled={busy} onClick={remove}>
            Delete
          </button>
        )}
      </div>
    </Modal>
  );
}
