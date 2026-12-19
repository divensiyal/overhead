import { API_URL, type Meta } from "../lib/api";
import { nf, relativeTime } from "../lib/format";
import { useApi } from "../lib/useApi";

export default function AboutPage() {
  const { data } = useApi<Meta>("/api/meta");
  return (
    <main className="page">
      <div className="page-head">
        <h1>About Overhead</h1>
        <p className="muted">
          A live map of everything humans have put in orbit and are still tracking, built to learn orbital mechanics, data
          engineering and machine learning end to end.
        </p>
      </div>

      <div className="prose">
        <h2>Where the data comes from</h2>
        <p>
          Orbital elements (GP data, in the OMM format) and the satellite catalog (SATCAT) come from{" "}
          <a href="https://celestrak.org" target="_blank" rel="noreferrer">
            CelesTrak
          </a>
          , which republishes US Space Force tracking data. A scheduled job downloads them once a day, following CelesTrak's usage
          policy, and stores them in PostgreSQL.
        </p>
        {data?.last_refresh && (
          <p className="muted">
            Last refresh {relativeTime(data.last_refresh.finished_at)}: {nf.format(data.counts.elements)} objects with orbit data,{" "}
            {nf.format(data.counts.satcat)} catalog entries.
          </p>
        )}

        <h2 style={{ marginTop: "1rem" }}>How it works</h2>
        <ul>
          <li>
            <strong>Globe.</strong> Your browser receives every object's orbital elements once and runs the SGP4 orbit model for all of them
            four times a second in a background thread. Objects in sunlight are drawn bright; objects in Earth's shadow are dimmed.
          </li>
          <li>
            <strong>Passes.</strong> The server predicts passes with Skyfield: it finds when an object rises above 10°, then checks, every
            10 seconds of the pass, whether the object is sunlit and whether your sky is dark.
          </li>
          <li>
            <strong>Explorer.</strong> Charts are computed from the catalog by the daily job, so the page loads instantly.
          </li>
          <li>
            <strong>Classifier.</strong> A scikit-learn model retrained daily, evaluated on launches it has never seen.
          </li>
        </ul>

        <h2 style={{ marginTop: "1rem" }}>Accuracy</h2>
        <p className="muted">
          Public orbit data is accurate to about a kilometre when it's published, and the error grows by a few kilometres a day
          after that. Pass times are good to within seconds for the ISS and other well-tracked objects. Positions on the globe are
          for showing the big picture, not for navigation or collision avoidance.
        </p>

        <h2 style={{ marginTop: "1rem" }}>Code and API</h2>
        <p>
          Source code:{" "}
          <a href="https://github.com/divensiyal/overhead" target="_blank" rel="noreferrer">
            github.com/divensiyal/overhead
          </a>
          . The API is public and documented at{" "}
          <a href={`${API_URL}/docs`} target="_blank" rel="noreferrer">
            {API_URL.replace("https://", "")}/docs
          </a>
          .
        </p>
        <p className="small faint">Built with Python, Skyfield, pandas, scikit-learn, FastAPI, PostgreSQL, React and CesiumJS.</p>
      </div>
    </main>
  );
}
