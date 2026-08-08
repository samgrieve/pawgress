/**
 * Leaderboards, records and milestone progress.
 *
 * This is the competitive bit — the thing that made the original Home
 * Assistant dashboard worth looking at. Records show who holds them, because
 * that's the whole point.
 */

import { useEffect, useState } from "react";

import { useStatus } from "../api/StatusProvider";
import { api } from "../api/client";
import type { Period, Stats as StatsPayload } from "../api/types";
import { formatDate, formatDuration, joinNames } from "../lib/format";

const PERIODS: { value: Period; label: string }[] = [
  { value: "today", label: "Today" },
  { value: "week", label: "Week" },
  { value: "month", label: "Month" },
  { value: "all", label: "All time" },
];

const MEDALS = ["🥇", "🥈", "🥉"];

export function Stats() {
  const { status } = useStatus();
  const [period, setPeriod] = useState<Period>("week");
  const [stats, setStats] = useState<StatsPayload | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .stats(period)
      .then((payload) => !cancelled && setStats(payload))
      .catch((err) => !cancelled && setError(err instanceof Error ? err.message : "Failed"));
    return () => {
      cancelled = true;
    };
  }, [period]);

  const timezone = status?.timezone;
  const milestones = stats?.milestones;

  return (
    <>
      <div className="page-head">
        <h1>Stats</h1>
        {stats && stats.streak_days > 0 && (
          <span className="badge badge--live">🔥 {stats.streak_days}-day streak</span>
        )}
      </div>

      <div className="tabs" role="tablist">
        {PERIODS.map((option) => (
          <button
            key={option.value}
            type="button"
            role="tab"
            className="tab"
            aria-selected={period === option.value}
            onClick={() => setPeriod(option.value)}
          >
            {option.label}
          </button>
        ))}
      </div>

      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
      {!stats && !error && <p className="muted">Loading…</p>}

      {stats && (
        <>
          <div className="card">
            <div className="status">
              <div className="stat">
                <div className="stat__value">{stats.totals.walks}</div>
                <div className="stat__label">Walks</div>
              </div>
              <div className="stat">
                <div className="stat__value">{formatDuration(stats.totals.walk_minutes)}</div>
                <div className="stat__label">Time walked</div>
              </div>
              <div className="stat">
                <div className="stat__value">{stats.totals.feeds}</div>
                <div className="stat__label">Feeds</div>
              </div>
              <div className="stat">
                <div className="stat__value">{stats.totals.potty}</div>
                <div className="stat__label">
                  Potty{stats.totals.accidents > 0 && ` · ${stats.totals.accidents} indoors`}
                </div>
              </div>
            </div>
          </div>

          <div className="card">
            <div className="card__title">
              <span>Leaderboard</span>
              <span>{PERIODS.find((option) => option.value === period)?.label}</span>
            </div>
            {stats.per_person.length === 0 ? (
              <p className="muted">Nothing logged in this period yet.</p>
            ) : (
              <div className="list">
                {stats.per_person.map((person, index) => (
                  <div className="row" key={person.person_id}>
                    <span className="rank">{MEDALS[index] ?? index + 1}</span>
                    <span
                      className="person__dot"
                      style={{ background: person.colour }}
                      aria-hidden="true"
                    />
                    <div className="row__main">
                      <div className="row__title">
                        {person.emoji} {person.name}
                      </div>
                      <div className="row__sub">
                        {person.walks} {person.walks === 1 ? "walk" : "walks"} ·{" "}
                        {formatDuration(person.walk_minutes)} · {person.feeds}{" "}
                        {person.feeds === 1 ? "feed" : "feeds"}
                      </div>
                    </div>
                    <span className="row__value">{person.walks}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card">
            <div className="card__title">
              <span>Records</span>
            </div>
            <div className="list">
              <RecordRow
                title="Longest walk this week"
                record={stats.longest_walk_week}
                timezone={timezone}
              />
              <RecordRow
                title="Longest walk ever"
                record={stats.longest_walk_all_time}
                timezone={timezone}
              />
            </div>
            <p className="field__hint" style={{ marginTop: 10 }}>
              Auto-closed walks are logged as estimates and can't set records.
            </p>
          </div>

          {milestones && (
            <div className="card">
              <div className="card__title">
                <span>Distance</span>
                <span>{milestones.total_km.toLocaleString()} km</span>
              </div>
              <p className="muted" style={{ marginTop: 0 }}>
                {formatDuration(milestones.total_minutes)} of walking, all time — about{" "}
                {milestones.total_km.toLocaleString()} km at {milestones.pace_kmh} km/h.
              </p>

              {milestones.reached && (
                <p>
                  <span className="badge">Reached</span> {milestones.reached.label}
                </p>
              )}

              {milestones.next ? (
                <>
                  <div className="bar" style={{ marginTop: 12 }}>
                    <div
                      className="bar__fill"
                      style={{ width: `${milestones.percent_to_next ?? 0}%` }}
                    />
                  </div>
                  <p className="muted" style={{ marginTop: 8 }}>
                    <strong>{milestones.next.label}</strong> — {milestones.km_to_next} km to go.
                    <br />
                    <span className="field__hint">{milestones.next.description}</span>
                  </p>
                </>
              ) : (
                <p className="muted">Every milestone reached. Someone get that dog a medal.</p>
              )}
            </div>
          )}

          <div className="card">
            <div className="card__title">
              <span>All time</span>
            </div>
            <div className="status">
              <div className="stat">
                <div className="stat__value">{stats.all_time.walks}</div>
                <div className="stat__label">Walks</div>
              </div>
              <div className="stat">
                <div className="stat__value">{formatDuration(stats.all_time.walk_minutes)}</div>
                <div className="stat__label">Time walked</div>
              </div>
              <div className="stat">
                <div className="stat__value">{stats.all_time.feeds}</div>
                <div className="stat__label">Feeds</div>
              </div>
              <div className="stat">
                <div className="stat__value">{stats.all_time.potty}</div>
                <div className="stat__label">Potty</div>
              </div>
            </div>
            <p className="field__hint" style={{ marginTop: 10 }}>
              Weight and health notes live on the <strong>Health</strong> tab — they're about the
              dog rather than the leaderboard.
            </p>
          </div>
        </>
      )}
    </>
  );
}

function RecordRow({
  title,
  record,
  timezone,
}: {
  title: string;
  record: StatsPayload["longest_walk_week"];
  timezone?: string;
}) {
  return (
    <div className="row">
      <div className="row__main">
        <div className="row__title">{title}</div>
        <div className="row__sub">
          {record.duration_mins == null
            ? "Not set yet"
            : `${joinNames(record.holders)} · ${formatDate(record.achieved_on, timezone)}`}
        </div>
      </div>
      <span className="row__value">{formatDuration(record.duration_mins)}</span>
    </div>
  );
}
