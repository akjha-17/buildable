import { motion } from "motion/react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, type SitingEvent, type SitingRun, type Site, type SourceEntry } from "../api";
import { WorkTag, VerdictChip } from "../components/bits";
import { Cited } from "../components/Cited";
import { Info } from "../components/Info";
import { medianValues, Radar, tradeoffSet } from "../components/Radar";
import { Numbering, parseToken, TOOL_WORDS, type CiteRef } from "../cite";
import { day } from "../format";
import { useAsync } from "../hooks";
import { num, outranked, stressPercent, stressWords, summaryPoints, thirdPerson, VERDICT } from "../words";

interface Props {
  site: Site;
  run: SitingRun;
  sites: Site[];
  events: SitingEvent[];
  onClose: () => void;
  onOpen: (id: string) => void;
  /** The workspace's comparison picks: this site in or out (three at most). */
  compare?: { picked: boolean; full: boolean; onToggle: () => void; alone?: boolean };
}

interface LiveItem {
  passage_id: string;
  title?: string;
  url?: string;
  published?: string;
  text?: string;
  found_on?: string;
}

/** One site's decision dossier: the same record for the developer and for the regulator and community (framing rule 2). */
export function Dossier({ site, run, sites, events, onClose, onOpen, compare }: Props) {
  const [lens, setLens] = useState<"developer" | "regulator">("developer");
  const [active, setActive] = useState<number | null>(null);
  const [open, setOpen] = useState<Set<string>>(new Set()); // every section starts closed: the whole dossier at one glance
  const sources = useAsync(() => api.sources(run.region), [run.region]);
  const summaryOpen = open.has("summary");
  const lensText = useAsync(site.verdict && summaryOpen ? () => api.lens(run.id, site.id, lens) : null, [run.id, site.id, lens, Boolean(site.verdict), summaryOpen]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const toggle = (id: string, force?: boolean) =>
    setOpen((was) => {
      const next = new Set(was);
      if (force ?? !next.has(id)) next.add(id);
      else next.delete(id);
      return next;
    });

  // A citation opens its source: the sources section opens and the entry scrolls into view.
  const showSource = (n: number) => {
    setActive(n);
    toggle("sources", true);
  };
  useEffect(() => {
    if (active === null) return;
    const timer = window.setTimeout(() => document.getElementById(`src-${active}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 60);
    return () => window.clearTimeout(timer);
  }, [active]);

  // The agents' words, in the third person.
  const reasons = useMemo(() => site.verdict_reasons.map((r) => thirdPerson(r, "the adjudicator")), [site]);

  // Number every citation once, in reading order, so [n] means the same thing all down the page.
  const numbering = useMemo(() => {
    const n = new Numbering();
    n.feed(reasons);
    for (const p of site.policy) p.passage_id && n.number(ref(p.passage_id));
    for (const w of site.water_supply) w.passage_id && n.number(ref(w.passage_id));
    for (const c of site.concerns) c.passage_id && n.number(ref(c.passage_id));
    n.feed(site.commitments.map((c) => c.commitment));
    n.feed(site.conflicts.flatMap((c) => c.values));
    n.feed(site.open_questions);
    return n;
  }, [site, reasons]);

  const index = useMemo(() => new Map((sources.value ?? []).map((s) => [s.id, s])), [sources.value]);
  // What the record itself says about a document, for when the sources list is not reachable.
  const known = useMemo(() => {
    const out = new Map<string, { title?: string; url?: string | null; status?: string | null }>();
    for (const p of site.policy) if (p.passage_id) out.set(p.passage_id.split("#")[0], { title: p.document, url: p.url, status: p.status });
    for (const c of site.concerns) if (c.passage_id) out.set(c.passage_id.split("#")[0], { title: c.evidence.slice(0, 80), url: c.url });
    for (const w of site.water_supply) if (w.passage_id) out.set(w.passage_id.split("#")[0], { title: w.source, url: w.url });
    return out;
  }, [site]);
  // Live web items keep their page in the run's events: every one links to where it was found (rule 4).
  const live = useMemo(() => {
    const out = new Map<string, LiveItem>();
    for (const e of events) {
      if (e.kind !== "live_source" || (e.site_id && e.site_id !== site.id)) continue;
      for (const item of ((e.detail as { items?: LiveItem[] }).items ?? [])) if (item.passage_id) out.set(item.passage_id, item);
    }
    return out;
  }, [events, site.id]);

  const cite = (text: string) => <Cited text={text} numbering={numbering} onCite={showSource} active={active} />;
  const mark = (passage?: string | null) => {
    if (!passage) return null;
    const r = parseToken(passage);
    if (!r) return null;
    const n = numbering.number(r);
    return (
      <button type="button" className={`cite ${active === n ? "cite-on" : ""}`} onClick={() => showSource(n)} aria-label={`Source ${n}`}>
        {n}
      </button>
    );
  };

  const m = site.resilience.metrics ?? {};
  const disagree = site.rank !== null && site.rank <= 2 && site.verdict === "do_not_advance";
  const reviewed = Boolean(site.verdict);
  const answers = (id: string) => site.commitments.filter((c) => c.answers_concern === id);
  const h = site.hazards;
  const p = site.power;
  const reference = tradeoffSet(sites);
  const failed = site.exclusions.checks.filter((c) => !c.passed);
  const mapsUrl = `https://www.google.com/maps/@?api=1&map_action=map&center=${site.lat},${site.lon}&zoom=17&basemap=satellite`;
  const section = (id: string, title: ReactNode, opts: { n?: number; badge?: ReactNode; info?: ReactNode }, body: ReactNode) => (
    <Section id={id} n={opts.n} title={title} badge={opts.badge} info={opts.info} open={open.has(id)} onToggle={() => toggle(id)}>
      {body}
    </Section>
  );

  return (
    <motion.aside
      className="dossier"
      role="dialog"
      aria-label={`Dossier for ${site.id}`}
      initial={{ opacity: 0, x: 32 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0, x: 32 }}
      transition={{ duration: 0.24, ease: [0.2, 0.8, 0.2, 1] }}
    >
      <header className="dossier-head">
        <div>
          <p className="eyebrow">
            Site dossier · <span className="mono">{site.id}</span>
            {site.rank ? ` · ranked ${site.rank} by code` : ""}
          </p>
          <h2>{site.name}</h2>
          <p className="muted small">
            {num(site.area_ha)} ha · {num(site.distance_km)} km from {run.brief.anchor?.name}
            {site.district ? ` · ${site.district} district` : ""}
            {site.estate ? ` · ${site.estate}` : ""}
          </p>
          <p className="dossier-links small">
            <a href={site.source} target="_blank" rel="noreferrer">
              Parcel on OpenStreetMap ↗
            </a>
            <a href={mapsUrl} target="_blank" rel="noreferrer">
              On Google Maps, satellite ↗
            </a>
          </p>
        </div>
        <button type="button" className="button" onClick={onClose}>
          Close
        </button>
      </header>

      <div className="dossier-scroll">
        <section className="verdict-row">
          {reviewed ? (
            <>
              <div>
                <span className="mini-label">
                  <WorkTag kind="agent" /> AI verdict
                </span>
                <VerdictChip verdict={site.verdict} />
              </div>
              <div>
                <span className="mini-label">Confidence</span>
                <strong className="cap">{site.confidence ?? "–"}</strong>
              </div>
              <div>
                <span className="mini-label">AI auditor</span>
                <span>
                  {site.review.critic_rounds ?? 0} round{site.review.critic_rounds === 1 ? "" : "s"},{" "}
                  {site.review.critic_approved ? "approved" : "not approved: open points stay visible"}
                </span>
              </div>
              <div>
                <span className="mini-label">
                  <WorkTag kind="person" /> Your decision
                </span>
                {site.decision && <VerdictChip verdict={site.decision.decision} />}
                {compare?.alone && (
                  <Link className="button small-btn primary" to={`../decide?compare=${site.id}`} title="The only site in the trade-off set: record your decision in Decide">
                    Decide →
                  </Link>
                )}
                {compare && !compare.alone && (
                  <button
                    type="button"
                    className={`button small-btn ${compare.picked ? "" : "primary"}`}
                    aria-pressed={compare.picked}
                    disabled={!compare.picked && compare.full}
                    title={!compare.picked && compare.full ? "Three at most: take one out first" : "Compare it in Decide with the other sites you pick"}
                    onClick={compare.onToggle}
                  >
                    {compare.picked ? "✓ In the comparison" : "Add to compare"}
                  </button>
                )}
              </div>
            </>
          ) : (
            <p className="muted">
              {site.funnel_state === "shortlist"
                ? "The AI specialists have not finished this site yet."
                : outranked(site)
                  ? `Unbeaten on the measures, but ranked #${site.rank} by your priorities, below the top ${run.brief.review_budget ?? 5} that form the trade-off set: code's facts only, no AI review.`
                  : site.funnel_state === "dropped"
                    ? "Dropped at measurements: another site is as good or better on every measure."
                    : "Ruled out by a hard rule at screening."}
            </p>
          )}
        </section>

        {disagree && (
          <div className="callout callout-ai">
            <strong>The AI review overturns the code's ranking.</strong> Code ranks this site {site.rank} on measured factors; the
            specialists found what the numbers can't show. Both are kept and shown.
          </div>
        )}

        {reference.length > 1 && Object.keys(m).length > 0 && (
          <section className="radar-card" aria-label="Measured factors">
            <Radar
              label={`Spider graph of ${site.id}'s measured factors against the trade-off set`}
              reference={reference}
              series={[
                { id: "median", values: medianValues(reference), color: "#8a8f8b", dash: "3 4", width: 1.4, fill: 0 },
                { id: site.id, values: m, color: "#0e5e52", width: 2.6, fill: 0.12 },
              ]}
            />
            <div className="radar-side">
              <div className="radar-title">
                <strong>Measured factors</strong>
                <Info label="About the spider graph">
                  Each axis compares {site.id} with the {reference.length} sites in the trade-off set: the outer edge is the best of
                  them, the centre the worst. Measured factors only: policy and community findings are never turned into scores,
                  and heat is shown, never compared.
                </Info>
              </div>
              <ul className="radar-key">
                <li>
                  <span className="key-line" style={{ borderTopColor: "#0e5e52" }} /> <span className="mono">{site.id}</span>
                </li>
                <li>
                  <span className="key-line key-dash" /> Middle of the trade-off set
                </li>
              </ul>
              <dl className="radar-values">
                <div>
                  <dt>Water today</dt>
                  <dd>{stressPercent(m.water_today)}</dd>
                </div>
                <div>
                  <dt>Water 2050</dt>
                  <dd>{stressPercent(m.water_2050)}</dd>
                </div>
                <div>
                  <dt>Grid</dt>
                  <dd>{num(m.grid_km)} km</dd>
                </div>
                <div>
                  <dt>Substations</dt>
                  <dd>{num(m.substations_10km)}</dd>
                </div>
                <div>
                  <dt>Floods</dt>
                  <dd>{num(m.flood_events)}</dd>
                </div>
              </dl>
            </div>
          </section>
        )}

        <div className="sections">
          {reviewed &&
            section(
              "summary",
              "Summary",
              { badge: lens === "developer" ? "For the developer" : "For the regulator and community", info: "Same evidence, two readers: the summary is written only from the record below, for whichever reader you choose." },
              <>
                <div className="lens-switch" role="group" aria-label="Lens">
                  <button type="button" aria-pressed={lens === "developer"} onClick={() => setLens("developer")}>
                    Developer
                  </button>
                  <button type="button" aria-pressed={lens === "regulator"} onClick={() => setLens("regulator")}>
                    Regulator and community
                  </button>
                </div>
                {lensText.loading && <p className="muted">Writing the summary from the record…</p>}
                {lensText.error && <p className="muted">{lensText.error}</p>}
                {lensText.value && <SummaryPoints points={summaryPoints(thirdPerson(lensText.value.text, "the review"))} cite={cite} />}
              </>,
            )}

          {reasons.length > 0 &&
            section(
              "why",
              "Why this verdict",
              { badge: `${reasons.length} reason${reasons.length === 1 ? "" : "s"}` },
              <ol className="reasons">
                {reasons.map((reasonText, i) => (
                  <li key={i}>{cite(reasonText)}</li>
                ))}
              </ol>,
            )}

          {section(
            "q1",
            "Is it allowed here?",
            {
              n: 1,
              badge: failed.length ? <span className="fail">{failed.length} rule{failed.length === 1 ? "" : "s"} rule it out</span> : <span className="pass">passes every rule</span>,
              info: "Hard rules, checked by code for every candidate. Excluding a notified eco-sensitive zone is a conservative screening choice, not the law; zone shapes are from OpenStreetMap, not checked against the gazette.",
            },
            <>
              <table className="table rules">
                <tbody>
                  {site.exclusions.checks.map((check) => (
                    <tr key={check.rule}>
                      <td className="mono">{check.rule}</td>
                      <td>{check.label}</td>
                      <td className="mono">{showValue(check.value, check.unit)}</td>
                      <td>{check.passed ? <span className="pass">passes</span> : <span className="fail">rules it out</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {site.flags.length > 0 && (
                <ul className="flags">
                  {site.flags.map((flag) => (
                    <li key={flag.id}>
                      <span className="flag">Flag</span> <strong>{flag.label}</strong>
                      {flag.detail.length ? `: ${flag.detail.join("; ")}` : ""} <span className="muted small">({flag.source})</span>
                    </li>
                  ))}
                </ul>
              )}
              {site.policy.length > 0 && (
                <>
                  <h4>What policy says here</h4>
                  <ul className="claims">
                    {site.policy.map((claim, i) => (
                      <li key={i}>
                        <span className={`status-badge st-${claim.status ?? "unknown"}`}>{claim.status ?? "status unknown"}</span>
                        {claim.reviewed === false && <span className="badge badge-unreviewed">unreviewed</span>} {thirdPerson(claim.claim, "the policy specialist")} {mark(claim.passage_id)}
                        <span className="claim-doc">{claim.document}</span>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              {site.policy_summary && <p className="summary">{cite(thirdPerson(site.policy_summary, "the policy specialist"))}</p>}
            </>,
          )}

          {section(
            "q2",
            "Will it stay safe?",
            {
              n: 2,
              badge: `${h.flood_events ?? 0} mapped flood${h.flood_events === 1 ? "" : "s"}`,
              info: (
                <>
                  Floods from the Global Flood Database, 2000–2018: two or more rule a site out (R4). Heat is shown, never compared.
                  {h.heat_note ? ` ${h.heat_note}` : ""}
                </>
              ),
            },
            <dl className="facts-grid">
              <Fact name="Mapped floods, 2000–2018" value={`${h.flood_events ?? 0}`} />
              <Fact
                name={`Days a year above ${num(h.heat_threshold_c)} °C`}
                value={`${num(h.heat_days_now)} → ${num(h.heat_days_2050)}`}
                note={`Today → 2050 (${h.heat_scenario ?? "ssp245"}), range ${h.heat_days_2050_range ? h.heat_days_2050_range.map((v) => num(v)).join("–") : "–"}`}
              />
            </dl>,
          )}

          {section(
            "q3",
            "Will there be water, now and in 2050?",
            {
              n: 3,
              badge: `${stressWords(site.water.projected_2050)} in 2050`,
              info: `${site.water.scale_caveat ?? "Basin scale: screening only."} A basin's value cannot clear a single parcel. Water stress from WRI Aqueduct 4.0, business as usual.`,
            },
            <>
              <dl className="facts-grid">
                <Fact name="Water stress today" value={`${stressWords(site.water.baseline_stress)} (${stressPercent(site.water.baseline_stress)})`} />
                <Fact name="In 2050" value={`${stressWords(site.water.projected_2050)} (${stressPercent(site.water.projected_2050)})`} />
              </dl>
              {site.water_demand_text && (
                <p className="demand">
                  <WorkTag kind="code" /> {site.water_demand_text}
                </p>
              )}
              {site.water_supply.length > 0 && (
                <>
                  <h4>Where the water would come from</h4>
                  <ul className="claims">
                    {site.water_supply.map((w, i) => (
                      <li key={i}>
                        <span className={`status-badge ws-${w.status}`}>{w.status}</span> <strong>{w.source}</strong>: {thirdPerson(w.claim, "the water specialist")} {mark(w.passage_id)}
                      </li>
                    ))}
                  </ul>
                </>
              )}
              {site.water_summary && <p className="summary">{cite(thirdPerson(site.water_summary, "the water specialist"))}</p>}
            </>,
          )}

          {section(
            "q4",
            "Can it get power, reliably and cleanly?",
            {
              n: 4,
              badge: p.nearest_ehv ? `${num(p.nearest_ehv.km)} km to 220 kV+` : undefined,
              info: "Substations from OpenStreetMap. Two or more within 10 km means two independent feeds are possible, never proven: they may share an upstream line.",
            },
            <>
              <dl className="facts-grid">
                <Fact
                  name="Nearest 220 kV+ substation"
                  value={p.nearest_ehv ? `${num(p.nearest_ehv.km)} km` : "–"}
                  note={p.nearest_ehv ? `${p.nearest_ehv.name ?? "unnamed"}, ${p.nearest_ehv.kv ?? "?"} kV` : undefined}
                />
                <Fact name="Substations within 10 km" value={`${p.ehv_within_10km ?? 0}`} />
                <Fact name="400 kV within 10 km" value={`${p.ehv_400kv_within_10km ?? 0}`} />
                <Fact name="Planned by the go-live year" value={p.planned_ehv_by_online_year == null ? "not in this pack" : p.planned_ehv_by_online_year ? "yes" : "no"} />
              </dl>
              <p className="small">Connection capacity: {p.grid_capacity ?? "unconfirmed, confirm with the transmission utility"}.</p>
            </>,
          )}

          {section(
            "q5",
            "What would it mean for the community around it?",
            {
              n: 5,
              badge: reviewed ? `${site.concerns.length} concern${site.concerns.length === 1 ? "" : "s"} · ${site.commitments.length} promise${site.commitments.length === 1 ? "" : "s"}` : undefined,
              info: "Concern mapping, never protest avoidance: concerns never decide the verdict, and they are never drawn on the map. Each concern is answered by a promise the developer would make.",
            },
            <>
              {site.concerns.length === 0 && <p className="muted">{reviewed ? "No sourced concerns were found near this site." : "Concerns come from the community specialist's review."}</p>}
              <ul className="concerns">
                {site.concerns.map((concern) => (
                  <li key={concern.id}>
                    <div className="concern">
                      <span className="mono muted">{concern.id}</span> <strong>Concern to address:</strong> {concern.concern} {mark(concern.passage_id)}
                      {concern.reviewed === false && <span className="badge badge-unreviewed">unreviewed</span>}
                      <p className="evidence">{concern.evidence}</p>
                      {concern.original && <p className="original">{concern.original}</p>}
                    </div>
                    {answers(concern.id).map((c, i) => (
                      <div key={i} className="promise">
                        <span className="promise-label">Promise</span> {cite(thirdPerson(c.commitment, "the developer"))}
                        {c.cost_note && <span className="muted small"> · {c.cost_note}</span>}
                      </div>
                    ))}
                  </li>
                ))}
              </ul>
              {site.community_summary && <p className="summary">{cite(thirdPerson(site.community_summary, "the community specialist"))}</p>}
            </>,
          )}

          {site.conflicts.length > 0 &&
            section(
              "conflicts",
              "Where the evidence disagrees",
              { badge: `${site.conflicts.length}` },
              site.conflicts.map((conflict, i) => (
                <div key={i} className="conflict">
                  <strong>{conflict.topic}</strong>
                  <ul>
                    {conflict.values.map((value, j) => (
                      <li key={j}>{cite(thirdPerson(value, "the adjudicator"))}</li>
                    ))}
                  </ul>
                </div>
              )),
            )}

          {site.open_questions.length > 0 &&
            section(
              "open",
              "Still to confirm (open diligence)",
              { badge: `${site.open_questions.length}` },
              <ul className="open">
                {site.open_questions.map((q, i) => (
                  <li key={i}>{cite(thirdPerson(q, "the adjudicator"))}</li>
                ))}
              </ul>,
            )}

          {section(
            "facts",
            "Also shown, not scored",
            { info: "Facts that inform the reader but decide nothing: they never rule a site out and never change its rank." },
            <dl className="facts-grid">
              <Fact name="Seismic zone" value={site.facts.seismic_zone ?? "not in this pack"} />
              <Fact name="Nearest subsea cable landing" value={site.facts.cable_landing_km != null ? `${num(site.facts.cable_landing_km)} km` : "not in this pack"} />
            </dl>,
          )}

          {section(
            "sources",
            "Sources",
            {
              badge: `${numbering.entries().length}`,
              info: "Every numbered citation in the dossier opens its entry here. Documents come from the region pack's approved sources; live web items were found during this run, after the pack was built, and stay labelled unreviewed until a person checks them.",
            },
            <>
              <ol className="rail-list">
                {numbering.entries().map((entry) => (
                  <EvidenceItem key={entry.key} n={entry.n} refs={entry.refs} index={index} known={known} live={live} active={active === entry.n} />
                ))}
              </ol>
              {sources.error && <p className="fineprint">The pack's source list is not reachable; links come from the record itself.</p>}
            </>,
          )}

          {section(
            "metadata",
            "Metadata",
            { badge: site.provenance.pack ? `${site.provenance.pack.name} pack v${site.provenance.pack.version}` : undefined },
            <>
              <dl className="meta-grid">
                <div>
                  <dt>Run</dt>
                  <dd className="mono">{run.id}</dd>
                </div>
                <div>
                  <dt>Region pack</dt>
                  <dd>{site.provenance.pack ? `${site.provenance.pack.name}, version ${site.provenance.pack.version}, ${site.provenance.pack.status}` : "–"}</dd>
                </div>
                <div>
                  <dt>Facts computed</dt>
                  <dd>{site.provenance.computed_at ? day(site.provenance.computed_at) : "–"}</dd>
                </div>
                <div>
                  <dt>Measured</dt>
                  <dd>
                    water today {stressPercent(m.water_today)}, 2050 {stressPercent(m.water_2050)}, substation {num(m.grid_km)} km
                  </dd>
                </div>
              </dl>
              <h4>Datasets behind the numbers</h4>
              <ul className="plain small">
                {Object.entries(site.provenance.datasets ?? {}).map(([key, text]) => (
                  <li key={key}>
                    <span className="mono-label">{key.replace(/_/g, " ")}</span> {text}
                  </li>
                ))}
              </ul>
            </>,
          )}
        </div>

        <p className="screening-note">
          <strong>Screening, not certification.</strong> This shortlist is a place to start investigating, never a substitute for a
          hydrological or environmental study.
        </p>
      </div>

      <Neighbours site={site} sites={sites} onOpen={onOpen} />
    </motion.aside>
  );
}

function ref(passage: string): CiteRef {
  return parseToken(passage) ?? { key: passage, kind: "document", doc: passage, passage: null };
}

function showValue(value: unknown, unit: string | null): string {
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (typeof value === "number") return unit === "share" ? `${Math.round(value * 100)}%` : `${num(value)}${unit && unit !== "share" ? ` ${unit}` : ""}`;
  return value == null ? "–" : String(value);
}

/** The summary, brief: its first four points, the rest a click away. */
function SummaryPoints({ points, cite }: { points: string[]; cite: (text: string) => ReactNode }) {
  const [all, setAll] = useState(false);
  const shown = all ? points : points.slice(0, 4);
  return (
    <>
      <ul className="summary-points">
        {shown.map((point, i) => (
          <li key={i}>{cite(point)}</li>
        ))}
      </ul>
      {points.length > 4 && (
        <button type="button" className="link small" onClick={() => setAll((a) => !a)}>
          {all ? "Show fewer" : `Show all ${points.length} points`}
        </button>
      )}
    </>
  );
}

/** A collapsible section: the title, a one-line peek at what is inside, and an "i" for how the data was made. */
function Section(props: { id: string; n?: number; title: ReactNode; badge?: ReactNode; info?: ReactNode; open: boolean; onToggle: () => void; children: ReactNode }) {
  const { id, n, title, badge, info, open, onToggle, children } = props;
  return (
    <section className={`dsec ${open ? "dsec-open" : ""}`} aria-labelledby={`dsec-${id}`}>
      <div className="dsec-head">
        <button type="button" id={`dsec-${id}`} className="dsec-toggle" aria-expanded={open} aria-controls={`dsec-body-${id}`} onClick={onToggle}>
          <svg className="dsec-chevron" viewBox="0 0 16 16" aria-hidden="true">
            <path d="M6 4l4 4-4 4" />
          </svg>
          {n !== undefined && <span className="q-n">{n}</span>}
          <span className="dsec-title">{title}</span>
          {badge && <span className="dsec-badge">{badge}</span>}
        </button>
        {info && <Info label={`About ${typeof title === "string" ? title.toLowerCase() : "this section"}`}>{info}</Info>}
      </div>
      {open && (
        <div className="dsec-body" id={`dsec-body-${id}`}>
          {children}
        </div>
      )}
    </section>
  );
}

function Fact({ name, value, note }: { name: string; value: string; note?: string }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{value}</dd>
      {note && <span className="fact-note">{note}</span>}
    </div>
  );
}

function EvidenceItem({
  n,
  refs,
  index,
  known,
  live,
  active,
}: {
  n: number;
  refs: CiteRef[];
  index: Map<string, SourceEntry>;
  known: Map<string, { title?: string; url?: string | null; status?: string | null }>;
  live: Map<string, LiveItem>;
  active: boolean;
}) {
  const first = refs[0];
  const li = (body: ReactNode) => (
    <li id={`src-${n}`} className={active ? "rail-on" : ""}>
      <span className="rail-n">{n}</span>
      <div>{body}</div>
    </li>
  );
  if (!first) return null;
  if (first.kind === "tool")
    return li(
      <>
        <WorkTag kind="code" /> <strong>{TOOL_WORDS[first.doc] ?? first.doc}</strong>
        <span className="muted small"> · tool output, checked by code against the draft</span>
      </>,
    );
  if (first.kind === "live") {
    const item = live.get(first.doc);
    return li(
      <>
        <span className="badge badge-unreviewed">unreviewed</span>{" "}
        {item?.url ? (
          <a href={item.url} target="_blank" rel="noreferrer">
            <strong>{item.title || "Live web item"}</strong> ↗
          </a>
        ) : (
          <strong>Live web item</strong>
        )}
        <span className="muted small">
          {" "}
          · found during this run, after the pack was built{item?.published ? ` · published ${item.published}` : ""}
        </span>
        {item?.text && <span className="live-text small">“{item.text.replace(/\*+/g, "").slice(0, 220)}{item.text.length > 220 ? "…" : ""}”</span>}
        {item?.url && <span className="url small">{item.url.replace(/^https?:\/\/(www\.)?/, "").slice(0, 70)}</span>}
      </>,
    );
  }
  const entry = index.get(first.doc);
  const fallback = known.get(first.doc);
  const title = entry?.title ?? fallback?.title ?? first.doc;
  const url = entry?.url ?? fallback?.url;
  const passages = refs.map((r) => r.passage).filter(Boolean);
  return li(
    <>
      {url ? (
        <a href={url} target="_blank" rel="noreferrer">
          <strong>{title}</strong> ↗
        </a>
      ) : (
        <strong>{title}</strong>
      )}
      <span className="muted small">
        {[entry?.issuer, entry?.status ?? fallback?.status, entry?.date].filter(Boolean).join(" · ")}
        {passages.length ? ` · passages ${passages.join(", ")}` : ""}
      </span>
      {entry && (
        <span className="chain small">
          Found by {entry.found_by ?? "the document collector"}
          {entry.found_query ? ` searching “${entry.found_query}”` : ""}
          {entry.approved_by ? ` · approved by ${entry.approved_by}${entry.approved_on ? `, ${day(entry.approved_on)}` : ""}` : ""}
        </span>
      )}
    </>,
  );
}

/** Previous and next site, docked at the foot of the dossier so they are always within reach. */
function Neighbours({ site, sites, onOpen }: { site: Site; sites: Site[]; onOpen: (id: string) => void }) {
  const list = sites
    .filter((s) => s.funnel_state === site.funnel_state)
    .sort((a, b) => (a.rank ?? 999) - (b.rank ?? 999) || a.distance_km - b.distance_km);
  const i = list.findIndex((s) => s.id === site.id);
  if (i < 0 || list.length < 2) return null;
  const prev = list[(i - 1 + list.length) % list.length];
  const next = list[(i + 1) % list.length];
  const words = (s: Site) => (s.verdict ? VERDICT[s.verdict] : s.rank ? `#${s.rank}` : "");
  return (
    <footer className="dossier-foot">
      <button type="button" className="button" onClick={() => onOpen(prev.id)}>
        ← {prev.id} <span className="muted small">{words(prev)}</span>
      </button>
      <span className="muted small">
        {i + 1} of {list.length}
      </span>
      <button type="button" className="button" onClick={() => onOpen(next.id)}>
        {next.id} <span className="muted small">{words(next)}</span> →
      </button>
    </footer>
  );
}
