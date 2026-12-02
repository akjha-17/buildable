// The API's shapes, mirrored from app/models.py and the routes in app/api/. One place to change when they change.

import { ensureVisitor, idToken } from "./firebase";

// ---- Region builds (the admin view) ------------------------------------------------

export type StageKind = "code" | "agent" | "person";
export type StageStatus = "pending" | "running" | "done" | "skipped" | "waiting" | "failed" | "not_built" | "stopped";
export type RunStatus =
  | "queued"
  | "running"
  | "awaiting_recipe_approval"
  | "awaiting_review"
  | "awaiting_budget_approval"
  | "partial"
  | "done"
  | "failed"
  | "stopped";

export interface OutputFile {
  path: string;
  sha256: string;
  bytes: number;
}

export interface Stage {
  key: string;
  number: string;
  name: string;
  kind: StageKind;
  what: string;
  status: StageStatus;
  result: string | null;
  started_at: string | null;
  finished_at: string | null;
  seconds: number | null;
  inputs_hash: string | null;
  outputs: OutputFile[];
  facts: Record<string, unknown>;
  error: string | null;
}

export interface RunEvent {
  seq: number;
  ts: string;
  stage: string | null;
  kind: string;
  level: "headline" | "detail";
  summary: string;
  detail: Record<string, unknown>;
}

export interface Run {
  id: string;
  region: string;
  status: RunStatus;
  created_at: string;
  updated_at: string;
  finished_at: string | null;
  waiting_for: string | null;
  started_by_name?: string | null;
  where?: string | null;
  stale: boolean; // running, but the job has stopped writing
  stop_requested?: boolean;
  stopped_by?: string | null;
  version?: number | null; // the pack version this build published, if it did
}

export interface BuildOutput {
  path: string;
  found: boolean;
  bytes: number | null;
  text: string | null; // null when not found, not text, or too large to show
  note: string | null;
}

export interface PackFile {
  name: string;
  exists: boolean;
  text: string;
  sha256: string | null;
  editable: boolean;
  why_not: string | null;
}

export interface PlanStage {
  key: string;
  number: string;
  name: string;
  kind: StageKind;
  what: string;
  built: boolean;
}

export interface Approval {
  by: string;
  on: string;
  sha256: string;
}

export interface Recipe {
  exists: boolean;
  text: string | null;
  sha256: string | null;
  approval: Approval | null;
}

export interface BuildSnapshot {
  run: Run;
  stages: Stage[];
  events: RunEvent[];
}

export interface Limit {
  used: number;
  limit: number;
}

export interface BuildConfig {
  sample_build?: { region: string; run_id: string } | null; // the build the admin view opens on
  local_admin: boolean;
  signed_in: boolean;
  can_act: boolean;
  where: string;
  regions: string[];
  limits: Record<string, Limit | number>;
}

export interface DraftDocument {
  id: string;
  title: string | null;
  issuer: string | null;
  date: string | null;
  status: string | null;
  corpus: string | null;
  district: string | null;
  language: string | null;
  url: string | null;
  found_by: string | null;
  found_query: string | null;
  why: string | null;
  support_flags: string[] | null;
}

export interface PackReview {
  exists: boolean;
  text: string | null;
  sha256: string | null;
  approval: Approval | null;
  drafts: DraftDocument[];
  approved_documents: number;
}

// ---- Siting runs (the user view) ----------------------------------------------------

export type Verdict = "advance" | "conditional" | "do_not_advance";
export type FunnelState = "excluded" | "dropped" | "tradeoff" | "shortlist";
export type FieldSource = "user" | "answered" | "default" | "fixed";
export type Cooling = "evaporative" | "hybrid" | "closed_loop" | "compare";
export type SitingStatus =
  | "draft"
  | "screening"
  | "screened"
  | "reviewing"
  | "awaiting_decision"
  | "decided"
  | "done"
  | "no_candidates"
  | "failed";

export interface Anchor {
  name: string;
  lat: number | null;
  lon: number | null;
}

export interface Brief {
  region: string | null;
  anchor: Anchor | null;
  max_distance_km: number | null;
  capacity_mw: number | null;
  online_year: number | null;
  min_area_ha: number | null;
  cooling: Cooling | null;
  water_source: "municipal" | "recycled" | "compare" | null;
  no_potable_water_for_cooling: boolean | null;
  max_grid_distance_km: number | null;
  priorities: string[] | null;
  horizon_year: number;
  heat_threshold_c: number;
  review_budget: number;
  clarify: string[];
}

export interface Funnel {
  candidates?: number;
  passed_rules?: number;
  excluded?: number;
  excluded_by?: Record<string, number>;
  dropped?: number;
  outranked?: number;
  tradeoff?: number;
  shortlist?: number;
  priorities?: string[];
  seconds?: number;
}

export interface SitingRun {
  id: string;
  owner: string;
  owner_name: string | null;
  region: string;
  region_version: number | null;
  status: SitingStatus;
  brief: Brief;
  brief_messages: { role: "user" | "assistant"; text: string; withheld?: boolean }[];
  field_sources: Record<string, FieldSource>;
  stages: Stage[];
  funnel: Funnel;
  review_progress: { running?: number; queued?: number; failed?: number; done?: number };
  usage: { cost_usd?: number; tokens_in?: number; tokens_out?: number; model_calls?: number };
  options: { live_check?: boolean };
  is_sample: boolean;
  read_only?: boolean; // the sample, or someone else's run (hackathon: every started run can be opened)
  created_at: string;
  updated_at: string;
}

export interface SitingEvent {
  seq: number;
  ts: string;
  stage: string | null;
  site_id: string | null;
  agent: string | null;
  kind: string;
  level: "headline" | "detail";
  summary: string;
  detail: Record<string, unknown>;
}

export interface Check {
  rule: string;
  label: string;
  passed: boolean;
  value: unknown;
  unit: string | null;
  threshold: unknown;
}

export interface Flag {
  id: string;
  label: string;
  value: unknown;
  detail: string[];
  source: string;
}

export interface WaterSupply {
  source: string;
  status: "documented" | "assumed" | "missing";
  claim: string;
  url?: string | null;
  passage_id?: string | null;
}

export interface PolicyClaim {
  claim: string;
  document: string;
  clause?: string | null;
  url?: string | null;
  status?: string | null;
  reviewed?: boolean;
  passage_id?: string | null;
}

export interface Concern {
  id: string;
  concern: string;
  evidence: string;
  url?: string | null;
  reviewed?: boolean;
  passage_id?: string | null;
  original?: string | null;
  language?: string | null;
}

export interface Commitment {
  commitment: string;
  answers_concern: string;
  cost_note?: string | null;
}

export interface Conflict {
  topic: string;
  values: string[];
  sources: string[];
}

export interface Decision {
  decision: Verdict;
  reason: string | null;
  by: string;
  at: string;
  ai_verdict: Verdict | null;
  differs_from_ai: boolean;
}

export interface Memo {
  markdown: string;
  model: string;
  at: string;
  sources: { n: number; id: string; title: string; url?: string; issuer?: string; status?: string; date?: string }[];
}

export interface Site {
  id: string;
  parcel_id: string;
  name: string;
  lat: number;
  lon: number;
  source: string;
  area_ha: number;
  district: string | null;
  estate: string | null;
  distance_km: number;
  funnel_state: FunnelState;
  rank: number | null;
  exclusions: {
    passed: boolean;
    protected_area?: { inside: boolean; nearest_km: number | null; name: string | null };
    checks: Check[];
  };
  water: {
    baseline_stress?: number | null;
    projected_2050?: number | null;
    label_today?: string | null;
    label_2050?: string | null;
    basin?: string | number | null;
    scale_caveat?: string;
  };
  hazards: {
    flood_events?: number | null;
    flood_history?: boolean | null;
    flooded_share?: number | null;
    heat_days_now?: number | null;
    heat_days_2050?: number | null;
    heat_days_2050_range?: [number, number] | null;
    heat_threshold_c?: number | null;
    heat_scenario?: string | null;
    heat_note?: string | null;
    cooling_switch_over_c?: number | null;
    water_cooling_days_now?: number | null;
    water_cooling_days_2050?: number | null;
  };
  power: {
    nearest_ehv?: { name: string | null; km: number; kv: number | null; id?: string } | null;
    nearest_ehv_km?: number | null;
    ehv_within_10km?: number | null;
    ehv_400kv_within_10km?: number | null;
    planned_ehv_by_online_year?: boolean | null;
    grid_capacity?: string;
  };
  flags: Flag[];
  facts: { seismic_zone?: string | null; cable_landing_km?: number | null; nearby_generation_mw?: Record<string, number> | null };
  resilience: {
    metrics?: Record<string, number | null>;
    dominated_by?: string[];
    outranked?: boolean; // unbeaten on the measures, but below the top N by the brief's priorities (18 Oct)
    scenario?: { cooling?: string; water_source?: string };
  };
  water_supply: WaterSupply[];
  policy: PolicyClaim[];
  concerns: Concern[];
  commitments: Commitment[];
  conflicts: Conflict[];
  verdict: Verdict | null;
  verdict_reasons: string[];
  confidence: "low" | "medium" | "high" | null;
  open_questions: string[];
  review: { status?: string; critic_rounds?: number; critic_approved?: boolean; objections?: number; seconds?: number; error?: string };
  decision: Decision | null;
  memo: Memo | null;
  provenance: { run_id?: string; computed_at?: string; datasets?: Record<string, string>; pack?: { name: string; version: number; status: string } };
  water_summary?: string | null;
  policy_summary?: string | null;
  community_summary?: string | null;
  water_demand_text?: string | null;
}

export interface BriefTurn {
  run_id: string;
  brief: Brief;
  field_sources: Record<string, FieldSource>;
  assistant_message: string;
  clarify: string[];
  missing: string[];
  ready: boolean;
  pin: { lat: number; lon: number } | null;
  region: string | null;
  screening?: { blocked: boolean; prompt: Screening; response: Screening | null }; // Model Armor (D49)
}

/** One Model Armor check (app/security/model_armor.py). */
export interface Screening {
  template: string;
  direction: "prompt" | "response" | "document";
  matched: boolean;
  filters: string[];
  error: string | null;
  ms: number;
  skipped: boolean;
}

export interface WhyRank {
  kind: "ranked" | "dropped" | "excluded";
  fact?: string;
  higher?: string;
  lower?: string;
  ranks?: Record<string, number>;
  priorities?: string[];
  steps?: ({ measure: string; label: string; better: "lower" | "higher"; tolerance: number; tied: boolean } & Record<string, unknown>)[];
  deciding_measure?: string;
  gap?: number | null;
  swap_at?: { measure: string; needs: string; value: number };
  dominated_by?: string[];
  rules?: Check[];
  site?: string;
  explanation?: string;
  /** The AI review's side (18 Oct): each verdict with its reasons, and whether it agrees with code's order. */
  ai?: {
    sites: Record<string, { verdict: Verdict; confidence: string | null; critic_approved?: boolean | null; code_rank?: number | null; reasons: string[] }>;
    agreement: "agrees" | "contradicts" | "same_verdict" | "not_both_reviewed";
    better_verdict?: string | null;
  };
}

export interface RunSummary {
  id: string;
  status: SitingStatus;
  region: string;
  region_version: number | null;
  brief: Brief;
  funnel: Funnel;
  review_progress: { running?: number; queued?: number; failed?: number; done?: number };
  stages: { key: string; status: string; result: string | null }[];
  created_at: string;
  is_sample: boolean;
  yours: boolean; // the hackathon lists everyone's runs; the others open read-only
}

// ---- Regions and their map layers ------------------------------------------------------

export interface RegionSummary {
  name: string;
  label: string;
  country: string;
  country_name?: string | null;
  published_on?: string | null;
  status: "published" | "draft";
  status_label: string;
  version: number | null;
  origin: string;
  bbox: { south: number; west: number; north: number; east: number };
  camera: { lat: number; lon: number; zoom: number };
  built: string | null;
  parcels: number;
  layers: string[];
  siting_ready: boolean;
  data?: Record<string, string>;
  layer_resolution?: number;
  languages?: string[];
}

export interface LayerSpec {
  id: string;
  label: string;
  question: string;
  kind: "cells" | "cells+points";
  columns?: string[];
  periods?: Record<string, string>;
  unit?: string;
  categories?: { max: number | null; label: string }[];
  thresholds_c?: number[];
  default_threshold_c?: number;
  default_scenario?: string;
  metrics?: Record<string, string>;
  rules?: { rule: string; label: string; column: string }[];
  source: string;
  caveat: string;
  cells?: number;
  points?: number;
}

export interface LayerIndex {
  built: string;
  resolution: number;
  cells: number;
  centre: { lat: number; lon: number };
  layers: LayerSpec[];
  note?: string;
}

export interface LayerData {
  columns: string[];
  rows: (string | number | null)[][];
  points?: { id: string; name: string | null; kv: number | null; lat: number; lon: number; in_region?: boolean; source_url?: string }[];
  source?: string;
  caveat?: string;
}

export interface Geometry {
  type: string;
  coordinates: unknown;
}

export interface Feature<P = Record<string, unknown>> {
  type: "Feature";
  geometry: Geometry;
  properties: P;
}

export interface FeatureCollection<P = Record<string, unknown>> {
  type: "FeatureCollection";
  features: Feature<P>[];
  note?: string;
}

export interface ParcelProps {
  site_id: string;
  name: string;
  funnel_state: FunnelState;
  rank: number | null;
  verdict: Verdict | null;
  decision: Verdict | null;
  area_ha: number;
  source: string;
}

export interface Preview {
  region: string;
  candidates: number;
  parcels_in_circle: number;
  area_ha: number;
  pin_inside_pack: boolean;
  share_outside_pack: number;
  status: string;
}

export interface SourceEntry {
  id: string;
  title: string | null;
  issuer: string | null;
  date: string | null;
  corpus: string | null;
  status: string | null;
  district: string | null;
  language: string | null;
  url: string | null;
  found_by: string | null;
  found_query: string | null;
  found_on: string | null;
  approved_by: string | null;
  approved_on: string | null;
}

export interface BuildReport {
  region: { name: string; label: string; country: string; status: string; version: number | null; origin: string };
  run_id: string;
  written: string;
  data: { openstreetmap?: { snapshot?: string; data_until?: string; licence?: string }; datasets?: Record<string, string> };
  counts: Record<string, number>;
  stages: { key: string; number: string; name: string; kind: string; status: string; result: string | null; seconds: number | null }[];
  agents?: unknown;
  earth_engine?: unknown;
  checkpoints?: unknown;
  gaps?: unknown;
  published?: { on?: string; by?: string } | null;
}

export interface RegionRequest {
  id: string;
  place: string;
  label: string;
  lat: number | null;
  lon: number | null;
  country: string | null;
  admin_area: string | null;
  note: string | null;
  requested_by_name: string | null;
  created_at: string;
  status: string;
  build_run_id: string | null;
  region: string | null;
  rejected_by?: string | null;
  rejected_on?: string | null;
  rejected_reason?: string | null;
}

export interface QuickLook {
  lat: number;
  lon: number;
  water: { today: number | null; today_label: string | null; y2050: number | null; y2050_label: string | null; source: string; caveat: string };
  floods: { events_within_1km: number; source: string };
  land_cover: { class: number | null; label: string | null; source: string };
  protected_within_10km: { name: string; designation: string; status: string; km: number }[];
  protected_caveat: string;
  from_cache: boolean;
}

// ---- Calls -------------------------------------------------------------------------------

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  // The user flow needs no login (D47): a visitor gets an invisible anonymous id the first time it is needed.
  let token = await idToken();
  if (!token) token = (await ensureVisitor()) ? await idToken() : null;
  const headers: Record<string, string> = {};
  if (init?.body) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`/api${path}`, { ...init, headers });
  if (!response.ok) {
    // FastAPI puts the reason in `detail`.
    const body = await response.json().catch(() => null);
    throw new ApiError(typeof body?.detail === "string" ? body.detail : `The API answered ${response.status}`, response.status);
  }
  return response.json() as Promise<T>;
}

const post = <T,>(path: string, body: unknown) => call<T>(path, { method: "POST", body: JSON.stringify(body) });

// Map layers are large and never change within a pack version: ask once per page load.
const memo = new Map<string, Promise<unknown>>();
function once<T>(path: string): Promise<T> {
  if (!memo.has(path)) {
    const pending = call<T>(path);
    pending.catch(() => memo.delete(path));
    memo.set(path, pending);
  }
  return memo.get(path) as Promise<T>;
}

const q = (params: Record<string, string | number | undefined | null>) =>
  Object.entries(params)
    .filter(([, value]) => value !== undefined && value !== null)
    .map(([key, value]) => `${key}=${encodeURIComponent(String(value))}`)
    .join("&");

export const api = {
  // Region builds
  config: () => call<BuildConfig>("/onboarding/config"),
  plan: () => call<PlanStage[]>("/onboarding/stages"),
  runs: (region: string) => call<Run[]>(`/onboarding/runs?region=${region}`),
  allRuns: () => call<Run[]>("/onboarding/runs"),
  buildOutput: (id: string, path: string) => call<BuildOutput>(`/onboarding/runs/${id}/outputs?path=${encodeURIComponent(path)}`),
  stopRun: (id: string) => post<{ status: "stopping" | "stopped"; run_id: string }>(`/onboarding/runs/${id}/stop`, {}),
  packFile: (region: string, name: string) => call<PackFile>(`/onboarding/regions/${region}/files/${name}`),
  savePackFile: (region: string, name: string, text: string, sha256: string | null) =>
    call<{ name: string; sha256: string }>(`/onboarding/regions/${region}/files/${name}`, { method: "PUT", body: JSON.stringify({ text, sha256 }) }),
  packs: () => call<RegionSummary[]>("/regions"), // fresh each time: the admin view defines new ones
  run: (id: string, after: number) => call<BuildSnapshot>(`/onboarding/runs/${id}?after=${after}`),
  recipe: (region: string) => call<Recipe>(`/onboarding/regions/${region}/recipe`),
  approveRecipe: (region: string, by: string, sha256: string) =>
    post<Approval>(`/onboarding/regions/${region}/approvals/recipe`, { by, sha256 }),
  start: (region: string, resume?: string, requestId?: string) =>
    post<{ run_id: string }>("/onboarding/runs", { region, resume, request_id: requestId }),
  review: (region: string) => call<PackReview>(`/onboarding/regions/${region}/review`),
  approvePack: (region: string, by: string, sha256: string, documents: string[]) =>
    post<Approval>(`/onboarding/regions/${region}/approvals/pack`, { by, sha256, documents }),
  defineRegion: (state: string, country: string, requestId?: string) =>
    post<{ region: string; label?: string }>("/onboarding/regions", { state, country, request_id: requestId }),

  // Siting runs
  briefTurn: (message: string, runId?: string | null) => post<BriefTurn>("/brief/turn", { message, run_id: runId ?? null }),
  sitingRun: (id: string, after: number) => call<{ run: SitingRun; events: SitingEvent[] }>(`/runs/${id}?after=${after}`),
  startRun: (id: string, liveCheck: boolean) => post<SitingRun>(`/runs/${id}/start`, { options: { live_check: liveCheck } }),
  sites: (id: string) => call<Site[]>(`/runs/${id}/sites`),
  parcels: (id: string) => call<FeatureCollection<ParcelProps>>(`/runs/${id}/parcels`),
  sample: () => call<{ run_id: string; brief: Brief; status: SitingStatus }>("/runs/sample"),
  myRuns: () => call<RunSummary[]>("/runs"), // hackathon: every visitor's started runs, yours marked
  usage: () => call<Record<string, Limit>>("/usage"),
  retryReview: (id: string, siteId: string) => post<{ queued: string }>(`/runs/${id}/sites/${siteId}/review`, {}),
  decide: (id: string, siteId: string, decision: Verdict, reason: string | null) =>
    post<Decision>(`/runs/${id}/sites/${siteId}/decision`, { decision, reason }),
  memo: (id: string, siteId: string) => post<Memo>(`/runs/${id}/sites/${siteId}/memo`, {}),
  lens: (id: string, siteId: string, lens: "developer" | "regulator") =>
    call<{ lens: string; text: string }>(`/runs/${id}/sites/${siteId}/lens/${lens}`),
  whyRank: (id: string, a: string, b: string) => post<WhyRank>(`/runs/${id}/whynot`, { a, b }),

  // Regions
  regions: () => once<RegionSummary[]>("/regions"),
  region: (region: string) => once<RegionSummary>(`/regions/${region}`),
  boundary: (region: string) => once<FeatureCollection>(`/regions/${region}/boundary`),
  outlines: (region: string) => once<FeatureCollection<{ kind: string; name: string | null }>>(`/regions/${region}/outlines`),
  layers: (region: string) => once<LayerIndex>(`/regions/${region}/layers`),
  layer: (region: string, layer: string, threshold?: number) =>
    once<LayerData>(`/regions/${region}/layers/${layer}${threshold !== undefined ? `?threshold=${threshold}` : ""}`),
  buildReport: (region: string) => once<BuildReport>(`/regions/${region}/build`),
  sources: (region: string) => once<SourceEntry[]>(`/regions/${region}/sources`),
  preview: (region: string, lat: number, lon: number, km: number, ha: number) =>
    call<Preview>(`/regions/${region}/preview?${q({ lat, lon, max_distance_km: km, min_area_ha: ha })}`),
  japac: () => once<LayerData>("/layers/japac"),

  // A pin outside every pack (D5)
  requestRegion: (place: string, note?: string, lat?: number, lon?: number) =>
    post<RegionRequest>("/region-requests", { place, note, lat, lon }),
  requests: () => call<RegionRequest[]>("/region-requests"),
  rejectRequest: (id: string, reason: string | null) => post<RegionRequest>(`/region-requests/${id}/reject`, { reason }),
  quickLook: (lat: number, lon: number) => call<QuickLook>(`/quick-look?${q({ lat, lon })}`),
};

export function errorText(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}
