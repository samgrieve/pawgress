/**
 * Writing down something you noticed.
 *
 * The one field that has to be quick is the body — you're typing it because
 * the dog just did something odd and you want it recorded before you forget.
 * Everything else has a sensible default: now, symptom, nobody, no tags.
 */

import { useState } from "react";

import { api } from "../api/client";
import type { HealthNote, HealthNoteKind, HealthTag, Person } from "../api/types";
import { Modal } from "./Modal";
import { PersonGrid } from "./PersonGrid";
import { TagInput } from "./TagInput";
import { useToast } from "./Toast";
import { fromLocalInputValue, toLocalInputValue } from "../lib/format";

export const NOTE_KINDS: { value: HealthNoteKind; label: string; icon: string }[] = [
  { value: "symptom", label: "Symptom", icon: "🩺" },
  { value: "behaviour", label: "Behaviour", icon: "🐾" },
  { value: "incident", label: "Incident", icon: "⚠️" },
  { value: "vet", label: "Vet", icon: "🏥" },
  { value: "other", label: "Other", icon: "📝" },
];

export function HealthNoteEditor({
  note,
  people,
  tags,
  timezone,
  onCancel,
  onSaved,
}: {
  note?: HealthNote;
  people: Person[];
  tags: HealthTag[];
  timezone?: string;
  onCancel: () => void;
  onSaved: () => void;
}) {
  const toast = useToast();
  const [kind, setKind] = useState<HealthNoteKind>(note?.kind ?? "symptom");
  const [body, setBody] = useState(note?.body ?? "");
  const [personId, setPersonId] = useState<number | null>(note?.person_id ?? null);
  const [noteTags, setNoteTags] = useState<string[]>(note?.tags ?? []);
  const [when, setWhen] = useState(
    toLocalInputValue(note?.occurred_at ?? new Date().toISOString(), timezone),
  );
  const [resolved, setResolved] = useState(note?.resolved_at != null);
  const [busy, setBusy] = useState(false);

  const save = async () => {
    if (!body.trim()) {
      toast("Write something first", "error");
      return;
    }
    setBusy(true);
    try {
      const occurredAt = fromLocalInputValue(when, timezone);
      if (note) {
        const wasResolved = note.resolved_at != null;
        await api.updateHealthNote(note.id, {
          kind,
          body,
          person_id: personId,
          occurred_at: occurredAt,
          tags: noteTags,
          // Only send a resolution when it actually changed, so editing the
          // body of a note resolved last week doesn't restamp its end date.
          ...(resolved && !wasResolved ? { resolved_at: new Date().toISOString() } : {}),
          ...(!resolved && wasResolved ? { reopen: true } : {}),
        });
      } else {
        await api.logHealthNote({
          kind,
          body,
          person_id: personId,
          occurred_at: occurredAt,
          tags: noteTags,
          ...(resolved ? { resolved_at: new Date().toISOString() } : {}),
          source: "manual",
        });
      }
      toast(note ? "Note updated" : "Note added");
      onSaved();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not save", "error");
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!note) return;
    setBusy(true);
    try {
      await api.deleteHealthNote(note.id);
      toast("Note deleted");
      onSaved();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not delete", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={note ? "Edit note" : "Add note"} onClose={onCancel}>
      <div className="field">
        <span className="field__label">What kind</span>
        <div className="chips">
          {NOTE_KINDS.map((option) => (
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
        <label className="field__label" htmlFor="note-body">
          What happened
        </label>
        <textarea
          id="note-body"
          className="input"
          rows={3}
          value={body}
          placeholder="Limping on the back left after the park"
          onChange={(e) => setBody(e.target.value)}
        />
      </div>

      <TagInput value={noteTags} known={tags} onChange={setNoteTags} />

      <div className="field">
        <label className="field__label" htmlFor="note-when">
          When it started
        </label>
        <input
          id="note-when"
          className="input"
          type="datetime-local"
          value={when}
          onChange={(e) => setWhen(e.target.value)}
        />
      </div>

      <label className="switch">
        <input type="checkbox" checked={resolved} onChange={(e) => setResolved(e.target.checked)} />
        <span>
          This has resolved
          <br />
          <span className="field__hint">
            Unresolved notes stay on the health page with a running day count.
          </span>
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

      <div className="btn-row">
        <button type="button" className="btn btn--primary" disabled={busy} onClick={save}>
          Save
        </button>
        <button type="button" className="btn btn--ghost" onClick={onCancel}>
          Cancel
        </button>
        {note && (
          <button type="button" className="btn btn--danger" disabled={busy} onClick={remove}>
            Delete
          </button>
        )}
      </div>
    </Modal>
  );
}
