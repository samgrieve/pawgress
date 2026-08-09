/**
 * Weight, symptoms, behaviour and the potty pattern.
 *
 * This page exists to answer the question a vet actually asks — *how long has
 * it been like this?* — so the running day count on an unresolved note is the
 * biggest number on the screen, above the charts and above the history.
 *
 * It's separate from Stats deliberately. Stats is the leaderboard: who walked
 * furthest, who fed them, who holds the record. None of that is about the dog
 * being well, and mixing the two would make both worse.
 */

import { useCallback, useEffect, useState } from "react";

import { useStatus } from "../api/StatusProvider";
import { api } from "../api/client";
import type {
  HealthNote,
  HealthNoteKind,
  HealthTag,
  PottySummary,
  WeightSeries,
} from "../api/types";
import { DayBars } from "../components/DayBars";
import { HealthNoteEditor, NOTE_KINDS } from "../components/HealthNoteEditor";
import { MedicationsSection } from "../components/MedicationsSection";
import { Sparkline } from "../components/Sparkline";
import { useToast } from "../components/Toast";
import { WeightEditor } from "../components/WeightEditor";
import {
  formatDate,
  formatDaysSince,
  formatWeight,
  formatWeightDelta,
} from "../lib/format";

type Editing = { kind: "note"; note: HealthNote } | { kind: "new-note" } | { kind: "new-weight" } | null;

export function Health() {
  const { status, refresh } = useStatus();
  const toast = useToast();
  const [series, setSeries] = useState<WeightSeries | null>(null);
  const [summary, setSummary] = useState<PottySummary | null>(null);
  const [notes, setNotes] = useState<HealthNote[]>([]);
  const [tags, setTags] = useState<HealthTag[]>([]);
  const [kindFilter, setKindFilter] = useState<HealthNoteKind | null>(null);
  const [tagFilter, setTagFilter] = useState<string | null>(null);
  const [editing, setEditing] = useState<Editing>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [weightSeries, pottySummary, noteList, tagList] = await Promise.all([
        api.weightSeries(),
        api.pottySummary(14),
        api.healthNotes({ kind: kindFilter ?? undefined, tag: tagFilter ?? undefined }),
        api.healthTags(),
      ]);
      setSeries(weightSeries);
      setSummary(pottySummary);
      setNotes(noteList);
      setTags(tagList);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not load health", "error");
    } finally {
      setLoading(false);
    }
  }, [toast, kindFilter, tagFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!status) return null;
  const timezone = status.timezone;
  const unit = status.weight_unit;

  const afterChange = async () => {
    setEditing(null);
    await Promise.all([load(), refresh()]);
  };

  const resolve = async (note: HealthNote) => {
    try {
      await api.updateHealthNote(note.id, { resolved_at: new Date().toISOString() });
      toast(`Resolved after ${formatDaysSince(note.occurred_at, timezone)}`);
      await afterChange();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not resolve that", "error");
    }
  };

  // Filtering happens server-side, so "still going" is computed from the
  // unfiltered set only when no filter is applied — otherwise it would
  // silently hide open notes that don't match.
  const open = notes.filter((note) => note.resolved_at == null);
  const usedTags = tags.filter((tag) => tag.note_count > 0);

  return (
    <>
      <div className="page-head">
        <h1>Health</h1>
        {status.open_health_notes > 0 && (
          <span className="badge badge--estimate">
            {status.open_health_notes} still going
          </span>
        )}
      </div>

      {/* ------------------------------------------------------------ weight */}
      <div className="card">
        <div className="card__title">
          <span>Weight</span>
          <button
            type="button"
            className="btn btn--ghost btn--small"
            onClick={() =>
              setEditing(editing?.kind === "new-weight" ? null : { kind: "new-weight" })
            }
          >
            + Log weight
          </button>
        </div>

        {series && series.points.length > 0 ? (
          <>
            <div className="weight-now">
              <span className="weight-now__value">
                {formatWeight(series.latest?.value_kg, unit)}
              </span>
              {series.change_kg != null && (
                <span className={series.change_kg >= 0 ? "delta--up" : "delta--down"}>
                  {formatWeightDelta(series.change_kg, unit)} since last
                </span>
              )}
              {series.change_kg_30d != null && (
                <span className="muted">
                  {formatWeightDelta(series.change_kg_30d, unit)} in 30 days
                </span>
              )}
            </div>
            <div style={{ marginTop: 12 }}>
              <Sparkline
                points={series.points.map((point) => ({
                  at: point.occurred_at,
                  value: point.value_kg,
                }))}
                label={`Weight trend, ${series.points.length} readings`}
                formatValue={(value) => formatWeight(value, unit)}
              />
            </div>
            <p className="chart__caption">
              {series.points.length} {series.points.length === 1 ? "reading" : "readings"}, from{" "}
              {formatDate(series.points[0].occurred_at, timezone)} to{" "}
              {formatDate(series.points[series.points.length - 1].occurred_at, timezone)}.
            </p>
          </>
        ) : (
          <p className="muted">No weigh-ins yet. Log one and the trend starts here.</p>
        )}

        {editing?.kind === "new-weight" && (
          <WeightEditor
            people={status.people}
            unit={unit}
            timezone={timezone}
            onCancel={() => setEditing(null)}
            onSaved={afterChange}
          />
        )}
      </div>

      {/* ------------------------------------------------------- medications */}
      <MedicationsSection timezone={timezone} />

      {/* -------------------------------------------------------- still going */}
      {open.length > 0 && (
        <div className="card">
          <div className="card__title">
            <span>Still going</span>
          </div>
          <div className="list">
            {open.map((note) => (
              <div key={`open-${note.id}`}>
                <div className="row">
                  <span aria-hidden="true">{noteIcon(note.kind)}</span>
                  <div className="row__main">
                    <div className="row__title">{note.body}</div>
                    <div className="row__sub">
                      since {formatDate(note.occurred_at, timezone)}
                      {note.tags.length > 0 && ` · ${note.tags.join(", ")}`}
                    </div>
                  </div>
                  <span className="since">
                    <span className="since__value">
                      {formatDaysSince(note.occurred_at, timezone)}
                    </span>
                    <br />
                    <span className="since__label">so far</span>
                  </span>
                </div>
                <div className="btn-row" style={{ marginBottom: 10 }}>
                  <button
                    type="button"
                    className="btn btn--success btn--small"
                    onClick={() => resolve(note)}
                  >
                    Mark resolved
                  </button>
                  <button
                    type="button"
                    className="btn btn--ghost btn--small"
                    onClick={() =>
                      setEditing(
                        editing?.kind === "note" && editing.note.id === note.id
                          ? null
                          : { kind: "note", note },
                      )
                    }
                  >
                    Edit
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ------------------------------------------------------------- potty */}
      {summary && (
        <div className="card">
          <div className="card__title">
            <span>Potty — last 14 days</span>
            <span>{summary.per_day} a day</span>
          </div>
          {summary.total === 0 ? (
            <p className="muted">Nothing logged in the last fortnight.</p>
          ) : (
            <>
              <DayBars days={summary.days} timezone={timezone} />
              <p className="chart__caption">
                {summary.total} {summary.total === 1 ? "trip" : "trips"}
                {summary.accidents > 0
                  ? `, ${summary.accidents} indoors (marked in red)`
                  : ", none indoors"}
                . <span className="faint">Blue is pees, amber is poos.</span>
              </p>
            </>
          )}
        </div>
      )}

      {/* ------------------------------------------------------------- notes */}
      <div className="card">
        <div className="card__title">
          <span>Notes &amp; incidents</span>
          <button
            type="button"
            className="btn btn--ghost btn--small"
            onClick={() => setEditing(editing?.kind === "new-note" ? null : { kind: "new-note" })}
          >
            + Add note
          </button>
        </div>

        <div className="chips">
          <button
            type="button"
            className="chip chip--small"
            aria-pressed={kindFilter === null}
            onClick={() => setKindFilter(null)}
          >
            All
          </button>
          {NOTE_KINDS.map((option) => (
            <button
              key={option.value}
              type="button"
              className="chip chip--small"
              aria-pressed={kindFilter === option.value}
              onClick={() => setKindFilter(kindFilter === option.value ? null : option.value)}
            >
              {option.icon} {option.label}
            </button>
          ))}
        </div>

        {usedTags.length > 0 && (
          <div className="chips" style={{ marginTop: 8 }}>
            {usedTags.map((tag) => (
              <button
                key={tag.id}
                type="button"
                className="chip chip--small"
                aria-pressed={tagFilter === tag.slug}
                onClick={() => setTagFilter(tagFilter === tag.slug ? null : tag.slug)}
              >
                {tag.label} <span className="faint">{tag.note_count}</span>
              </button>
            ))}
          </div>
        )}

        {editing?.kind === "new-note" && (
          <HealthNoteEditor
            people={status.people}
            tags={tags}
            timezone={timezone}
            onCancel={() => setEditing(null)}
            onSaved={afterChange}
          />
        )}

        {loading && <p className="muted">Loading…</p>}
        {!loading && notes.length === 0 && (
          <p className="muted" style={{ marginTop: 12 }}>
            {kindFilter || tagFilter
              ? "Nothing matches that filter."
              : "Nothing noted yet. Anything odd — a limp, a skipped meal, barking at nothing — is worth writing down."}
          </p>
        )}

        <div className="list">
          {notes.map((note) => (
            <div key={note.id}>
              <button
                type="button"
                className="row"
                style={{ width: "100%", border: 0, textAlign: "left", cursor: "pointer" }}
                onClick={() =>
                  setEditing(
                    editing?.kind === "note" && editing.note.id === note.id
                      ? null
                      : { kind: "note", note },
                  )
                }
              >
                <span aria-hidden="true">{noteIcon(note.kind)}</span>
                <div className="row__main">
                  <div className="row__title">
                    {note.body}
                    {note.resolved_at == null && (
                      <span className="badge badge--estimate" style={{ marginLeft: 8 }}>
                        still going
                      </span>
                    )}
                  </div>
                  <div className="row__sub">
                    {formatDate(note.occurred_at, timezone)}
                    {note.person_name ? ` · ${note.person_name}` : ""}
                    {note.edited_at ? " · edited" : ""}
                    {note.tags.length > 0 && (
                      <>
                        {" · "}
                        {note.tags.map((tag) => (
                          <span className="tag tag--static" key={tag} style={{ marginRight: 4 }}>
                            {tag}
                          </span>
                        ))}
                      </>
                    )}
                  </div>
                </div>
              </button>
              {editing?.kind === "note" && editing.note.id === note.id && (
                <HealthNoteEditor
                  note={editing.note}
                  people={status.people}
                  tags={tags}
                  timezone={timezone}
                  onCancel={() => setEditing(null)}
                  onSaved={afterChange}
                />
              )}
            </div>
          ))}
        </div>
      </div>
    </>
  );
}

const noteIcon = (kind: HealthNoteKind) =>
  NOTE_KINDS.find((option) => option.value === kind)?.icon ?? "📝";
