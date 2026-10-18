import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, ApiError, errorText, type Site, type Verdict, type WhyRank } from "../api";
import { VerdictChip, WorkTag } from "../components/bits";
import { Markdown } from "../components/Markdown";
import { Radar, tradeoffSet } from "../components/Radar";
import { Splitter } from "../components/Splitter";
import { loadDraft, loadPicks, saveDraft, savePicks } from "../picks";
import { num, stressPercent, stressWords, VERDICT } from "../words";
import { useRun } from "./RunLayout";

const MEASURE_ROWS: { id: string; label: string; show: (v: number | null | undefined) => string; better: "lower" | "higher" }[] = [
  { id: "water_2050", label: "Water stress in 2050", show: (v) => `${stressWords(v)} · ${stressPercent(v)}`, better: "lower" },
  { id: "water_today", label: "Water stress today", show: (v) => `${stressWords(v)} · ${stressPercent(v)}`, better: "lower" },
  { id: "grid_km", label: "Nearest 220 kV+ substation", show: (v) => `${num(v)} km`, better: "lower" },
  { id: "substations_10km", label: "Substations within 10 km", show: (v) => num(v), better: "higher" },
  { id: "flood_events", label: "Mapped floods", show: (v) => num(v), better: "lower" },
];

// One line style per compared site, the same on the spider graph, the table and the decisions.
const SLOTS = [
  { color: "#1a1d1b", dash: undefined, line: "solid" },
  { color: "#0e5e52", dash: "7 5", line: "dashed" },
  { color: "#a35f00", dash: "2 4", line: "dotted" },
] as const;

// The five questions, one line each, from the record (code's facts and the specialists' counts).
const QUESTION_ROWS: { label: string; show: (s: Site) => string }[] = [
  {
    label: "1 · Is it allowed here?",
    show: (s) => (s.exclusions.passed ? `Yes${s.flags.length ? ` · ${s.flags.length} flag${s.flags.length === 1 ? "" : "s"}` : ""}` : "No: a hard rule rules it out"),
  },
  { label: "2 · Will it stay safe?", show: (s) => `${num(s.hazards.flood_events ?? 0)} mapped flood${s.hazards.flood_events === 1 ? "" : "s"}` },
  {
    label: "3 · Water, now and in 2050?",
    show: (s) => `${stressPercent(s.water.baseline_stress)} today → ${stressPercent(s.water.projected_2050)} in 2050`,
  },
  {
    label: "4 · Power?",
    show: (s) => `${s.power.nearest_ehv ? `${num(s.power.nearest_ehv.km)} km` : "–"} · ${num(s.power.ehv_within_10km ?? 0)} within 10 km`,
  },
  {
    label: "5 · The community around it?",
    show: (s) => `${s.concerns.length} concern${s.concerns.length === 1 ? "" : "s"} → ${s.commitments.length} promise${s.commitments.length === 1 ? "" : "s"}`,
  },
];

function SlotLine({ i }: { i: number }) {
  const slot = SLOTS[i] ?? SLOTS[0];
  return <span className="slot-line" style={{ borderTopColor: slot.color, borderTopStyle: slot.line }} aria-hidden="true" />;
}

// Two columns (team's request, 18 Oct): the comparison, with your decisions docked under it on the same columns, and the
// AI explainer beside it. Only the comparison scrolls.
// The explainer's column: dragged wider or narrower, never more than half the window.
const SIDE_MIN = 300;
const sideMax = () => Math.max(SIDE_MIN, Math.round(window.innerWidth / 2));
function storedSide(): number {
  try {
    const v = Number(window.localStorage.getItem("decide.sideW"));
    if (v > 0) return v;
  } catch {
    // no storage: the default below
  }
  return Math.round(window.innerWidth / 3);
}

export function Decide() {
  const { run, sites, setSites } = useRun();
  const { runId } = useParams();
  const [params] = useSearchParams();
  const shortlist = useMemo(() => (sites ?? []).filter((s) => s.funnel_state === "shortlist").sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99)), [sites]);
  const [picked, setPicked] = useState<string[]>([]);
  const [sideW, setSideW] = useState(storedSide);
  const opened = useRef(false);
  const focus = params.get("site");
  const compare = params.get("compare");

  // Open with what the workspace sent (?compare=a,b,c), else the picks kept from the workspace, else the site
  // asked about, else the top three. Once only: removing every chip leaves the comparison empty.
  useEffect(() => {
    if (opened.current || !shortlist.length) return;
    opened.current = true;
    const known = (ids: string[]) => ids.filter((id) => shortlist.some((s) => s.id === id)).slice(0, 3);
    const sent = known((compare ?? "").split(","));
    const kept = known(loadPicks(runId));
    if (sent.length) return setPicked(sent);
    if (kept.length) return setPicked(kept);
    const first = shortlist.slice(0, 3).map((s) => s.id);
    setPicked(focus && !first.includes(focus) ? [focus, ...first.slice(0, 2)] : first);
  }, [shortlist, focus, compare, runId]);
  useEffect(() => {
    if (opened.current) savePicks(runId, picked);
  }, [runId, picked]);

  if (!run || !sites) return <main className="page" />;
  const chosen = picked.map((id) => shortlist.find((s) => s.id === id)).filter((s): s is Site => Boolean(s));
  const toggle = (id: string) =>
    setPicked((have) => (have.includes(id) ? have.filter((x) => x !== id) : have.length >= 3 ? [...have.slice(1), id] : [...have, id]));
  const replace = (site: Site) => setSites(sites.map((s) => (s.id === site.id ? site : s)));
  const reference = tradeoffSet(sites);
  const bestWorst = (site: Site) => {
    const best: string[] = [];
    const worst: string[] = [];
    if (chosen.length > 1)
      for (const row of MEASURE_ROWS) {
        const mine = site.resilience.metrics?.[row.id];
        if (typeof mine !== "number") continue;
        const others = chosen.filter((o) => o !== site).map((o) => o.resilience.metrics?.[row.id]).filter((v): v is number => typeof v === "number");
        if (!others.length) continue;
        const better = (a: number, b: number) => (row.better === "lower" ? a < b : a > b);
        const words = row.label.charAt(0).toLowerCase() + row.label.slice(1);
        if (others.every((o) => better(mine, o))) best.push(words);
        if (others.every((o) => better(o, mine))) worst.push(words);
      }
    return { best: best.join(", ") || "nothing on its own", worst: worst.join(", ") || "nothing on its own" };
  };
  const memos = chosen.filter((s) => s.memo);
  const columns = { ["--cols" as string]: Math.max(chosen.length, 1) } as CSSProperties;
  const widths = { ["--side-w" as string]: `${Math.min(Math.max(sideW, SIDE_MIN), sideMax())}px` } as CSSProperties;

  return (
    <main className="decide" style={widths}>
      <div className="decide-main">
        <div className="decide-scroll">
          <div className="heading">
            <div className="heading-title">
              <p className="eyebrow">Step 3 · Decide</p>
              <h1>Which one, on what terms?</h1>
              <p className="muted">
                Code ranked the trade-off set by your priorities, and the AI specialists reviewed every site in it. Your decision is
                yours, recorded beside the AI's, never over it.
              </p>
            </div>
          </div>

          <div className="comparing" role="group" aria-label="Sites to compare">
            <span className="comparing-label">Comparing</span>
            {chosen.map((site, i) => (
              <span key={site.id} className="cmp-chip">
                <SlotLine i={i} />
                <span className="mono">{site.id}</span>
                <button type="button" className="cmp-x" onClick={() => toggle(site.id)} aria-label={`Remove ${site.id} from the comparison`}>
                  ×
                </button>
              </span>
            ))}
            <span className="comparing-rule" aria-hidden="true" />
            <span className="comparing-label">Add</span>
            {shortlist
              .filter((s) => !picked.includes(s.id))
              .map((site) => (
                <button
                  key={site.id}
                  type="button"
                  className="cmp-add mono"
                  disabled={picked.length >= 3 || !site.verdict}
                  title={!site.verdict ? "Available when its review finishes" : picked.length >= 3 ? "Remove a site to add another (three at most)" : "Add to the comparison"}
                  onClick={() => toggle(site.id)}
                >
                  + #{site.rank} {site.id}
                </button>
              ))}
          </div>

          {chosen.length > 0 && (
            <section className="radar-card radar-compare" aria-label="Measured factors">
              <Radar
                label={`Spider graph of measured factors for ${chosen.map((s) => s.id).join(", ")}`}
                reference={reference}
                series={chosen
                  .map((site, i) => ({ id: site.id, values: site.resilience.metrics ?? {}, color: SLOTS[i].color, dash: SLOTS[i].dash }))
                  .reverse()}
              />
              <div className="radar-side">
                <strong>Measured factors only</strong>
                <p className="small muted">
                  Each axis is relative to the {reference.length} sites in the trade-off set: the outer edge is the best of them, the
                  centre the worst. Policy and community findings are not scores, so they never appear here, and heat is shown, never
                  compared.
                </p>
                <ul className="radar-key">
                  {chosen.map((site, i) => (
                    <li key={site.id}>
                      <SlotLine i={i} /> <span className="mono">{site.id}</span> <span className="muted">{site.name}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </section>
          )}

          <section className="compare panel" aria-label="Compare">
            <table className="table compare-table">
              <colgroup>
                <col className="cmp-label-col" />
                {chosen.map((site) => (
                  <col key={site.id} />
                ))}
              </colgroup>
              <thead>
                <tr>
                  <th />
                  {chosen.map((site, i) => (
                    <th key={site.id}>
                      <span className="th-id">
                        <SlotLine i={i} /> <span className="mono">#{site.rank} {site.id}</span>
                      </span>
                      <span className="th-name">{site.name}</span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                <tr className="row-verdict">
                  <th>
                    <WorkTag kind="agent" /> AI verdict
                  </th>
                  {chosen.map((site) => (
                    <td key={site.id}>
                      <VerdictChip verdict={site.verdict} /> <span className="muted small cap">{site.confidence ?? ""} confidence</span>
                    </td>
                  ))}
                </tr>
                <tr className="row-group">
                  <th colSpan={chosen.length + 1}>The five questions</th>
                </tr>
                {QUESTION_ROWS.map((row) => (
                  <tr key={row.label}>
                    <th>{row.label}</th>
                    {chosen.map((site) => (
                      <td key={site.id}>{row.show(site)}</td>
                    ))}
                  </tr>
                ))}
                <tr className="row-group">
                  <th colSpan={chosen.length + 1}>Measured, by code</th>
                </tr>
                {MEASURE_ROWS.map((row) => {
                  const values = chosen.map((s) => s.resilience.metrics?.[row.id]);
                  const numeric = values.filter((v): v is number => typeof v === "number");
                  const best = numeric.length ? (row.better === "lower" ? Math.min(...numeric) : Math.max(...numeric)) : null;
                  const tied = numeric.every((v) => v === best); // all the same: nobody wins the row
                  return (
                    <tr key={row.id}>
                      <th>
                        <WorkTag kind="code" /> {row.label}
                      </th>
                      {chosen.map((site, i) => {
                        const wins = values[i] === best && numeric.length > 1 && !tied;
                        return (
                          <td key={site.id} className={wins ? "best" : ""}>
                            {row.show(values[i])}
                            {wins && <span className="best-chip">Best</span>}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
                <tr>
                  <th>Heat days above {num(run.brief.heat_threshold_c)} °C, 2050</th>
                  {chosen.map((site) => (
                    <td key={site.id} className="muted">
                      {num(site.hazards.heat_days_2050)} (shown, not compared)
                    </td>
                  ))}
                </tr>
                <tr>
                  <th>Promises asked of the developer</th>
                  {chosen.map((site) => (
                    <td key={site.id}>{site.commitments.length}</td>
                  ))}
                </tr>
                <tr>
                  <th>Open questions</th>
                  {chosen.map((site) => (
                    <td key={site.id}>{site.open_questions.length}</td>
                  ))}
                </tr>
                <tr className="row-best">
                  <th>Best of these on</th>
                  {chosen.map((site) => (
                    <td key={site.id}>{bestWorst(site).best}</td>
                  ))}
                </tr>
                <tr className="row-worst">
                  <th>Weakest of these on</th>
                  {chosen.map((site) => (
                    <td key={site.id}>{bestWorst(site).worst}</td>
                  ))}
                </tr>
                <tr>
                  <th />
                  {chosen.map((site) => (
                    <td key={site.id}>
                      <Link className="button small-btn" to={`../workspace?site=${site.id}`}>
                        Open the dossier
                      </Link>
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
            <p className="fineprint compare-note">Best value in each row in bold, marked Best (none when all are equal). There is no total: these quantities have no common unit, so no weights.</p>
          </section>

          {memos.length > 0 && (
            <section className="memos" aria-label="Siting memos">
              <h2>Siting memos</h2>
              {memos.map((site) => (
                <article key={site.id} id={`memo-${site.id}`} className="memo panel">
                  <div id={`memo-body-${site.id}`}>
                    <Markdown text={site.memo!.markdown} />
                  </div>
                </article>
              ))}
            </section>
          )}
        </div>

        <section className="decide-dock" aria-label="Your decisions">
          <div className="dock-grid" style={columns}>
            <div className="dock-label">
              <h2>
                <WorkTag kind="person" /> Your decision
              </h2>
              <p className="small muted">Recorded beside the AI's verdict, never over it.</p>
              {(run.read_only ?? run.is_sample) && (
                <p className="small">
                  {run.is_sample ? "The sample run" : "This run is someone else's: it"} is read-only. <Link to="/brief">Start your own run</Link> to
                  decide.
                </p>
              )}
            </div>
            {chosen.length ? (
              chosen.map((site, i) => <DecisionCell key={site.id} slot={i} runId={run.id} site={site} readOnly={run.read_only ?? run.is_sample} onSaved={replace} />)
            ) : (
              <p className="dock-cell muted">Add a reviewed site to compare and decide.</p>
            )}
          </div>
        </section>
      </div>

      <Splitter
        label="Resize the comparison and the explainer"
        onMove={(dx) => setSideW((w) => Math.min(Math.max(w - dx, SIDE_MIN), sideMax()))}
        onDone={() =>
          setSideW((w) => {
            try {
              window.localStorage.setItem("decide.sideW", String(w));
            } catch {
              // the width just isn't kept
            }
            return w;
          })
        }
      />

      <aside className="decide-side" aria-label="AI explainer">
        {shortlist.length >= 2 ? (
          <WhyThisRank runId={run.id} shortlist={shortlist} first={chosen[0]?.id} second={chosen[1]?.id} />
        ) : (
          <p className="muted">The explainer needs two reviewed sites.</p>
        )}
      </aside>
    </main>
  );
}

const AGREEMENT: Record<string, string> = {
  agrees: "The AI review agrees with code's order.",
  same_verdict: "Both have the same verdict, so code's order on your priorities separates them.",
};

/** Why one site is above another: the AI review's verdicts first (they carry the most weight), then code's ranking. */
function WhyThisRank({ runId, shortlist, first, second }: { runId: string; shortlist: Site[]; first?: string; second?: string }) {
  const [a, setA] = useState(first ?? shortlist[0].id);
  const [b, setB] = useState(second && second !== (first ?? shortlist[0].id) ? second : shortlist.find((s) => s.id !== (first ?? shortlist[0].id))!.id);
  const [why, setWhy] = useState<WhyRank | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const byId = useMemo(() => new Map(shortlist.map((s) => [s.id, s])), [shortlist]);
  const ask = async (x = a, y = b) => {
    if (x === y) return;
    setBusy(true);
    setError(null);
    try {
      setWhy(await api.whyRank(runId, x, y));
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  };
  const ai = why?.ai;
  const reviewed = ai ? [why?.higher ?? a, why?.lower ?? b].filter((id) => ai.sites[id]) : [];
  return (
    <section className="why" aria-label="Why this rank">
      <header className="why-head">
        <h2>Why this rank?</h2>
        <p className="muted small">The AI review's verdicts first, then code's ranking on your priorities. Computed by code and the agents; put into words by Gemini.</p>
      </header>
      <div className="why-ask">
        <select value={a} onChange={(e) => setA(e.target.value)} aria-label="First site">
          {shortlist.map((s) => (
            <option key={s.id} value={s.id}>
              #{s.rank} {s.id}
            </option>
          ))}
        </select>
        <span>against</span>
        <select value={b} onChange={(e) => setB(e.target.value)} aria-label="Second site">
          {shortlist.map((s) => (
            <option key={s.id} value={s.id}>
              #{s.rank} {s.id}
            </option>
          ))}
        </select>
        <button type="button" className="button primary" disabled={busy || a === b} onClick={() => ask()}>
          {busy ? "Working it out…" : "Explain"}
        </button>
      </div>
      {error && <div className="callout callout-bad">{error}</div>}
      {busy && !why && <p className="muted small">Gemini is reading both verdicts and code's ranking…</p>}
      {!busy && !why && !error && (
        <p className="why-empty">
          Pick two reviewed sites and press <strong>Explain</strong>: Gemini puts the AI review's verdicts and code's ranking side by
          side, in words. It runs only when you ask.
        </p>
      )}
      <AnimatePresence mode="wait">
        {why && (
          <motion.div key={`${why.higher ?? why.site}-${why.lower ?? ""}`} className="why-answer" initial={{ opacity: 0, y: 6 }} animate={{ opacity: busy ? 0.5 : 1, y: 0 }} exit={{ opacity: 0 }}>
            {(why.explanation || why.fact) && (
              <div className="why-words">
                <WorkTag kind="agent" />
                {(why.explanation || why.fact || "").split(/\n\s*\n/).map((para, i) => (
                  <p key={i}>{para}</p>
                ))}
              </div>
            )}

            {ai && reviewed.length > 0 && (
              <div className="why-block why-ai">
                <h3>
                  <WorkTag kind="agent" /> The AI review's verdicts
                </h3>
                {ai.agreement === "contradicts" ? (
                  <p className="why-flag">The AI review favours {ai.better_verdict}, against code's order on measured factors alone.</p>
                ) : (
                  AGREEMENT[ai.agreement] && <p className="small muted">{AGREEMENT[ai.agreement]}</p>
                )}
                {reviewed.map((id) => {
                  const s = ai.sites[id];
                  return (
                    <div key={id} className="why-ai-site">
                      <p className="why-ai-head">
                        <span className="mono">
                          #{byId.get(id)?.rank ?? s.code_rank} {id}
                        </span>
                        <VerdictChip verdict={s.verdict} />
                        <span className="small muted">
                          {s.confidence ?? "–"} confidence{s.critic_approved ? " · approved by the AI auditor" : ""}
                        </span>
                      </p>
                      <ul>
                        {s.reasons.slice(0, 3).map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    </div>
                  );
                })}
              </div>
            )}

            {why.kind === "ranked" && why.steps && (
              <div className="why-block">
                <h3>
                  <WorkTag kind="code" /> Code's ranking on your priorities
                </h3>
                <ol className="why-steps">
                  {why.steps.map((step) => (
                    <li key={step.measure} className={step.tied ? "tied" : "decides"}>
                      <span className="why-measure">{step.label}</span>
                      <span className="why-result">{step.tied ? "tied within tolerance, next priority" : "decides"}</span>
                      <span className="mono">
                        {why.higher}: {fmt(step[why.higher!])} · {why.lower}: {fmt(step[why.lower!])}
                      </span>
                    </li>
                  ))}
                </ol>
                {why.swap_at && (
                  <p className="small">
                    They would swap if {why.lower} were {why.swap_at.needs} {fmt(why.swap_at.value)} on {why.swap_at.measure.replace(/_/g, " ")}.
                  </p>
                )}
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}

function fmt(value: unknown): string {
  return typeof value === "number" ? num(value, value < 1 ? 3 : 2) : value == null ? "–" : String(value);
}

/** One site's decision, in the docked row, under that site's column. */
function DecisionCell({ slot, runId, site, readOnly, onSaved }: { slot: number; runId: string; site: Site; readOnly: boolean; onSaved: (site: Site) => void }) {
  // What is being written survives a visit to the workspace: a draft per site, until it is recorded.
  const [choice, setChoice] = useState<Verdict | null>(() => loadDraft(runId, site.id)?.choice ?? site.decision?.decision ?? null);
  const [reason, setReason] = useState(() => loadDraft(runId, site.id)?.reason ?? site.decision?.reason ?? "");
  useEffect(() => {
    if (readOnly) return;
    const same = choice === (site.decision?.decision ?? null) && reason === (site.decision?.reason ?? "");
    saveDraft(runId, site.id, same ? null : { choice, reason });
  }, [runId, site.id, site.decision, choice, reason, readOnly]);
  const [busy, setBusy] = useState<"save" | "memo" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const differs = choice !== null && site.verdict !== null && choice !== site.verdict;

  const save = async () => {
    if (!choice) return;
    setBusy("save");
    setError(null);
    try {
      const decision = await api.decide(runId, site.id, choice, reason.trim() || null);
      onSaved({ ...site, decision, memo: null });
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(null);
    }
  };
  const writeMemo = async () => {
    setBusy("memo");
    setError(null);
    try {
      const written = await api.memo(runId, site.id);
      onSaved({ ...site, memo: written });
      window.setTimeout(() => document.getElementById(`memo-${site.id}`)?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : errorText(reason));
    } finally {
      setBusy(null);
    }
  };
  const saved = site.decision;
  const unchanged = choice === saved?.decision && (reason.trim() || null) === (saved?.reason ?? null);
  return (
    <div className="dock-cell">
      <p className="dock-cell-head">
        <SlotLine i={slot} /> <span className="mono">{site.id}</span>
        <span className="grow" />
        <span className="small muted">AI</span> <VerdictChip verdict={site.verdict} />
      </p>
      <fieldset disabled={readOnly || busy !== null}>
        <legend className="sr-only">Your decision on {site.id}</legend>
        <div className="dec-opts">
          {(["advance", "conditional", "do_not_advance"] as Verdict[]).map((v) => (
            <button key={v} type="button" className={`dec-opt dec-${v}`} aria-pressed={choice === v} onClick={() => setChoice(v)}>
              {VERDICT[v]}
            </button>
          ))}
        </div>
        {differs && (
          <label className="reason">
            <span className="small">It differs from the AI verdict, so it needs a reason (both are kept).</span>
            <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why you decided differently" />
          </label>
        )}
        {!(saved && unchanged) && (
          <button type="button" className="button primary small-btn" onClick={save} disabled={!choice || (differs && !reason.trim()) || unchanged}>
            {busy === "save" ? "Saving…" : saved ? "Save the change" : "Record my decision"}
          </button>
        )}
      </fieldset>
      {saved && (
        <p className="small muted">
          Recorded: {VERDICT[saved.decision]} by {saved.by}
          {saved.differs_from_ai ? ` (AI said ${saved.ai_verdict ? VERDICT[saved.ai_verdict] : "–"})` : ""}.
        </p>
      )}
      {site.memo ? (
        <div className="memo-actions">
          <button
            type="button"
            className="button small-btn soft"
            onClick={() => document.getElementById(`memo-${site.id}`)?.scrollIntoView({ behavior: "smooth", block: "start" })}
          >
            Read the memo ↑
          </button>
          <a
            className="button small-btn soft"
            download={`siting-memo-${site.id}.md`}
            href={`data:text/markdown;charset=utf-8,${encodeURIComponent(site.memo.markdown)}`}
          >
            Download MD
          </a>
          <button type="button" className="button small-btn soft" onClick={() => printMemo(site)} title="Opens the print dialog: choose Save as PDF">
            Download PDF
          </button>
        </div>
      ) : (
        saved &&
        saved.decision !== "do_not_advance" &&
        !readOnly && (
          <button type="button" className="button small-btn soft" onClick={writeMemo} disabled={busy !== null}>
            {busy === "memo" ? "Writing the memo with Gemini Pro…" : "Write the siting memo"}
          </button>
        )
      )}
      {error && <div className="callout callout-bad">{error}</div>}
    </div>
  );
}

// The memo alone on a page, for the browser's print dialog ("Save as PDF"): no PDF library needed.
const PRINT_CSS = `
  @page { margin: 18mm 16mm; }
  body { font: 11pt/1.5 Georgia, "Times New Roman", serif; color: #1d1d1b; max-width: 720px; margin: 0 auto; }
  h1, h2, h3, h4 { font-family: system-ui, "Segoe UI", sans-serif; line-height: 1.25; margin: 1.2em 0 0.4em; break-after: avoid; }
  h1 { font-size: 18pt; } h2 { font-size: 14pt; } h3 { font-size: 12pt; }
  table { border-collapse: collapse; width: 100%; margin: 0.6em 0; font-size: 10pt; }
  th, td { border: 1px solid #c9c4b8; padding: 4px 6px; text-align: left; vertical-align: top; }
  a { color: #0e5e52; }
  li { margin: 0.15em 0; }
  .foot { margin-top: 2em; font: 9pt system-ui, sans-serif; color: #6b675e; border-top: 1px solid #c9c4b8; padding-top: 6px; }
`;

function printMemo(site: Site) {
  const body = document.getElementById(`memo-body-${site.id}`)?.innerHTML;
  if (!body) return;
  const frame = document.createElement("iframe");
  frame.setAttribute("aria-hidden", "true");
  frame.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden";
  frame.srcdoc = `<!doctype html><html><head><meta charset="utf-8"><title>siting-memo-${site.id}</title><style>${PRINT_CSS}</style></head><body>${body}<p class="foot">Buildable · siting memo for ${site.id} · screening, not certification</p></body></html>`;
  frame.onload = () => {
    const win = frame.contentWindow;
    if (!win) return frame.remove();
    win.addEventListener("afterprint", () => frame.remove());
    win.focus();
    win.print();
    window.setTimeout(() => frame.remove(), 120_000);
  };
  document.body.appendChild(frame);
}
