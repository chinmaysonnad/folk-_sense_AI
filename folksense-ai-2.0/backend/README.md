# FolkSense AI 2.0 — backend

Combined **folk-knowledge validation** and **crop lifecycle tracking** API.

- FastAPI + SQLAlchemy (SQLite locally, Supabase PostgreSQL via `DATABASE_URL`)
- Curated crop-variety catalogue with stage schedules (no LLM-invented durations)
- Folk observation pipeline: voice/text -> interpretation -> **farmer confirmation**
- Open-Meteo weather (forecast, ensemble fallback, archive) with provenance stored
- Deterministic validation engine + seasonal baselines + reliability statistics
- Background worker for pending-window evaluation and alert refresh
- Alert engine that separates official forecast, verified records and folk evidence

## Run

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # optional; all values have working defaults
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The first start seeds the curated catalogue, a demo farmer and a clearly
labelled historical demo dataset (evaluated against real archived weather).

## Worker

The scheduler starts with the API (`WORKER_ENABLED=1`). One-shot cycle:

```bash
python -m app.worker --once
```

## Supabase PostgreSQL

Set `DATABASE_URL` in `backend/.env` to the Supabase connection string, e.g.

```
DATABASE_URL=postgresql+psycopg://postgres:PASSWORD@db.<project>.supabase.co:5432/postgres
```

Tables are created automatically on first start.

## Key endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/meta` | Districts, zones, languages, indicator choices |
| POST | `/api/farmers` | Farmer onboarding |
| POST | `/api/farms` | Field registration |
| GET | `/api/catalogue` | Curated crops and varieties |
| POST | `/api/crops` | Register a crop, returns timeline |
| GET | `/api/crops/{id}/timeline` | Estimated stage, harvest window, tasks |
| POST | `/api/observations/interpret` | AI interpretation draft |
| POST | `/api/observations/voice` | Voice upload / transcript |
| POST | `/api/observations` | Save confirmed observation (pending) |
| GET | `/api/observations` | Observation list + evaluation status |
| POST | `/api/observations/demo-set` | Load labelled historical demo set |
| GET | `/api/weather/forecast` | Forecast with provenance + missing days |
| GET | `/api/analytics/reliability` | Hit rate, false alarms, baseline, sample size |
| GET | `/api/farm/alerts` | Alerts with sources separated |
| POST | `/api/farm/alerts/{id}/feedback` | Alert feedback / outcome verification |
| GET | `/api/system/status` | Provider + worker diagnostics |
| POST | `/api/admin/run-evaluation` | Run an evaluation cycle now |
| POST | `/api/admin/run-alerts` | Refresh alerts now |

Interactive docs: `http://localhost:8000/docs`
