// The API's shapes, mirrored from app/models.py. One place to change when they change.

export type StageKind = "code" | "agent" | "person";
export type StageStatus = "pending" | "running" | "done" | "skipped" | "waiting" | "failed" | "not_built";
export type RunStatus =
  | "running"
  | "awaiting_recipe_approval"
  | "awaiting_review"
  | "awaiting_budget_approval"
  | "partial"
  | "done"
  | "failed";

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
  stale: boolean; // running, but the job has stopped writing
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

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: init?.body ? { "Content-Type": "application/json" } : undefined,
  });
  if (!response.ok) {
    // FastAPI puts the reason in `detail`.
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `The API answered ${response.status}`);
  }
  return response.json() as Promise<T>;
}

const post = <T,>(path: string, body: unknown) => call<T>(path, { method: "POST", body: JSON.stringify(body) });

export const api = {
  config: () => call<{ local_admin: boolean; regions: string[] }>("/onboarding/config"),
  plan: () => call<PlanStage[]>("/onboarding/stages"),
  runs: (region: string) => call<Run[]>(`/onboarding/runs?region=${region}`),
  run: (id: string, after: number) => call<BuildSnapshot>(`/onboarding/runs/${id}?after=${after}`),
  recipe: (region: string) => call<Recipe>(`/onboarding/regions/${region}/recipe`),
  approveRecipe: (region: string, by: string, sha256: string) =>
    post<Approval>(`/onboarding/regions/${region}/approvals/recipe`, { by, sha256 }),
  start: (region: string, resume?: string) => post<{ run_id: string }>("/onboarding/runs", { region, resume }),
};
