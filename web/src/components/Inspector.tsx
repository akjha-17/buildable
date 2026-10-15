import { useEffect, useState, type ReactNode } from "react";
import { api, type Recipe, type Run, type Stage } from "../api";
import { clock, day, duration, fileSize, label, utcStamp } from "../format";
import { KindTag, StatusMark } from "./bits";

interface Props {
  stage: Stage;
  run: Run | null;
  region: string;
  localAdmin: boolean;
  busy: boolean;
  onContinue: () => void;
}

/** Everything about one stage: what it is for, what it did, what it wrote. */
export function Inspector({ stage, run, region, localAdmin, busy, onContinue }: Props) {
  return (
    <section className="panel inspector" aria-label="Stage details">
      <header className="panel-head">
        <KindTag kind={stage.kind} />
        <h2>
          Stage {stage.number} · {stage.name}
        </h2>
        <span className="grow" />
        <StatusMark status={stage.status} />
      </header>
      <div className="inspector-body">
        <Block title="What this stage does">
          <p>{stage.what}</p>
        </Block>

        {stage.error && (
          <Block title="Why it failed">
            <p className="note note-bad">{stage.error}</p>
          </Block>
        )}

        {stage.key === "cpA" && (
          <RecipeCheckpoint
            region={region}
            stageStatus={stage.status}
            run={run}
            localAdmin={localAdmin}
            busy={busy}
            onContinue={onContinue}
          />
        )}

        {stage.result && stage.status !== "not_built" && (
          <Block title="Result">
            <p>{stage.result}</p>
          </Block>
        )}

        {Object.entries(stage.facts).map(([group, value]) => (
          <Block key={group} title={label(group)}>
            {isRecord(value) ? (
              <dl className="facts">
                {Object.entries(value).map(([key, item]) => (
                  <div key={key}>
                    <dt>{label(key)}</dt>
                    <dd>{renderValue(key, item)}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p>{renderValue(group, value)}</p>
            )}
          </Block>
        ))}

        {stage.outputs.length > 0 && (
          <Block title="Files written to the draft pack">
            <ul className="files">
              {stage.outputs.map((file) => (
                <li key={file.path}>
                  <span className="mono">{file.path}</span>
                  <span className="muted">{fileSize(file.bytes)}</span>
                  <span className="mono muted" title={`sha256 ${file.sha256}`}>
                    {file.sha256.slice(0, 12)}
                  </span>
                </li>
              ))}
            </ul>
          </Block>
        )}
      </div>
      <footer className="panel-foot mono">{footer(stage)}</footer>
    </section>
  );
}

function footer(stage: Stage): string {
  const parts = [];
  if (stage.started_at) parts.push(`started ${clock(stage.started_at)}`);
  if (stage.seconds !== null) parts.push(`took ${duration(stage.seconds)}`);
  if (stage.inputs_hash) parts.push(`inputs ${stage.inputs_hash.slice(0, 12)}`);
  return parts.join(" · ") || "No record yet";
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="block">
      <h3>{title}</h3>
      {children}
    </div>
  );
}

/**
 * Checkpoint A. The job cannot pass this stage on its own: it only checks that
 * a person signed the recipe as it stands. This panel is where they read it
 * and sign.
 */
function RecipeCheckpoint(props: {
  region: string;
  stageStatus: Stage["status"];
  run: Run | null;
  localAdmin: boolean;
  busy: boolean;
  onContinue: () => void;
}) {
  const { region, stageStatus, run, localAdmin, busy, onContinue } = props;
  const [recipe, setRecipe] = useState<Recipe | null>(null);
  const [name, setName] = useState(() => remembered());
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .recipe(region)
      .then((loaded) => !cancelled && setRecipe(loaded))
      .catch((reason: Error) => !cancelled && setError(reason.message));
    return () => {
      cancelled = true;
    };
  }, [region, stageStatus]);

  if (!recipe) return error ? <p className="note note-bad">{error}</p> : null;
  if (!recipe.exists) {
    return <p className="note">This region has no recipe.yaml yet. The scout drafts it; until then it is written by hand.</p>;
  }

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
    <Block title={`The recipe · regions/${region}/recipe.yaml`}>
      <pre className="mono-block recipe">{recipe.text}</pre>
      {recipe.approval ? (
        <>
          <p className="note note-good">
            Approved by {recipe.approval.by} on {day(recipe.approval.on)} at {clock(recipe.approval.on)}. Any edit to the file
            voids this.
          </p>
          {waitingHere && localAdmin && (
            <button type="button" className="button primary" disabled={busy} onClick={onContinue}>
              {busy ? "Starting…" : "Continue the build"}
            </button>
          )}
          {waitingHere && !localAdmin && <Command text={`python -m onboarding.run ${region} --resume`} />}
        </>
      ) : localAdmin ? (
        <form
          className="approve"
          onSubmit={(event) => {
            event.preventDefault();
            approve();
          }}
        >
          <p className="note">
            Read it first. Approving records your name, the time and a fingerprint of this exact file ({recipe.sha256!.slice(0, 12)}
            ).
          </p>
          <label htmlFor="approver">Your name</label>
          <div className="approve-row">
            <input id="approver" value={name} onChange={(event) => setName(event.target.value)} maxLength={80} autoComplete="name" />
            <button type="submit" className="button primary" disabled={saving || !name.trim()}>
              {saving ? "Recording…" : "Approve this recipe"}
            </button>
          </div>
          {error && <p className="note note-bad">{error}</p>}
        </form>
      ) : (
        <>
          <p className="note">Not approved yet. On the machine that runs the job:</p>
          <Command text={`python -m onboarding.approve ${region} recipe --by "Your Name"`} />
        </>
      )}
    </Block>
  );
}

export function Command({ text }: { text: string }) {
  return <pre className="mono-block command">{text}</pre>;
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
  if (Array.isArray(value)) return value.map(String).join(", ");
  if (isRecord(value)) {
    return Object.entries(value)
      .map(([k, v]) => `${k} ${String(v)}`)
      .join(" · ");
  }
  return String(value);
}
