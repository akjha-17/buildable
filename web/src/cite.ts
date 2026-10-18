// Citations in the agents' text: "[mh-water-policy-2019#c18]", "[water_demand]", "[a#c1, enacted; site_facts]",
// "[live:policy:2:1]". Code numbers them in the order they first appear, so every [n] on a dossier opens one
// entry of its evidence rail (framing rule 4: every claim is traceable).

import type { SourceEntry } from "./api";

export type CiteKind = "document" | "tool" | "live";

export interface CiteRef {
  key: string; // the token as written: "mh-water-policy-2019#c18"
  kind: CiteKind;
  doc: string; // the document id ("mh-water-policy-2019"), the tool name, or the live item id
  passage: string | null; // "c18"
}

const STATUS_WORDS = new Set(["enacted", "draft", "announced", "secondary", "reviewed", "unreviewed", "news", "policy"]);
const BRACKET = /\[([^\[\]]{2,200})\]/g;

export function parseToken(raw: string): CiteRef | null {
  const token = raw.trim().replace(/^`|`$/g, "");
  if (!token || STATUS_WORDS.has(token.toLowerCase())) return null;
  if (token.startsWith("live:")) return { key: token, kind: "live", doc: token, passage: null };
  const hash = token.indexOf("#");
  if (hash > 0) return { key: token, kind: "document", doc: token.slice(0, hash), passage: token.slice(hash + 1) };
  if (/^[a-z][a-z0-9_]*$/.test(token)) return { key: token, kind: "tool", doc: token, passage: null };
  if (/^[a-z0-9][a-z0-9-]+$/.test(token)) return { key: token, kind: "document", doc: token, passage: null };
  return null;
}

/** Split a text into plain runs and citation groups. */
export function splitCitations(text: string): ({ text: string } | { refs: CiteRef[] })[] {
  const out: ({ text: string } | { refs: CiteRef[] })[] = [];
  let last = 0;
  for (const match of text.matchAll(BRACKET)) {
    const refs = match[1]
      .split(/[,;]/)
      .map(parseToken)
      .filter((ref): ref is CiteRef => ref !== null);
    if (!refs.length) continue; // "[sic]" and the like stay as text
    const at = match.index ?? 0;
    if (at > last) out.push({ text: text.slice(last, at) });
    out.push({ refs });
    last = at + match[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last) });
  return out;
}

/** Numbers each distinct cited document (or tool) in order of first appearance. */
export class Numbering {
  private order = new Map<string, number>();
  private refs = new Map<string, CiteRef[]>();

  number(ref: CiteRef): number {
    const key = ref.kind === "document" ? `doc:${ref.doc}` : `${ref.kind}:${ref.doc}`;
    if (!this.order.has(key)) {
      this.order.set(key, this.order.size + 1);
      this.refs.set(key, []);
    }
    const list = this.refs.get(key)!;
    if (!list.some((r) => r.key === ref.key)) list.push(ref);
    return this.order.get(key)!;
  }

  /** Feed every text first, so numbers are stable however the dossier is laid out. */
  feed(texts: (string | null | undefined)[]) {
    for (const text of texts) {
      if (!text) continue;
      for (const part of splitCitations(text)) if ("refs" in part) part.refs.forEach((ref) => this.number(ref));
    }
  }

  entries(): { n: number; key: string; refs: CiteRef[] }[] {
    return [...this.order.entries()].map(([key, n]) => ({ n, key, refs: this.refs.get(key) ?? [] }));
  }
}

export const TOOL_WORDS: Record<string, string> = {
  water_demand: "Water demand, computed by code from the brief and the cited water-use factors",
  site_facts: "The site's measured facts, computed by code at build time",
  heat_days: "Heat days, from NASA's CMIP6 projections, computed by code",
  nearest_ehv: "Nearest substation, from OpenStreetMap, computed by code",
  precedents_near: "Named projects nearby (context only, never candidates)",
  water_stress: "Water stress, from WRI Aqueduct 4.0",
};

export function sourceFor(ref: CiteRef, sources: Map<string, SourceEntry>): SourceEntry | undefined {
  return ref.kind === "document" ? sources.get(ref.doc) : undefined;
}
