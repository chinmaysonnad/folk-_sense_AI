# FolkSense AI 2.0

Combined **folk-knowledge validation** and **crop lifecycle tracking** for smallholder
farmers. One application handles farmer onboarding, fields, crop lifecycles, traditional
field observations (voice or text), deterministic validation against measured weather,
reliability statistics and contextual farm alerts.

Built exactly along the process model in the product workflow document:

```
Farmer
  └─ React + Vite web app
       ├─ My Farm dashboard            (stage, days since sowing, harvest window, tasks)
       ├─ Crop registration + timeline (curated catalogue, farmer corrections)
       ├─ Voice / text folk observation
       ├─ Interpretation confirmation  (farmer must confirm before storage)
       ├─ Alerts with separated sources
       └─ Reliability dashboard        (sample size, hit rate, baseline, uncertainty)
  └─ FastAPI API gateway
       ├─ Farmer / farm / crop APIs
       ├─ Observation APIs
       ├─ Weather APIs
       ├─ Analytics APIs
       └─ Alert APIs
  └─ Services
       ├─ Crop Lifecycle Engine   (curated duration + stage schedules)
       ├─ FolkSense AI Pipeline   (speech → interpretation → confirmation → record)
       ├─ Weather Service         (Open-Meteo forecast / ensemble / archive)
       ├─ Validation Engine       (deterministic rules over measured weather)
       ├─ Reliability Engine      (hit rate, false alarms, seasonal baseline, skill)
       └─ Alert Engine            (crop stage + forecast + validated folk evidence)
  └─ Background job worker (APScheduler)
       ├─ evaluates observations once prediction windows close
       ├─ retries unverifiable outcomes when the archive fills gaps
       ├─ refreshes crop / weather alert rules
       └─ housekeeping (audio drafts, stale forecast cache)
  └─ Database
       └─ SQLite by default · Supabase PostgreSQL via DATABASE_URL
```

## Quick start

```bash
chmod +x run.sh   # first time only
./run.sh
```

Needs Python 3.10+ and Node.js 18+. The first run creates `backend/.venv`, installs
dependencies and copies `.env.example` to `.env`. On Windows, run it from Git Bash or WSL,
or use the manual steps below.

- Web app: <http://localhost:3000>
- API docs: <http://localhost:8000/docs>

The first start seeds the curated crop catalogue, a demo farmer with three crops and a
**clearly labelled historical demo dataset** that is evaluated against real archived
weather. Nothing is fabricated as real farmer evidence.

Manual start:

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # optional
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

cd ../frontend
npm install
npm run dev                     # http://localhost:3000
```

Production-style single port: `cd frontend && npm run build`, then run only the API —
FastAPI serves `frontend/dist` with SPA fallback on <http://localhost:8000>.

## Configuration

All settings are optional; every one has a working local default (`backend/.env.example`).

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Supabase PostgreSQL URI. Unset → local SQLite (`backend/folksense.db`). |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | Enables Gemini interpretation. Unset → built-in multilingual extractor. |
| `SPEECH_PROVIDER` / `OPENAI_API_KEY` | Server-side speech-to-text. Unset → browser transcription or typed transcript. |
| `WORKER_ENABLED` | Start the background scheduler with the API (default 1). |
| `EVALUATION_INTERVAL_MINUTES` / `ALERT_INTERVAL_MINUTES` | Worker cadence. |
| `MIN_SAMPLE_FOR_SUPPORT` | Minimum scored observations before an indicator may be called supported. |
| `ADMIN_ACTIONS_ENABLED` | Exposes the `POST /api/admin/*` manual worker triggers (default 1). Set `0` on any deployment you do not fully control. |
| `AUTO_SEED` | Seed catalogue + demo data on boot. |
| `STORAGE_DIR` / `AUDIO_DRAFT_RETENTION_HOURS` | Audio references and retention policy. |
| `PUBLIC_APP_URL` | Base URL used in verification and password-reset links (default `http://localhost:3000`). |
| `SMTP_HOST` · `SMTP_PORT` · `SMTP_USER` · `SMTP_PASSWORD` · `EMAIL_FROM` | Real email delivery for verification and reset links. Unset → console mode: the message is logged and the link is returned by the API so the flow can be tested locally. |
| `EXPOSE_AUTH_LINKS` | Return verification/reset links in API responses while console mail mode is active (default `1`). Set `0` on any shared deployment. |

### Supabase

1. Create a Supabase project → **Settings → Database → Connection string (URI)**.
2. Put it in `backend/.env`:
   ```
   DATABASE_URL=postgresql+psycopg://postgres:PASSWORD@db.<project>.supabase.co:5432/postgres
   ```
3. Restart the API. Tables are created on first start.

### Optional Gemini

Set `GEMINI_API_KEY` in `backend/.env`. The service asks Gemini for the structured
observation fields; if the call fails it falls back to the offline extractor so the
farmer is never blocked. The model never supplies crop durations or reliability numbers.

### Optional server-side speech-to-text

Set `SPEECH_PROVIDER=openai` and `OPENAI_API_KEY`. Without it the web app records audio,
transcribes in the browser when the browser supports it, and otherwise lets the farmer
type the transcript — the audio reference is still attached (with consent).

## End-to-end walkthrough

1. Open the app and **create an account** (or sign in) with your email and password. The
   account gets its own farmer profile, editable from **Profile**; add further profiles with
   **+ Create another profile** in the sidebar.
2. **Fields → Register a field** with area, village, district and optional coordinates. Either
   press **Use my current location** (needs browser permission and HTTPS/localhost) or type
   the latitude and longitude from Google Maps; leaving both empty uses the district centre.
3. **Crops → Add crop**: crop, variety, field, area, sowing/transplanting date. The
   lifecycle engine returns the estimated stage, maturity and harvest window plus
   monitoring tasks. Correct the sowing date or observed stage any time from the crop page.
4. **Record observation**: press the voice orb (browser transcription) or switch to text.
   Kannada, Hindi, Marathi and English are supported, e.g.
   *“Ants were carrying eggs to higher ground near the bund”*.
5. Review the AI interpretation — indicator, organism, behaviour, traditional hypothesis,
   prediction window, checkable rule — edit anything, tick the confirmation box and save.
   The observation is stored as **pending** until its prediction window closes. The words are
   kept in the language they were recorded in and shown again in English in brackets
   (`original_text_en`, translated by the configured model; without a key the English
   indicator and behaviour are used).
6. **Observations** shows the original words with the English rendering, the confirmed
   structure, the evaluation status and (once evaluated) the measured value, data source and
   verification state. Each record also carries your own **Did this happen?** report
   (yes / no / not sure), kept separate from the weather-based score and changeable at any
   time — it is also asked on the saved screen right after recording. Use **Load demo
   historical set** to see the validation maths with labelled demo records.
7. **Reliability** shows, per indicator: sample size, correct predictions, false alarms,
   hit rate, local seasonal baseline, skill versus baseline, unverifiable and
   awaiting-pest counts, confidence wording and the exact rule.
8. **Alerts** shows generated alerts with the official/model forecast as the primary
   source, folk indicators as explicitly labelled supporting context with sample sizes,
   an uncertainty label, and a feedback form. Feedback is stored as a new record; you can
   also report the true outcome.
9. **Profile → Manual cycles** runs the evaluation/alert worker on demand.

## Daily use

The first screen is **Today on your farm**: the 3-day rain outlook for the farmer's field,
the next job on each active crop (overdue first), and how many days remain before the
harvest window. Every line stays inside the same safeguards - if a forecast day is
missing it says so instead of showing zero rain, and harvest dates are the curated
window, not a promise. **Copy summary** produces a plain-text message for WhatsApp or SMS
to share with family or an extension officer; the interface labels follow the farmer's
language (English, Kannada, Hindi, Marathi).

Everything else supports that loop: register the field and crop once, record signs as
they appear, confirm the interpretation, then read the validated statistics when you want
them.

## Safeguards implemented

| Safeguard | Where |
| --- | --- |
| Curated crop-variety durations; no LLM-invented schedules | `data/crop_catalogue.py`, seeded `crop_varieties` / `crop_stages` |
| Harvest as an estimated window + disclaimer | `services/crop_lifecycle.py`, crop UI |
| Original words kept separate from AI interpretation | `folk_observations` vs `observation_structures` |
| Farmer confirmation required before storage | `POST /api/observations` returns 400 unless confirmed; UI checkbox |
| No reliability claim on tiny samples | `confidence_label()`, confidence badges everywhere |
| Missing weather never counted as zero | `services/weather.py` returns `None` + missing days; validation marks unverifiable |
| Forecasts never used as measurements | `validation.evaluate_observation` scores measured rows only |
| Pest claims need verified records | `PestRecord`, `requires_pest_verification`, awaiting-pest status |
| Local seasonal baseline before claiming value | `reliability.seasonal_baseline` from 3 years of archive weather |
| Forecasts, measurements, farmer reports, AI output visibly distinct | provenance labels in API + UI |
| Demo data clearly labelled | `source_kind=demo_historical`, dataset tag, UI banners |

## Data model

Farmers · farms/fields · crop catalogue (varieties + stage schedules) · farmer crops ·
folk observations (original) · observation structures (confirmed) · weather records ·
outcomes · pest records · reliability summaries · farm alerts · alert feedback ·
baseline cache.

## API (summary)

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/meta` | districts, zones, languages, indicator choices |
| POST | `/api/farmers`, `/api/farms` | onboarding and fields |
| GET | `/api/catalogue`, `/api/catalogue/varieties/{id}` | curated catalogue |
| POST | `/api/crops` | register crop, returns timeline |
| GET | `/api/crops/{id}/timeline` | recomputed stage / harvest window / tasks |
| PATCH | `/api/crops/{id}` | correct planting date, observed stage, status |
| POST | `/api/observations/interpret` | interpretation draft |
| POST | `/api/observations/voice` | audio + optional transcript |
| POST | `/api/observations` | save confirmed observation |
| GET | `/api/observations?farmer_id=` | list + evaluation status |
| POST | `/api/observations/demo-set` | load labelled demo historical set |
| GET | `/api/weather/forecast`, `/api/weather/history` | weather with provenance |
| GET | `/api/analytics/reliability` | full reliability dashboard data |
| GET | `/api/analytics/indicators/{code}` | rule, baseline, recent outcomes |
| GET | `/api/farm/alerts` | alerts, sources separated |
| POST | `/api/farm/alerts/{id}/view` / `/feedback` | read state and feedback |
| POST | `/api/pests` | verified pest records for pest validation |
| GET | `/api/system/status` | providers, counts, worker runs |
| POST | `/api/admin/run-evaluation`, `/run-alerts` | manual worker cycles |

## Tests

```bash
cd backend
.venv/bin/python scripts/smoke_api.py
```

Covers onboarding → field → crop timeline → Kannada/English interpretation → rejection
of unconfirmed saves → pending and evaluated observations → demo set → reliability →
alerts with separated sources → feedback → weather → system status.

```bash
cd frontend
npm run typecheck
npm run build
```

## Project layout

```
backend/
  app/
    main.py            FastAPI app, lifespan seeding, worker startup, SPA mount
    models.py          all tables
    schemas.py         request models
    serializers.py     response shapes
    seed.py            catalogue + demo farmer + labelled demo dataset
    worker.py          APScheduler jobs + CLI
    data/              curated catalogue and indicator rules
    services/          crop_lifecycle, weather, interpretation, validation,
                       reliability, alerts, speech
    routers/           farmers, crops, observations, insights
  scripts/smoke_api.py
frontend/
  src/pages/           dashboard, crops, crop detail, record, observations,
                       reliability, alerts, fields, profile, onboarding
  src/components/      layout, crop card, UI kit
  src/lib/             api client, i18n (en/kn/hi/mr), formatting, store
```

## Notes and limits

- Growth stages and harvest dates are estimates from curated data, not guarantees.
- Folk indicators are never presented as forecasts; they are scored deterministically and
  shown with sample size and a seasonal baseline.
- Without a Gemini key the offline multilingual extractor is used; interpretation quality
  is lower but the pipeline and confirmation step are identical.
- Weather depends on Open-Meteo availability. This VM can reach the archive and ensemble
  hosts; the standard forecast host is used first when reachable.
- Accounts are email + password, stored as PBKDF2-HMAC-SHA256 hashes, with opaque bearer
  tokens held in the database (`auth_sessions`, 30-day expiry, deleted on sign-out). Every
  API route except `/api/auth/*`, `/api/health` and `/api/meta` requires a session, and a
  farmer profile, its fields, crops, observations and alerts are only visible to the account
  that owns them. Sign up from the login page; each account gets its own farmer profile.
- Creating an account sends a verification link (24 hours); **Forgot your password?** on the
  login page sends a single-use reset link (1 hour). Only SHA-256 hashes of both tokens are
  stored, each token is invalidated on use, and a password reset signs out every device.
- With `SUPABASE_URL` and `SUPABASE_ANON_KEY` set, sign-up, sign-in, confirmation emails and
  password resets go through Supabase Auth instead; farmer data stays in this app's database.
- Not yet included: rate limiting on sign-in and two-factor login. Add those (or an
  authenticating proxy) before exposing the app to the open internet.
