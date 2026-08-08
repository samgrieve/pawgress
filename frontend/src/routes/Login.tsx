/**
 * Shown only when a household password is set — off by default.
 *
 * "Trust this device" is what keeps the kitchen tablet from ever seeing this
 * screen again after the one time it's set up.
 */

import { useState, type FormEvent } from "react";

import { useStatus } from "../api/StatusProvider";
import { api } from "../api/client";

export function Login() {
  const { refresh } = useStatus();
  const [password, setPassword] = useState("");
  const [trustDevice, setTrustDevice] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.login(password, trustDevice);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign in");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="solo">
      <form className="card" onSubmit={submit}>
        <img
          src="/brand/pawgress-lockup-horizontal.svg"
          alt="Pawgress"
          style={{ height: 40, marginBottom: 12 }}
        />
        <p className="muted" style={{ marginTop: 0 }}>
          This tracker is password protected.
        </p>

        <div className="field">
          <label className="field__label" htmlFor="password">
            Household password
          </label>
          <input
            id="password"
            className="input"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoFocus
          />
        </div>

        <label className="switch">
          <input
            type="checkbox"
            checked={trustDevice}
            onChange={(event) => setTrustDevice(event.target.checked)}
          />
          <span>
            Trust this device for a year
            <br />
            <span className="field__hint">Use this on the kitchen tablet.</span>
          </span>
        </label>

        {error && <p style={{ color: "var(--danger)" }}>{error}</p>}

        <button type="submit" className="btn btn--primary btn--big" disabled={busy || !password}>
          {busy ? "Checking…" : "Unlock"}
        </button>
      </form>
    </div>
  );
}
