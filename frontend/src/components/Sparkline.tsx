/**
 * A weight trend, drawn by hand.
 *
 * The frontend has three dependencies and pulling in a charting library for
 * one line isn't a trade worth making. This is a polyline, an area fill and a
 * dot on the newest reading, in a fixed viewBox scaled to the container.
 *
 * Readings are plotted against *time*, not against their index, so a gap of
 * six months and a gap of six days don't look the same.
 */

interface Point {
  at: string;
  value: number;
}

const WIDTH = 300;
const HEIGHT = 90;
const PADDING = 8;

export function Sparkline({
  points,
  label,
  formatValue,
}: {
  points: Point[];
  label: string;
  formatValue: (value: number) => string;
}) {
  if (points.length === 0) return null;

  const times = points.map((point) => new Date(point.at).getTime());
  const values = points.map((point) => point.value);

  const minTime = Math.min(...times);
  const maxTime = Math.max(...times);
  const minValue = Math.min(...values);
  const maxValue = Math.max(...values);

  // A flat line and a single reading both have zero range; centre them rather
  // than dividing by nothing.
  const timeSpan = maxTime - minTime || 1;
  const valueSpan = maxValue - minValue || 1;
  const flat = maxValue === minValue;

  const x = (time: number) =>
    points.length === 1
      ? WIDTH / 2
      : PADDING + ((time - minTime) / timeSpan) * (WIDTH - PADDING * 2);
  const y = (value: number) =>
    flat
      ? HEIGHT / 2
      : HEIGHT - PADDING - ((value - minValue) / valueSpan) * (HEIGHT - PADDING * 2);

  const coordinates = points.map((point, index) => `${x(times[index])},${y(point.value)}`);
  const lastX = x(times[times.length - 1]);
  const lastY = y(values[values.length - 1]);

  return (
    // Uniform scaling, deliberately: `preserveAspectRatio="none"` would stretch
    // the reading dots into ellipses along with everything else.
    <svg
      className="chart"
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      role="img"
      aria-label={label}
    >
      {points.length > 1 && (
        <polygon
          points={`${PADDING},${HEIGHT} ${coordinates.join(" ")} ${WIDTH - PADDING},${HEIGHT}`}
          fill="var(--accent)"
          opacity="0.14"
        />
      )}
      <polyline
        points={coordinates.join(" ")}
        fill="none"
        stroke="var(--accent)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
      />
      {points.map((point, index) => (
        <circle
          key={`${point.at}-${index}`}
          cx={x(times[index])}
          cy={y(point.value)}
          r="2"
          fill="var(--accent)"
          opacity="0.55"
        />
      ))}
      <circle cx={lastX} cy={lastY} r="4" fill="var(--accent-strong)" />
      <title>{`${label} — latest ${formatValue(values[values.length - 1])}`}</title>
    </svg>
  );
}
