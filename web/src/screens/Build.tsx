import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, errorText, type PlanStage, type RegionSummary, type Run, type Stage } from "../api";
import { Activity } from "../components/Activity";
import { KindTag } from "../components/bits";
import { Inspector } from "../components/Inspector";
import { StageRail } from "../components/StageRail";
import { clock, day, duration, secondsBetween } from "../format";
import { useBuild, useNow, useRuns } from "../useBuild";
import { useAdmin } from "./BuildLayout";

const ACTIVE = new Set(["queued", "running", "awaiting_recipe_approval", "awaiting_review", "awaiting_budget_approval"]);

/**
 * Region packs: pick a pack by country and state, then watch any of its builds work through the stages, and sign
 * its checkpoints. Build time, not run time: nothing here changes a siting run until a pack is published.
 */
export function Build() {
  const { runId } = useParams();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { config, plan, packs, canAct } = useAdmin();
  const sample = config.sample_build ?? null;
  const [region, setRegion] = useState<string | null>(() => params.get("region"));
  const [picked, setPicked] = useState<string | null>(null); // a stage the person clicked: it filters the activity
  const [busy, setBusy] = useState(false);
  // After Continue: the job takes a little while to come up. Until the build is seen to move, nothing can be pressed
  // again (a second press would start a second copy).
  const [continuing, setContinuing] = useState<string | null>(null); // the status the build had when Continue was pressed
  const [actionError, setActionError] = useState<string | null>(null);

  // No region asked for: the sample build's region, else Maharashtra, else the first one.
  useEffect(() => {
    if (region || !packs.length) return;
    const preferred = [sample?.region, "maharashtra"].find((name) => name && packs.some((p) => p.name === name));
    setRegion(preferred ?? packs[0].name);
  }, [region, packs, sample?.region]);

  const { runs, refresh } = useRuns(region ?? "");
  // No build in the address: the sample build for its region, else the newest one, without changing the address.
  const sampleHere = sample && sample.region === region && runs?.some((r) => r.id === sample.run_id) ? sample.run_id : undefined;
  const shownId = runId ?? sampleHere ?? runs?.[0]?.id;
  const { build, error: buildError } = useBuild(shownId);
  const run = build?.run ?? null;
  const live = run?.status === "running" && !run.stale;
  const now = useNow(live);

  // An open build decides the region shown.
  useEffect(() => {
    if (run && run.region !== region) setRegion(run.region);
  }, [run?.region]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => setPicked(null), [shownId]);

  // Before any build exists, the plan itself is shown as the stages.
  const stages: Stage[] = useMemo(() => build?.stages ?? plan.map(asBlankStage), [build, plan]);
  const picked_ = stages.find((stage) => stage.key === picked) ?? null;
  const selected = picked_ ?? focusStage(stages);
  const pack = packs.find((p) => p.name === region) ?? null;

  const choose = (name: string) => {
    setRegion(name);
    navigate(`/build/packs?region=${name}`);
  };

  const act = async (what: () => Promise<unknown>) => {
    setBusy(true);
    setActionError(null);
    try {
      await what();
      refresh();
    } catch (reason) {
      setActionError(errorText(reason));
    } finally {
      setBusy(false);
    }
  };
  const start = (resume?: string) =>
    act(async () => {
      if (resume && run) setContinuing(run.status);
      try {
        const { run_id } = await api.start(region!, resume);
        setPicked(null);
        navigate(`/build/packs/${run_id}`);
      } catch (failure) {
        setContinuing(null);
        throw failure;
      }
    });
  const stop = () => {
    if (!run || !window.confirm(`Stop this build of ${pack?.label ?? run.region}? It can be continued later from the stage it stopped at.`)) return;
    act(() => api.stopRun(run.id));
  };

  // The build moved on (queued, running, or ended): the buttons come back as they apply.
  useEffect(() => {
    if (continuing && run && run.status !== continuing) setContinuing(null);
  }, [continuing, run?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!region) return <main className="page" />;

  const anotherRunning = (runs ?? []).some((other) => other.status === "running" && !other.stale);
  const active = run !== null && ACTIVE.has(run.status); // a build that stopped answering can be stopped too
  // A pack kept in the repository is rebuilt on a developer's machine, never by the deployed job.
  const inRepo = pack?.origin !== "admin_view" && config.where === "Cloud Run Job" && !config.local_admin;
  const canContinue = run !== null && run.status !== "done" && !live && run.status !== "queued" && !inRepo;
  const counts = count(stages);
  const waitingAt = stages.find((stage) => stage.status === "waiting") ?? null;

  return (
    <main className="page build-page">
      <div className="heading">
        <div className="heading-title">
          <p className="eyebrow">Region packs</p>
          <h1>{pack ? `${pack.label}, ${pack.country_name ?? pack.country}` : region}</h1>
          <p className="muted">{run ? subtitle(run, now) : "No build yet. The plan below is what a build will do."}</p>
        </div>
        <dl className="counters">
          <Counter name="Stages done" value={`${counts.done} of ${stages.length}`} />
          <Counter name="Waiting for you" value={String(counts.waiting)} tone={counts.waiting ? "you" : undefined} />
          <Counter name="Events" value={String(build?.events.length ?? 0)} />
        </dl>
        <span className="grow" />
        <ul className="legend" aria-label="Who does the work">
          <li>
            <KindTag kind="code" /> Deterministic
          </li>
          <li>
            <KindTag kind="agent" /> A model reads and proposes
          </li>
          <li>
            <KindTag kind="person" /> A person signs off
          </li>
        </ul>
      </div>

      <div className="pack-pickers">
        <PackPicker packs={packs} region={region} onChoose={choose} />
        {runs && runs.length > 0 && (
          <label className="switcher">
            <span className="muted">Build</span>
            <select value={shownId ?? ""} onChange={(event) => navigate(`/build/packs/${event.target.value}`)}>
              {runs.map((item) => (
                <option key={item.id} value={item.id}>
                  {buildLabel(item)} · {statusWords(item)}
                </option>
              ))}
            </select>
          </label>
        )}
        <span className="grow" />
        {canAct ? (
          <div className="pack-actions">
            {active && (
              <button type="button" className="button danger" disabled={busy || run?.stop_requested} onClick={stop}>
                {run?.stop_requested ? "Stopping…" : "Stop this build"}
              </button>
            )}
            {canContinue && (
              <button type="button" className="button" disabled={busy || Boolean(continuing) || anotherRunning} onClick={() => start(run!.id)}>
                {continuing ? "Starting the job…" : "Continue this build"}
              </button>
            )}
            {inRepo ? (
              <span className="muted small pack-note">Kept in the repository: rebuilt on a developer's machine, read-only here.</span>
            ) : (
              <button type="button" className="button primary" disabled={busy || anotherRunning || active} onClick={() => start()}>
                {busy ? "Working…" : "Start a new build"}
              </button>
            )}
          </div>
        ) : (
          <span className="muted small">Read-only: sign in with Google to start, stop or approve builds.</span>
        )}
      </div>

      {actionError && <div className="callout callout-bad">{actionError}</div>}
      {buildError && shownId && <div className="callout callout-bad">Can't read this build: {buildError}</div>}

      {pack && <PackStrip pack={pack} run={run} />}
      {run && <Banner run={run} stages={stages} onShow={setPicked} />}

      <div className="columns">
        <StageRail
          stages={stages}
          events={build?.events ?? []}
          selected={selected?.key ?? null}
          now={now}
          onSelect={(key) => setPicked((was) => (was === key ? null : key))}
        />
        <Activity events={build?.events ?? []} stages={stages} stage={picked_} live={live} onStage={setPicked} />
        {selected && (
          <Inspector
            stage={selected}
            run={run}
            region={region}
            canAct={canAct}
            busy={busy || Boolean(continuing)}
            waitingAt={waitingAt}
            onShowStage={setPicked}
            onContinue={() => run && start(run.id)}
          />
        )}
      </div>

      <p className="fineprint">
        Nothing built here reaches the siting app until a person reviews the pack and it is published. Map data © OpenStreetMap
        contributors, ODbL.
      </p>
    </main>
  );
}

/** Country, then state or province: the packs that exist. */
function PackPicker({ packs, region, onChoose }: { packs: RegionSummary[]; region: string; onChoose: (name: string) => void }) {
  const country = (p: RegionSummary) => p.country_name ?? p.country;
  const countries = [...new Set(packs.map(country))].sort();
  const current = packs.find((p) => p.name === region);
  const inCountry = packs.filter((p) => current && country(p) === country(current)).sort((a, b) => a.label.localeCompare(b.label));
  return (
    <>
      <label className="switcher">
        <span className="muted">Country</span>
        <select
          value={current ? country(current) : ""}
          onChange={(event) => {
            const first = packs.filter((p) => country(p) === event.target.value).sort((a, b) => a.label.localeCompare(b.label))[0];
            if (first) onChoose(first.name);
          }}
        >
          {countries.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label className="switcher">
        <span className="muted">State or province</span>
        <select value={region} onChange={(event) => onChoose(event.target.value)}>
          {inCountry.map((p) => (
            <option key={p.name} value={p.name}>
              {p.label}
              {p.status === "published" ? "" : " (draft)"}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}

/** The pack's own version and standing, from its region.yaml, and which build is on screen. */
function PackStrip({ pack, run }: { pack: RegionSummary; run: Run | null }) {
  return (
    <section className="pack-strip" aria-label="This region pack">
      <div>
        <span className="mini-label">Pack version</span>
        <strong className="pack-version">{pack.version ? `v${pack.version}` : "none yet"}</strong>
      </div>
      <div>
        <span className="mini-label">Standing</span>
        <span className={pack.status === "published" ? "pack-standing pack-published" : "pack-standing"}>{pack.status_label}</span>
      </div>
      {pack.published_on && (
        <div>
          <span className="mini-label">Published</span>
          <span>{day(pack.published_on)}</span>
        </div>
      )}
      <div>
        <span className="mini-label">Parcels</span>
        <span>{pack.parcels != null ? pack.parcels.toLocaleString("en-GB") : "–"}</span>
      </div>
      <div>
        <span className="mini-label">Build on screen</span>
        <span>{run ? `${buildLabel(run)}${run.started_by_name ? ` · started by ${run.started_by_name}` : ""}` : "none yet"}</span>
      </div>
    </section>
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

/** One line saying where the build stands and what, if anything, it needs. */
function Banner({ run, stages, onShow }: { run: Run; stages: Stage[]; onShow: (key: string) => void }) {
  if (run.status === "queued") {
    return (
      <div className="callout">
        <strong>Starting.</strong> Cloud Run is bringing the job up, which usually takes under a minute; the stages carry on from
        where the build stopped.
      </div>
    );
  }
  if (run.stop_requested && run.status === "running") {
    return (
      <div className="callout callout-warn">
        <strong>Stopping.</strong> {run.stopped_by ?? "Someone"} asked this build to stop; the job ends within a few seconds.
      </div>
    );
  }
  if (run.stale) {
    return (
      <div className="callout callout-warn">
        <strong>The job has gone quiet.</strong> It last wrote at {clock(run.updated_at)} and should write every few seconds, so it
        has probably stopped. Continue the build to pick up where it left off, or stop it.
      </div>
    );
  }
  if (run.status === "stopped") {
    return (
      <div className="callout">
        <strong>Stopped by {run.stopped_by ?? "a person"}.</strong> Continue it to pick up from the stage it stopped at; finished
        stages are not run again.
      </div>
    );
  }
  if (run.status === "awaiting_recipe_approval" || run.status === "awaiting_review") {
    const key = run.status === "awaiting_recipe_approval" ? "cpA" : "cpB";
    return (
      <div className="callout callout-you">
        <strong>Waiting for you.</strong>{" "}
        {key === "cpA"
          ? "The build stopped at checkpoint A: read the recipe, edit it if needed, and approve it before anything is downloaded."
          : "The build stopped at checkpoint B: read the review, choose the documents and approve the pack before it is published."}{" "}
        <button type="button" className="link" onClick={() => onShow(key)}>
          Open checkpoint {key === "cpA" ? "A" : "B"}
        </button>
      </div>
    );
  }
  if (run.status === "failed") {
    const failed = stages.find((stage) => stage.status === "failed");
    return (
      <div className="callout callout-bad">
        <strong>Stage {failed?.number} failed.</strong> {failed?.error} Fix the cause, then continue the build: finished stages are
        not run again.
      </div>
    );
  }
  return null;
}

/** A build is known by the version it published; until then, by when it started. */
export function buildLabel(run: Run): string {
  if (run.version) return `Version ${run.version}`;
  return `Build of ${day(run.created_at)}, ${clock(run.created_at)}`;
}

function subtitle(run: Run, now: number): string {
  const started = `${buildLabel(run)} · started ${day(run.created_at)} at ${clock(run.created_at)}`;
  if (run.status === "running" && !run.stale) return `${started} · running for ${duration(secondsBetween(run.created_at, now))}`;
  if (run.finished_at) return `${started} · ended ${clock(run.finished_at)}`;
  return started;
}

export function statusWords(run: Run): string {
  if (run.stale) return "stopped responding";
  if (run.status.startsWith("awaiting")) return "waiting for a person";
  return (
    { queued: "starting", running: "running", partial: "ran what exists", done: "done", failed: "failed", stopped: "stopped" }[
      run.status as string
    ] ?? run.status
  );
}

function count(stages: Stage[]) {
  return {
    done: stages.filter((stage) => stage.status === "done" || stage.status === "skipped").length,
    waiting: stages.filter((stage) => stage.status === "waiting").length,
  };
}

/** The stage worth looking at when the person has not picked one. */
function focusStage(stages: Stage[]): Stage | undefined {
  const active = stages.find((stage) => ["running", "waiting", "failed", "stopped"].includes(stage.status));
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
