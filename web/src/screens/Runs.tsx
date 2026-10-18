import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type RunSummary, type SitingStatus } from "../api";
import { Spinner } from "../components/bits";
import { clock, day } from "../format";
import { useAsync } from "../hooks";
import { briefLine, num } from "../words";

// Where a run has got to, in words, with how far its review is when it is working.
const STATUS: Record<SitingStatus, string> = {
  draft: "Brief in progress",
  screening: "Screening",
  screened: "Screened",
  reviewing: "AI review running",
  awaiting_decision: "Awaiting a decision",
  decided: "Decided",
  done: "Done",
  no_candidates: "No candidates",
  failed: "Failed",
};

const WORKING = new Set<SitingStatus>(["screening", "reviewing"]);

/**
 * "Site a data centre" opens on the runs, newest first, so a run can be found again after leaving it. Hackathon: every
 * visitor's started runs are listed, read-only unless they are yours; production would list your own only.
 */
export function Runs() {
  const runs = useAsync(() => api.myRuns(), []);
  const packs = useAsync(() => api.packs(), []);
  const [only, setOnly] = useState<"all" | "yours">("all");
  const label = (region: string) => packs.value?.find((p) => p.name === region)?.label ?? region.charAt(0).toUpperCase() + region.slice(1);
  const all = runs.value ?? [];
  const shown = only === "yours" ? all.filter((r) => r.yours) : all;
  const yours = all.filter((r) => r.yours).length;

  return (
    <main className="page runs-page">
      <div className="heading runs-heading">
        <div className="heading-title">
          <p className="eyebrow">Site a data centre · previous runs</p>
          <h1>Siting runs</h1>
          <p className="muted">Open any run to see its pipeline, workspace and decisions, or start a new one from a brief.</p>
        </div>
        <span className="grow" />
        <Link to="/brief" className="button primary big runs-new">
          + Start a new siting run
        </Link>
      </div>

      <div className="admin-note runs-note" role="note">
        <svg className="admin-note-icon" viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="9.5" fill="none" stroke="currentColor" strokeWidth="2.2" />
          <rect x="10.9" y="10.2" width="2.2" height="7" rx="1.1" fill="currentColor" />
          <circle cx="12" cy="7.3" r="1.4" fill="currentColor" />
        </svg>
        <div>
          <p>
            <strong>For the hackathon, this list shows every visitor's runs, so judges can open each other's work.</strong>
          </p>
          <p>
            <em>
              In production, siting would sit behind Google sign-in and this list would hold only your own runs. Here, runs that are
              not yours open read-only.
            </em>
          </p>
        </div>
      </div>

      <div className="runs-bar">
        <div className="seg-toggle" role="group" aria-label="Which runs">
          <button type="button" aria-pressed={only === "all"} onClick={() => setOnly("all")}>
            All runs · {all.length}
          </button>
          <button type="button" aria-pressed={only === "yours"} onClick={() => setOnly("yours")}>
            Yours · {yours}
          </button>
        </div>
      </div>

      {runs.loading && (
        <p className="muted">
          <Spinner /> Loading the runs…
        </p>
      )}
      {runs.error && <div className="callout callout-bad">{runs.error}</div>}
      {runs.value && !shown.length && (
        <div className="panel runs-empty">
          <p>{only === "yours" ? "You have no runs yet." : "No runs yet."}</p>
          <Link to="/brief" className="button primary">
            Start a new siting run
          </Link>
        </div>
      )}

      {shown.length > 0 && (
        <ul className="runs-list">
          {shown.map((run) => (
            <li key={run.id}>
              <RunRow run={run} region={label(run.region)} />
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}

function RunRow({ run, region }: { run: RunSummary; region: string }) {
  const to = run.status === "draft" ? `/brief/${run.id}` : `/runs/${run.id}`;
  const progress = run.review_progress ?? {};
  const total = (progress.queued ?? 0) + (progress.running ?? 0) + (progress.done ?? 0) + (progress.failed ?? 0);
  const decided = run.stages?.find((s) => s.key === "decision")?.result;
  const status =
    run.status === "reviewing" && total
      ? `AI review: ${progress.done ?? 0} of ${total} sites`
      : run.status === "awaiting_decision" && decided
        ? `Awaiting a decision · ${decided}`
        : STATUS[run.status] ?? run.status;
  const f = run.funnel ?? {};
  return (
    <Link to={to} className={`run-row panel ${run.yours ? "run-row-yours" : ""}`}>
      <span className="run-row-main">
        <span className="run-row-brief">{briefLine(run.brief) || "A brief not finished yet"}</span>
        <span className="run-row-meta">
          <span className="mono">{run.id}</span> · {region}
          {run.region_version != null ? `, version ${run.region_version}` : ""} · {day(run.created_at)}, {clock(run.created_at).slice(0, 5)}
        </span>
      </span>
      <span className="run-row-funnel small muted">
        {f.candidates != null ? (
          <>
            {num(f.candidates)} candidates → {num(f.shortlist ?? 0)} shortlisted
          </>
        ) : null}
      </span>
      <span className="run-row-tags">
        {run.is_sample && <span className="badge badge-sample">Sample</span>}
        {run.yours ? <span className="badge badge-yours">Yours</span> : <span className="badge">Read-only</span>}
        <span className={`run-status run-status-${run.status}`}>
          {WORKING.has(run.status) && <Spinner />}
          {status}
        </span>
      </span>
      <span className="run-row-go" aria-hidden="true">
        →
      </span>
    </Link>
  );
}
