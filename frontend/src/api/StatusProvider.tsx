/**
 * Shared live status.
 *
 * One SSE connection for the whole app, with polling as a fallback. The
 * kitchen tablet has to notice a walk started from an NFC tap at the front
 * door, and it must not need touching to do so — but it also must not go stale
 * and silently wrong if the stream drops, hence the belt-and-braces poll.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { api, ApiError } from "./client";
import type { Status } from "./types";

interface StatusContextValue {
  status: Status | null;
  loading: boolean;
  error: string | null;
  /** True when the app is password protected and this browser isn't logged in. */
  locked: boolean;
  refresh: () => Promise<void>;
}

const StatusContext = createContext<StatusContextValue>({
  status: null,
  loading: true,
  error: null,
  locked: false,
  refresh: async () => {},
});

/** Slow poll while SSE is healthy; it exists to catch missed events. */
const BACKGROUND_POLL_MS = 60_000;
/** Faster poll while SSE is down, so the kiosk stays roughly current. */
const FALLBACK_POLL_MS = 10_000;

export function StatusProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [locked, setLocked] = useState(false);
  const [streamHealthy, setStreamHealthy] = useState(false);
  const latestRequest = useRef(0);

  /**
   * Always fetches. An earlier version skipped when a request was already in
   * flight, which meant `await refresh()` could return having changed nothing
   * — so a screen that had just written something would re-render from stale
   * state and, in the setup wizard's case, bounce straight back to the form.
   *
   * Concurrent fetches are made safe by sequence number instead: a response
   * that has been overtaken is discarded rather than allowed to clobber newer
   * state.
   */
  const refresh = useCallback(async () => {
    const request = ++latestRequest.current;
    try {
      const next = await api.status();
      if (request !== latestRequest.current) return;
      setStatus(next);
      setError(null);
      setLocked(false);
    } catch (err) {
      if (request !== latestRequest.current) return;
      if (err instanceof ApiError && err.status === 401) setLocked(true);
      else setError(err instanceof Error ? err.message : "Could not reach Pawgress");
    } finally {
      if (request === latestRequest.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    const source = new EventSource("/api/events/stream");
    source.onopen = () => setStreamHealthy(true);
    source.onmessage = () => {
      void refresh();
    };
    source.onerror = () => setStreamHealthy(false);
    return () => source.close();
  }, [refresh]);

  useEffect(() => {
    const interval = window.setInterval(
      () => void refresh(),
      streamHealthy ? BACKGROUND_POLL_MS : FALLBACK_POLL_MS,
    );
    return () => window.clearInterval(interval);
  }, [refresh, streamHealthy]);

  // A wall tablet sleeps and wakes; refresh on wake rather than showing
  // yesterday's numbers until the next poll.
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === "visible") void refresh();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [refresh]);

  return (
    <StatusContext.Provider value={{ status, loading, error, locked, refresh }}>
      {children}
    </StatusContext.Provider>
  );
}

export const useStatus = () => useContext(StatusContext);
