import { AnimatePresence, motion } from "motion/react";
import { useEffect } from "react";
import { api, type BuildReport } from "../api";
import { day, duration, utcStamp } from "../format";
import { useAsync } from "../hooks";
import { num } from "../words";
import { WorkTag } from "./bits";

const KIND: Record<string, "code" | "agent" | "person"> = { CODE: "code", AGENT: "agent", PERSON: "person" };

interface EeRow {
  stage: string;
  name: string;
  dataset: string;
  calls?: number;
  requests?: number;
  from_cache?: number | boolean;
  seconds?: number;
  scale_m?: number;
  models?: number;
}

interface Collector {
  model?: string;
  searches?: number;
  fetches?: number;
  drafts?: number;
  precedents?: number;
  gaps?: number;
  usage?: { model_calls?: number; cost_usd?: number };
  by_corpus?: Record<string, number>;
}

/** "How this region was built" (D24): the build report, so build-time work is visible at run time. */
export function RegionDrawer({ region, open, onClose }: { region: string; open: boolean; onClose: () => void }) {
  const { value: report, error } = useAsync<BuildReport>(open ? () => api.buildReport(region) : null, [region, open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div className="scrim" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} />
          <motion.aside
            className="drawer"
            role="dialog"
            aria-label="How this region was built"
            initial={{ x: 40, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: 40, opacity: 0 }}
            transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
          >
            <header className="drawer-head">
              <div>
                <p className="eyebrow">Build time · region pack</p>
                <h2>How {report?.region.label ?? "this region"} was built</h2>
              </div>
              <button type="button" className="button" onClick={onClose}>
                Close
              </button>
            </header>
            {error && <div className="callout callout-bad">{error}</div>}
            {report && <ReportBody report={report} />}
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}

function ReportBody({ report }: { report: BuildReport }) {
  const ee = (report.earth_engine as EeRow[] | undefined) ?? [];
  const agents = (report.agents as { scout?: { skipped_because?: string }; document_collector?: Collector } | undefined) ?? {};
  const collector = agents.document_collector;
  const checkpoints = (report.checkpoints as Record<string, { by: string; on: string; sha256: string }> | undefined) ?? {};
  const published = report.published as { on?: string; by?: string; documents_in_search?: number; standing?: string } | null;
  const c = report.counts;
  return (
    <div className="drawer-body">
      <p className="lead-sm">
        {published?.standing ? `${capital(published.standing)}` : `Status: ${report.region.status}`}
        {published?.on ? ` on ${day(published.on)}` : ""}
        {published?.by ? `, approved by ${published.by}` : ""}. Build {report.run_id}.
      </p>
      <dl className="count-grid">
        <Count name="Districts" value={c.districts} />
        <Count name="Industrial parcels" value={c.parcels} />
        <Count name="Protected areas" value={c.protected_areas} />
        <Count name="Eco-sensitive zones" value={c.eco_sensitive_zones} />
        <Count name="Substations, 220 kV+" value={c.substations} />
        <Count name="Approved documents" value={c.documents_approved} />
        <Count name="Map hexagons" value={c.hexagons} />
        <Count name="Map layers" value={c.layers} />
      </dl>

      <section className="drawer-section">
        <h3>Data and dates</h3>
        <ul className="plain">
          {report.data.openstreetmap?.snapshot && (
            <li>
              OpenStreetMap {report.data.openstreetmap.snapshot}, data to {utcStamp(report.data.openstreetmap.data_until ?? report.written)}.{" "}
              <span className="muted">{report.data.openstreetmap.licence}</span>
            </li>
          )}
          {Object.entries(report.data.datasets ?? {}).map(([key, text]) => (
            <li key={key}>
              <span className="mono-label">{key.replace(/_/g, " ")}</span> {text}
            </li>
          ))}
        </ul>
      </section>

      <section className="drawer-section">
        <h3>Earth Engine's work</h3>
        <p className="muted small">Computed once, at build time; a siting run makes no Earth Engine calls.</p>
        <table className="table">
          <thead>
            <tr>
              <th>Stage</th>
              <th>Export</th>
              <th>Dataset</th>
              <th className="r">Requests</th>
              <th className="r">From cache</th>
              <th className="r">Time</th>
            </tr>
          </thead>
          <tbody>
            {ee.map((row, i) => (
              <tr key={i}>
                <td className="mono">{row.stage}</td>
                <td>{row.name}</td>
                <td className="mono small">{row.dataset}</td>
                <td className="r mono">{row.calls ?? row.requests ?? "–"}</td>
                <td className="r mono">{typeof row.from_cache === "boolean" ? (row.from_cache ? "yes" : "no") : row.from_cache ?? "–"}</td>
                <td className="r mono">{row.seconds ? duration(row.seconds) : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="drawer-section">
        <h3>The two build-time agents</h3>
        <ul className="plain">
          <li>
            <WorkTag kind="agent" /> <strong>Scout</strong>:{" "}
            {agents.scout?.skipped_because ? `not run, because ${agents.scout.skipped_because}.` : "drafted the recipe of sources."}
          </li>
          {collector && (
            <li>
              <WorkTag kind="agent" /> <strong>Document collector</strong> ({collector.model}): {num(collector.searches)} searches,{" "}
              {num(collector.fetches)} pages fetched, {num(collector.drafts)} documents proposed
              {collector.by_corpus ? ` (${Object.entries(collector.by_corpus).map(([k, v]) => `${v} ${k}`).join(", ")})` : ""},{" "}
              {num(collector.precedents)} named projects kept as context only, {num(collector.gaps)} gaps recorded
              {collector.usage?.cost_usd != null ? `; about $${collector.usage.cost_usd.toFixed(2)} of model calls` : ""}.
            </li>
          )}
        </ul>
      </section>

      <section className="drawer-section">
        <h3>People who signed</h3>
        <ul className="plain">
          {Object.entries(checkpoints).map(([key, sign]) => (
            <li key={key}>
              <WorkTag kind="person" /> Checkpoint {key} ({key === "A" ? "the recipe" : "the pack and its documents"}): {sign.by}, {day(sign.on)}.{" "}
              <span className="mono small muted">sha256 {sign.sha256.slice(0, 12)}…</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="drawer-section">
        <h3>Every stage</h3>
        <ol className="stage-list">
          {report.stages.map((stage) => (
            <li key={stage.key}>
              <span className="stage-number">{stage.number}</span>
              <span>
                <span className="stage-head">
                  <strong>{stage.name}</strong> <WorkTag kind={KIND[stage.kind] ?? "code"} />
                </span>
                <span className="muted small">{stage.result}</span>
              </span>
            </li>
          ))}
        </ol>
      </section>
      <p className="fineprint">Screening, not certification. Zone shapes from OpenStreetMap as mapped, not checked against the gazette.</p>
    </div>
  );
}

function Count({ name, value }: { name: string; value: number | undefined }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{value != null ? num(value) : "–"}</dd>
    </div>
  );
}

function capital(text: string) {
  return text.charAt(0).toUpperCase() + text.slice(1);
}
