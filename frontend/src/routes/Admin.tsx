/**
 * Settings.
 *
 * Everything that would otherwise be hardcoded lives here, which is what makes
 * the same image useful to a household that isn't this one: people, pets,
 * timings, milestones, notification channel and the Home Assistant hooks.
 *
 * Stored secrets come back masked and are sent back masked unless retyped, so
 * changing a URL never means re-entering a token.
 */

import { useCallback, useEffect, useState } from "react";

import { useStatus } from "../api/StatusProvider";
import { api } from "../api/client";
import type { HealthTag, Milestone, Person, Settings } from "../api/types";
import { useToast } from "../components/Toast";

const CHANNELS = [
  { value: "null", label: "None" },
  { value: "homeassistant", label: "Home Assistant" },
  { value: "ntfy", label: "ntfy" },
  { value: "pushover", label: "Pushover" },
  { value: "webhook", label: "Generic webhook" },
];

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export function Admin() {
  const { status, refresh } = useStatus();
  const toast = useToast();
  const [settings, setSettings] = useState<Settings | null>(null);
  const [people, setPeople] = useState<Person[]>([]);
  const [milestones, setMilestones] = useState<Milestone[]>([]);
  const [tags, setTags] = useState<HealthTag[]>([]);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [nextSettings, nextPeople, nextMilestones, nextTags] = await Promise.all([
        api.settings(),
        api.people(true),
        api.milestones(),
        api.healthTags(),
      ]);
      setSettings(nextSettings);
      setPeople(nextPeople);
      setMilestones(nextMilestones);
      setTags(nextTags);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not load settings", "error");
    }
  }, [toast]);

  useEffect(() => {
    void load();
  }, [load]);

  const save = async (changes: Partial<Settings>) => {
    setBusy(true);
    try {
      setSettings(await api.updateSettings(changes));
      toast("Saved");
      await refresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not save", "error");
    } finally {
      setBusy(false);
    }
  };

  if (!settings || !status) return <p className="muted">Loading…</p>;

  return (
    <>
      <div className="page-head">
        <h1>Settings</h1>
      </div>

      <PeopleSection people={people} onChanged={load} />
      <PetSection onChanged={load} />

      <div className="card">
        <div className="card__title">
          <span>Routine</span>
        </div>
        <NumberField
          label="Walks a day to aim for"
          hint="The evening reminder only fires below this."
          value={settings.daily_walk_target}
          onSave={(value) => save({ daily_walk_target: value })}
          disabled={busy}
        />
        <NumberField
          label="Morning/evening cutoff (hour)"
          hint="Feeds logged before this hour count as the morning meal."
          value={settings.feed_cutoff_hour}
          min={0}
          max={23}
          onSave={(value) => save({ feed_cutoff_hour: value })}
          disabled={busy}
        />
        <div className="field">
          <label className="field__label" htmlFor="timezone">
            Timezone
          </label>
          <input
            id="timezone"
            className="input"
            defaultValue={settings.timezone}
            onBlur={(event) =>
              event.target.value !== settings.timezone && save({ timezone: event.target.value })
            }
          />
          <span className="field__hint">
            Currently {settings.timezone}. Day, week and month boundaries all follow it.
          </span>
        </div>
        <div className="field">
          <label className="field__label" htmlFor="weight-unit">
            Weight unit
          </label>
          <select
            id="weight-unit"
            className="select"
            value={settings.weight_unit}
            onChange={(event) => save({ weight_unit: event.target.value as Settings["weight_unit"] })}
          >
            <option value="kg">Kilograms</option>
            <option value="lb">Pounds</option>
          </select>
          <span className="field__hint">
            Display only — weigh-ins are always stored in kilograms, so switching this never
            changes a recorded number.
          </span>
        </div>
      </div>

      <div className="card">
        <div className="card__title">
          <span>Unfinished walks</span>
        </div>
        <p className="field__hint" style={{ marginTop: 0 }}>
          If nobody taps to end a walk, Pawgress asks whether the dog is still out, then closes
          it at an estimate rather than logging the whole elapsed time. Estimated walks never set
          records.
        </p>
        <NumberField
          label="Ask after (minutes)"
          value={settings.walk_checkin_after_mins}
          onSave={(value) => save({ walk_checkin_after_mins: value })}
          disabled={busy}
        />
        <NumberField
          label="Ask again every (minutes)"
          hint="After someone confirms the walk is still going."
          value={settings.walk_checkin_repeat_mins}
          onSave={(value) => save({ walk_checkin_repeat_mins: value })}
          disabled={busy}
        />
        <NumberField
          label="Give up after (minutes)"
          hint="With no answer, the walk is auto-closed this long after asking."
          value={settings.walk_autoclose_grace_mins}
          onSave={(value) => save({ walk_autoclose_grace_mins: value })}
          disabled={busy}
        />
        <NumberField
          label="Estimated length (minutes)"
          hint="What an auto-closed walk is recorded as."
          value={settings.walk_estimated_duration_mins}
          onSave={(value) => save({ walk_estimated_duration_mins: value })}
          disabled={busy}
        />
      </div>

      <div className="card">
        <div className="card__title">
          <span>Reminders</span>
        </div>
        <label className="switch">
          <input
            type="checkbox"
            checked={settings.evening_reminder_enabled}
            onChange={(event) => save({ evening_reminder_enabled: event.target.checked })}
          />
          <span>Evening nudge if the day is short on walks</span>
        </label>
        <div className="field">
          <label className="field__label" htmlFor="evening-time">
            Nudge at
          </label>
          <input
            id="evening-time"
            className="input"
            type="time"
            defaultValue={settings.evening_reminder_time}
            onBlur={(event) => save({ evening_reminder_time: event.target.value })}
          />
        </div>

        <label className="switch">
          <input
            type="checkbox"
            checked={settings.weekly_summary_enabled}
            onChange={(event) => save({ weekly_summary_enabled: event.target.checked })}
          />
          <span>Weekly summary</span>
        </label>
        <div className="grid-2">
          <div className="field">
            <label className="field__label" htmlFor="summary-day">
              On
            </label>
            <select
              id="summary-day"
              className="select"
              value={settings.weekly_summary_weekday}
              onChange={(event) => save({ weekly_summary_weekday: Number(event.target.value) })}
            >
              {WEEKDAYS.map((day, index) => (
                <option key={day} value={index}>
                  {day}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label className="field__label" htmlFor="summary-time">
              At
            </label>
            <input
              id="summary-time"
              className="input"
              type="time"
              defaultValue={settings.weekly_summary_time}
              onBlur={(event) => save({ weekly_summary_time: event.target.value })}
            />
          </div>
        </div>
      </div>

      <NotificationsSection settings={settings} onSave={save} busy={busy} />

      <div className="card">
        <div className="card__title">
          <span>Home Assistant &amp; links</span>
        </div>
        <TextField
          label="Public address of this app"
          hint="Used for links inside notifications, including the 'still walking?' confirm link. e.g. http://pawgress.local:8080"
          value={settings.public_base_url}
          onSave={(value) => save({ public_base_url: value })}
        />
        <TextField
          label="Event webhook URL"
          hint="Pawgress POSTs walk.started / walk.ended / feed.logged here so HA automations can react."
          value={settings.event_webhook_url}
          onSave={(value) => save({ event_webhook_url: value })}
        />
        <TextField
          label="Allowed iframe origins"
          hint="Needed to embed this app in a Home Assistant dashboard card. e.g. https://homeassistant.local:8123 (space-separated)."
          value={settings.iframe_ancestors}
          onSave={(value) => save({ iframe_ancestors: value })}
        />
      </div>

      <ImmichSection settings={settings} onSave={save} busy={busy} />

      <MilestonesSection
        milestones={milestones}
        pace={settings.walking_pace_kmh}
        onPaceChange={(value) => save({ walking_pace_kmh: value })}
        onChanged={load}
      />

      <TagsSection tags={tags} onChanged={load} />

      <AccessSection passwordSet={settings.password_set} onChanged={load} />
    </>
  );
}

/* ------------------------------------------------------------- fields */

function TextField({
  label,
  hint,
  value,
  onSave,
  type = "text",
}: {
  label: string;
  hint?: string;
  value: string;
  onSave: (value: string) => void;
  type?: string;
}) {
  return (
    <div className="field">
      <label className="field__label">{label}</label>
      <input
        className="input"
        type={type}
        defaultValue={value}
        onBlur={(event) => event.target.value !== value && onSave(event.target.value)}
      />
      {hint && <span className="field__hint">{hint}</span>}
    </div>
  );
}

function NumberField({
  label,
  hint,
  value,
  onSave,
  min = 0,
  max = 1440,
  disabled,
}: {
  label: string;
  hint?: string;
  value: number;
  onSave: (value: number) => void;
  min?: number;
  max?: number;
  disabled?: boolean;
}) {
  return (
    <div className="field">
      <label className="field__label">{label}</label>
      <input
        className="input"
        type="number"
        min={min}
        max={max}
        defaultValue={value}
        disabled={disabled}
        onBlur={(event) => {
          const next = Number(event.target.value);
          if (!Number.isNaN(next) && next !== value) onSave(next);
        }}
      />
      {hint && <span className="field__hint">{hint}</span>}
    </div>
  );
}

/* ------------------------------------------------------------ sections */

function PeopleSection({ people, onChanged }: { people: Person[]; onChanged: () => void }) {
  const toast = useToast();
  const [newName, setNewName] = useState("");

  const add = async () => {
    if (!newName.trim()) return;
    try {
      await api.createPerson({ name: newName.trim() });
      setNewName("");
      toast("Person added");
      onChanged();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not add", "error");
    }
  };

  const toggle = async (person: Person) => {
    try {
      if (person.is_active) await api.deletePerson(person.id);
      else await api.updatePerson(person.id, { is_active: true });
      onChanged();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not update", "error");
    }
  };

  return (
    <div className="card">
      <div className="card__title">
        <span>People</span>
      </div>
      <div className="list">
        {people.map((person) => (
          <div className="row" key={person.id}>
            <input
              type="color"
              value={person.colour}
              aria-label={`${person.name}'s colour`}
              style={{ width: 40, height: 40, border: 0, background: "none" }}
              onChange={(event) =>
                api.updatePerson(person.id, { colour: event.target.value }).then(onChanged)
              }
            />
            <div className="row__main">
              <input
                className="input"
                defaultValue={person.name}
                onBlur={(event) =>
                  event.target.value !== person.name &&
                  api.updatePerson(person.id, { name: event.target.value }).then(onChanged)
                }
              />
            </div>
            <button
              type="button"
              className={person.is_active ? "btn btn--danger btn--small" : "btn btn--small"}
              onClick={() => toggle(person)}
            >
              {person.is_active ? "Remove" : "Restore"}
            </button>
          </div>
        ))}
      </div>
      <p className="field__hint" style={{ marginTop: 8 }}>
        Removing someone who has history just hides them — their past walks and feeds keep their
        name.
      </p>
      <div className="btn-row" style={{ marginTop: 12 }}>
        <input
          className="input"
          style={{ flex: 1, minWidth: 160 }}
          placeholder="Add someone"
          value={newName}
          onChange={(event) => setNewName(event.target.value)}
          onKeyDown={(event) => event.key === "Enter" && add()}
        />
        <button type="button" className="btn" onClick={add}>
          Add
        </button>
      </div>
    </div>
  );
}

function PetSection({ onChanged }: { onChanged: () => void }) {
  const { status } = useStatus();
  const toast = useToast();
  if (!status) return null;

  return (
    <div className="card">
      <div className="card__title">
        <span>Pets</span>
      </div>
      <div className="list">
        {status.pets.map((pet) => (
          <div className="row" key={pet.id}>
            <span style={{ fontSize: "1.6rem" }}>{pet.emoji}</span>
            <div className="row__main">
              <input
                className="input"
                defaultValue={pet.name}
                onBlur={(event) =>
                  event.target.value !== pet.name &&
                  api
                    .updatePet(pet.id, { name: event.target.value })
                    .then(onChanged)
                    .catch(() => toast("Could not rename", "error"))
                }
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function NotificationsSection({
  settings,
  onSave,
  busy,
}: {
  settings: Settings;
  onSave: (changes: Partial<Settings>) => Promise<void>;
  busy: boolean;
}) {
  const toast = useToast();
  const config = settings.notify_config as Record<string, string>;

  const setConfig = (key: string, value: string) =>
    onSave({ notify_config: { ...config, [key]: value } });

  const sendTest = async () => {
    try {
      const result = await api.testNotification();
      if (result.success) toast(`Test sent via ${result.channel}`);
      else toast(result.error || "Test failed", "error");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Test failed", "error");
    }
  };

  return (
    <div className="card">
      <div className="card__title">
        <span>Notifications</span>
      </div>
      <div className="field">
        <label className="field__label" htmlFor="channel">
          Send through
        </label>
        <select
          id="channel"
          className="select"
          value={settings.notify_channel}
          disabled={busy}
          onChange={(event) => onSave({ notify_channel: event.target.value })}
        >
          {CHANNELS.map((channel) => (
            <option key={channel.value} value={channel.value}>
              {channel.label}
            </option>
          ))}
        </select>
      </div>

      {settings.notify_channel === "homeassistant" && (
        <>
          <div className="field">
            <label className="field__label" htmlFor="ha-mode">
              How
            </label>
            <select
              id="ha-mode"
              className="select"
              value={config.mode ?? "webhook"}
              onChange={(event) => setConfig("mode", event.target.value)}
            >
              <option value="webhook">Webhook into HA (no token needed here)</option>
              <option value="rest">Call notify.notify directly (needs a token)</option>
            </select>
          </div>
          {(config.mode ?? "webhook") === "webhook" ? (
            <TextField
              label="HA webhook URL"
              hint="From an HA automation with a webhook trigger. Pawgress POSTs title and message to it."
              value={config.webhook_url ?? ""}
              onSave={(value) => setConfig("webhook_url", value)}
            />
          ) : (
            <>
              <TextField
                label="Home Assistant URL"
                value={config.base_url ?? ""}
                onSave={(value) => setConfig("base_url", value)}
              />
              <TextField
                label="Long-lived access token"
                type="password"
                hint="Stored encrypted at rest is not claimed here — it's stored as given, so use a token scoped to what you need."
                value={config.token ?? ""}
                onSave={(value) => setConfig("token", value)}
              />
              <TextField
                label="Service"
                hint="Defaults to notify/notify. Use e.g. notify/mobile_app_sams_phone to target one device."
                value={config.service ?? "notify/notify"}
                onSave={(value) => setConfig("service", value)}
              />
            </>
          )}
        </>
      )}

      {settings.notify_channel === "ntfy" && (
        <>
          <TextField
            label="Server"
            value={config.server ?? "https://ntfy.sh"}
            onSave={(value) => setConfig("server", value)}
          />
          <TextField
            label="Topic"
            value={config.topic ?? ""}
            onSave={(value) => setConfig("topic", value)}
          />
          <TextField
            label="Token (optional)"
            type="password"
            value={config.token ?? ""}
            onSave={(value) => setConfig("token", value)}
          />
        </>
      )}

      {settings.notify_channel === "pushover" && (
        <>
          <TextField
            label="Application token"
            type="password"
            value={config.token ?? ""}
            onSave={(value) => setConfig("token", value)}
          />
          <TextField
            label="User key"
            type="password"
            value={config.user_key ?? ""}
            onSave={(value) => setConfig("user_key", value)}
          />
        </>
      )}

      {settings.notify_channel === "webhook" && (
        <TextField
          label="Webhook URL"
          value={config.url ?? ""}
          onSave={(value) => setConfig("url", value)}
        />
      )}

      <button
        type="button"
        className="btn"
        onClick={sendTest}
        disabled={settings.notify_channel === "null"}
      >
        Send a test notification
      </button>
    </div>
  );
}

/**
 * Immich.
 *
 * Uploaded photos always save locally first; this only controls whether they
 * also get mirrored into a shared Immich album in the background. Leaving it
 * blank is a fully supported no-op, not a degraded mode.
 */
function ImmichSection({
  settings,
  onSave,
  busy,
}: {
  settings: Settings;
  onSave: (changes: Partial<Settings>) => Promise<void>;
  busy: boolean;
}) {
  return (
    <div className="card">
      <div className="card__title">
        <span>Immich photo sync</span>
      </div>
      <p className="field__hint" style={{ marginTop: 0 }}>
        Photos attached to medications are always saved locally first. Fill this in and they're
        also pushed into a shared album in your Immich library.
      </p>
      <TextField
        label="Immich server URL"
        hint="e.g. http://immich.local:2283"
        value={settings.immich_base_url}
        onSave={(value) => onSave({ immich_base_url: value })}
      />
      <TextField
        label="API key"
        hint="From Immich account settings. Sent back masked once saved."
        type="password"
        value={settings.immich_api_key}
        onSave={(value) => onSave({ immich_api_key: value })}
      />
      <TextField
        label="Album name"
        hint="Created automatically the first time a photo syncs, if it doesn't already exist."
        value={settings.immich_album_name}
        onSave={(value) => onSave({ immich_album_name: value })}
      />
      {busy && <p className="muted">Saving…</p>}
    </div>
  );
}

function MilestonesSection({
  milestones,
  pace,
  onPaceChange,
  onChanged,
}: {
  milestones: Milestone[];
  pace: number;
  onPaceChange: (value: number) => void;
  onChanged: () => void;
}) {
  const toast = useToast();

  const seed = async () => {
    try {
      await api.seedMilestones();
      toast("Starter milestones added");
      onChanged();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not seed", "error");
    }
  };

  return (
    <div className="card">
      <div className="card__title">
        <span>Milestones</span>
        <span>{milestones.length}</span>
      </div>
      <div className="field">
        <label className="field__label">Assumed walking pace (km/h)</label>
        <input
          className="input"
          type="number"
          step="0.1"
          min="0.5"
          max="20"
          defaultValue={pace}
          onBlur={(event) => {
            const next = Number(event.target.value);
            if (!Number.isNaN(next) && next !== pace) onPaceChange(next);
          }}
        />
        <span className="field__hint">
          Walking minutes are converted to distance at this pace to work out milestones.
        </span>
      </div>

      {milestones.length === 0 ? (
        <button type="button" className="btn" onClick={seed}>
          Add the starter milestones
        </button>
      ) : (
        <div className="list">
          {milestones.map((milestone) => (
            <div className="row" key={milestone.id}>
              <div className="row__main">
                <div className="row__title">
                  {milestone.achieved && "✅ "}
                  {milestone.label}
                </div>
                <div className="row__sub" title={milestone.source}>
                  {milestone.description || milestone.source}
                </div>
              </div>
              <span className="row__value">{milestone.distance_km.toLocaleString()} km</span>
              <button
                type="button"
                className="btn btn--danger btn--small"
                onClick={() =>
                  api
                    .deleteMilestone(milestone.id)
                    .then(onChanged)
                    .catch(() => toast("Could not delete", "error"))
                }
              >
                ✕
              </button>
            </div>
          ))}
        </div>
      )}
      <p className="field__hint" style={{ marginTop: 10 }}>
        Every shipped milestone records where its distance came from. To add point-to-point ones
        ("as far as Newport to London") with real routed walking distances, run{" "}
        <code>pawgress milestones-route --from "…" --to "…"</code> in the container.
      </p>
    </div>
  );
}

/**
 * Health tags.
 *
 * Nothing is created here — tags appear the first time someone types one on a
 * note. This exists for the one thing use alone can't fix: after a year you
 * have both "limp" and "limping", and renaming one onto the other folds them
 * together rather than leaving the list slowly stop being useful.
 */
function TagsSection({ tags, onChanged }: { tags: HealthTag[]; onChanged: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  const rename = async (tag: HealthTag) => {
    const next = window.prompt(
      `Rename "${tag.label}". Renaming it onto an existing tag merges the two.`,
      tag.label,
    );
    if (next === null || next.trim() === tag.label) return;
    setBusy(true);
    try {
      const result = await api.renameHealthTag(tag.id, next);
      toast(
        result.slug === tag.slug ? "Renamed" : `Now "${result.label}" — ${result.note_count} notes`,
      );
      onChanged();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not rename that", "error");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (tag: HealthTag) => {
    if (
      !window.confirm(
        `Delete "${tag.label}"? It comes off ${tag.note_count} ${
          tag.note_count === 1 ? "note" : "notes"
        }. The notes themselves are kept.`,
      )
    ) {
      return;
    }
    setBusy(true);
    try {
      await api.deleteHealthTag(tag.id);
      toast("Tag deleted");
      onChanged();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not delete that", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card">
      <div className="card__title">
        <span>Health tags</span>
        <span>{tags.length}</span>
      </div>
      <p className="field__hint" style={{ marginTop: 0 }}>
        Tags are created by typing them on a note. Suggested ones stay on the form even at zero
        notes; the rest disappear when nothing uses them.
      </p>
      {tags.length === 0 ? (
        <p className="muted">No tags yet.</p>
      ) : (
        <div className="list">
          {tags.map((tag) => (
            <div className="row" key={tag.id}>
              <div className="row__main">
                <div className="row__title">
                  {tag.label}
                  {tag.is_suggested && (
                    <span className="badge" style={{ marginLeft: 8 }}>
                      suggested
                    </span>
                  )}
                </div>
                <div className="row__sub">
                  {tag.slug} · {tag.note_count} {tag.note_count === 1 ? "note" : "notes"}
                </div>
              </div>
              <div className="btn-row">
                <button
                  type="button"
                  className="btn btn--small"
                  disabled={busy}
                  onClick={() => rename(tag)}
                >
                  Rename
                </button>
                <button
                  type="button"
                  className="btn btn--danger btn--small"
                  disabled={busy}
                  onClick={() => remove(tag)}
                >
                  Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function AccessSection({
  passwordSet,
  onChanged,
}: {
  passwordSet: boolean;
  onChanged: () => void;
}) {
  const toast = useToast();
  const [password, setPassword] = useState("");

  const apply = async (value: string) => {
    try {
      await api.setPassword(value);
      setPassword("");
      toast(value ? "Password set" : "Password removed");
      onChanged();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not update", "error");
    }
  };

  return (
    <div className="card">
      <div className="card__title">
        <span>Access</span>
        <span className="badge">{passwordSet ? "Protected" : "Open"}</span>
      </div>
      <p className="field__hint" style={{ marginTop: 0 }}>
        Leave this off on a home network. Set a password if you expose Pawgress to the internet —
        it gates the whole app, and the kitchen tablet can be trusted once so it never asks again.
      </p>
      <div className="field">
        <label className="field__label" htmlFor="new-password">
          Household password
        </label>
        <input
          id="new-password"
          className="input"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
      </div>
      <div className="btn-row">
        <button
          type="button"
          className="btn btn--primary"
          disabled={!password}
          onClick={() => apply(password)}
        >
          {passwordSet ? "Change password" : "Turn on password"}
        </button>
        {passwordSet && (
          <button type="button" className="btn btn--danger" onClick={() => apply("")}>
            Remove password
          </button>
        )}
      </div>
    </div>
  );
}
