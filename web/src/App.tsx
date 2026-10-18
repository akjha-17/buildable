import type { User } from "firebase/auth";
import { useEffect, useState, type ReactNode } from "react";
import { BrowserRouter, Link, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api, errorText } from "./api";
import { Logo } from "./components/bits";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { MapProvider } from "./components/MapView";
import { configured, ensureVisitor, signInProblem, signInWithGoogle, signOutNow, watchUser } from "./firebase";
import { BriefScreen } from "./screens/Brief";
import { Build } from "./screens/Build";
import { BuildIndex, BuildLayout, LegacyBuild } from "./screens/BuildLayout";
import { BuildNew } from "./screens/BuildNew";
import { BuildRequests } from "./screens/BuildRequests";
import { Decide } from "./screens/Decide";
import { Landing } from "./screens/Landing";
import { Pipeline } from "./screens/Pipeline";
import { RunHome, RunLayout } from "./screens/RunLayout";
import { Runs } from "./screens/Runs";
import { Workspace } from "./screens/Workspace";

export function App() {
  const user = useUser();
  return (
    <BrowserRouter>
      <MapProvider>
        <TopBar user={user} />
        <Screens>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/sample" element={<SampleRun />} />
          <Route path="/brief/:runId?" element={<BriefScreen />} />
          <Route path="/runs" element={<Runs />} />
          <Route path="/runs/:runId" element={<RunLayout />}>
            <Route index element={<RunHome />} />
            <Route path="pipeline" element={<Pipeline />} />
            <Route path="workspace" element={<Workspace />} />
            <Route path="decide" element={<Decide />} />
          </Route>
          <Route path="/build" element={<AdminGate user={user}><BuildLayout /></AdminGate>}>
            <Route index element={<BuildIndex />} />
            <Route path="packs/:runId?" element={<Build />} />
            <Route path="new" element={<BuildNew />} />
            <Route path="requests" element={<BuildRequests />} />
            <Route path=":runId" element={<LegacyBuild />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Screens>
      </MapProvider>
    </BrowserRouter>
  );
}

/** Every screen inside one error boundary, reset when the address changes. */
function Screens({ children }: { children: ReactNode }) {
  const location = useLocation();
  return <ErrorBoundary resetKey={location.pathname}>{children}</ErrorBoundary>;
}

function useUser(): User | null | undefined {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  useEffect(() => {
    ensureVisitor(); // D47: an invisible anonymous id for the user flow
    return watchUser(setUser);
  }, []);
  return user;
}

function TopBar({ user }: { user: User | null | undefined }) {
  const { pathname } = useLocation();
  // The sample run lives at /runs/<its id>: it keeps "Sample run" lit, not "Site a data centre".
  const [sampleId, setSampleId] = useState<string | null>(null);
  useEffect(() => {
    api
      .sample()
      .then((s) => setSampleId(s.run_id))
      .catch(() => undefined);
  }, []);
  const onSample = pathname === "/sample" || (sampleId !== null && pathname.startsWith(`/runs/${sampleId}`));
  return (
    <header className="topbar">
      <Link to="/" className="brand" aria-label="Buildable, siting under constraints: home">
        <Logo />
        <span className="brand-text">
          <span className="brand-name">Buildable</span>
          <span className="brand-sub">Siting under constraints</span>
        </span>
      </Link>
      {/* The user flow, then the admin flow, each with its sample (team's request, 18 Oct). */}
      <nav aria-label="Sections" className="topnav">
        <NavLink to="/brief" end className={() => (/^\/(runs|brief)(\/|$)/.test(pathname) && !onSample ? "active" : "")}>
          Site a data centre
        </NavLink>
        <NavLink to="/sample" className={() => (onSample ? "active" : "")}>
          Sample run
        </NavLink>
        <NavLink to="/build/new" className={() => (pathname.startsWith("/build") ? "active" : "")}>
          Region Data Packs (Admin)
        </NavLink>
      </nav>
      <span className="grow" />
      {user && !user.isAnonymous ? (
        <span className="who">
          <span className="who-name">{user.displayName ?? user.email}</span>
          <button type="button" className="link" onClick={() => signOutNow().then(() => ensureVisitor())}>
            Sign out
          </button>
        </span>
      ) : (
        <SignIn ready={user !== undefined} />
      )}
    </header>
  );
}

/** Sign in at any time (a judge may want the admin flow later); siting itself still needs no sign-in (D47). */
function SignIn({ ready }: { ready: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <span className="who">
      {error && (
        <span className="who-error" role="alert">
          {error}
        </span>
      )}
      <button
        type="button"
        className="button small-btn"
        disabled={!ready || busy || !configured}
        title="Sign in with Google to build region data packs. Siting a data centre needs no sign-in."
        onClick={async () => {
          setBusy(true);
          setError(null);
          try {
            await signInWithGoogle();
          } catch (reason) {
            setError(signInProblem(reason));
          } finally {
            setBusy(false);
          }
        }}
      >
        {busy ? "Opening Google…" : "Sign in"}
      </button>
    </span>
  );
}

/** The public sample run (D21): open it straight in the Workspace. */
function SampleRun() {
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api
      .sample()
      .then((sample) => navigate(`/runs/${sample.run_id}/workspace`, { replace: true }))
      .catch((reason) => setError(errorText(reason)));
  }, [navigate]);
  return (
    <main className="page narrow">
      {error ? <div className="callout callout-bad">The sample run is not available: {error}</div> : <p className="muted">Opening the sample run…</p>}
    </main>
  );
}

/** Region builds need a Google account (D47). Hackathon only: any Google account may use the admin view (D34, D39). */
function AdminGate({ user, children }: { user: User | null | undefined; children: ReactNode }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (user === undefined) return <main className="page" />;
  if (user && !user.isAnonymous) return <>{children}</>;
  return (
    <main className="page narrow gate">
      <p className="eyebrow">Region Data Packs (Admin) · build time</p>
      <h1>Build a region pack</h1>
      <p className="lead">
        A region pack is what a siting run reads: every industrial parcel with its measured facts, the map layers, the hard
        rules and the approved documents. Building one runs the onboarding job, its two AI agents and two human checkpoints.
      </p>
      <button
        type="button"
        className="button primary big"
        disabled={busy || !configured}
        onClick={async () => {
          setBusy(true);
          setError(null);
          try {
            await signInWithGoogle();
          } catch (reason) {
            setError(signInProblem(reason));
          } finally {
            setBusy(false);
          }
        }}
      >
        {busy ? "Opening Google…" : "Sign in with Google"}
      </button>
      {error && <div className="callout callout-bad">{error}</div>}
      <p className="fineprint">
        This page exists only for the hackathon: any Google account may open Region Data Packs (Admin), within a daily limit of two
        builds. In production, role-based access control would send each user to the right view. Siting a data centre needs
        no sign-in.
      </p>
    </main>
  );
}
