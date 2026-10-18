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
