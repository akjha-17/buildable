// The spider graph of measured factors (D15, extended 18 Oct to the dossier). Every axis is relative to the trade-off
// set: the outer edge is the best of those sites, the centre the worst. Measured factors only: policy and community
// findings are never scores, and heat is shown, never compared (D45), so neither is an axis.

import type { Site } from "../api";

export interface RadarAxis {
  id: string;
  label: string;
  better: "lower" | "higher";
}

export interface RadarSeries {
  id: string;
  values: Record<string, number | null | undefined>;
  color: string;
  dash?: string;
  width?: number;
  fill?: number;
}

export const MEASURED_AXES: RadarAxis[] = [
  { id: "water_today", label: "Water today", better: "lower" },
  { id: "water_2050", label: "Water 2050", better: "lower" },
  { id: "flood_events", label: "Few floods", better: "lower" },
  { id: "grid_km", label: "Grid nearby", better: "lower" },
  { id: "substations_10km", label: "Substations", better: "higher" },
];

/** The sites every axis is measured against: the trade-off set (the shortlist is part of it). */
export function tradeoffSet(sites: Site[]): Site[] {
  return sites.filter((s) => s.funnel_state === "tradeoff" || s.funnel_state === "shortlist");
}

/** The middle of the reference sites on every axis, drawn faintly so one site has something to sit against. */
export function medianValues(reference: Site[], axes: RadarAxis[] = MEASURED_AXES): Record<string, number | null> {
  const out: Record<string, number | null> = {};
  for (const axis of axes) {
    const values = reference.map((s) => s.resilience.metrics?.[axis.id]).filter((v): v is number => typeof v === "number").sort((a, b) => a - b);
    out[axis.id] = values.length ? values[Math.floor(values.length / 2)] : null;
  }
  return out;
}

export function Radar({ series, reference, axes = MEASURED_AXES, label }: { series: RadarSeries[]; reference: Site[]; axes?: RadarAxis[]; label: string }) {
  const W = 380;
  const H = 280;
  const cx = W / 2;
  const cy = 146;
  const R = 100;
  const inner = 12;
  const angle = (i: number) => ((-90 + (i * 360) / axes.length) * Math.PI) / 180;
  const ranges = axes.map((axis) => {
    const values = reference.map((s) => s.resilience.metrics?.[axis.id]).filter((v): v is number => typeof v === "number");
    return values.length ? [Math.min(...values), Math.max(...values)] : [0, 1];
  });
  const point = (i: number, t: number) => {
    const r = inner + t * (R - inner);
    return [cx + r * Math.cos(angle(i)), cy + r * Math.sin(angle(i))];
  };
  const polygon = (t: (i: number) => number) => axes.map((_, i) => point(i, t(i)).map((v) => v.toFixed(1)).join(",")).join(" ");
  const score = (axis: RadarAxis, i: number, value: number | null | undefined) => {
    if (typeof value !== "number") return 0;
    const [lo, hi] = ranges[i];
    let t = hi === lo ? 1 : (value - lo) / (hi - lo);
    if (axis.better === "lower") t = 1 - t;
    return Math.max(0, Math.min(1, t));
  };
  return (
    <svg className="radar" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      {[1, 0.66, 0.33].map((t, k) => (
        <polygon key={t} points={polygon(() => t)} className={k === 0 ? "radar-rim" : "radar-ring"} />
      ))}
      {axes.map((_, i) => {
        const [x, y] = point(i, 1);
        return <line key={i} x1={cx} y1={cy} x2={x} y2={y} className="radar-spoke" />;
      })}
      {series.map((s) => (
        <polygon
          key={s.id}
          points={polygon((i) => score(axes[i], i, s.values[axes[i].id]))}
          fill={s.color}
          fillOpacity={s.fill ?? 0.08}
          stroke={s.color}
          strokeWidth={s.width ?? 2.4}
          strokeDasharray={s.dash}
          strokeLinejoin="round"
        />
      ))}
      {axes.map((axis, i) => {
        const [x, y] = point(i, 1);
        const c = Math.cos(angle(i));
        const anchor = Math.abs(c) < 0.2 ? "middle" : c > 0 ? "start" : "end";
        const dx = Math.abs(c) < 0.2 ? 0 : c > 0 ? 10 : -10;
        const dy = Math.sin(angle(i)) < -0.5 ? -10 : Math.sin(angle(i)) > 0.5 ? 18 : 4;
        return (
          <text key={axis.id} x={x + dx} y={y + dy} textAnchor={anchor} className="radar-label">
            {axis.label}
          </text>
        );
      })}
    </svg>
  );
}
