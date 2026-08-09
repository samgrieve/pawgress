/**
 * Medications: the active list, one-tap dose logging, and per-dose photos.
 *
 * Lives on the Health page next to weight and notes — same "how's the dog
 * doing" theme, not the walk/feed leaderboard in Stats.
 */

import { useCallback, useEffect, useState } from "react";

import { api } from "../api/client";
import type { Medication, MedicationDose, Photo } from "../api/types";
import { formatDateTime } from "../lib/format";
import { MedicationEditor } from "./MedicationEditor";
import { PhotoUploader } from "./PhotoUploader";
import { useToast } from "./Toast";

type Editing = { kind: "new" } | { kind: "medication"; medication: Medication } | null;

export function MedicationsSection({ timezone }: { timezone?: string }) {
  const toast = useToast();
  const [medications, setMedications] = useState<Medication[]>([]);
  const [editing, setEditing] = useState<Editing>(null);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [historyRefresh, setHistoryRefresh] = useState(0);

  const load = useCallback(async () => {
    try {
      setMedications(await api.medications());
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not load medications", "error");
    }
  }, [toast]);

  useEffect(() => {
    void load();
  }, [load]);

  const afterChange = async () => {
    setEditing(null);
    await load();
  };

  const logDose = async (medication: Medication) => {
    try {
      await api.logMedicationDose(medication.id, {});
      toast(`Logged ${medication.name}`);
      setHistoryRefresh((n) => n + 1);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not log that dose", "error");
    }
  };

  return (
    <div className="card">
      <div className="card__title">
        <span>Medications</span>
        <button
          type="button"
          className="btn btn--ghost btn--small"
          onClick={() => setEditing(editing?.kind === "new" ? null : { kind: "new" })}
        >
          + Add medication
        </button>
      </div>

      {editing?.kind === "new" && <MedicationEditor onCancel={() => setEditing(null)} onSaved={afterChange} />}

      {medications.length === 0 && editing?.kind !== "new" && (
        <p className="muted">No medications yet.</p>
      )}

      <div className="list">
        {medications.map((medication) => (
          <div key={medication.id}>
            <div className="row">
              <span aria-hidden="true">💊</span>
              <div className="row__main">
                <div className="row__title">
                  {medication.name}
                  {medication.dosage && ` · ${medication.dosage}`}
                </div>
                <div className="row__sub">
                  {medication.schedule_times.length > 0
                    ? medication.schedule_times.join(", ")
                    : "As needed"}
                </div>
              </div>
            </div>
            <div className="btn-row" style={{ marginBottom: 10 }}>
              <button
                type="button"
                className="btn btn--success btn--small"
                onClick={() => logDose(medication)}
              >
                Log dose
              </button>
              <button
                type="button"
                className="btn btn--ghost btn--small"
                onClick={() =>
                  setEditing(
                    editing?.kind === "medication" && editing.medication.id === medication.id
                      ? null
                      : { kind: "medication", medication },
                  )
                }
              >
                Edit
              </button>
              <button
                type="button"
                className="btn btn--ghost btn--small"
                onClick={() => setExpanded(expanded === medication.id ? null : medication.id)}
              >
                {expanded === medication.id ? "Hide history" : "History"}
              </button>
            </div>

            {editing?.kind === "medication" && editing.medication.id === medication.id && (
              <MedicationEditor
                medication={editing.medication}
                onCancel={() => setEditing(null)}
                onSaved={afterChange}
              />
            )}

            {expanded === medication.id && (
              <DoseHistory medication={medication} timezone={timezone} refreshKey={historyRefresh} />
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

function DoseHistory({
  medication,
  timezone,
  refreshKey,
}: {
  medication: Medication;
  timezone?: string;
  refreshKey: number;
}) {
  const toast = useToast();
  const [doses, setDoses] = useState<MedicationDose[]>([]);
  const [photosByDose, setPhotosByDose] = useState<Record<number, Photo[]>>({});
  const [openDose, setOpenDose] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      setDoses(await api.medicationDoses(medication.id, 10));
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not load doses", "error");
    }
  }, [medication.id, toast]);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  const loadPhotos = async (doseId: number) => {
    const photos = await api.photos("medication_dose", doseId);
    setPhotosByDose((current) => ({ ...current, [doseId]: photos }));
  };

  useEffect(() => {
    if (openDose != null) void loadPhotos(openDose);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openDose]);

  const remove = async (dose: MedicationDose) => {
    try {
      await api.deleteMedicationDose(dose.id);
      toast("Dose deleted");
      await load();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not delete that dose", "error");
    }
  };

  if (doses.length === 0) return <p className="muted">No doses logged yet.</p>;

  return (
    <div className="list" style={{ marginBottom: 10 }}>
      {doses.map((dose) => (
        <div key={dose.id}>
          <button
            type="button"
            className="row"
            style={{ width: "100%", border: 0, textAlign: "left", cursor: "pointer" }}
            onClick={() => setOpenDose(openDose === dose.id ? null : dose.id)}
          >
            <div className="row__main">
              <div className="row__title">
                {formatDateTime(dose.occurred_at, timezone)}
                {dose.status !== "given" && (
                  <span className="badge badge--estimate" style={{ marginLeft: 8 }}>
                    {dose.status}
                  </span>
                )}
              </div>
              <div className="row__sub">
                {dose.person_name ? dose.person_name : "Unattributed"}
                {dose.note && ` · ${dose.note}`}
              </div>
            </div>
          </button>
          {openDose === dose.id && (
            <>
              <PhotoUploader
                attachableType="medication_dose"
                attachableId={dose.id}
                petId={dose.pet_id}
                photos={photosByDose[dose.id] ?? []}
                onChanged={() => loadPhotos(dose.id)}
              />
              <div className="btn-row" style={{ marginBottom: 10 }}>
                <button
                  type="button"
                  className="btn btn--danger btn--small"
                  onClick={() => remove(dose)}
                >
                  Delete dose
                </button>
              </div>
            </>
          )}
        </div>
      ))}
    </div>
  );
}
