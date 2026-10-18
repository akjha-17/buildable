import { useEffect, useRef, useState } from "react";
import { api, errorText, type SitingEvent, type SitingRun, type Site } from "./api";

const LIVE_MS = 1000; // while code or the agents are working
const IDLE_MS = 5000; // otherwise: still watching, for decisions made in another tab

const ACTIVE = new Set(["screening", "screened", "reviewing"]);

/**
 * Follows one siting run by asking the API once a second (polling), as the Build
 * screen does. Each request carries the number of the last event already held,
 * so the answer holds only what is new. The browser never reads Firestore
 * directly: firestore.rules deny every client read.
 */
export function useSitingRun(runId: string | undefined) {
  const [run, setRun] = useState<SitingRun | null>(null);
  const [events, setEvents] = useState<SitingEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const lastSeq = useRef(0);

  useEffect(() => {
    setRun(null);
    setEvents([]);
    setError(null);
    lastSeq.current = 0;
    if (!runId) return;
    let cancelled = false;
    let timer: number | undefined;

    const poll = async () => {
      let delay = IDLE_MS;
      try {
        const next = await api.sitingRun(runId, lastSeq.current);
        if (cancelled) return;
        if (next.events.length) {
          lastSeq.current = next.events[next.events.length - 1].seq;
          setEvents((have) => appendNew(have, next.events));
        }
        setRun(next.run);
        setError(null);
        if (ACTIVE.has(next.run.status)) delay = LIVE_MS;
      } catch (reason) {
        if (cancelled) return;
        setError(errorText(reason));
      }
      if (!document.hidden || delay === LIVE_MS) timer = window.setTimeout(poll, delay);
      else timer = window.setTimeout(poll, IDLE_MS * 3);
    };
    poll();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [runId]);

  return { run, events, error };
}

function appendNew<T extends { seq: number }>(have: T[], more: T[]): T[] {
  const last = have.length ? have[have.length - 1].seq : 0;
  const fresh = more.filter((event) => event.seq > last);
  return fresh.length ? [...have, ...fresh] : have;
}

/** A run's sites, read again whenever the run moves on (a site reviewed, a decision taken). */
export function useSites(run: SitingRun | null) {
  const [sites, setSites] = useState<Site[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const key = run
    ? [
        run.id,
        run.status,
        run.review_progress?.queued ?? 0, // a site starting its review: "Being reviewed now…" in the workspace
        run.review_progress?.done ?? 0,
        run.review_progress?.failed ?? 0,
        run.stages.find((s) => s.key === "decision")?.result ?? "",
      ].join("|")
    : "";

  useEffect(() => {
    if (!run || run.status === "draft") return;
    let cancelled = false;
    api
      .sites(run.id)
      .then((list) => !cancelled && (setSites(list), setError(null)))
      .catch((reason) => !cancelled && setError(errorText(reason)));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  return { sites, error, setSites };
}

/** Any one-off request: its value, its error, and whether it is still on its way. */
export function useAsync<T>(load: (() => Promise<T>) | null, deps: unknown[]) {
  const [state, setState] = useState<{ value: T | null; error: string | null; loading: boolean }>({
    value: null,
    error: null,
    loading: Boolean(load),
  });
  useEffect(() => {
    if (!load) {
      setState({ value: null, error: null, loading: false });
      return;
    }
    let cancelled = false;
    setState((previous) => ({ ...previous, loading: true }));
    load()
      .then((value) => !cancelled && setState({ value, error: null, loading: false }))
      .catch((reason) => !cancelled && setState({ value: null, error: errorText(reason), loading: false }));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return state;
}

/** The current time, updated every second while `active`, for "running for 1 min 4 s". */
export function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  return now;
}

/** True when the visitor asked their system for less motion. */
export function useReducedMotion(): boolean {
  const query = "(prefers-reduced-motion: reduce)";
  const [reduced, setReduced] = useState(() => typeof window !== "undefined" && window.matchMedia(query).matches);
  useEffect(() => {
    const list = window.matchMedia(query);
    const update = () => setReduced(list.matches);
    list.addEventListener("change", update);
    return () => list.removeEventListener("change", update);
  }, []);
  return reduced;
}
