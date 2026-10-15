import { useState } from "react";
import type { RunEvent, Stage } from "../api";
import { clock } from "../format";

type Filter = "headline" | "all" | "stage";

interface Props {
  events: RunEvent[];
  stages: Stage[];
  selectedStage: Stage | null;
  live: boolean;
  onSelectStage: (key: string) => void;
}

/** What the job said, newest first. Headlines by default; everything on demand (D17). */
export function Activity({ events, stages, selectedStage, live, onSelectStage }: Props) {
  const [filter, setFilter] = useState<Filter>("headline");
  const [open, setOpen] = useState<number | null>(null);
  const numbers = new Map(stages.map((stage) => [stage.key, stage.number]));

  const shown = events
    .filter((event) => {
      if (filter === "headline") return event.level === "headline";
      if (filter === "stage") return selectedStage !== null && event.stage === selectedStage.key;
      return true;
    })
    .reverse();

  const filters: [Filter, string][] = [
    ["headline", "Headlines"],
    ["all", "Everything"],
    ["stage", selectedStage ? `Stage ${selectedStage.number} only` : "This stage"],
  ];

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
        <div className="chips" role="group" aria-label="Filter events">
          {filters.map(([value, text]) => (
            <button key={value} type="button" className="chip" aria-pressed={filter === value} onClick={() => setFilter(value)}>
              {text}
            </button>
          ))}
        </div>
      </header>
      <div className="events">
        {shown.length === 0 && <p className="empty">Nothing to show yet.</p>}
        {shown.map((event) => {
          const hasDetail = Object.keys(event.detail).length > 0;
          const isOpen = open === event.seq;
          return (
            <div key={event.seq} className={`event kind-${event.kind}`}>
              <button
                type="button"
                className="event-row"
                aria-expanded={hasDetail ? isOpen : undefined}
                onClick={() => {
                  if (event.stage) onSelectStage(event.stage);
                  setOpen(isOpen || !hasDetail ? null : event.seq);
                }}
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
