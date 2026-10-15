import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type PlanStage, type Run, type Stage } from "../api";
import { Activity } from "../components/Activity";
import { KindTag } from "../components/bits";
import { Command, Inspector } from "../components/Inspector";
import { StageRail } from "../components/StageRail";
import { clock, day, duration, secondsBetween, titleCase } from "../format";
import { useBuild, useNow, useRuns } from "../useBuild";

/**
 * Region build: watch the onboarding job work through its stages, and sign its
 * checkpoints. Build time, not run time: nobody using the siting app sees this
 * screen, and nothing here publishes a pack.
 */
export function Build() {
  const { runId } = useParams();
  const navigate = useNavigate();
  const [region, setRegion] = useState<string | null>(null);
  const [localAdmin, setLocalAdmin] = useState(false);
  const [plan, setPlan] = useState<PlanStage[]>([]);
  const [apiDown, setApiDown] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null); // a stage the person clicked
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.config(), api.plan()])
      .then(([config, stages]) => {
        setRegion(config.regions[0] ?? null);
        setLocalAdmin(config.local_admin);
        setPlan(stages);
      })
      .catch((reason: Error) => setApiDown(reason.message));
  }, []);

  const { runs, refresh } = useRuns(region ?? "");
  const { build, error: buildError } = useBuild(runId);
  const run = build?.run ?? null;
  const live = run?.status === "running" && !run.stale;
  const now = useNow(live);

  // No build in the address: open the newest one.
  useEffect(() => {
    if (!runId && runs && runs.length > 0) navigate(`/build/${runs[0].id}`, { replace: true });
  }, [runId, runs, navigate]);

  useEffect(() => setPicked(null), [runId]);

  // Before any build exists, the plan itself is shown as the stages.
  const stages: Stage[] = useMemo(() => build?.stages ?? plan.map(asBlankStage), [build, plan]);
  const selected = stages.find((stage) => stage.key === picked) ?? focusStage(stages);

  const start = async (resume?: string) => {
    if (!region) return;
    setBusy(true);
    setActionError(null);
    try {
      const { run_id } = await api.start(region, resume);
      refresh();
      setPicked(null);
      navigate(`/build/${run_id}`);
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  };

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
  if (!region) return <main className="page" />;

  const anotherRunning = (runs ?? []).some((other) => other.status === "running" && !other.stale);
  const canContinue = run !== null && run.status !== "done" && !live;
  const counts = count(stages);

  return (
    <main className="page">
      <div className="heading">
        <div className="heading-title">
          <h1>Region build · {titleCase(region)}</h1>
          <p className="muted">{run ? subtitle(run, now) : "No build yet. The plan below is what a build will do."}</p>
        </div>
        <dl className="counters">
          <Counter name="Stages done" value={`${counts.done} of ${stages.length}`} />
          <Counter name="Waiting for you" value={String(counts.waiting)} tone={counts.waiting ? "you" : undefined} />
          <Counter name="Not built yet" value={String(counts.notBuilt)} />
          <Counter name="Events" value={String(build?.events.length ?? 0)} />
        </dl>
        <span className="grow" />
        <ul className="legend" aria-label="Who does the work">
          <li>
            <KindTag kind="code" /> Same answer every time
          </li>
          <li>
            <KindTag kind="agent" /> A model reads and proposes
          </li>
          <li>
            <KindTag kind="person" /> A person signs off
          </li>
        </ul>
      </div>

      <div className="toolbar">
        {runs && runs.length > 0 && (
          <label className="switcher">
            <span className="muted">Build</span>
            <select value={runId ?? ""} onChange={(event) => navigate(`/build/${event.target.value}`)}>
              {runs.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.id} · {statusWords(item)} · {day(item.created_at)} {clock(item.created_at)}
                </option>
              ))}
            </select>
          </label>
        )}
        <span className="grow" />
        {localAdmin ? (
          <>
            {canContinue && (
              <button type="button" className="button" disabled={busy || anotherRunning} onClick={() => start(run.id)}>
                Continue this build
              </button>
            )}
            <button type="button" className="button primary" disabled={busy || anotherRunning} onClick={() => start()}>
              {busy ? "Starting…" : "Start a new build"}
            </button>
          </>
        ) : (
          <span className="muted">Read-only here. Builds are started from the machine that runs the job.</span>
        )}
      </div>

      {actionError && <div className="callout callout-bad">{actionError}</div>}
      {buildError && runId && <div className="callout callout-bad">Can't read build {runId}: {buildError}</div>}
      {run && <Banner run={run} stages={stages} onShow={setPicked} />}

      <div className="columns">
        <StageRail stages={stages} events={build?.events ?? []} selected={selected?.key ?? null} now={now} onSelect={setPicked} />
        <Activity events={build?.events ?? []} stages={stages} selectedStage={selected ?? null} live={live} onSelectStage={setPicked} />
        {selected && (
          <Inspector
            stage={selected}
            run={run}
            region={region}
            localAdmin={localAdmin}
            busy={busy}
            onContinue={() => run && start(run.id)}
          />
        )}
      </div>

      <p className="fineprint">
        Draft pack. Nothing built here reaches the siting app until a person reviews it and it is published. Map data ©
        OpenStreetMap contributors, ODbL.
      </p>
    </main>
  );
}

function Counter({ name, value, tone }: { name: string; value: string; tone?: "you" }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd className={tone ? `tone-${tone}` : undefined}>{value}</dd>
    </div>
  );
}

/** One line under the counters saying where the build stands and what, if anything, it needs. */
function Banner({ run, stages, onShow }: { run: Run; stages: Stage[]; onShow: (key: string) => void }) {
  if (run.stale) {
    return (
      <div className="callout callout-warn">
        <strong>The job has gone quiet.</strong> It last wrote at {clock(run.updated_at)} and should write every few seconds,
        so it has probably stopped. Continue the build to pick up where it left off.
      </div>
    );
  }
  if (run.status === "awaiting_recipe_approval") {
    return (
      <div className="callout callout-you">
        <strong>Waiting for you.</strong> The job stopped at checkpoint A: a person has to read and approve the recipe before
        anything is downloaded or built.{" "}
        <button type="button" className="link" onClick={() => onShow("cpA")}>
          Read the recipe
        </button>
      </div>
    );
  }
  if (run.status === "failed") {
    const failed = stages.find((stage) => stage.status === "failed");
    return (
      <div className="callout callout-bad">
        <strong>Stage {failed?.number} failed.</strong> {failed?.error} Fix the cause, then continue the build: finished
        stages are not run again.
      </div>
    );
  }
  if (run.status === "partial") {
    const notBuilt = stages.filter((stage) => stage.status === "not_built").length;
    return (
      <div className="callout">
        <strong>This build ran every stage it could.</strong> {notBuilt} of the {stages.length} stages are not built yet, so
        the pack is not complete and cannot be published.
      </div>
    );
  }
  return null;
}

function subtitle(run: Run, now: number): string {
  const started = `Build ${run.id} · started ${day(run.created_at)} at ${clock(run.created_at)}`;
  if (run.status === "running" && !run.stale) return `${started} · running for ${duration(secondsBetween(run.created_at, now))}`;
  if (run.finished_at) return `${started} · ended ${clock(run.finished_at)}`;
  return started;
}

function statusWords(run: Run): string {
  if (run.stale) return "stopped responding";
  if (run.status.startsWith("awaiting")) return "waiting for a person";
  return { running: "running", partial: "ran what exists", done: "done", failed: "failed" }[run.status as string] ?? run.status;
}

function count(stages: Stage[]) {
  return {
    done: stages.filter((stage) => stage.status === "done" || stage.status === "skipped").length,
    waiting: stages.filter((stage) => stage.status === "waiting").length,
    notBuilt: stages.filter((stage) => stage.status === "not_built").length,
  };
}

/** The stage worth looking at when the person has not picked one. */
function focusStage(stages: Stage[]): Stage | undefined {
  const active = stages.find((stage) => ["running", "waiting", "failed"].includes(stage.status));
  if (active) return active;
  const finished = stages.filter((stage) => stage.status === "done" || stage.status === "skipped");
  return finished[finished.length - 1] ?? stages[0];
}

function asBlankStage(stage: PlanStage): Stage {
  return {
    ...stage,
    status: stage.built ? "pending" : "not_built",
    result: stage.built ? null : "Not built yet",
    started_at: null,
    finished_at: null,
    seconds: null,
    inputs_hash: null,
    outputs: [],
    facts: {},
    error: null,
  };
}
