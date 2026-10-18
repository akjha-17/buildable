import { Count } from "../components/Count";
import { Navigate, NavLink, Outlet, useOutletContext, useParams } from "react-router-dom";
import type { SitingEvent, SitingRun, Site } from "../api";
import { useSitingRun, useSites } from "../hooks";
import { briefLine } from "../words";

export interface RunContext {
  run: SitingRun | null;
  events: SitingEvent[];
  sites: Site[] | null;
  setSites: (sites: Site[]) => void;
  error: string | null;
}

export function useRun(): RunContext {
  return useOutletContext<RunContext>();
}

/** One poller for the whole run, so moving between its tabs never starts over. */
export function RunLayout() {
  const { runId } = useParams();
  const { run, events, error } = useSitingRun(runId);
  const { sites, setSites } = useSites(run);
  const context: RunContext = { run, events, sites, setSites, error };

  if (error && !run) {
    return (
      <main className="page narrow">
        <div className="callout callout-bad">
          Can't open run {runId}: {error}
        </div>
      </main>
    );
  }
  const screened = run && !["draft", "screening"].includes(run.status);
  const reviewed = run && (["awaiting_decision", "decided", "done"].includes(run.status) || (run.review_progress?.done ?? 0) > 0);
  const decided = run?.stages.find((s) => s.key === "decision")?.result;

  return (
    <div className="run-shell">
      {/* Site level is the top bar; under it the run's own tabs, then what this run is (its brief), then the tab itself.
          The tabs and the brief stay docked under the top bar while the page scrolls (team's request, 18 Oct). */}
      <div className="run-head">
        <nav className="run-tabs tabs" aria-label="This run">
          <NavLink to="pipeline">
            <span className="tab-n">1</span> Pipeline
          </NavLink>
          {screened ? (
            <NavLink to="workspace">
              <span className="tab-n">2</span> Workspace
              {run?.funnel.shortlist != null && (
                <span className="tab-count">
                  <Count value={run.funnel.shortlist} /> shortlisted
                </span>
              )}
            </NavLink>
          ) : (
            <span className="tab-off" aria-disabled="true">
              <span className="tab-n">2</span> Workspace
            </span>
          )}
          {reviewed ? (
            <NavLink to="decide">
              <span className="tab-n">3</span> Decide
              {decided && <span className="tab-count">{decided}</span>}
            </NavLink>
          ) : (
            <span className="tab-off" aria-disabled="true">
              <span className="tab-n">3</span> Decide
            </span>
          )}
        </nav>
        <div className="run-brief">
          {run?.is_sample ? (
            <span className="badge badge-sample">Sample run · read-only</span>
          ) : (
            run?.read_only && <span className="badge badge-readonly">Someone else's run · read-only</span>
          )}
          <span className="runbar-line">{run ? briefLine(run.brief) : "Loading the run…"}</span>
        </div>
      </div>
      <Outlet context={context} />
    </div>
  );
}

/** /runs/:id opens wherever the run has got to. */
export function RunHome() {
  const { run } = useRun();
  const { runId } = useParams();
  if (!run) return <main className="page" />;
  if (run.status === "draft") return <Navigate to={`/brief/${runId}`} replace />;
  if (["awaiting_decision", "decided", "done", "no_candidates"].includes(run.status)) return <Navigate to="workspace" replace />;
  return <Navigate to="pipeline" replace />;
}
