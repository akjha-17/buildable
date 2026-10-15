import type { RunEvent, Stage } from "../api";
import { duration, secondsBetween } from "../format";
import { KindTag, StatusMark } from "./bits";

interface Props {
  stages: Stage[];
  events: RunEvent[];
  selected: string | null;
  now: number;
  onSelect: (key: string) => void;
}

/** The plan, top to bottom: every stage of a build, done or not, built or not. */
export function StageRail({ stages, events, selected, now, onSelect }: Props) {
  return (
    <ol className="rail" aria-label="Stages">
      {stages.map((stage) => {
        const share = stage.status === "running" ? downloadShare(events, stage.key) : null;
        return (
          <li key={stage.key}>
            <button
              type="button"
              className={`stage stage-${stage.status}`}
              aria-pressed={selected === stage.key}
              onClick={() => onSelect(stage.key)}
            >
              <span className="stage-number">{stage.number}</span>
              <span className="stage-body">
                <span className="stage-head">
                  <span className="stage-name">{stage.name}</span>
                  <KindTag kind={stage.kind} />
                </span>
                <span className="stage-result">{summaryLine(stage)}</span>
                {share !== null && (
                  <span className="bar" role="progressbar" aria-valuenow={Math.round(share * 100)} aria-valuemin={0} aria-valuemax={100}>
                    <span style={{ width: `${share * 100}%` }} />
                  </span>
                )}
              </span>
              <span className="stage-side">
                <StatusMark status={stage.status} />
                <span className="stage-time">{timeTaken(stage, now)}</span>
              </span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}

/** What the stage did; for a stage that has not run, what it is for. */
function summaryLine(stage: Stage): string {
  if (stage.status === "failed") return stage.error ?? "Failed";
  if (stage.status === "pending" || stage.status === "not_built") return stage.what;
  return stage.result ?? "";
}

function timeTaken(stage: Stage, now: number): string {
  if (stage.status === "running" && stage.started_at) return duration(secondsBetween(stage.started_at, now));
  // A stage that only checks a file takes no time worth showing.
  return stage.status === "done" && stage.seconds !== null && stage.seconds >= 0.1 ? duration(stage.seconds) : "";
}

/** How far a download has got, from the stage's latest progress event that carries byte counts. */
function downloadShare(events: RunEvent[], stageKey: string): number | null {
  for (let i = events.length - 1; i >= 0; i--) {
    const event = events[i];
    if (event.stage !== stageKey) continue;
    const { done, total } = event.detail as { done?: number; total?: number };
    if (typeof done === "number" && typeof total === "number" && total > 0) {
      return done < total ? done / total : null;
    }
  }
  return null;
}
