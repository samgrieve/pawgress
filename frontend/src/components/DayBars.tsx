/**
 * Fourteen days of potty trips as a stacked column per day.
 *
 * The shape of the week is the thing worth seeing — three a day and then
 * suddenly nine is the signal you'd otherwise only notice in hindsight. Pees
 * and poos stack; a day with an indoor accident is marked underneath rather
 * than coloured in, so a bad day is visible without hiding the volume.
 */

import type { PottyDay } from "../api/types";

const BAR = 14;
const GAP = 6;
const HEIGHT = 92;
const FOOT = 16;

export function DayBars({ days, timezone }: { days: PottyDay[]; timezone?: string }) {
  if (days.length === 0) return null;

  const tallest = Math.max(1, ...days.map((day) => day.pees + day.poos));
  const width = days.length * BAR + (days.length - 1) * GAP;
  const scale = (count: number) => (count / tallest) * (HEIGHT - FOOT - 10);

  const weekday = (iso: string) =>
    new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-GB", {
      weekday: "narrow",
      timeZone: timezone,
    });

  return (
    <svg
      className="chart"
      viewBox={`0 0 ${width} ${HEIGHT}`}
      role="img"
      aria-label={`Potty trips over the last ${days.length} days`}
    >
      {days.map((day, index) => {
        const x = index * (BAR + GAP);
        const poo = scale(day.poos);
        const pee = scale(day.pees);
        const baseline = HEIGHT - FOOT;
        return (
          <g key={day.local_date}>
            {/* Poos sit at the bottom of the stack, pees above. */}
            <rect
              x={x}
              y={baseline - poo}
              width={BAR}
              height={poo}
              rx="3"
              fill="var(--warning)"
              opacity="0.85"
            />
            <rect
              x={x}
              y={baseline - poo - pee}
              width={BAR}
              height={pee}
              rx="3"
              fill="var(--accent)"
              opacity="0.85"
            />
            {day.accidents > 0 && (
              <circle cx={x + BAR / 2} cy={baseline + 5} r="2.5" fill="var(--danger)" />
            )}
            <text
              className="chart__label"
              x={x + BAR / 2}
              y={HEIGHT - 2}
              textAnchor="middle"
            >
              {weekday(day.local_date)}
            </text>
            <title>
              {`${day.local_date}: ${day.pees} pee, ${day.poos} poo` +
                (day.accidents > 0 ? `, ${day.accidents} indoors` : "")}
            </title>
          </g>
        );
      })}
    </svg>
  );
}
