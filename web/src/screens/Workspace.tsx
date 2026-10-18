import { Count } from "../components/Count";
import type { PickingInfo } from "@deck.gl/core";
import { LayoutGroup, motion } from "motion/react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, type FunnelState, type LayerData, type LayerIndex, type LayerSpec, type ParcelProps, type Site } from "../api";
import { VerdictChip } from "../components/bits";
import { flyTo, MapView, type Camera } from "../components/MapView";
import { Splitter } from "../components/Splitter";
import { useAsync, useReducedMotion } from "../hooks";
import {
  circleLayers,
  floodCells,
  FLOOD_COLOURS,
  GRID_COLOURS,
  GRID_STEPS,
  gridCells,
  HEAT_COLOURS,
  HEAT_STEPS,
  heatColumns,
  markerLayers,
  outlineLayer,
  parcelLayer,
  protectedLayer,
  RGB,
  ruledOutCells,
  substationPoints,
  VERDICT_RGB,
  WATER_COLOURS,
  waterColumns,
  type Marker,
} from "../mapLayers";
import { loadPicks, savePicks } from "../picks";
import { num, outranked, stressPercent, stressWords, VERDICT } from "../words";
import { Dossier } from "./Dossier";
import { useRun } from "./RunLayout";

type Filter = "all" | "rules" | "tradeoff";
type LayerId = "ruled_out" | "floods" | "water" | "heat" | "grid" | "none";

const FILTERS: { id: Filter; label: string; keep: (s: FunnelState) => boolean }[] = [
  { id: "all", label: "All candidates", keep: () => true },
  { id: "rules", label: "Pass the rules", keep: (s) => s !== "excluded" },
  { id: "tradeoff", label: "Trade-off set · AI reviewed", keep: (s) => s === "shortlist" },
];

// The layer switcher follows the five questions (docs/project.md §3): one layer at a time, never a combined colour.
const LAYERS: { id: LayerId; label: string; question: string }[] = [
  { id: "ruled_out", label: "Ruled out", question: "Is it allowed here?" },
  { id: "floods", label: "Floods", question: "Will it stay safe?" },
  { id: "water", label: "Water", question: "Will there be water?" },
  { id: "heat", label: "Heat", question: "Will there be water?" },
  { id: "grid", label: "Grid", question: "Can it get power?" },
  { id: "none", label: "None", question: "" },
];

// Column widths the reader set, kept between visits.
function stored(key: string, fallback: number): number {
  try {
    const v = Number(window.localStorage.getItem(key));
    return Number.isFinite(v) && v > 0 ? v : fallback;
  } catch {
    return fallback;
  }
}

function saveWidth(key: string, value: number) {
  try {
    window.localStorage.setItem(key, String(Math.round(value)));
  } catch {
    // private windows refuse storage; the widths still work for this visit
  }
}

const clampWidth = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));

export function Workspace() {
  const { run, sites, events } = useRun();
  const [listW, setListW] = useState(() => stored("ws.listW", 380));
  const [dossierW, setDossierW] = useState(() => stored("ws.dossierW", 640));
  const { runId } = useParams();
  const [picks, setPicks] = useState<string[]>(() => loadPicks(runId));
  useEffect(() => savePicks(runId, picks), [runId, picks]);
  const [params, setParams] = useSearchParams();
  const [filter, setFilter] = useState<Filter>("all");
  const [layer, setLayer] = useState<LayerId>("water");
  const [period, setPeriod] = useState<"today" | "2050">("today");
  const [showZones, setShowZones] = useState(true);
  const [map, setMap] = useState<google.maps.Map | null>(null);
  const reduced = useReducedMotion();
  const selected = params.get("site");
  const region = run?.region ?? "maharashtra";

  const index = useAsync<LayerIndex>(run ? () => api.layers(region) : null, [region, Boolean(run)]);
  const parcels = useAsync(run && run.status !== "draft" ? () => api.parcels(run.id) : null, [run?.id, run?.status, run?.review_progress?.done]);
  const boundary = useAsync(run ? () => api.boundary(region) : null, [region, Boolean(run)]);
  const outlines = useAsync(run ? () => api.outlines(region) : null, [region, Boolean(run)]);
  const threshold = run?.brief.heat_threshold_c ?? 32;
  const data = useLayerData(region, layer, threshold, Boolean(run));

  const byId = useMemo(() => new Map((sites ?? []).map((s) => [s.id, s])), [sites]);
  const keep = FILTERS.find((f) => f.id === filter)!.keep;
  const counts = useMemo(() => {
    const out: Record<Filter, number> = { all: 0, rules: 0, tradeoff: 0 };
    for (const s of sites ?? []) for (const f of FILTERS) if (f.keep(s.funnel_state)) out[f.id]++;
    return out;
  }, [sites]);

  const open = useCallback(
    (id: string | null) => {
      const next = new URLSearchParams(params);
      if (id) next.set("site", id);
      else next.delete("site");
      setParams(next, { replace: false });
    },
    [params, setParams],
  );

  // First view: the search circle, tilted, so columns read as columns.
  const camera: Camera | null = useMemo(() => {
    if (!run) return null;
    const a = run.brief.anchor;
    const km = run.brief.max_distance_km ?? 80;
    const zoom = Math.max(6.5, Math.min(11.5, 12.4 - Math.log2(km / 10))); // the circle fills the map
    return a?.lat != null ? { lat: a.lat, lon: a.lon!, zoom, tilt: 45, heading: -12 } : { lat: 19.1, lon: 73.0, zoom: 8, tilt: 45, heading: -12 };
  }, [run?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Opening a site flies to it; closing returns to the circle.
  useEffect(() => {
    if (!map || !camera) return;
    const site = selected ? byId.get(selected) : null;
    // The dossier is its own column now, so the parcel goes in the middle of the map, not left of an overlay.
    if (site) flyTo(map, { lat: site.lat, lon: site.lon, zoom: 13.2, tilt: 55, heading: -20 }, 1600, reduced);
  }, [map, selected, byId.size]); // eslint-disable-line react-hooks/exhaustive-deps

  const visibleParcel = useCallback((p: ParcelProps) => keep(p.funnel_state), [keep]);

  const layers = useMemo(() => {
    const out = [];
    const spec = index.value?.layers.find((l) => l.id === layer);
    if (data && spec) {
      if (layer === "water") out.push(waterColumns("water", data, period === "today" ? "today" : "y2050", { metres: 9_000, opacity: 0.72 }));
      if (layer === "heat") out.push(heatColumns("heat", data, period === "today" ? "now" : "ssp245", { metres: 7_000 }));
      if (layer === "floods") out.push(floodCells("floods", data));
      if (layer === "ruled_out") out.push(ruledOutCells("ruled_out", data));
      if (layer === "grid") out.push(gridCells("grid", data), substationPoints("substations", data));
    }
    if (boundary.value) out.push(outlineLayer("boundary", boundary.value, RGB.ink, 1.4));
    if (showZones && outlines.value) out.push(protectedLayer("zones", outlines.value));
    if (run?.brief.anchor?.lat != null) out.push(...circleLayers("circle", run.brief.anchor.lat, run.brief.anchor.lon!, run.brief.max_distance_km).slice(0, 1));
    if (parcels.value) out.push(parcelLayer("parcels", parcels.value, { visible: visibleParcel, selected }));
    const markers: Marker[] = (sites ?? [])
      .filter((s) => s.funnel_state === "shortlist")
      .map((s) => ({
        id: s.id,
        lat: s.lat,
        lon: s.lon,
        rank: s.rank,
        colour: s.verdict ? VERDICT_RGB[s.verdict] : RGB.ai,
        selected: s.id === selected,
        dim: !keep(s.funnel_state),
      }));
    out.push(...markerLayers("sites", markers));
    return out;
  }, [index.value, layer, data, period, boundary.value, showZones, outlines.value, run, parcels.value, visibleParcel, selected, sites, keep]);

  const tooltip = useCallback(
    (info: PickingInfo) => tooltipFor(info, layer, period, index.value?.layers.find((l) => l.id === layer)),
    [layer, period, index.value],
  );
  const click = useCallback(
    (info: PickingInfo) => {
      const object = info.object as { properties?: ParcelProps; id?: string } | undefined;
      const id = object?.properties?.site_id ?? (info.layer?.id === "sites-dots" ? object?.id : undefined);
      if (id) open(id);
    },
    [open],
  );

  if (!run || !camera) return <main className="page" />;
  const spec = index.value?.layers.find((l) => l.id === layer);
  const site = selected ? byId.get(selected) ?? null : null;
  const reviewedShortlist = (sites ?? []).filter((s) => s.funnel_state === "shortlist" && s.verdict);
  // Fewer than two sites in the trade-off set: nothing to compare, so each "Add to compare" becomes "Decide".
  const alone = (sites ?? []).filter((s) => s.funnel_state === "shortlist").length < 2;
  const togglePick = (id: string) => setPicks((have) => (have.includes(id) ? have.filter((x) => x !== id) : have.length >= 3 ? have : [...have, id]));
  const maxDossier = Math.max(380, (typeof window !== "undefined" ? window.innerWidth : 1600) - listW - 380);
  const widths = { ["--list-w" as string]: `${listW}px`, ["--dossier-w" as string]: `${clampWidth(dossierW, 380, maxDossier)}px` };

  return (
    <main className={`workspace ${site ? "has-dossier" : ""}`} style={widths}>
      <section className="ws-list" aria-label="Candidates">
        <div className="filters" role="tablist" aria-label="Funnel">
          {FILTERS.map((f) => (
            <button key={f.id} type="button" role="tab" aria-selected={filter === f.id} className="filter" onClick={() => setFilter(f.id)}>
              <span className="filter-count">
                <Count value={counts[f.id]} />
              </span>
              <span className="filter-label">{f.label}</span>
            </button>
          ))}
        </div>
        <SiteList sites={sites ?? []} keep={keep} selected={selected} onOpen={open} picks={alone ? null : picks} onPick={togglePick} budget={run.brief.review_budget ?? 5} />
        {alone && reviewedShortlist.length === 1 && (
          <div className="compare-bar">
            <span className="small">
              Only <span className="mono">{reviewedShortlist[0].id}</span> came through the trade-off set: nothing to compare it with.
            </span>
            <span className="grow" />
            <Link className="button primary big" to={`../decide?compare=${reviewedShortlist[0].id}`}>
              Decide →
            </Link>
          </div>
        )}
        {!alone && reviewedShortlist.length >= 2 && (
          <div className="compare-bar">
            <span className="small">
              <strong>{picks.length} of 3</strong> picked to compare
            </span>
            {picks.map((id) => (
              <span key={id} className="pick-chip mono">
                {id}
              </span>
            ))}
            <span className="grow" />
            {picks.length >= 2 ? (
              <Link className="button primary big" to={`../decide?compare=${picks.join(",")}`}>
                Compare in Decide →
              </Link>
            ) : (
              <span className="compare-hint">Tick 2 or 3 reviewed sites</span>
            )}
          </div>
        )}
      </section>

      <Splitter
        label="Resize the list and the map"
        onMove={(dx) => setListW((w) => clampWidth(w + dx, 260, 680))}
        onDone={() => setListW((w) => (saveWidth("ws.listW", w), w))}
      />

      <section className="ws-map">
        <MapView camera={camera} layers={layers} getTooltip={tooltip} onClick={click} onMap={setMap} label="Map of the candidates and the chosen layer">
          <div className="layer-bar" role="toolbar" aria-label="Map layer">
            {LAYERS.filter((l) => l.id === "none" || index.value?.layers.some((s) => s.id === l.id)).map((l) => (
              <button key={l.id} type="button" className="layer-btn" aria-pressed={layer === l.id} onClick={() => setLayer(l.id)} title={l.question}>
                {l.label}
              </button>
            ))}
            {(layer === "water" || layer === "heat") && (
              <div className="period" role="group" aria-label="Period">
                <button type="button" aria-pressed={period === "today"} onClick={() => setPeriod("today")}>
                  Today
                </button>
                <button type="button" aria-pressed={period === "2050"} onClick={() => setPeriod("2050")}>
                  2050
                </button>
              </div>
            )}
            <label className="zones">
              <input type="checkbox" checked={showZones} onChange={(e) => setShowZones(e.target.checked)} /> Protected areas and zones
            </label>
          </div>
          {spec && <Legend spec={spec} layer={layer} period={period} threshold={threshold} />}
        </MapView>
      </section>

      {site && (
        <Splitter
          label="Resize the map and the dossier"
          onMove={(dx) => setDossierW((w) => clampWidth(w - dx, 380, maxDossier))}
          onDone={() => setDossierW((w) => (saveWidth("ws.dossierW", w), w))}
        />
      )}
      {site && (
        <Dossier
          key={site.id}
          site={site}
          run={run}
          sites={sites ?? []}
          events={events}
          onClose={() => open(null)}
          onOpen={open}
          compare={{ picked: picks.includes(site.id), full: picks.length >= 3, onToggle: () => togglePick(site.id), alone }}
        />
      )}
    </main>
  );
}

function useLayerData(region: string, layer: LayerId, threshold: number, ready: boolean): LayerData | null {
  const [data, setData] = useState<LayerData | null>(null);
  useEffect(() => {
    if (!ready || layer === "none") {
      setData(null);
      return;
    }
    let cancelled = false;
    api
      .layer(region, layer, layer === "heat" ? threshold : undefined)
      .then((d) => !cancelled && setData(d))
      .catch(() => !cancelled && setData(null));
    return () => {
      cancelled = true;
    };
  }, [region, layer, threshold, ready]);
  return data;
}

// The trade-off set is the top N by your priorities, and the AI reviews all of it (team's request, 18 Oct). Sites
// below it are dropped at measurements, with the ones beaten on every measure.
const GROUPS: { id: string; state: FunnelState; title: string; has: (s: Site) => boolean }[] = [
  { id: "shortlist", state: "shortlist", title: "Trade-off set: reviewed by the AI specialists", has: (s) => s.funnel_state === "shortlist" },
  { id: "dropped", state: "dropped", title: "Dropped at measurements", has: (s) => s.funnel_state === "dropped" || s.funnel_state === "tradeoff" },
  { id: "excluded", state: "excluded", title: "Ruled out by a hard rule", has: (s) => s.funnel_state === "excluded" },
];

function SiteList(props: {
  sites: Site[];
  keep: (s: FunnelState) => boolean;
  selected: string | null;
  onOpen: (id: string) => void;
  picks: string[] | null; // null: nothing to compare, no tick boxes
  onPick: (id: string) => void;
  budget: number;
}) {
  const { sites, keep, selected, onOpen, picks, onPick, budget } = props;
  const [more, setMore] = useState<Record<string, boolean>>({});
  return (
    <LayoutGroup>
      <div className="groups">
        {GROUPS.filter((g) => keep(g.state)).map((group) => {
          const rows = sites
            .filter(group.has)
            .sort((a, b) => (a.rank ?? 999) - (b.rank ?? 999) || a.distance_km - b.distance_km);
          if (!rows.length) return null;
          const limit = more[group.id] || group.id === "shortlist" ? rows.length : 6;
          return (
            <motion.section key={group.id} layout className="group">
              <h3>
                {group.title} <span className="muted">· {rows.length}</span>
              </h3>
              <ul>
                {rows.slice(0, limit).map((site) => (
                  <motion.li key={site.id} layout className={site.funnel_state === "shortlist" && picks ? "site-li site-li-pick" : "site-li"}>
                    {site.funnel_state === "shortlist" && picks && (
                      <input
                        type="checkbox"
                        className="pick-box"
                        checked={picks.includes(site.id)}
                        disabled={!site.verdict || (!picks.includes(site.id) && picks.length >= 3)}
                        onChange={() => onPick(site.id)}
                        aria-label={`Compare ${site.id}`}
                        title={!site.verdict ? "Available once its review finishes" : picks.length >= 3 && !picks.includes(site.id) ? "Three at most" : "Add to the comparison"}
                      />
                    )}
                    <button type="button" className={`site-row ${selected === site.id ? "site-row-on" : ""}`} onClick={() => onOpen(site.id)}>
                      <span className={`rank rank-${outranked(site) ? "dropped" : site.funnel_state}`}>{site.rank ?? "·"}</span>
                      <span className="site-main">
                        <span className="site-name">
                          <span className="mono">{site.id}</span> {site.name}
                        </span>
                        <span className="site-meta">
                          {num(site.area_ha)} ha · {num(site.distance_km)} km away{site.district ? ` · ${site.district}` : ""}
                        </span>
                        <span className="site-reason">{reason(site, budget)}</span>
                      </span>
                      {site.funnel_state === "shortlist" && <VerdictChip verdict={site.verdict} />}
                    </button>
                  </motion.li>
                ))}
              </ul>
              {rows.length > limit && (
                <button type="button" className="link more" onClick={() => setMore((m) => ({ ...m, [group.id]: true }))}>
                  Show all {rows.length}
                </button>
              )}
            </motion.section>
          );
        })}
      </div>
    </LayoutGroup>
  );
}

function reason(site: Site, topN: number): string {
  if (site.funnel_state === "excluded") {
    const failed = site.exclusions.checks.filter((c) => !c.passed).map((c) => c.label);
    return failed.join(" · ");
  }
  if (outranked(site)) return `Unbeaten, but ranked #${site.rank} by your priorities: below the top ${topN}, so not in the trade-off set`;
  if (site.funnel_state === "dropped") {
    const by = site.resilience.dominated_by ?? [];
    return `${by.slice(0, 3).join(", ")}${by.length > 3 ? ` +${by.length - 3}` : ""} ${by.length === 1 ? "is" : "are"} as good or better on every measure`;
  }
  if (!site.verdict) return site.review.status === "running" ? "Being reviewed now…" : "Waiting for review";
  const m = site.resilience.metrics ?? {};
  const disagree = site.rank === 1 && site.verdict === "do_not_advance";
  return `${disagree ? "AI overturns code's #1 · " : ""}water 2050 ${stressWords(m.water_2050)} · substation ${num(m.grid_km)} km`;
}

function Legend({ spec, layer, period, threshold }: { spec: LayerSpec; layer: LayerId; period: "today" | "2050"; threshold: number }) {
  const entries: { colour: readonly number[]; label: string }[] = [];
  if (layer === "water") (spec.categories ?? []).forEach((c, i) => entries.push({ colour: WATER_COLOURS[i], label: c.label }));
  if (layer === "heat")
    HEAT_COLOURS.forEach((c, i) =>
      entries.push({ colour: c, label: i === 0 ? `< ${HEAT_STEPS[0]} days` : i === HEAT_COLOURS.length - 1 ? `${HEAT_STEPS[i - 1]}+ days` : `${HEAT_STEPS[i - 1]}–${HEAT_STEPS[i]} days` }),
    );
  if (layer === "floods") [1, 2, 3].forEach((n) => entries.push({ colour: FLOOD_COLOURS[n], label: n === 3 ? "3 or more floods" : `${n} mapped flood${n > 1 ? "s" : ""}` }));
  if (layer === "ruled_out") entries.push({ colour: [160, 44, 28, 200], label: "A hard rule applies (darker: more of the hexagon)" });
  if (layer === "grid")
    GRID_COLOURS.forEach((c, i) =>
      entries.push({ colour: c, label: i === 0 ? `< ${GRID_STEPS[0]} km to 220 kV+` : i === GRID_COLOURS.length - 1 ? `${GRID_STEPS[i - 1]}+ km` : `${GRID_STEPS[i - 1]}–${GRID_STEPS[i]} km` }),
    );
  const title =
    layer === "water"
      ? `Water stress ${period === "today" ? "today" : "in 2050"}`
      : layer === "heat"
        ? `Days a year above ${num(threshold)} °C, ${period === "today" ? "modelled today" : "2050 (ssp245)"}`
        : spec.label;
  return (
    <div className="legend-card">
      <strong>{title}</strong>
      <ul>
        {entries.map((e) => (
          <li key={e.label}>
            <span className="swatch" style={{ background: `rgba(${e.colour[0]},${e.colour[1]},${e.colour[2]},${(e.colour[3] ?? 255) / 255})` }} />
            {e.label}
          </li>
        ))}
      </ul>
      <p className="legend-note">{spec.caveat}</p>
      {layer === "heat" && <p className="legend-note">Shown, never compared: heat rules no site out and ranks none.</p>}
      <p className="legend-source">{spec.source}</p>
    </div>
  );
}

function tooltipFor(info: PickingInfo, layer: LayerId, period: "today" | "2050", spec: LayerSpec | undefined) {
  const object = info.object as unknown;
  if (!object) return null;
  const id = info.layer?.id ?? "";
  if (id === "parcels") {
    const p = (object as { properties: ParcelProps }).properties;
    return {
      html: `<strong>${p.site_id}</strong> ${p.name}<br/>${num(p.area_ha)} ha · ${p.funnel_state}${p.rank ? ` #${p.rank}` : ""}${p.verdict ? ` · ${VERDICT[p.verdict]}` : ""}`,
      className: "map-tip",
    };
  }
  if (id === "sites-dots") {
    const m = object as Marker;
    return { html: `<strong>${m.id}</strong>${m.rank ? ` · rank ${m.rank}` : ""}`, className: "map-tip" };
  }
  if (id === "substations") {
    const p = object as { name: string | null; kv: number | null };
    return { html: `${p.name ?? "Substation"} · ${p.kv ?? "?"} kV<br/><span>OpenStreetMap</span>`, className: "map-tip" };
  }
  if (id === "zones") {
    const p = (object as { properties: { kind: string; name: string | null } }).properties;
    return { html: `${p.name ?? "Unnamed"}<br/><span>${p.kind === "protected_area" ? "Protected area" : "Eco-sensitive zone, from OpenStreetMap, not checked against the gazette"}</span>`, className: "map-tip" };
  }
  const row = object as (string | number | null)[];
  if (!Array.isArray(row) || !spec) return null;
  const cols = spec.id === "heat" ? ["h3", "days_now", "days_ssp245", "days_ssp585"] : ["h3", ...(spec.columns ?? [])];
  const value = (name: string) => row[cols.indexOf(name)] as number | null;
  if (layer === "water") {
    const v = value(period === "today" ? "today" : "y2050");
    return { html: `Water stress ${period === "today" ? "today" : "in 2050"}: <strong>${stressWords(v)}</strong> (${stressPercent(v)})<br/><span>Basin scale: screening only</span>`, className: "map-tip" };
  }
  if (layer === "heat") return { html: `<strong>${num(Number(row[period === "today" ? 1 : 2]))}</strong> days a year above the threshold<br/><span>Modelled, CMIP6 median</span>`, className: "map-tip" };
  if (layer === "floods") return { html: `<strong>${row[1]}</strong> mapped flood events, 2000–2018`, className: "map-tip" };
  if (layer === "ruled_out") return { html: `A hard rule covers <strong>${Math.round(Number(row[1]) * 100)}%</strong> of this hexagon`, className: "map-tip" };
  if (layer === "grid") return { html: `<strong>${num(Number(row[1]))} km</strong> to the nearest 220 kV+ substation<br/>${row[2]} within 10 km`, className: "map-tip" };
  return null;
}
