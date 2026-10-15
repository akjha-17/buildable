import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Logo } from "./components/bits";
import { Build } from "./screens/Build";

export function App() {
  return (
    <BrowserRouter>
      <header className="topbar">
        <span className="brand">
          <Logo />
          <span>Siting Under Constraint</span>
        </span>
        <nav aria-label="Sections">
          <a href="/build" aria-current="page">
            Region build
          </a>
        </nav>
        <span className="grow" />
        <span className="tag tag-code">BUILD TIME</span>
      </header>
      <Routes>
        <Route path="/build" element={<Build />} />
        <Route path="/build/:runId" element={<Build />} />
        {/* The run-time screens (Brief, Pipeline, Workspace, Decide) take over "/" when they exist. */}
        <Route path="*" element={<Navigate to="/build" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
