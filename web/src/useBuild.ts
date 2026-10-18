import { useEffect, useRef, useState } from "react";
import { api, type BuildSnapshot, type Run, type RunEvent } from "./api";

const LIVE_MS = 1000; // while the job is working
const IDLE_MS = 5000; // while it is stopped: still watching, in case someone continues it

/**
 * Follows one build by asking the API again and again (polling).
 *
 * Each request carries the number of the last event already shown, so the
 * answer holds only what is new. The siting run's screens will use Firestore's
 * onSnapshot instead, where the server pushes changes; for one admin watching
 * a job that runs for minutes, asking once a second is simpler and enough.
 */
export function useBuild(runId: string | undefined) {
  const [build, setBuild] = useState<BuildSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const lastSeq = useRef(0);

  useEffect(() => {
    setBuild(null);
    setError(null);
    lastSeq.current = 0;
    if (!runId) return;

    let cancelled = false;
    let timer: number | undefined;

    const poll = async () => {
      let delay = IDLE_MS;
      try {
        const next = await api.run(runId, lastSeq.current);
        if (cancelled) return;
        if (next.events.length) lastSeq.current = next.events[next.events.length - 1].seq;
        setBuild((previous) => ({
          run: next.run,
          stages: next.stages,
          events: previous ? appendNew(previous.events, next.events) : next.events,
        }));
        setError(null);
        if (next.run.status === "running" && !next.run.stale) delay = LIVE_MS;
      } catch (reason) {
        if (cancelled) return;
        setError(reason instanceof Error ? reason.message : String(reason));
      }
      timer = window.setTimeout(poll, delay);
    };
    poll();

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [runId]);

  return { build, error };
}

function appendNew(have: RunEvent[], more: RunEvent[]): RunEvent[] {
  const last = have.length ? have[have.length - 1].seq : 0;
  const fresh = more.filter((event) => event.seq > last);
  return fresh.length ? [...have, ...fresh] : have;
}

/** The builds of a region, newest first, refreshed every few seconds and on demand. */
export function useRuns(region: string) {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const listed = useRef(region);

  useEffect(() => {
    if (!region) return;
    if (listed.current !== region) {
      listed.current = region;
      setRuns(null); // another region: never act on the last region's list
    }
    let cancelled = false;
    const load = () =>
      api
        .runs(region)
        .then((list) => {
          if (cancelled) return;
          setRuns(list);
          setError(null);
        })
        .catch((reason: Error) => !cancelled && setError(reason.message));
    load();
    const timer = window.setInterval(load, IDLE_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [region, tick]);

  return { runs, error, refresh: () => setTick((n) => n + 1) };
}

/** The current time, updated every second, for "running for 1 min 4 s". */
export function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  return now;
}
