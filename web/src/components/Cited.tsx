import type { ReactNode } from "react";
import { splitCitations, type Numbering } from "../cite";

interface Props {
  text: string;
  numbering: Numbering;
  onCite?: (n: number) => void;
  active?: number | null;
}

/** Text with its citations as numbered marks; each opens its entry in the evidence rail. */
export function Cited({ text, numbering, onCite, active }: Props) {
  const parts = splitCitations(text);
  const out: ReactNode[] = [];
  parts.forEach((part, i) => {
    if ("text" in part) {
      out.push(<span key={i}>{part.text}</span>);
      return;
    }
    const numbers = [...new Set(part.refs.map((ref) => numbering.number(ref)))];
    out.push(
      <span key={i} className="cites">
        {numbers.map((n) => (
          <button
            key={n}
            type="button"
            className={`cite ${active === n ? "cite-on" : ""}`}
            onClick={() => onCite?.(n)}
            aria-label={`Source ${n}`}
          >
            {n}
          </button>
        ))}
      </span>,
    );
  });
  return <>{out}</>;
}
