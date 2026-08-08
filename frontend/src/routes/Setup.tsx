/**
 * First run.
 *
 * A stranger's `docker run` lands here, so nothing is pre-filled with another
 * family's dog. Everything set here is editable later in Settings — the point
 * is to get to a usable kiosk in under a minute.
 */

import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { useStatus } from "../api/StatusProvider";
import { api } from "../api/client";

const COMMON_TIMEZONES = [
  "Europe/London",
  "Europe/Dublin",
  "Europe/Paris",
  "Europe/Berlin",
  "Europe/Madrid",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "Australia/Sydney",
  "Pacific/Auckland",
  "UTC",
];

const PET_EMOJI = ["🐶", "🐕", "🦮", "🐩", "🐈", "🐇", "🐎", "🐾"];

function detectedTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "Europe/London";
  } catch {
    return "Europe/London";
  }
}

export function Setup() {
  const navigate = useNavigate();
  const { refresh } = useStatus();

  const [householdName, setHouseholdName] = useState("");
  const [timezone, setTimezone] = useState(detectedTimezone);
  const [petName, setPetName] = useState("");
  const [petEmoji, setPetEmoji] = useState("🐶");
  const [people, setPeople] = useState<string[]>(["", ""]);
  const [seedMilestones, setSeedMilestones] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const namedPeople = people.map((name) => name.trim()).filter(Boolean);
  const canSubmit = householdName.trim() && petName.trim() && namedPeople.length > 0;

  // The browser's zone is usually right, but a server in another region
  // shouldn't force someone to hunt through a list of 400 entries.
  const timezoneOptions = Array.from(new Set([detectedTimezone(), ...COMMON_TIMEZONES]));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.setup({
        household_name: householdName.trim(),
        timezone,
        pets: [{ name: petName.trim(), species: "dog", emoji: petEmoji }],
        people: namedPeople.map((name) => ({ name })),
        seed_milestones: seedMilestones,
      });
      await refresh();
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Setup failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="app__main" style={{ maxWidth: 640 }}>
      <div className="page-head">
        <img src="/brand/pawgress-lockup-horizontal.svg" alt="Welcome to Pawgress" style={{ height: 48 }} />
      </div>

      <form onSubmit={submit}>
        <div className="card">
          <div className="card__title">
            <span>Your household</span>
          </div>
          <div className="field">
            <label className="field__label" htmlFor="household">
              Household name
            </label>
            <input
              id="household"
              className="input"
              value={householdName}
              onChange={(event) => setHouseholdName(event.target.value)}
              placeholder="The Smiths"
              autoFocus
            />
          </div>
          <div className="field">
            <label className="field__label" htmlFor="timezone">
              Timezone
            </label>
            <select
              id="timezone"
              className="select"
              value={timezone}
              onChange={(event) => setTimezone(event.target.value)}
            >
              {timezoneOptions.map((zone) => (
                <option key={zone} value={zone}>
                  {zone}
                </option>
              ))}
            </select>
            <span className="field__hint">
              Days, weeks and the morning/evening meal split are all worked out in this zone.
            </span>
          </div>
        </div>

        <div className="card">
          <div className="card__title">
            <span>Your pet</span>
          </div>
          <div className="field">
            <label className="field__label" htmlFor="pet">
              Name
            </label>
            <input
              id="pet"
              className="input"
              value={petName}
              onChange={(event) => setPetName(event.target.value)}
              placeholder="Bruce"
            />
          </div>
          <div className="btn-row">
            {PET_EMOJI.map((emoji) => (
              <button
                key={emoji}
                type="button"
                className="btn"
                aria-pressed={petEmoji === emoji}
                style={{
                  fontSize: "1.5rem",
                  borderColor: petEmoji === emoji ? "var(--accent)" : undefined,
                }}
                onClick={() => setPetEmoji(emoji)}
              >
                {emoji}
              </button>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="card__title">
            <span>Who looks after them?</span>
          </div>
          {people.map((name, index) => (
            <div className="field" key={index}>
              <input
                className="input"
                value={name}
                onChange={(event) =>
                  setPeople((current) =>
                    current.map((item, position) =>
                      position === index ? event.target.value : item,
                    ),
                  )
                }
                placeholder={`Person ${index + 1}`}
              />
            </div>
          ))}
          <button
            type="button"
            className="btn btn--ghost"
            onClick={() => setPeople((current) => [...current, ""])}
          >
            + Add another
          </button>
          <p className="field__hint" style={{ marginTop: 10 }}>
            No passwords or accounts — everyone just taps their name.
          </p>
        </div>

        <div className="card">
          <label className="switch">
            <input
              type="checkbox"
              checked={seedMilestones}
              onChange={(event) => setSeedMilestones(event.target.checked)}
            />
            <span>
              Add the starter milestones
              <br />
              <span className="field__hint">
                Distance landmarks to aim for — a marathon, the Pennine Way, Land's End to John
                o' Groats. Editable later.
              </span>
            </span>
          </label>
        </div>

        {error && <p style={{ color: "var(--danger)" }}>{error}</p>}

        <button type="submit" className="btn btn--primary btn--huge" disabled={busy || !canSubmit}>
          {busy ? "Setting up…" : "Get started"}
        </button>
      </form>
    </div>
  );
}
