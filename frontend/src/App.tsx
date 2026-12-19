import { lazy, Suspense } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import "./styles/app.css";

const TrackerPage = lazy(() => import("./pages/TrackerPage"));
const PassesPage = lazy(() => import("./pages/PassesPage"));
const ExplorerPage = lazy(() => import("./pages/ExplorerPage"));
const ClassifierPage = lazy(() => import("./pages/ClassifierPage"));
const AboutPage = lazy(() => import("./pages/AboutPage"));

const NAV = [
  { to: "/", label: "Globe", end: true },
  { to: "/passes", label: "Passes" },
  { to: "/explorer", label: "Explorer" },
  { to: "/classifier", label: "Classifier" },
  { to: "/about", label: "About" },
];

export default function App() {
  return (
    <>
      <header className="nav">
        <NavLink to="/" className="wordmark" aria-label="Overhead home">
          <svg viewBox="0 0 32 32" width="22" height="22" aria-hidden="true">
            <circle cx="16" cy="16" r="7" fill="#1A2846" stroke="#E6EAF2" strokeWidth="1.6" />
            <ellipse cx="16" cy="16" rx="13.5" ry="5" fill="none" stroke="#E6EAF2" strokeOpacity=".55" strokeWidth="1.3" transform="rotate(-28 16 16)" />
            <circle cx="26.4" cy="11" r="2.6" fill="#F4B942" />
          </svg>
          Overhead
        </NavLink>
        <nav aria-label="Main">
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => (isActive ? "active" : undefined)}>
              {n.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <Suspense fallback={<div className="page muted">Loading…</div>}>
        <Routes>
          <Route path="/" element={<TrackerPage />} />
          <Route path="/passes" element={<PassesPage />} />
          <Route path="/explorer" element={<ExplorerPage />} />
          <Route path="/classifier" element={<ClassifierPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route
            path="*"
            element={
              <div className="page">
                <h1>Nothing in this orbit</h1>
                <p className="muted" style={{ marginTop: "1rem" }}>
                  That page doesn't exist. <NavLink to="/">Back to the globe</NavLink>.
                </p>
              </div>
            }
          />
        </Routes>
      </Suspense>
    </>
  );
}
