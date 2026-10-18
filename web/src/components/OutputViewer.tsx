import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, errorText, type BuildOutput } from "../api";
import { fileSize } from "../format";
import { Markdown } from "./Markdown";

/** One file a build wrote, read-only, in a popup over the Build screen. Escape or a click outside closes it. */
export function OutputViewer({ runId, path, onClose }: { runId: string; path: string; onClose: () => void }) {
  const [file, setFile] = useState<BuildOutput | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Fetched once per file: the screen re-renders as it polls, and that must not start the request over.
  useEffect(() => {
    let cancelled = false;
    api
      .buildOutput(runId, path)
      .then((loaded) => !cancelled && setFile(loaded))
      .catch((reason) => !cancelled && setError(errorText(reason)));
    return () => {
      cancelled = true;
    };
  }, [runId, path]);

  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const key = (event: KeyboardEvent) => event.key === "Escape" && close.current();
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, []);

  return createPortal(
    <div className="viewer-backdrop" onClick={onClose}>
      <section className="viewer panel" role="dialog" aria-modal="true" aria-label={`${path}, read-only`} onClick={(e) => e.stopPropagation()}>
        <header className="viewer-head">
          <span className="mono viewer-path">{path}</span>
          {file?.bytes != null && <span className="muted small">{fileSize(file.bytes)} · read-only</span>}
          <span className="grow" />
          <button type="button" className="button small-btn" onClick={onClose} autoFocus>
            Close
          </button>
        </header>
        <div className="viewer-body">
          {!file && !error && <p className="muted">Opening…</p>}
          {error && <p className="note note-bad">{error}</p>}
          {file && file.text !== null && <Rendered path={path} text={file.text} />}
          {file && file.text === null && <p className="note">{file.note}</p>}
        </div>
      </section>
    </div>,
    document.body,
  );
}

/** Markdown reads as a document and CSV as a table; everything else as the text it is. */
function Rendered({ path, text }: { path: string; text: string }) {
  const kind = path.toLowerCase().split(".").pop();
  if (kind === "md") return <Markdown text={text} />;
  if (kind === "csv") {
    const [head, ...rows] = parseCsv(text);
    if (!head) return <p className="muted">An empty file.</p>;
    return (
      <div className="md-table-wrap">
        <table className="md-table">
          <thead>
            <tr>
              {head.map((cell, i) => (
                <th key={i}>{cell}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, r) => (
              <tr key={r}>
                {head.map((_, i) => (
                  <td key={i}>{row[i] ?? ""}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <p className="muted small">
          {rows.length} row{rows.length === 1 ? "" : "s"} · {head.length} columns
        </p>
      </div>
    );
  }
  return <pre className="viewer-text">{text}</pre>;
}

/** CSV with quoted fields (commas, quotes and line breaks inside quotes), the way the pack writes it. */
function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') {
        cell += '"';
        i++;
      } else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") {
      row.push(cell);
      cell = "";
    } else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(cell);
      if (row.some((value) => value !== "")) rows.push(row);
      row = [];
      cell = "";
    } else cell += c;
  }
  row.push(cell);
  if (row.some((value) => value !== "")) rows.push(row);
  return rows;
}
