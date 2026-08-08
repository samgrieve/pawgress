/**
 * "Yes, still walking."
 *
 * Reached from the push notification the watchdog sends after 90 minutes. It
 * fires the confirmation on load rather than asking for another tap: the
 * person has already tapped the notification, and making them tap again in a
 * dark field is how walks end up auto-closed.
 */

import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";

import { api } from "../api/client";
import { formatDuration } from "../lib/format";

type State =
  | { kind: "working" }
  | { kind: "confirmed"; minutes: number }
  | { kind: "failed"; message: string };

export function Confirm() {
  const { token } = useParams<{ token: string }>();
  const [state, setState] = useState<State>({ kind: "working" });

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    api
      .confirmWalk(token)
      .then((walk) => {
        if (cancelled) return;
        const minutes = Math.floor((Date.now() - new Date(walk.started_at).getTime()) / 60000);
        setState({ kind: "confirmed", minutes });
      })
      .catch((err) => {
        if (cancelled) return;
        setState({
          kind: "failed",
          message: err instanceof Error ? err.message : "That link didn't work",
        });
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  return (
    <div className="solo">
      <div className="card center">
        {state.kind === "working" && <p className="muted">Confirming…</p>}

        {state.kind === "confirmed" && (
          <>
            <div className="solo__done">👍</div>
            <h1>Still walking</h1>
            <p className="muted">
              Thanks — we'll leave you to it and check again in an hour. The walk has been going{" "}
              {formatDuration(state.minutes)} so far, and will record its real length when you
              tap to end it.
            </p>
          </>
        )}

        {state.kind === "failed" && (
          <>
            <div className="solo__done">🤷</div>
            <h1>Couldn't confirm</h1>
            <p className="muted">{state.message}</p>
            <a className="btn btn--big" style={{ marginTop: 16 }} href="/">
              Open Pawgress
            </a>
          </>
        )}
      </div>
    </div>
  );
}
