import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api, errorText, type Run } from "../api";
import { OTHER, PLACES } from "../buildGuide";
import { buildLabel, statusWords } from "./Build";
import { useAdmin } from "./BuildLayout";

// Countries in the list by the two-letter code the geocoder gives a region request.
const CODES: Record<string, string> = {
  AU: "Australia", BD: "Bangladesh", IN: "India", ID: "Indonesia", JP: "Japan", MY: "Malaysia", NZ: "New Zealand", KR: "South Korea",
  LK: "Sri Lanka",
};
const ACTIVE = new Set(["queued", "running", "awaiting_recipe_approval", "awaiting_review", "awaiting_budget_approval"]);

interface Prefill {
  state?: string;
  country?: string;
  requestId?: string;
  place?: string;
}

/** A new region from a state and a country: code finds it on the map, writes its first files and starts the build. */
export function BuildNew() {
  const { canAct, packs, refresh } = useAdmin();
  const navigate = useNavigate();
  const prefill = (useLocation().state as Prefill | null) ?? {};
  const listed = prefill.country ? CODES[prefill.country.toUpperCase()] ?? (PLACES[prefill.country] ? prefill.country : null) : null;
  const [country, setCountry] = useState(prefill.country ? listed ?? OTHER : "India");
  const [typedCountry, setTypedCountry] = useState(listed ? "" : prefill.country ?? "");
  const states = PLACES[country] ?? [];
  const stateListed = prefill.state && states.includes(prefill.state) ? prefill.state : null;
  // Without a request to answer: India and Maharashtra, as everywhere else in the admin view.
  const unbuilt = (name: string, list: string[]) => list.find((s) => !packs.some((p) => p.label === s && p.country_name === name)) ?? list[0];
  const [state, setState] = useState(prefill.state ? stateListed ?? OTHER : country === "India" ? "Maharashtra" : unbuilt(country, states) ?? OTHER);
  const [typedState, setTypedState] = useState(stateListed ? "" : prefill.state ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [started, setStarted] = useState<{ label: string; runId: string } | null>(null);

  const countryName = country === OTHER ? typedCountry.trim() : country;
  const stateName = state === OTHER ? typedState.trim() : state;
  const existing = packs.find((p) => p.label.toLowerCase() === stateName.toLowerCase() && (p.country_name ?? "").toLowerCase() === countryName.toLowerCase());

  const build = async () => {
    setBusy(true);
    setError(null);
    try {
      const defined = await api.defineRegion(stateName, countryName, prefill.requestId);
      const { run_id } = await api.start(defined.region, undefined, prefill.requestId);
      setStarted({ label: defined.label ?? stateName, runId: run_id });
      refresh();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="page build-new">
      <div className="heading">
        <div className="heading-title">
          <p className="eyebrow">Build a new region</p>
          <h1>A region data pack for another state</h1>
          <p className="muted">
            Code finds the state on the map (Google Geocoding, then its OpenStreetMap boundary) and writes its first files; the scout
            agent proposes the sources and stops at checkpoint A for you. The build runs end to end in a Cloud Run Job; once you
            approve the pack at checkpoint B it is published, and anyone can site a data centre in it.
          </p>
        </div>
      </div>

      <form
        className="panel new-region"
        onSubmit={(event) => {
          event.preventDefault();
          build();
        }}
      >
        {prefill.requestId && (
          <p className="callout callout-you">
            Answering a user's request for <strong>{prefill.place ?? `${prefill.state}, ${prefill.country}`}</strong>.
          </p>
        )}
        <div className="new-region-row">
          <label>
            <span>Country</span>
            <select
              value={country}
              onChange={(event) => {
                const next = event.target.value;
                setCountry(next);
                setState(PLACES[next] ? unbuilt(next, PLACES[next]) : OTHER);
              }}
            >
              {Object.keys(PLACES).map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
              <option value={OTHER}>{OTHER}</option>
            </select>
          </label>
          {country === OTHER && (
            <label>
              <span>Country name</span>
              <input value={typedCountry} onChange={(e) => setTypedCountry(e.target.value)} placeholder="e.g. Thailand" required minLength={2} />
            </label>
          )}
          <label>
            <span>State or province</span>
            <select value={state} onChange={(event) => setState(event.target.value)}>
              {states.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
              <option value={OTHER}>{OTHER}</option>
            </select>
          </label>
          {state === OTHER && (
            <label>
              <span>State or province name</span>
              <input value={typedState} onChange={(e) => setTypedState(e.target.value)} placeholder="e.g. Chonburi" required minLength={2} />
            </label>
          )}
          <button type="submit" className="button primary big" disabled={busy || !canAct || stateName.length < 2 || countryName.length < 2 || Boolean(existing)}>
            {busy ? "Defining and starting…" : "Define and start the build"}
          </button>
        </div>
        {existing && (
          <p className="note">
            {existing.label} already has a pack ({existing.status_label}).{" "}
            <Link to={`/build/packs?region=${existing.name}`}>Open its builds</Link> to continue or rebuild it.
          </p>
        )}
        {!canAct && <p className="note">Sign in with Google to build a region.</p>}
        {error && <p className="note note-bad">{error}</p>}
        {started && (
          <p className="note note-good">
            The build of {started.label} has started.{" "}
            <button type="button" className="link" onClick={() => navigate(`/build/packs/${started.runId}`)}>
              Watch it
            </button>{" "}
            or stop it below.
          </p>
        )}
      </form>

      <InProgress canAct={canAct} labels={Object.fromEntries(packs.map((p) => [p.name, `${p.label}, ${p.country_name ?? p.country}`]))} />
    </main>
  );
}

/** Every build that has not ended, whoever started it: watch it, or stop it. */
function InProgress({ canAct, labels }: { canAct: boolean; labels: Record<string, string> }) {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    const load = () =>
      api
        .allRuns()
        .then((all) => !cancelled && setRuns(all.filter((r) => ACTIVE.has(r.status))))
        .catch((reason) => !cancelled && setError(errorText(reason)));
    load();
    const timer = window.setInterval(load, 4000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [tick]);

  const stop = async (run: Run) => {
    if (!window.confirm(`Stop this build of ${labels[run.region] ?? run.region}? It can be continued later.`)) return;
    try {
      await api.stopRun(run.id);
      setTick((n) => n + 1);
    } catch (reason) {
      setError(errorText(reason));
    }
  };

  return (
    <section className="panel in-progress" aria-label="Builds in progress">
      <header className="panel-head">
        <h2>Builds in progress</h2>
        <span className="muted small">Any build that has not ended, by anyone. Stopping one keeps its finished stages.</span>
      </header>
      {error && <p className="note note-bad">{error}</p>}
      {!runs && !error && <p className="empty">Loading…</p>}
      {runs && runs.length === 0 && <p className="empty">No build is running or waiting right now.</p>}
      {runs && runs.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              <th>Region</th>
              <th>Build</th>
              <th>Where it stands</th>
              <th>Started by</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {runs.map((run) => (
              <tr key={run.id}>
                <td>{labels[run.region] ?? run.region}</td>
                <td className="small">{buildLabel(run)}</td>
                <td>{run.stop_requested && run.status === "running" ? "stopping…" : statusWords(run)}</td>
                <td className="small">{run.started_by_name ?? "–"}</td>
                <td className="row-actions">
                  <Link className="button small-btn" to={`/build/packs/${run.id}`}>
                    Watch
                  </Link>
                  {canAct && (
                    <button type="button" className="button small-btn danger" disabled={run.stop_requested} onClick={() => stop(run)}>
                      Stop
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
