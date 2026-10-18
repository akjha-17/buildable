// Plain words on screen (docs/story.md, "Say it plainly"), in one place.

import type { Brief, FieldSource, FunnelState, Verdict } from "./api";

export const VERDICT: Record<Verdict, string> = {
  advance: "Advance",
  conditional: "Conditional",
  do_not_advance: "Do not advance",
};

export const COOLING: Record<string, string> = {
  evaporative: "Evaporative",
  hybrid: "Hybrid",
  closed_loop: "Closed-loop",
  compare: "Compare all three",
};

export const WATER_SOURCE: Record<string, string> = {
  municipal: "Municipal water",
  recycled: "Recycled water",
  compare: "Compare both",
};

/** Ranked below the top N: unbeaten on the measures, but never reviewed (older runs kept such sites as "tradeoff"). */
export function outranked(site: { funnel_state: FunnelState; resilience: { outranked?: boolean } }): boolean {
  return site.funnel_state === "tradeoff" || (site.funnel_state === "dropped" && Boolean(site.resilience.outranked));
}

export const FUNNEL: Record<FunnelState, string> = {
  excluded: "Ruled out by a hard rule",
  dropped: "Beaten on every measure",
  tradeoff: "In the trade-off set",
  shortlist: "Shortlisted for AI review",
};

export const FIELD_SOURCE: Record<FieldSource, string> = {
  user: "from you",
  answered: "you answered",
  default: "default",
  fixed: "fixed",
};

/** The brief's fields as chips, in the order a person reads them. Required ones first. */
export const BRIEF_FIELDS: { key: string; label: string; required: boolean; show: (b: Brief) => string | null }[] = [
  { key: "anchor", label: "Near", required: true, show: (b) => (b.anchor?.lat != null ? b.anchor.name : null) },
  { key: "max_distance_km", label: "Within", required: true, show: (b) => (b.max_distance_km != null ? `${num(b.max_distance_km)} km` : null) },
  { key: "capacity_mw", label: "IT load", required: true, show: (b) => (b.capacity_mw != null ? `${num(b.capacity_mw)} MW` : null) },
  { key: "online_year", label: "Online by", required: true, show: (b) => (b.online_year != null ? String(b.online_year) : null) },
  { key: "min_area_ha", label: "Land", required: true, show: (b) => (b.min_area_ha != null ? `${num(b.min_area_ha)} ha or more` : null) },
  { key: "cooling", label: "Cooling", required: true, show: (b) => (b.cooling ? COOLING[b.cooling] : null) },
  { key: "water_source", label: "Water", required: false, show: (b) => (b.water_source ? WATER_SOURCE[b.water_source] : null) },
  {
    key: "no_potable_water_for_cooling",
    label: "Drinking water",
    required: false,
    show: (b) => (b.no_potable_water_for_cooling == null ? null : b.no_potable_water_for_cooling ? "never for cooling" : "allowed"),
  },
  { key: "max_grid_distance_km", label: "Grid within", required: false, show: (b) => (b.max_grid_distance_km != null ? `${num(b.max_grid_distance_km)} km` : null) },
  { key: "review_budget", label: "AI reviews", required: false, show: (b) => `top ${b.review_budget}` },
  { key: "horizon_year", label: "Horizon", required: false, show: (b) => String(b.horizon_year) },
  { key: "heat_threshold_c", label: "Heat shown above", required: false, show: (b) => `${num(b.heat_threshold_c)} °C` },
];

/** The measures stage 2 compares, as words (rules.yaml ids). */
export const MEASURE: Record<string, { label: string; unit: string; better: "lower" | "higher" }> = {
  water_2050: { label: "Water stress in 2050", unit: "", better: "lower" },
  water_today: { label: "Water stress today", unit: "", better: "lower" },
  grid_km: { label: "Distance to a 220 kV+ substation", unit: "km", better: "lower" },
  substations_10km: { label: "Substations within 10 km", unit: "", better: "higher" },
  flood_events: { label: "Mapped floods", unit: "", better: "lower" },
};

/** 12 → "12", 12.345 → "12.3", 0.0334 → "0.033". */
export function num(value: number | null | undefined, digits?: number): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "–";
  if (digits !== undefined) return value.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: 0 });
  const abs = Math.abs(value);
  const d = abs >= 100 ? 0 : abs >= 10 ? 1 : abs >= 1 ? 1 : 3;
  return value.toLocaleString("en-IN", { maximumFractionDigits: d });
}

/** A water-stress ratio as Aqueduct's words: 0.13 → "Low to medium". */
export function stressWords(ratio: number | null | undefined): string {
  if (ratio === null || ratio === undefined) return "no data";
  if (ratio < 0.1) return "Low";
  if (ratio < 0.2) return "Low to medium";
  if (ratio < 0.4) return "Medium to high";
  if (ratio < 0.8) return "High";
  return "Extremely high";
}

/** A share of available water as a percentage: 0.0597 → "6%". */
export function stressPercent(ratio: number | null | undefined): string {
  if (ratio === null || ratio === undefined) return "–";
  const pct = ratio * 100;
  return `${pct < 10 ? pct.toFixed(1) : Math.round(pct)}%`;
}

export function briefLine(b: Brief): string {
  const parts = [
    b.capacity_mw != null ? `${num(b.capacity_mw)} MW` : null,
    b.anchor?.name && b.max_distance_km != null ? `within ${num(b.max_distance_km)} km of ${b.anchor.name}` : b.anchor?.name ?? null,
    b.online_year ? `online by ${b.online_year}` : null,
    b.cooling === "compare" ? "all three coolings compared" : b.cooling ? COOLING[b.cooling].toLowerCase() + " cooling" : null,
    b.water_source === "compare" ? "both water sources compared" : b.water_source ? WATER_SOURCE[b.water_source].toLowerCase() : null,
  ];
  return parts.filter(Boolean).join(" · ");
}

// Agents speak in the third person, never "I" or "we" (team's request, 18 Oct). The prompts say so; this keeps
// older records, written before that, from reading as if the model were talking to you.
const MODALS = new Set(["can", "cannot", "could", "will", "would", "shall", "should", "may", "might", "must"]);
const IRREGULAR: Record<string, string> = { am: "is", are: "is", have: "has", do: "does", was: "was", were: "was", go: "goes" };

function conjugate(verb: string): string {
  if (MODALS.has(verb)) return verb;
  if (IRREGULAR[verb]) return IRREGULAR[verb];
  if (/(s|sh|ch|x|z|o)$/.test(verb)) return `${verb}es`;
  if (/[^aeiou]y$/.test(verb)) return `${verb.slice(0, -1)}ies`;
  return `${verb}s`;
}

/** "I disagree with code's rank" → "The adjudicator disagrees with code's rank". */
export function thirdPerson(text: string, who: string): string {
  return text.replace(/(^|[.!?]\s+|\s)(I|We|we)\s+([a-z]+)/g, (_match, before: string, _pronoun: string, verb: string) => {
    const startsSentence = before === "" || /[.!?]\s+$/.test(before);
    const subject = startsSentence ? who.charAt(0).toUpperCase() + who.slice(1) : who;
    return `${before}${subject} ${conjugate(verb)}`;
  });
}

/** A summary as short points: the model's own bullets, or its sentences one per point. */
export function summaryPoints(text: string): string[] {
  const lines = text.split(/\n+/).map((l) => l.trim()).filter(Boolean);
  const bullets = lines.filter((l) => /^[-•*]\s+/.test(l)).map((l) => l.replace(/^[-•*]\s+/, ""));
  const points = bullets.length ? bullets : lines.join(" ").split(/(?<=[.!?])\s+(?=[A-Z"“(])/);
  // The dossier says "screening, not certification" once, at its foot; the summary needn't repeat it.
  return points.map((p) => p.trim()).filter((p) => p && !/screening,? not certification/i.test(p));
}
