import { useState } from "react";
import type { RunEvent, Stage } from "../api";
import { clock } from "../format";

interface Props {
  events: RunEvent[];
  stages: Stage[];
  stage: Stage | null; // a stage the person clicked: only its entries are shown
  live: boolean;
  onStage: (key: string | null) => void;
}

/** What the job said, newest first. Headlines by default; everything on demand; a clicked stage filters it. */
export function Activity({ events, stages, stage, live, onStage }: Props) {
  const [level, setLevel] = useState<"headline" | "all">("headline");
  const [order, setOrder] = useState<"newest" | "oldest">("newest");
  const [open, setOpen] = useState<number | null>(null);
  const numbers = new Map(stages.map((s) => [s.key, s.number]));

  const kept = events.filter((event) => (!stage || event.stage === stage.key) && (level === "all" || event.level === "headline"));
  const shown = order === "newest" ? [...kept].reverse() : kept;

  return (
    <section className="panel activity" aria-label="Activity">
      <header className="panel-head">
        <h2>Activity</h2>
        {live && (
          <span className="live">
            <span className="dot dot-live" aria-hidden="true" />
            Live
          </span>
        )}
        <span className="grow" />
        <div className="seg-toggle" role="group" aria-label="Which entries">
          <button type="button" aria-pressed={level === "headline"} onClick={() => setLevel("headline")}>
            Headlines
          </button>
          <button type="button" aria-pressed={level === "all"} onClick={() => setLevel("all")}>
            Everything
          </button>
        </div>
        <button
          type="button"
          className="sort-btn"
          onClick={() => setOrder((o) => (o === "newest" ? "oldest" : "newest"))}
          aria-label={order === "newest" ? "Newest first; show oldest first" : "Oldest first; show newest first"}
        >
          <span aria-hidden="true">{order === "newest" ? "↓" : "↑"}</span> {order === "newest" ? "Newest first" : "Oldest first"}
        </button>
      </header>
      {stage && (
        <div className="activity-filter">
          <span className="muted small">Showing</span>
          <button type="button" className="chip chip-on" onClick={() => onStage(null)} aria-label="Show every stage again">
            Stage {stage.number} · {stage.name} <span aria-hidden="true">×</span>
          </button>
        </div>
      )}
      <div className="events">
        {shown.length === 0 && (
          <p className="empty">
            {stage
              ? level === "headline" && events.some((e) => e.stage === stage.key)
                ? `No headlines from stage ${stage.number}: choose Everything to see all it wrote.`
                : `Stage ${stage.number} has written nothing yet.`
              : "Nothing to show yet."}
          </p>
        )}
        {shown.map((event) => {
          const hasDetail = Object.keys(event.detail).length > 0;
          const isOpen = open === event.seq;
          return (
            <div key={event.seq} className={`event kind-${event.kind}`}>
              <button
                type="button"
                className="event-row"
                aria-expanded={hasDetail ? isOpen : undefined}
                onClick={() => setOpen(isOpen || !hasDetail ? null : event.seq)}
              >
                <span className="event-time">{clock(event.ts)}</span>
                <span className="event-stage">{event.stage ? numbers.get(event.stage) ?? "" : "·"}</span>
                <span className="event-dot" aria-hidden="true" />
                <span className={event.level === "headline" ? "event-text strong" : "event-text"}>{event.summary}</span>
              </button>
              {isOpen && <pre className="mono-block">{detailText(event.detail)}</pre>}
            </div>
          );
        })}
      </div>
    </section>
  );
}

function detailText(detail: Record<string, unknown>): string {
  // A traceback reads better as plain lines than as an escaped JSON string.
  if (typeof detail.traceback === "string") return detail.traceback.trim();
  return JSON.stringify(detail, null, 2);
}
