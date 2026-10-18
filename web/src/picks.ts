// The sites picked to compare, per run, shared by the Workspace's checkboxes and Decide's chips, so moving between
// the two keeps them. Kept for this browser tab only (sessionStorage); a private window may refuse it, which only
// means the picks start empty.

const key = (runId: string) => `compare:${runId}`;

export function loadPicks(runId: string | undefined): string[] {
  if (!runId) return [];
  try {
    const value = JSON.parse(window.sessionStorage.getItem(key(runId)) ?? "[]");
    return Array.isArray(value) ? value.filter((id): id is string => typeof id === "string").slice(0, 3) : [];
  } catch {
    return [];
  }
}

export function savePicks(runId: string | undefined, ids: string[]): void {
  if (!runId) return;
  try {
    window.sessionStorage.setItem(key(runId), JSON.stringify(ids.slice(0, 3)));
  } catch {
    // Storage refused: the picks last until the page changes.
  }
}

// A decision being written, per run and site, so going to the workspace to read something and coming back keeps
// it. Cleared once the decision is recorded (it then matches what was saved).
const draftKey = (runId: string, siteId: string) => `decision:${runId}:${siteId}`;
const VERDICTS = ["advance", "conditional", "do_not_advance"] as const;
export interface DecisionDraft {
  choice: (typeof VERDICTS)[number] | null;
  reason: string;
}

export function loadDraft(runId: string, siteId: string): DecisionDraft | null {
  try {
    const value = JSON.parse(window.sessionStorage.getItem(draftKey(runId, siteId)) ?? "null");
    if (!value || typeof value.reason !== "string") return null;
    return { choice: VERDICTS.includes(value.choice) ? value.choice : null, reason: value.reason };
  } catch {
    return null;
  }
}

export function saveDraft(runId: string, siteId: string, draft: DecisionDraft | null): void {
  try {
    if (draft) window.sessionStorage.setItem(draftKey(runId, siteId), JSON.stringify(draft));
    else window.sessionStorage.removeItem(draftKey(runId, siteId));
  } catch {
    // Storage refused: the draft lasts until the page changes.
  }
}
