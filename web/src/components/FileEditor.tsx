import { useEffect, useState } from "react";
import { api, errorText, type PackFile } from "../api";

interface Props {
  region: string;
  name: string; // recipe.yaml, rules.yaml or assumptions.yaml
  onSaved?: () => void;
}

/**
 * A plain text editor for one pack file, for the person at a checkpoint. Saving is checked by the API (valid YAML,
 * the shape the build reads, and no one else's edit in between); any approval of the file then no longer counts.
 */
export function FileEditor({ region, name, onSaved }: Props) {
  const [file, setFile] = useState<PackFile | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setFile(null);
    setSaved(null);
    setError(null);
    api
      .packFile(region, name)
      .then((loaded) => {
        if (cancelled) return;
        setFile(loaded);
        setText(loaded.text);
      })
      .catch((reason) => !cancelled && setError(errorText(reason)));
    return () => {
      cancelled = true;
    };
  }, [region, name]);

  if (!file) return error ? <p className="note note-bad">{error}</p> : <p className="muted small">Opening {name}…</p>;
  if (!file.exists) return <p className="note">This pack has no {name} yet.</p>;

  const changed = text !== file.text;
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const out = await api.savePackFile(region, name, text, file.sha256);
      setFile({ ...file, text, sha256: out.sha256 });
      setSaved(`Saved. Any approval of ${name} no longer counts: read it again, then approve.`);
      onSaved?.();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="file-editor">
      <div className="file-editor-head">
        <span className="mono">regions/{region}/{name}</span>
        <span className="grow" />
        <span className="muted small">{file.editable ? (changed ? "Edited, not saved" : "Editable") : "Read-only"}</span>
      </div>
      <textarea
        className="file-text"
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          setSaved(null);
        }}
        readOnly={!file.editable}
        spellCheck={false}
        rows={Math.min(22, Math.max(10, text.split("\n").length + 1))}
        aria-label={`Contents of ${name}`}
      />
      {file.editable ? (
        <div className="file-editor-actions">
          <button type="button" className="button primary small-btn" disabled={!changed || busy} onClick={save}>
            {busy ? "Saving…" : `Save ${name}`}
          </button>
          <button type="button" className="button small-btn" disabled={!changed || busy} onClick={() => setText(file.text)}>
            Undo my edits
          </button>
        </div>
      ) : (
        file.why_not && <p className="muted small">{file.why_not}</p>
      )}
      {saved && <p className="note note-good">{saved}</p>}
      {error && <p className="note note-bad">{error}</p>}
    </div>
  );
}
