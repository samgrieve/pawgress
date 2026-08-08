/**
 * Tagging a note.
 *
 * Three ways in, deliberately: attached tags show as removable chips, the
 * household's existing tags are offered as one-tap suggestions, and anything
 * else can be typed with autocomplete over what's been used before. Typing is
 * the escape hatch, not the main path — the whole app avoids making you type
 * on a tablet.
 *
 * Matching is done on a slug so "Left Ear" finds "left-ear", the same fold the
 * backend applies when it stores the tag.
 */

import { useMemo, useState } from "react";

import type { HealthTag } from "../api/types";

/** Mirrors `slugify` in app/services/health.py. */
function slugify(raw: string): string {
  return raw
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .join("-")
    .replace(/[^a-z0-9-]/g, "")
    .replace(/-{2,}/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 48);
}

const MAX_SUGGESTIONS = 6;

export function TagInput({
  value,
  known,
  onChange,
}: {
  value: string[];
  known: HealthTag[];
  onChange: (tags: string[]) => void;
}) {
  const [draft, setDraft] = useState("");

  const attached = useMemo(() => new Set(value.map(slugify)), [value]);

  const add = (label: string) => {
    const slug = slugify(label);
    if (!slug || attached.has(slug)) {
      setDraft("");
      return;
    }
    onChange([...value, label.trim()]);
    setDraft("");
  };

  const remove = (label: string) => onChange(value.filter((item) => item !== label));

  // One-tap chips: the starter set plus anything the household actually uses,
  // most-used first, minus what's already on this note.
  const chips = known
    .filter((tag) => tag.is_suggested || tag.note_count > 0)
    .filter((tag) => !attached.has(tag.slug))
    .slice(0, 12);

  const matches = draft.trim()
    ? known
        .filter((tag) => tag.slug.includes(slugify(draft)) && !attached.has(tag.slug))
        .slice(0, MAX_SUGGESTIONS)
    : [];

  return (
    <div className="field">
      <span className="field__label">Tags</span>

      {value.length > 0 && (
        <div className="chips" style={{ marginBottom: 8 }}>
          {value.map((label) => (
            <span className="tag" key={label}>
              {label}
              <button
                type="button"
                className="tag__remove"
                aria-label={`Remove ${label}`}
                onClick={() => remove(label)}
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}

      <div className="suggest">
        <input
          className="input"
          value={draft}
          placeholder="Type a tag, or tap one below"
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") {
              e.preventDefault();
              add(draft);
            } else if (e.key === "Backspace" && !draft && value.length > 0) {
              remove(value[value.length - 1]);
            }
          }}
        />
        {matches.length > 0 && (
          <ul className="suggest__list">
            {matches.map((tag) => (
              <li key={tag.id}>
                <button type="button" className="suggest__item" onClick={() => add(tag.label)}>
                  <span>{tag.label}</span>
                  <span className="faint">{tag.note_count || ""}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {chips.length > 0 && (
        <div className="chips" style={{ marginTop: 8 }}>
          {chips.map((tag) => (
            <button
              key={tag.id}
              type="button"
              className="chip chip--small"
              onClick={() => add(tag.label)}
            >
              + {tag.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
