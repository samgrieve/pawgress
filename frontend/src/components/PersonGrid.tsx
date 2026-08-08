/**
 * The "who?" control.
 *
 * One large button per family member, used identically for feeds, walk
 * starters and the "anyone else coming?" step — the same muscle memory
 * everywhere. Supports single-tap select and multi-select.
 */

import type { Person } from "../api/types";

interface Props {
  people: Person[];
  /** Currently selected ids. Single-select passes at most one. */
  selected?: number[];
  onSelect: (person: Person) => void;
  disabled?: boolean;
  /** Ids to hide — used to keep the primary walker out of the "also" list. */
  exclude?: number[];
}

export function PersonGrid({ people, selected = [], onSelect, disabled, exclude = [] }: Props) {
  const visible = people.filter((person) => !exclude.includes(person.id));

  if (visible.length === 0) {
    return <p className="muted">Nobody to choose from — add people in Settings.</p>;
  }

  return (
    <div className="people">
      {visible.map((person) => {
        const isSelected = selected.includes(person.id);
        return (
          <button
            key={person.id}
            type="button"
            className="person"
            aria-pressed={isSelected}
            disabled={disabled}
            onClick={() => onSelect(person)}
          >
            {isSelected && <span className="person__check">✓</span>}
            {person.emoji ? (
              <span className="person__emoji">{person.emoji}</span>
            ) : (
              <span className="person__dot" style={{ background: person.colour }} />
            )}
            {person.name}
          </button>
        );
      })}
    </div>
  );
}
