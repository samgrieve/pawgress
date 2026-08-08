/** Live elapsed clock for a walk in progress. */

import { useEffect, useState } from "react";

import { elapsedSince } from "../lib/format";

export function WalkTimer({ startedAt }: { startedAt: string }) {
  const [label, setLabel] = useState(() => elapsedSince(startedAt));

  useEffect(() => {
    setLabel(elapsedSince(startedAt));
    const interval = window.setInterval(() => setLabel(elapsedSince(startedAt)), 1000);
    return () => window.clearInterval(interval);
  }, [startedAt]);

  return (
    <div className="walk-live__timer" aria-label="Time on this walk">
      {label}
    </div>
  );
}
