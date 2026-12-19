# Overhead

**A live 3D tracker of everything orbiting Earth.** Every tracked satellite, rocket body and piece of debris on a globe in real time; when the ISS and other bright satellites will pass over you and whether you'll be able to see them; charts of who launches what and how crowded each orbit is; and a machine-learning model that tells working satellites from junk using only their orbits.

- **Live site:** _deploying_
- **API docs:** _deploying_

| | |
|---|---|
| **Globe** | ~20,000 objects propagated with SGP4 in a Web Worker, 4 times a second. Sunlit objects glow; objects in Earth's shadow fade. Search, and filter by type, orbit, country, operator and naked-eye brightness. |
| **Passes** | Uses your location (rounded to ~1 km). Skyfield finds every pass of an object and checks, every 10 s, whether it is sunlit while your sky is dark. A twilight band shows tonight's visible passes; a sky plot shows each path. Alerts as browser notifications or calendar events with alarms. |
| **Explorer** | Launches per year by country, objects in orbit since 1957 (debris dated by catalog entry, so breakups show as jumps), crowding by altitude, Starlink's growth, owners and operators. |
| **Classifier** | Gradient-boosted trees: working satellite vs rocket body vs debris from orbital elements + radar size. Evaluated on held-out *launches*, against baselines, with leakage, Starlink and time-based checks reported. |

## Architecture

```mermaid
flowchart LR
  CT[(CelesTrak<br/>GP/OMM + SATCAT)] -->|daily, CSV, once per update| JOB
  subgraph GHA[GitHub Actions]
    JOB[refresh job<br/>parse · enrich · stats · train]
  end
  JOB -->|COPY in one transaction| DB[(PostgreSQL<br/>Supabase)]
  DB --> API[FastAPI on Render<br/>Skyfield passes · cached payloads]
  API -->|elements once, gzip + ETag| WEB[React + CesiumJS on Vercel]
  WEB -->|SGP4 in a Web Worker| WEB
  WEB -->|passes · stats · predict| API
```

- `backend/overhead/orbits` – orbit maths: OMM parsing, Kepler/J2 quantities, orbit classes, Skyfield propagation, batch SGP4, ground tracks, pass prediction and visibility. **No web or DB imports; reusable as a library.**
- `backend/overhead/catalog` – CelesTrak client (follows its usage policy), GP/SATCAT parsing, enrichment, chart statistics. Also a reusable library.
- `backend/overhead/ml` – features, training with honest evaluation, prediction.
- `backend/overhead/db` – SQLAlchemy Core schema and all SQL.
- `backend/overhead/jobs/refresh.py` – the daily pipeline.
- `backend/overhead/api` – FastAPI app, in-process cache keyed on the latest refresh.
- `frontend/` – Vite + React + TypeScript, CesiumJS globe, satellite.js worker, Recharts.

## Run it locally

Needs Python 3.12+, Node 22 and PostgreSQL (or Docker).

```bash
# database
docker compose up -d db

# backend
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/overhead
python -m overhead.jobs.refresh                       # real data from CelesTrak
# or offline: python scripts/make_synthetic_data.py && python -m overhead.jobs.refresh --from-dir data/synthetic
uvicorn overhead.api.main:app --reload                # http://localhost:8000/docs

# frontend (another terminal)
cd frontend && npm install && npm run dev            # http://localhost:5173
```

Tests: `cd backend && pytest` (needs PostgreSQL; set `TEST_DATABASE_URL` if it isn't on localhost).

## Deploy (all free tiers)

1. **Supabase**: create a project; copy the **Session pooler** connection string (Render and GitHub Actions only speak IPv4, and Supabase's direct connection is IPv6).
2. **GitHub**: add it as the repository secret `DATABASE_URL`, then run *Actions → Daily data refresh → Run workflow* once.
3. **Render**: *New → Blueprint* → this repo. `render.yaml` defines the API; paste the same `DATABASE_URL` when asked.
4. **Vercel**: import the repo with root directory `frontend` and set `VITE_API_URL` to the Render URL.

## Data and credits

Orbital data and the satellite catalog come from [CelesTrak](https://celestrak.org) (Dr. T.S. Kelso), derived from US Space Force tracking. The refresh job requests compressed CSV once a day and stops on any non-200 response, as CelesTrak's usage policy asks. Globe imagery: Natural Earth II, bundled with CesiumJS. Planetary ephemeris: JPL DE421 (via the `skyfield-data` package).
