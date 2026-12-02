# FolkSense AI 2.0 — Project Folder Structure

Annotated tree of the project as it exists today. Every path below is real; the note beside
each entry says what the file is responsible for, so a new contributor knows where to put
code before writing any.

```
folksense-ai/
├── README.md                  product overview, setup, safeguards, API map, limits
├── run.sh                     one-command local start (backend venv + API + Vite)
├── .gitignore                 venv, node_modules, dist, *.db, .env, audio drafts
│
├── backend/                   FastAPI service + background worker + seeded data
└── frontend/                  React 18 + Vite + TypeScript SPA
```

---

## 1. Backend — `backend/`

```
backend/
├── requirements.txt           pinned Python deps (fastapi, sqlalchemy, apscheduler, httpx…)
├── .env.example               every setting with a working default, documented
├── README.md                  backend-only notes (run, worker CLI, DB)
├── app/                       the application package
└── scripts/
    └── smoke_api.py           end-to-end API smoke test (real HTTP, throwaway SQLite)
```

### 1.1 `backend/app/` — the layers, in the order a request passes through them

```
app/
├── main.py            FastAPI app factory: lifespan seeding, worker start, CORS,
│                      router registration, SPA mount for the built frontend
├── config.py          Settings object, env parsing, all feature switches
├── constants.py       districts → agro-climatic zones, languages, metric labels
│
├── models.py          SQLAlchemy tables: farmer, field, crop variety/stage, farmer crop,
│                      folk observation, observation structure, weather, outcome,
│                      pest record, reliability summary, alert, alert feedback, baseline
├── schemas.py         Pydantic request bodies (what the API accepts)
├── serializers.py     response shapes (what the API returns — separate from models)
├── database.py        engine, session factory, Base, SQLite/Postgres switch
├── seed.py            curated catalogue seeding, demo farmer, labelled demo dataset
├── worker.py          APScheduler jobs + CLI: evaluate, retry, alerts, housekeeping
│
├── data/                      all curated, reviewable content — no logic, no I/O
│   ├── crop_catalogue.py      crops, varieties, stage schedules, durations, harvest windows
│   ├── indicators.py          folk-indicator rules: metric, operator, threshold, window,
│   │                          multilingual pattern lexicon, pest-verification flag
│   └── regions.py             district / zone reference data
│
├── services/                  pure-ish domain logic, no HTTP, testable in isolation
│   ├── crop_lifecycle.py      sowing date + curated schedule → stage, tasks, harvest window
│   ├── weather.py             Open-Meteo forecast/archive clients, provenance, missing days
│   ├── interpretation.py      speech/typed text → structured observation (Gemini or offline)
│   ├── validation.py          deterministic rule evaluation against measured weather
│   ├── reliability.py         hit rate, false alarms, seasonal baseline, skill, confidence
│   ├── alerts.py              crop stage + forecast + validated folk evidence → alerts
│   └── speech.py              optional server-side transcription provider
│
└── routers/                   HTTP surface; thin — validate, call services, serialize
    ├── farmers.py             onboarding, fields, meta, system status
    ├── crops.py               catalogue, crop registration, timeline, corrections
    ├── observations.py        interpret, voice upload, save-confirmed, list, demo set
    └── insights.py            weather, reliability/analytics, alerts, pests, admin cycles
```

**Layering rule:** `routers → services → data/models`. A router never contains agronomy, a
rule threshold or a reliability formula; a service never imports a router or a Pydantic
request schema; `data/` never imports `services/`.

---

## 2. Frontend — `frontend/`

```
frontend/
├── index.html                 app shell, theme colour, title
├── package.json / lock.json   scripts (dev, build, typecheck) and pinned deps
├── vite.config.ts             dev server on :3000, /api proxy to :8000
├── tsconfig.json              strict TypeScript
├── public/
│   └── favicon.svg            static asset served as-is
└── src/
    ├── main.tsx               React root, router, providers
    ├── App.tsx                route table
    ├── styles.css             single design-token stylesheet (colours, provenance tones)
    │
    ├── lib/                   cross-cutting, framework-free helpers
    │   ├── api.ts             typed fetch client for every backend endpoint
    │   ├── store.tsx          selected farmer / language / session context
    │   ├── i18n.ts            en / kn / hi dictionaries + makeT() with {n} interpolation
    │   └── format.ts          dates, mm, °C, day counts, confidence wording
    │
    ├── components/            reusable, stateless where possible
    │   ├── Layout.tsx         nav shell, farmer switcher, language switcher
    │   ├── ui.tsx             Card, Badge, Provenance, Confidence, EmptyState, form atoms
    │   ├── CropCard.tsx       crop summary with stage and harvest countdown
    │   └── TodayPanel.tsx     "Today on your farm": rain verdict, next job, copy summary
    │
    └── pages/                 one file per route, composed from components
        ├── Dashboard.tsx          farm overview + TodayPanel
        ├── Onboarding.tsx         new farmer profile
        ├── Fields.tsx             field registry and map-less location entry
        ├── Crops.tsx              crop list, filters
        ├── AddCrop.tsx            crop + variety + field + sowing date
        ├── CropDetail.tsx         timeline, stage correction, harvest window
        ├── RecordObservation.tsx  voice orb / text → interpretation → confirmation
        ├── Observations.tsx       records with evaluation status and measured value
        ├── Reliability.tsx        per-indicator statistics, baseline, rules
        ├── Alerts.tsx             alerts with separated sources and feedback
        └── Profile.tsx            farmer settings, manual worker cycles
```

**Frontend rule:** a page owns layout and data fetching; anything rendered twice lives in
`components/`; anything with no JSX lives in `lib/`. User-visible strings go through
`i18n.ts` when a key exists — the rest of the UI is still English-only (documented limit).

---

## 3. Generated and never committed

```
backend/.venv/           local virtualenv          (gitignored, recreate from requirements)
backend/folksense.db     default SQLite database   (gitignored, recreated and seeded)
frontend/node_modules/   npm deps                  (gitignored, recreate from lockfile)
frontend/dist/           production SPA build      (gitignored, `npm run build`)
backend/storage/         audio drafts              (gitignored, retention by worker)
.env                     real secrets              (gitignored; only .env.example is tracked)
```

`frontend/dist/` is optional at runtime: without it the API serves no UI, with it FastAPI
serves the built SPA on a single port — which is how production runs.

---

## 4. Conventions to keep this structure honest

| Rule | Why |
| --- | --- |
| New agronomic value → `data/`, never a literal in a service | curated content stays reviewable by an agronomist |
| New rule type → `services/validation.py` + `data/indicators.py` | scoring stays deterministic |
| New endpoint → a router + a `schemas.py` entry + a serializer | no ad-hoc dicts leaking out of the API |
| New screen → `pages/`, reusable pieces → `components/` | pages stay thin |
| New user-visible string → `lib/i18n.ts` (en/kn/hi) | keeps translation coverage visible |
| New setting → `config.py` + `.env.example` + README row | deployable without reading code |
| New external call → a `services/` client with a fallback | the app never blocks on a provider |

---

## 5. Where to change things (quick map)

- Crop durations, stages, harvest windows → `backend/app/data/crop_catalogue.py`
- Folk indicators, thresholds, prediction windows, keywords → `backend/app/data/indicators.py`
- What counts as "verified" rain or pest pressure → `backend/app/services/validation.py`
- Reliability maths, baseline, confidence wording → `backend/app/services/reliability.py`
- Which alerts fire and their wording → `backend/app/services/alerts.py`
- Worker cadence and jobs → `backend/app/config.py`, `backend/app/worker.py`
- Any screen's copy or layout → `frontend/src/pages/…`, strings in `lib/i18n.ts`
- Colours, badges, provenance tones → `frontend/src/styles.css`, `components/ui.tsx`
