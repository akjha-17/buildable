import { useCallback, useEffect, useState } from "react";
import { Navigate, NavLink, Outlet, useLocation, useOutletContext, useParams } from "react-router-dom";
import { api, type BuildConfig, type Limit, type PlanStage, type RegionRequest, type RegionSummary } from "../api";
import { Command } from "../components/Inspector";

export interface AdminContext {
  config: BuildConfig;
  plan: PlanStage[];
  packs: RegionSummary[];
  requests: RegionRequest[] | null;
  canAct: boolean;
  refresh: () => void; // packs, limits and requests again, e.g. after a new region is defined
}

export function useAdmin(): AdminContext {
  return useOutletContext<AdminContext>();
}

/**
 * The admin view: region data packs, at build time. Its own tabs under the top bar, the way a siting run has
 * Pipeline, Workspace and Decide: the packs that exist and their builds, a new region, and what users asked for.
 */
export function BuildLayout() {
  const [config, setConfig] = useState<BuildConfig | null>(null);
  const [plan, setPlan] = useState<PlanStage[]>([]);
  const [packs, setPacks] = useState<RegionSummary[]>([]);
  const [requests, setRequests] = useState<RegionRequest[] | null>(null);
  const [apiDown, setApiDown] = useState<string | null>(null);

  const refresh = useCallback(() => {
    Promise.all([api.config(), api.packs()])
      .then(([config, packs]) => {
        setConfig(config);
        setPacks(packs);
      })
      .catch((reason: Error) => setApiDown(reason.message));
    api
      .requests()
      .then(setRequests)
      .catch(() => setRequests([]));
  }, []);

  useEffect(() => {
    api
      .plan()
      .then(setPlan)
      .catch((reason: Error) => setApiDown(reason.message));
    refresh();
  }, [refresh]);

  if (apiDown) {
    return (
      <main className="page">
        <div className="callout callout-bad">
          <strong>The API is not answering.</strong> {apiDown}
          <Command text="uvicorn app.main:app --port 8080" />
        </div>
      </main>
    );
  }
  if (!config) return <main className="page" />;

  const open = (requests ?? []).filter((r) => r.status === "open").length;
  const mine = config.limits.region_builds as Limit | undefined;
  const everyone = config.limits.region_builds_everyone as Limit | undefined;
  const context: AdminContext = { config, plan, packs, requests, canAct: config.local_admin || config.can_act, refresh };

  return (
    <div className="run-shell admin-shell">
      <div className="run-head">
        <nav className="run-tabs tabs" aria-label="Region data packs">
          <NavLink to="/build/packs">
            <span className="tab-n">1</span> Region packs
            <span className="tab-count">{packs.length}</span>
          </NavLink>
          <NavLink to="/build/new">
            <span className="tab-n">2</span> Build a new region
          </NavLink>
          <NavLink to="/build/requests">
            <span className="tab-n">3</span> Region requests
            {open > 0 && <span className="tab-count">{open} open</span>}
          </NavLink>
        </nav>
        <div className="run-brief">
          <span className="badge badge-admin">Admin view · build time</span>
          <span className="runbar-line">
            Region data packs are built before anyone sites a data centre: code, two AI agents and two sign-offs by a person.
            {mine && !config.limits.unlimited && (
              <>
                {" "}
                Builds today: yours {mine.used} of {mine.limit}
                {everyone ? ` · everyone ${everyone.used} of ${everyone.limit}` : ""} · they run on {config.where}.
              </>
            )}
          </span>
        </div>
      </div>
      <Outlet context={context} />
    </div>
  );
}

/** /build: the region packs tab, or the new-region form for links that ask for it (?new=1). */
export function BuildIndex() {
  const { search } = useLocation();
  return <Navigate to={new URLSearchParams(search).has("new") ? "/build/new" : "/build/packs"} replace />;
}

/** Links from before the tabs (/build/<build id>) open that build in the packs tab. */
export function LegacyBuild() {
  const { runId } = useParams();
  return <Navigate to={`/build/packs/${runId ?? ""}`} replace />;
}
