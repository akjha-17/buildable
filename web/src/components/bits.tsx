import type { FieldSource, StageKind, StageStatus, Verdict } from "../api";
import { FIELD_SOURCE, VERDICT } from "../words";

/** A verdict is never colour alone: the words are always there (guardrails). */
export function VerdictChip({ verdict, label }: { verdict: Verdict | null | undefined; label?: string }) {
  if (!verdict) return <span className="verdict verdict-none">{label ?? "Not reviewed"}</span>;
  return (
    <span className={`verdict verdict-${verdict}`}>
      <span className="verdict-mark" aria-hidden="true" />
      {label ? `${label}: ` : ""}
      {VERDICT[verdict]}
    </span>
  );
}

export function SourceTag({ source }: { source: FieldSource | undefined }) {
  if (!source) return null;
  return <span className={`src src-${source}`}>{FIELD_SOURCE[source]}</span>;
}

/** Who does a piece of work, in the same four words everywhere: BUILD, CODE, AI, YOU. */
export function WorkTag({ kind }: { kind: "build" | StageKind }) {
  if (kind === "build") return <span className="tag tag-build">BUILD</span>;
  return <KindTag kind={kind} />;
}

// Who does the work. The same three labels as the run-time Pipeline screen.
const KIND: Record<StageKind, { text: string; className: string }> = {
  code: { text: "CODE", className: "tag tag-code" },
  agent: { text: "AI", className: "tag tag-ai" },
  person: { text: "YOU", className: "tag tag-you" },
};

export function KindTag({ kind }: { kind: StageKind }) {
  return <span className={KIND[kind].className}>{KIND[kind].text}</span>;
}

export function Check() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3.5 8.5l3 3 6-7" />
    </svg>
  );
}

export function Cross() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
      <path d="M4 4l8 8M12 4l-8 8" />
    </svg>
  );
}

export function Spinner() {
  return <span className="spinner" aria-hidden="true" />;
}

export const STATUS_TEXT: Record<StageStatus, string> = {
  pending: "Not run yet",
  running: "Running",
  done: "Done",
  skipped: "Unchanged, reused",
  waiting: "Waiting for you",
  failed: "Failed",
  not_built: "Not built yet",
  stopped: "Stopped",
};

/** The status as a mark plus words: never colour alone. */
export function StatusMark({ status }: { status: StageStatus }) {
  return (
    <span className={`status status-${status}`}>
      {status === "running" && <Spinner />}
      {(status === "done" || status === "skipped") && <Check />}
      {status === "failed" && <Cross />}
      {status === "waiting" && <span className="dot dot-you" aria-hidden="true" />}
      <span>{STATUS_TEXT[status]}</span>
    </span>
  );
}

export function Logo() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 2.5l8.2 4.75v9.5L12 21.5l-8.2-4.75v-9.5z" />
      <circle cx="12" cy="12" r="2.6" />
    </svg>
  );
}
