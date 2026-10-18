import { useEffect, useState, type ReactNode } from "react";
import { watchUser } from "../firebase";
import { api, type PackReview, type Recipe, type Run, type Stage } from "../api";
import { STAGE_GUIDE } from "../buildGuide";
import { clock, day, duration, fileSize, label, utcStamp } from "../format";
import { KindTag, Spinner, StatusMark } from "./bits";
import { FileEditor } from "./FileEditor";
import { OutputViewer } from "./OutputViewer";

interface Props {
  stage: Stage;
  run: Run | null;
  region: string;
  canAct: boolean;
  busy: boolean;
  waitingAt: Stage | null; // the stage the build is stopped at for a person, if any
  onShowStage: (key: string) => void;
  onContinue: () => void;
}

/** Everything about one stage, laid out like a dossier: your part first, then what it did and what it wrote. */
export function Inspector({ stage, run, region, canAct, busy, waitingAt, onShowStage, onContinue }: Props) {
  const facts = Object.entries(stage.facts);
  const [viewing, setViewing] = useState<string | null>(null);
  return (
    <section className="panel inspector" aria-label="Stage details">
      <header className="insp-head">
        <span className="insp-num">{stage.number}</span>
        <div className="insp-head-text">
          <p className="insp-eyebrow">
            Stage {stage.number} <KindTag kind={stage.kind} />
          </p>
          <h2 className="insp-title">{stage.name}</h2>
        </div>
        <span className="grow" />
        <StatusMark status={stage.status} />
      </header>
      <div className="inspector-body">
        <YourPart stage={stage} waitingAt={waitingAt} onShowStage={onShowStage} />

        <Sec title="What this stage does">
          <p>{stage.what}</p>
        </Sec>

        {stage.error && (
          <Sec title="Why it failed">
            <p className="note note-bad">{stage.error}</p>
          </Sec>
        )}

        {stage.result && stage.status !== "not_built" && (
          <Sec title="Result">
            <p className="insp-result">{stage.result}</p>
          </Sec>
        )}

        {stage.key === "cpA" && (
          <RecipeCheckpoint region={region} stageStatus={stage.status} run={run} canAct={canAct} busy={busy} onContinue={onContinue} />
        )}

        {stage.key === "s11" && (
          <Sec title="Rules and assumptions">
            <FileTabs region={region} names={["rules.yaml", "assumptions.yaml"]} />
          </Sec>
        )}

        {stage.key === "cpB" && (
          <PackCheckpoint region={region} stageStatus={stage.status} run={run} canAct={canAct} busy={busy} onContinue={onContinue} />
        )}

        {facts.length > 0 && (
          <Sec title="Facts recorded">
            {facts.map(([group, value]) =>
              isRecord(value) ? (
                <div key={group} className="insp-facts-group">
                  <h4>{label(group)}</h4>
                  <dl className="insp-facts">
                    {Object.entries(value).map(([key, item]) => (
                      <div key={key} className={isRecordList(item) ? "insp-fact-wide" : undefined}>
                        <dt>{label(key)}</dt>
                        <dd>{renderValue(key, item)}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              ) : (
                <dl key={group} className="insp-facts">
                  <div className={isRecordList(value) ? "insp-fact-wide" : undefined}>
                    <dt>{label(group)}</dt>
                    <dd>{renderValue(group, value)}</dd>
                  </div>
                </dl>
              ),
            )}
          </Sec>
        )}

        {stage.outputs.length > 0 && (
          <Sec title={`Files written to the draft pack · ${stage.outputs.length}`}>
            <table className="insp-files">
              <tbody>
                {stage.outputs.map((file) => (
                  <tr key={file.path}>
                    <td className="mono">
                      {run ? (
                        <button type="button" className="file-link" onClick={() => setViewing(file.path)} title="Open it, read-only">
                          {file.path}
                        </button>
                      ) : (
                        file.path
                      )}
                    </td>
                    <td className="muted">{fileSize(file.bytes)}</td>
                    <td className="mono muted" title={`sha256 ${file.sha256}`}>
                      {file.sha256.slice(0, 10)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Sec>
        )}
      </div>
      <footer className="panel-foot mono">{footer(stage)}</footer>
      {viewing && run && <OutputViewer runId={run.id} path={viewing} onClose={() => setViewing(null)} />}
    </section>
  );
}

/** What a person has to do, or should look at, in this stage's output. */
function YourPart({ stage, waitingAt, onShowStage }: { stage: Stage; waitingAt: Stage | null; onShowStage: (key: string) => void }) {
  const guide = STAGE_GUIDE[stage.key];
  if (stage.status === "waiting") {
    return (
      <div className="your-part your-part-now" role="status">
        <p className="your-part-label">Needs you now</p>
        <p>{guide?.check ?? "The build is stopped here until a person signs off."}</p>
      </div>
    );
  }
  return (
    <div className={`your-part ${guide?.you ? "your-part-you" : ""}`}>
      {waitingAt && waitingAt.key !== stage.key && (
        <p className="your-part-elsewhere">
          The build is waiting for you at stage {waitingAt.number}, {waitingAt.name}.{" "}
          <button type="button" className="link" onClick={() => onShowStage(waitingAt.key)}>
            Go there
          </button>
        </p>
      )}
      <p className="your-part-label">{guide?.you ? "Your part" : "What to check here"}</p>
      <p>{guide?.check ?? "What the stage wrote, below."}</p>
    </div>
  );
}

function footer(stage: Stage): string {
  const parts = [];
  if (stage.started_at) parts.push(`started ${clock(stage.started_at)}`);
  if (stage.seconds !== null) parts.push(`took ${duration(stage.seconds)}`);
  if (stage.inputs_hash) parts.push(`inputs ${stage.inputs_hash.slice(0, 12)}`);
  return parts.join(" · ") || "No record yet";
}

function Sec({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="insp-sec">
      <h3>{title}</h3>
      {children}
    </section>
  );
}

/** Several pack files, one at a time. */
function FileTabs({ region, names, onSaved }: { region: string; names: string[]; onSaved?: () => void }) {
  const [shown, setShown] = useState(names[0]);
  return (
    <div className="file-tabs">
      <div className="seg-toggle" role="group" aria-label="File">
        {names.map((name) => (
          <button key={name} type="button" aria-pressed={shown === name} onClick={() => setShown(name)}>
            {name}
          </button>
        ))}
      </div>
      <FileEditor key={shown} region={region} name={shown} onSaved={onSaved} />
    </div>
  );
}

/**
 * Checkpoint A. The job cannot pass this stage on its own: it only checks that a person signed the recipe as it
 * stands. Here they read it, edit it if needed, and sign.
 */
function RecipeCheckpoint(props: { region: string; stageStatus: Stage["status"]; run: Run | null; canAct: boolean; busy: boolean; onContinue: () => void }) {
  const { region, stageStatus, run, canAct, busy, onContinue } = props;
  const [recipe, setRecipe] = useState<Recipe | null>(null);
  const signedIn = useSignedInName();
  const [typed, setName] = useState(() => remembered());
  const name = signedIn ?? typed;
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    api
      .recipe(region)
      .then((loaded) => !cancelled && setRecipe(loaded))
      .catch((reason: Error) => !cancelled && setError(reason.message));
    return () => {
      cancelled = true;
    };
  }, [region, stageStatus, tick]);

  if (!recipe) return error ? <p className="note note-bad">{error}</p> : null;
  if (!recipe.exists) return <p className="note">This region has no recipe.yaml yet: stage 0 writes it.</p>;

  const approve = async () => {
    setSaving(true);
    setError(null);
    try {
      await api.approveRecipe(region, name, recipe.sha256!);
      remember(name);
      setRecipe(await api.recipe(region));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setSaving(false);
    }
  };
  const waitingHere = run?.status === "awaiting_recipe_approval";

  return (
    <>
      <Sec title="The recipe">
        <FileEditor region={region} name="recipe.yaml" onSaved={() => setTick((n) => n + 1)} />
      </Sec>
      <Sec title="Sign-off · checkpoint A">
        {recipe.approval ? (
          <>
            <p className="note note-good">
              Approved by {recipe.approval.by} on {day(recipe.approval.on)} at {clock(recipe.approval.on)}. Any edit to the file voids
              this.
            </p>
            {waitingHere && canAct && (
              <button type="button" className="button primary" disabled={busy} onClick={onContinue}>
                {busy ? (
                  <>
                    <Spinner /> Starting the job…
                  </>
                ) : (
                  "Continue the build"
                )}
              </button>
            )}
          </>
        ) : canAct ? (
          <ApproveForm
            id="approver-a"
            fromAccount={Boolean(signedIn)}
            note={`Not approved since the file last changed. Approving records your name, the time and a fingerprint of the saved file (${recipe.sha256!.slice(0, 12)}).`}
            button="Approve the recipe"
            name={name}
            setName={setName}
            saving={saving}
            onApprove={approve}
            error={error}
          />
        ) : (
          <p className="note">Not approved since the file last changed. Sign in with Google to approve it.</p>
        )}
      </Sec>
    </>
  );
}

/**
 * Checkpoint B: the person reads REVIEW.md, checks the rules and assumptions, and ticks which documents the
 * collector found may enter search. Unticked ones are recorded as rejected. The approval is a name, a time and
 * the file's fingerprint.
 */
function PackCheckpoint(props: { region: string; stageStatus: Stage["status"]; run: Run | null; canAct: boolean; busy: boolean; onContinue: () => void }) {
  const { region, stageStatus, run, canAct, busy, onContinue } = props;
  const [review, setReview] = useState<PackReview | null>(null);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const signedIn = useSignedInName();
  const [typed, setName] = useState(() => remembered());
  const name = signedIn ?? typed;
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [showText, setShowText] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .review(region)
      .then((loaded) => {
        if (cancelled) return;
        setReview(loaded);
        // Everything the collector found starts ticked, except what the support check flagged.
        setTicked(new Set(loaded.drafts.filter((d) => !(d.support_flags ?? []).length).map((d) => d.id)));
      })
      .catch((reason: Error) => !cancelled && setError(reason.message));
    return () => {
      cancelled = true;
    };
  }, [region, stageStatus]);

  if (!review) return error ? <p className="note note-bad">{error}</p> : null;
  if (!review.exists) return <p className="note">REVIEW.md is written by stage 12; nothing to review yet.</p>;

  const approve = async () => {
    setSaving(true);
    setError(null);
    try {
      await api.approvePack(region, name, review.sha256!, [...ticked]);
      remember(name);
      setReview(await api.review(region));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setSaving(false);
    }
  };
  const waitingHere = run?.status === "awaiting_review";
  const toggle = (id: string) =>
    setTicked((have) => {
      const next = new Set(have);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <>
      <Sec title="The review · REVIEW.md">
        <p>
          {review.approved_documents} documents already approved. {review.drafts.length} found by the document collector wait for
          you.
        </p>
        <button type="button" className="button small-btn" onClick={() => setShowText((s) => !s)}>
          {showText ? "Hide REVIEW.md" : "Read REVIEW.md"}
        </button>
        {showText && <pre className="mono-block recipe">{review.text}</pre>}
      </Sec>

      {review.drafts.length > 0 && !review.approval && (
        <Sec title={`Documents that may enter search · ${ticked.size} of ${review.drafts.length} ticked`}>
          <ul className="docs-check">
            {review.drafts.map((doc) => {
              const flags = doc.support_flags ?? [];
              return (
                <li key={doc.id} className={flags.length ? "doc-flagged" : undefined}>
                  <label className="doc-row">
                    <input type="checkbox" checked={ticked.has(doc.id)} onChange={() => toggle(doc.id)} disabled={!canAct} />
                    <span className="doc-main">
                      <span className="doc-title">{doc.title ?? doc.id}</span>
                      <span className="doc-meta">
                        {[doc.issuer, doc.status, doc.corpus, doc.district, doc.language].filter(Boolean).join(" · ")}
                        {doc.url && (
                          <a href={doc.url} target="_blank" rel="noreferrer" className="doc-link" onClick={(e) => e.stopPropagation()}>
                            open
                          </a>
                        )}
                      </span>
                      {flags.length > 0 && (
                        <span className="doc-flag" title="The source check found the text says otherwise: unticked until you decide">
                          Check: {flags.join(", ")} {flags.length === 1 ? "differs" : "differ"} from the text
                        </span>
                      )}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        </Sec>
      )}

      <Sec title="Rules and assumptions">
        <FileTabs region={region} names={["rules.yaml", "assumptions.yaml"]} />
      </Sec>

      <Sec title="Sign-off · checkpoint B">
        {review.approval ? (
          <>
            <p className="note note-good">
              Approved by {review.approval.by} on {day(review.approval.on)} at {clock(review.approval.on)}.
            </p>
            {waitingHere && canAct && (
              <button type="button" className="button primary" disabled={busy} onClick={onContinue}>
                {busy ? (
                  <>
                    <Spinner /> Starting the job…
                  </>
                ) : (
                  "Continue: publish"
                )}
              </button>
            )}
          </>
        ) : canAct ? (
          <ApproveForm
            id="approver-b"
            fromAccount={Boolean(signedIn)}
            note={`Approving records your name, the time and a fingerprint of REVIEW.md (${review.sha256!.slice(0, 12)}). Publishing then makes it a published pack anyone can site in.`}
            button="Approve the pack"
            name={name}
            setName={setName}
            saving={saving}
            onApprove={approve}
            error={error}
          />
        ) : (
          <p className="note">Not approved yet. Sign in with Google to approve it.</p>
        )}
      </Sec>
    </>
  );
}

function ApproveForm(props: {
  id: string;
  fromAccount: boolean; // the name comes from the Google sign-in and can't be changed here
  note: string;
  button: string;
  name: string;
  setName: (name: string) => void;
  saving: boolean;
  onApprove: () => void;
  error: string | null;
}) {
  const { id, fromAccount, note, button, name, setName, saving, onApprove, error } = props;
  return (
    <form
      className="approve"
      onSubmit={(event) => {
        event.preventDefault();
        onApprove();
      }}
    >
      <p className="note">{note}</p>
      <label htmlFor={id}>{fromAccount ? "Signing as (from your Google account)" : "Your name"}</label>
      <div className="approve-row">
        <input
          id={id}
          value={name}
          onChange={(event) => setName(event.target.value)}
          readOnly={fromAccount}
          maxLength={80}
          autoComplete="name"
        />
        <button type="submit" className="button primary" disabled={saving || !name.trim()}>
          {saving ? "Recording…" : button}
        </button>
      </div>
      {error && <p className="note note-bad">{error}</p>}
    </form>
  );
}

export function Command({ text }: { text: string }) {
  return <pre className="mono-block command">{text}</pre>;
}

/** The signed-in person's name from their Google account; null for a visitor or on a developer's machine. */
function useSignedInName(): string | null {
  const [name, setName] = useState<string | null>(null);
  useEffect(
    () => watchUser((user) => setName(user && !user.isAnonymous ? user.displayName?.trim() || user.email || null : null)),
    [],
  );
  return name;
}

const KEY = "siting.approver";

function remembered(): string {
  try {
    return window.localStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}

function remember(name: string): void {
  try {
    window.localStorage.setItem(KEY, name);
  } catch {
    // Private windows may refuse storage; the name is only a convenience.
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isRecordList(value: unknown): value is Record<string, unknown>[] {
  return Array.isArray(value) && value.length > 0 && value.every(isRecord);
}

/** A list of records (coverage per district and language, say) as a small table: one row each. */
function RecordTable({ rows }: { rows: Record<string, unknown>[] }) {
  const columns = [...new Set(rows.flatMap((row) => Object.keys(row)))].slice(0, 8);
  return (
    <div className="record-table-wrap">
      <table className="record-table">
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c}>{label(c)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {columns.map((c) => (
                <td key={c}>{renderValue(c, row[c])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function renderValue(key: string, value: unknown): ReactNode {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") {
    if (key === "bytes") return fileSize(value);
    // Ids are names, not quantities: no thousands separators.
    return /relation|_id$/.test(key) ? String(value) : value.toLocaleString("en-GB");
  }
  if (typeof value === "string") {
    if (/^https?:\/\//.test(value)) {
      return (
        <a href={value} target="_blank" rel="noreferrer">
          {value.replace(/^https?:\/\//, "")}
        </a>
      );
    }
    if (/^[0-9a-f]{64}$/.test(value)) {
      return (
        <span className="mono" title={value}>
          {value.slice(0, 12)}
        </span>
      );
    }
    if (/^\d{4}-\d\d-\d\dT/.test(value)) return utcStamp(value);
    return value;
  }
  if (isRecordList(value)) return <RecordTable rows={value} />;
  if (Array.isArray(value)) return value.map((v) => (isRecord(v) ? JSON.stringify(v) : String(v))).join(", ");
  if (isRecord(value)) {
    return Object.entries(value)
      .map(([k, v]) => `${k} ${String(v)}`)
      .join(" · ");
  }
  return String(value);
}
