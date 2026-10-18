import { Count } from "../components/Count";
import { AnimatePresence, motion } from "motion/react";
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { api, errorText, type SitingEvent, type SitingRun, type Site } from "../api";
import { Check, Spinner, VerdictChip, WorkTag } from "../components/bits";
import { PipelineGraph, STEP_WORDS, stepMatches, type StepKey } from "../components/PipelineGraph";
import { RegionDrawer } from "../components/RegionDrawer";
import { clock, duration, secondsBetween } from "../format";
import { useAsync, useNow, useReducedMotion } from "../hooks";
import { num } from "../words";
import { useRun } from "./RunLayout";

// The landing page's scene, loaded only when someone opens it here.
const EquilibriumScene = lazy(() => import("../scene/Equilibrium").then((m) => ({ default: m.EquilibriumScene })));

// The agents, in plain words (story.md "Say it plainly").
export const AGENT_WORDS: Record<string, string> = {
  Water: "Water specialist",
  Policy: "Policy specialist",
  Community: "Community specialist",
  Adjudicator: "Adjudicator",
  Critic: "AI auditor",
  "Code check": "Code check",
  Verdict: "Verdict",
  You: "You",
  "AI review": "AI review",
};

type Level = "headline" | "all";

export function Pipeline() {
  const { run, events, sites } = useRun();
  const [level, setLevel] = useState<Level>("headline");
  const [step, setStep] = useState<StepKey | null>(null);
  const [site, setSite] = useState<string | null>(null);
  const [order, setOrder] = useState<"newest" | "oldest">("newest");
  const [drawer, setDrawer] = useState(false);
  const log = useRef<HTMLElement>(null);
  const reduced = useReducedMotion();
  const closeDrawer = useCallback(() => setDrawer(false), []);
  const reviewing = run?.status === "reviewing" || run?.status === "screened" || run?.status === "screening";
  const now = useNow(Boolean(reviewing));
  const region = useAsync(run ? () => api.region(run.region) : null, [run?.region]);

  if (!run) return <main className="page" />;
  const siteIds = [...new Set(events.map((e) => e.site_id).filter((id): id is string => Boolean(id)))];
  const shown = events.filter(
    (e) => (level === "all" || e.level === "headline") && (!step || stepMatches(step, e)) && (!site || e.site_id === site),
  );
  if (order === "newest") shown.reverse();

  const toLog = () => window.setTimeout(() => log.current?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" }), 30);
  // A step or a site narrows the log to what it produced, and shows every entry, not just the headlines.
  const pickStep = (key: StepKey) => {
    setStep((was) => (was === key ? null : key));
    setLevel("all");
    toLog();
  };
  const pickSite = (id: string) => {
    setSite((was) => (was === id ? null : id));
    setLevel("all");
    toLog();
  };

  return (
    <main className="pipeline">
      <PipelineGraph
        run={run}
        events={events}
        sites={sites}
        now={now}
        region={region.value ? `${region.value.label} · ${region.value.status_label}` : null}
        selected={step}
        onSelect={pickStep}
        onRegion={() => setDrawer(true)}
      />

      <Funnel run={run} />

      <TraceGrid events={events} sites={sites} runId={run.id} owner={!(run.read_only ?? run.is_sample)} selected={site} onSite={pickSite} />

      <div className="pipe-columns">
        <section className="panel feed" aria-label="Activity" ref={log}>
          <header className="panel-head feed-head">
            <h2>Activity</h2>
            {reviewing && (
              <span className="live">
                <span className="dot dot-live" aria-hidden="true" />
                Live
              </span>
            )}
            <span className="muted small">
              {shown.length} entr{shown.length === 1 ? "y" : "ies"}
            </span>
            <span className="grow" />
            <div className="seg-toggle" role="group" aria-label="How much to show">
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
              aria-label={order === "newest" ? "Newest first; switch to oldest first" : "Oldest first; switch to newest first"}
            >
              <svg viewBox="0 0 16 16" aria-hidden="true">
                {order === "newest" ? <path d="M8 3v10M4.5 9.5L8 13l3.5-3.5" /> : <path d="M8 13V3M4.5 6.5L8 3l3.5 3.5" />}
              </svg>
              {order === "newest" ? "Newest first" : "Oldest first"}
            </button>
          </header>
          <div className="feed-filters">
            <span className="small muted">Filter</span>
            {step && (
              <button type="button" className="chip chip-on" onClick={() => setStep(null)} aria-label={`Clear the ${STEP_WORDS[step]} filter`}>
                {STEP_WORDS[step]} ×
              </button>
            )}
            {siteIds.map((id) => (
              <button key={id} type="button" className="chip mono" aria-pressed={site === id} onClick={() => setSite((was) => (was === id ? null : id))}>
                {id}
              </button>
            ))}
            {(step || site) && (
              <button
                type="button"
                className="link small"
                onClick={() => {
                  setStep(null);
                  setSite(null);
                }}
              >
                Clear filters
              </button>
            )}
          </div>
          <div className="feed-list">
            {shown.length === 0 && <p className="empty">Nothing here yet.</p>}
            <AnimatePresence initial={false}>
              {shown.slice(0, 200).map((event) => (
                <motion.div
                  key={event.seq}
                  layout="position"
                  initial={{ opacity: 0, y: -8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.22 }}
                >
                  <EventCard event={event} />
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        </section>

        <aside className="pipe-side">
          {/* The workspace opens as soon as code has screened the parcels; its list fills in as each site's review ends. */}
          {run.status === "screening" ? (
            <button type="button" className="button primary big block" disabled>
              <Spinner /> The workspace opens once the parcels are screened
            </button>
          ) : (
            <Link className="button primary big block" to="../workspace">
              Open the workspace →
            </Link>
          )}
          {reviewing && <WhileYouWait />}
          <Totals run={run} now={now} />
          <Progress run={run} />
        </aside>
      </div>

      <RegionDrawer region={run.region} open={drawer} onClose={closeDrawer} />
    </main>
  );
}

/** The funnel's counts, ticking as code works (the numbers come from code, so the motion stays honest). */
export function Funnel({ run }: { run: SitingRun }) {
  const f = run.funnel;
  const cells: [string, number | undefined, string][] = [
    ["Candidates", f.candidates, "industrial parcels in your circle"],
    ["Pass the rules", f.passed_rules, `${f.excluded ?? 0} ruled out`],
    ["Trade-off set", f.tradeoff, `top ${f.tradeoff ?? "N"} by your priorities · ${f.dropped ?? 0} dropped`],
    ["AI review", f.shortlist, "every site in the trade-off set"],
  ];
  return (
    <section className="funnel" aria-label="Funnel">
      {cells.map(([name, value, note], i) => (
        <div key={name} className="funnel-cell">
          <span className="funnel-name">{name}</span>
          <span className="funnel-value">{value == null ? "–" : <Count value={value} />}</span>
          <span className="funnel-note">{note}</span>
          {i < cells.length - 1 && <span className="funnel-arrow" aria-hidden="true" />}
        </div>
      ))}
    </section>
  );
}

function Totals({ run, now }: { run: SitingRun; now: number }) {
  const u = run.usage ?? {};
  const review = run.stages.find((s) => s.key === "review");
  const seconds = review?.seconds ?? (review?.started_at ? secondsBetween(review.started_at, now) : null);
  return (
    <div className="panel totals">
      <h3>This run</h3>
      <dl>
        <div>
          <dt>AI review time</dt>
          <dd>{seconds != null ? duration(seconds) : "–"}</dd>
        </div>
        <div>
          <dt>Model calls</dt>
          <dd>
            <Count value={u.model_calls ?? 0} />
          </dd>
        </div>
        <div>
          <dt>Tokens in · out</dt>
          <dd>
            {num((u.tokens_in ?? 0) / 1000, 0)}k · {num((u.tokens_out ?? 0) / 1000, 0)}k
          </dd>
        </div>
        <div>
          <dt>Estimated cost</dt>
          <dd>${(u.cost_usd ?? 0).toFixed(2)}</dd>
        </div>
      </dl>
    </div>
  );
}

function Progress({ run }: { run: SitingRun }) {
  const p = run.review_progress ?? {};
  const total = (p.done ?? 0) + (p.running ?? 0) + (p.queued ?? 0) + (p.failed ?? 0);
  if (!total) return null;
  return (
    <div className="panel progress">
      <h3>Sites reviewed</h3>
      <div className="progress-bar" role="progressbar" aria-valuenow={p.done ?? 0} aria-valuemin={0} aria-valuemax={total}>
        <span style={{ width: `${((p.done ?? 0) / total) * 100}%` }} />
        <span className="progress-running" style={{ width: `${((p.running ?? 0) / total) * 100}%` }} />
      </div>
      <p className="small">
        {p.done ?? 0} done · {p.running ?? 0} running · {p.queued ?? 0} waiting{p.failed ? ` · ${p.failed} failed` : ""}
      </p>
    </div>
  );
}

/** One event as people read it. The auditor's objections get the most care: they are the moment the system catches itself. */
function EventCard({ event }: { event: SitingEvent }) {
  const who = event.agent ? AGENT_WORDS[event.agent] ?? event.agent : event.stage ? "Code" : "";
  const d = event.detail as Record<string, unknown>;
  if (event.kind === "objection") return <Objection event={event} />;
  if (event.kind === "code_check" && event.level === "headline") {
    const objections = (d.objections as { check: string; claim: string; why: string }[]) ?? [];
    return (
      <article className="ev ev-code">
        <EvHead event={event} who="Code check" kind="code" />
        <p className="ev-text">{event.summary.replace(/^Code check: /, "")}</p>
        {objections.map((o, i) => (
          <div key={i} className="ev-quote">
            <p className="claim">
              <span className="struck">{o.claim}</span>
            </p>
            <p className="ev-why">{o.why}</p>
          </div>
        ))}
        <p className="fineprint">Checked by code before the AI auditor reads the draft: cited passages exist, quotes and numbers match.</p>
      </article>
    );
  }
  if (event.kind === "live_source") {
    const items = (d.items as { title: string; url: string; text: string; reviewed: boolean }[]) ?? [];
    return (
      <article className="ev ev-live">
        <EvHead event={event} who={who} kind="agent" />
        <p className="ev-text">
          Live check found {items.length} item{items.length === 1 ? "" : "s"} newer than the pack. <span className="badge badge-unreviewed">unreviewed</span>
        </p>
        {items.slice(0, 2).map((item, i) => (
          <a key={i} className="ev-link" href={item.url} target="_blank" rel="noreferrer">
            {item.title}: {item.text.replace(/\*+/g, "").slice(0, 180)}
            {item.text.length > 180 ? "…" : ""}
          </a>
        ))}
      </article>
    );
  }
  if (event.kind === "verdict" || event.kind === "draft") {
    const verdict = (event.kind === "verdict" ? (d.verdict as { verdict?: string })?.verdict : (d.verdict as string)) as never;
    return (
      <article className={`ev ev-${event.kind}`}>
        <EvHead event={event} who={who} kind="agent" />
        <p className="ev-text">
          {event.kind === "draft" ? "Draft verdict " : "Verdict "}
          <VerdictChip verdict={verdict} />
          <span className="muted"> {event.summary.replace(/^.*?·/, "·")}</span>
        </p>
      </article>
    );
  }
  if (event.kind === "approved") {
    return (
      <article className="ev ev-approved">
        <EvHead event={event} who="AI auditor" kind="agent" />
        <p className="ev-text">Approved the draft: every check passed.</p>
      </article>
    );
  }
  if (event.kind === "decision") {
    return (
      <article className="ev ev-decision">
        <EvHead event={event} who="You" kind="person" />
        <p className="ev-text">{event.summary}</p>
      </article>
    );
  }
  if (event.kind === "tool_call") {
    const args = d.arguments as Record<string, unknown> | undefined;
    return (
      <article className="ev ev-tool">
        <EvHead event={event} who={who} kind="agent" />
        <p className="ev-text">
          <span className="mono">{event.summary.split("(")[0]}</span>
          {args && Object.keys(args).length ? <span className="mono muted"> {JSON.stringify(args).slice(0, 140)}</span> : null}
        </p>
      </article>
    );
  }
  const kind = event.stage && ["candidates", "rules", "measurements"].includes(event.stage) ? "code" : event.stage === "brief" ? "agent" : "code";
  return (
    <article className={`ev ev-${event.kind}`}>
      <EvHead event={event} who={who || "Code"} kind={kind} />
      <p className="ev-text">{event.summary}</p>
    </article>
  );
}

function EvHead({ event, who, kind }: { event: SitingEvent; who: string; kind: "code" | "agent" | "person" }) {
  return (
    <header className="ev-head">
      <WorkTag kind={kind} />
      <span className="ev-who">{who}</span>
      {event.site_id && <span className="ev-site mono">{event.site_id}</span>}
      <span className="grow" />
      <time className="mono small muted">{clock(event.ts)}</time>
    </header>
  );
}

/** The AI auditor rejects a claim: the claim struck through, the failed check, why, and what the adjudicator must change. */
function Objection({ event }: { event: SitingEvent }) {
  const reduced = useReducedMotion();
  const d = event.detail as { claim?: string; check?: string; why?: string; suggestion?: string };
  return (
    <article className="ev ev-objection">
      <EvHead event={event} who="AI auditor" kind="agent" />
      <p className="ev-check">
        Objection · <strong>{d.check}</strong>
      </p>
      <div className="ev-quote">
        {/* The line is on an inline span, so it strikes every wrapped line, not one line through the paragraph. */}
        <p className="claim">
          <motion.span
            className="struck"
            initial={reduced ? false : { backgroundSize: "0% 2px" }}
            animate={{ backgroundSize: "100% 2px" }}
            transition={{ duration: 0.6, ease: "easeOut", delay: 0.15 }}
          >
            {d.claim}
          </motion.span>
        </p>
        <p className="ev-why">{d.why}</p>
        {d.suggestion && (
          <motion.p className="ev-fix" initial={reduced ? false : { opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.6, duration: 0.3 }}>
            <span className="fix-label">Asked to revise:</span> {d.suggestion}
          </motion.p>
        )}
      </div>
    </article>
  );
}

const COLUMNS = ["Water", "Policy", "Community", "Adjudicator", "Critic"] as const;

/** Per-site grid: who worked on which site, how much, and where it ended (D17's trace view). A row filters the log. */
function TraceGrid(props: { events: SitingEvent[]; sites: Site[] | null; runId: string; owner: boolean; selected: string | null; onSite: (id: string) => void }) {
  const { events, sites, runId, owner, selected, onSite } = props;
  const shortlist = (sites ?? []).filter((s) => s.funnel_state === "shortlist").sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99));
  const tally = useMemo(() => {
    const out = new Map<string, number>();
    for (const e of events) if (e.site_id && e.agent) out.set(`${e.site_id}|${e.agent}|${e.kind}`, (out.get(`${e.site_id}|${e.agent}|${e.kind}`) ?? 0) + 1);
    return out;
  }, [events]);
  const [retry, setRetry] = useState<string | null>(null);
  if (!shortlist.length) return null;
  const count = (id: string, agent: string, kind: string) => tally.get(`${id}|${agent}|${kind}`) ?? 0;

  const cell = (site: Site, agent: (typeof COLUMNS)[number]) => {
    const finished = Boolean(site.verdict) || site.review.status === "done";
    const running = site.review.status === "running";
    const mark = finished ? <Check /> : running ? <Spinner /> : null;
    if (agent === "Adjudicator") {
      const drafts = count(site.id, "Adjudicator", "draft");
      return (
        <>
          {mark} {drafts ? `${drafts} draft${drafts === 1 ? "" : "s"}` : "–"}
        </>
      );
    }
    if (agent === "Critic") {
      const objections = count(site.id, "Critic", "objection");
      return (
        <>
          {mark} {objections} objection{objections === 1 ? "" : "s"}
          {site.verdict ? `, ${site.review.critic_approved ? "approved" : "not approved"} in round ${site.review.critic_rounds ?? 1}` : ""}
        </>
      );
    }
    const calls = count(site.id, agent, "tool_call");
    const live = count(site.id, agent, "live_source");
    return (
      <>
        {mark} {calls} tool call{calls === 1 ? "" : "s"}
        {live ? ` · ${live} live` : ""}
      </>
    );
  };

  return (
    <section className="panel trace" aria-label="Full trace">
      <header className="panel-head">
        <h2>Full trace</h2>
        <span className="muted small">
          The shortlist, by rank. Water, policy and community work in parallel; then the adjudicator and the AI auditor loop, up
          to three rounds. Select a site to see its entries in the activity below.
        </span>
      </header>
      <table className="table trace-table">
        <thead>
          <tr>
            <th>Site</th>
            {COLUMNS.map((c) => (
              <th key={c}>{AGENT_WORDS[c]}</th>
            ))}
            <th>Verdict</th>
          </tr>
        </thead>
        <tbody>
          {shortlist.map((site) => (
            <tr key={site.id} className={`trace-row ${selected === site.id ? "trace-on" : ""}`} onClick={() => onSite(site.id)}>
              <td>
                <button
                  type="button"
                  className="trace-site"
                  aria-pressed={selected === site.id}
                  onClick={(e) => {
                    e.stopPropagation();
                    onSite(site.id);
                  }}
                >
                  <span className="trace-rank">#{site.rank}</span> <span className="mono">{site.id}</span>
                  <span className="trace-name">{site.name}</span>
                </button>
              </td>
              {COLUMNS.map((c) => (
                <td key={c} className="trace-cell">
                  {cell(site, c)}
                </td>
              ))}
              <td>
                {site.verdict ? (
                  <VerdictChip verdict={site.verdict} />
                ) : site.review.status === "failed" ? (
                  <>
                    <span className="status status-failed">Failed</span>{" "}
                    {owner && (
                      <button
                        type="button"
                        className="link"
                        disabled={retry === site.id}
                        onClick={(e) => {
                          e.stopPropagation();
                          setRetry(site.id);
                          api.retryReview(runId, site.id).catch((reason) => alert(errorText(reason)));
                        }}
                      >
                        Retry
                      </button>
                    )}
                  </>
                ) : (
                  <span className="muted">{site.review.status ?? "waiting"}</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** While the agents work: the landing page's scene, in a popup that opens fresh each time. Illustration, not data. */
function WhileYouWait() {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  return (
    <div className="panel wait-panel">
      <p className="small">The AI specialists take a few minutes per site.</p>
      <button type="button" className="button soft big block" onClick={() => setOpen(true)}>
        Try it out while you wait
      </button>
      <p className="fineprint">A data centre in a garden: see how load, cooling and water tip the balance. Illustration, not data.</p>
      {open && <ScenePopup onClose={close} />}
    </div>
  );
}

function ScenePopup({ onClose }: { onClose: () => void }) {
  // The scene's sky, night and colours stay inside this box, so the run's page behind it never changes.
  const [box, setBox] = useState<HTMLDivElement | null>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const key = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", key);
    closeButton.current?.focus();
    const scroll = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", key);
      document.body.style.overflow = scroll;
    };
  }, [onClose]);

  return createPortal(
    <div className="viewer-backdrop scene-popup-backdrop" onClick={onClose}>
      <div className="scene-popup sky-box" ref={setBox} role="dialog" aria-modal="true" aria-label="See what happens: an illustration" onClick={(e) => e.stopPropagation()}>
        <button ref={closeButton} type="button" className="scene-popup-x" aria-label="Close" onClick={onClose}>
          ×
        </button>
        <div className="scene-popup-body">
          {box && (
            <Suspense fallback={<div className="scene-wait" aria-hidden="true" />}>
              <EquilibriumScene box={box} />
            </Suspense>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}
