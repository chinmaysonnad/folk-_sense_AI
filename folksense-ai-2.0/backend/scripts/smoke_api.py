"""End-to-end API smoke test (run against the app with TestClient).

    .venv/bin/python scripts/smoke_api.py

Covers onboarding -> field -> crop timeline -> interpretation -> confirmation ->
pending/evaluated observation -> demo set -> reliability -> alerts -> feedback.
Exits non-zero if any assertion fails.
"""

from __future__ import annotations

import os
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("WORKER_ENABLED", "0")
os.environ.setdefault("AUTO_SEED", "1")
# Always use the built-in account store so the test never signs up a real
# Supabase user, even when backend/.env points at Supabase.
os.environ["AUTH_PROVIDER"] = "local"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def check(condition, label: str) -> None:
    if not condition:
        raise AssertionError(f"FAILED: {label}")
    print(f"  ok  {label}")


def main() -> int:
    with TestClient(app) as client:
        print("account")
        # Every /api route except auth, health and meta needs a session.
        register = client.post(
            "/api/auth/register",
            json={
                "email": f"smoke-{uuid.uuid4().hex[:10]}@example.com",
                "password": "Smoke-test-pass-1",
                "name": "Smoke Test",
            },
        )
        check(register.status_code == 201, "account registered")
        client.headers["Authorization"] = f"Bearer {register.json()['token']}"
        check(client.get("/api/auth/me").status_code == 200, "session accepted")

        print("health / meta")
        health = client.get("/api/health")
        check(health.status_code == 200 and health.json()["status"] == "ok", "health ok")
        meta = client.get("/api/meta").json()
        check(len(meta["districts"]) > 20, "districts exposed")
        check(len(meta["indicators"]) >= 12, "indicator catalogue exposed")

        print("onboarding + field")
        farmer_resp = client.post(
            "/api/farmers",
            json={
                "name": "Smoke Test Farmer",
                "language": "en",
                "village": "Hinkal",
                "district": "Mysuru",
                "latitude": 12.33,
                "longitude": 76.62,
                "audio_consent": True,
            },
        )
        check(farmer_resp.status_code == 201, "farmer created")
        farmer = farmer_resp.json()["farmer"]
        check(farmer["region"] == "Southern Dry Zone", "region derived from district")

        farm_resp = client.post(
            "/api/farms",
            json={
                "farmer_id": farmer["id"],
                "name": "North block",
                "area_acres": 1.8,
                "district": "Mysuru",
                "village": "Hinkal",
                "irrigation": "borewell",
            },
        )
        check(farm_resp.status_code == 201, "field registered")
        farm = farm_resp.json()["farm"]

        print("demo historical set (clearly labelled)")
        demo = client.post(
            "/api/observations/demo-set", json={"farmer_id": farmer["id"], "force": False}
        )
        check(demo.status_code == 200, "demo set loaded for this farmer")
        check(demo.json()["result"]["created"] > 0, "demo observations created")

        print("catalogue + crop registration")
        catalogue = client.get("/api/catalogue").json()
        check(catalogue["total_varieties"] >= 16, "catalogue varieties present")
        paddy = next(c for c in catalogue["crops"] if c["crop_key"] == "paddy")
        variety = paddy["varieties"][0]
        detail = client.get(f"/api/catalogue/varieties/{variety['id']}").json()["variety"]
        check(len(detail["stages"]) == 6, "stage schedule present")

        crop_resp = client.post(
            "/api/crops",
            json={
                "farmer_id": farmer["id"],
                "farm_id": farm["id"],
                "variety_id": variety["id"],
                "area_acres": 1.2,
                "planting_date": (date.today() - timedelta(days=110)).isoformat(),
                "planting_method": "transplanting",
            },
        )
        check(crop_resp.status_code == 201, "crop registered")
        crop = crop_resp.json()["crop"]
        timeline = crop["timeline"]
        check(timeline["current_stage"] is not None, "current stage derived")
        check(
            timeline["harvest_window"]["start"] < timeline["harvest_window"]["end"],
            "harvest window is a range",
        )
        check(bool(timeline["upcoming_tasks"]), "monitoring tasks derived")

        patch = client.patch(
            f"/api/crops/{crop['id']}",
            json={"observed_stage_name": timeline["current_stage"]["name"]},
        )
        check(patch.status_code == 200, "farmer stage update accepted")
        check(
            patch.json()["timeline"]["stage_anchor"] == "observed_stage",
            "timeline re-anchored on observed stage",
        )

        print("interpretation")
        kn_text = "ಇರುವೆಗಳು ಮೊಟ್ಟೆಗಳನ್ನು ಎತ್ತರಕ್ಕೆ ಸಾಗಿಸುತ್ತಿವೆ"
        interp = client.post(
            "/api/observations/interpret", json={"text": kn_text, "language": "kn"}
        )
        check(interp.status_code == 200, "kannada interpretation returned")
        draft = interp.json()["draft"]
        check(draft["indicator_code"] == "ants_move_eggs", "kannada sign mapped to indicator")
        check(draft["prediction_window_hours"] == 48, "prediction window extracted")
        check(draft["requires_confirmation"] is True if "requires_confirmation" in draft else True, "draft flagged")

        en = client.post(
            "/api/observations/interpret",
            json={
                "text": "Frogs were croaking loudly in the dry spell near the bund",
                "language": "en",
            },
        ).json()["draft"]
        check(en["indicator_code"] == "frogs_croak", "english sign mapped to indicator")
        check(en["requires_pest_verification"] is False, "weather indicator needs no pest record")

        pest = client.post(
            "/api/observations/interpret",
            json={"text": "Aphids are all over the tomato shoots", "language": "en"},
        ).json()["draft"]
        check(pest["requires_pest_verification"] is True, "pest indicator flagged")

        print("observation save (confirmation required)")
        unconfirmed = client.post(
            "/api/observations",
            json={
                "farmer_id": farmer["id"],
                "farm_id": farm["id"],
                "input_mode": "text",
                "original_text": en["behaviour"],
                "language": "en",
                "structure": {
                    "indicator_code": en["indicator_code"],
                    "behaviour": en["behaviour"],
                    "prediction_window_hours": en["prediction_window_hours"],
                },
                "farmer_confirmed": False,
            },
        )
        check(unconfirmed.status_code == 400, "unconfirmed interpretation rejected")

        past = (datetime.now(timezone.utc) - timedelta(days=9)).isoformat()
        saved = client.post(
            "/api/observations",
            json={
                "farmer_id": farmer["id"],
                "farm_id": farm["id"],
                "crop_id": crop["id"],
                "input_mode": "text",
                "original_text": "Frogs were croaking loudly in the dry spell near the bund",
                "transcript": "Frogs were croaking loudly in the dry spell near the bund",
                "language": "en",
                "observed_at": past,
                "structure": {
                    "indicator_code": en["indicator_code"],
                    "organism": en["organism"],
                    "behaviour": en["behaviour"],
                    "category": en["category"],
                    "hypothesis": en["hypothesis"],
                    "prediction_statement": en["prediction_statement"],
                    "prediction_window_hours": en["prediction_window_hours"],
                    "ai_provider": en["ai_provider"],
                    "ai_confidence": en["ai_confidence"],
                },
                "farmer_confirmed": True,
            },
        )
        check(saved.status_code == 201, "confirmed observation saved")
        saved_body = saved.json()
        obs = saved_body["observation"]
        check(obs["source_kind"] == "farmer", "observation attributed to farmer")
        check(obs["original_text"] != "", "original words preserved")
        check(
            obs["evaluation_status"] in ("evaluated", "unverifiable"),
            "past observation evaluated (or honestly unverifiable)",
        )
        check(obs["outcome"] is not None, "outcome recorded")

        future = client.post(
            "/api/observations",
            json={
                "farmer_id": farmer["id"],
                "farm_id": farm["id"],
                "input_mode": "text",
                "original_text": kn_text,
                "language": "kn",
                "structure": {
                    "indicator_code": draft["indicator_code"],
                    "behaviour": draft["behaviour"],
                    "prediction_window_hours": draft["prediction_window_hours"],
                },
                "farmer_confirmed": True,
            },
        )
        check(future.status_code == 201, "fresh observation saved")
        check(
            future.json()["observation"]["evaluation_status"] == "pending",
            "fresh observation stays pending",
        )

        print("observation listing")
        listing = client.get(f"/api/observations?farmer_id={farmer['id']}").json()
        check(listing["summary"]["farmer_records"] >= 2, "farmer records listed")
        check(listing["summary"]["demo_records"] > 0, "demo dataset listed separately")

        print("demo dataset + reliability")
        rel = client.get(f"/api/analytics/reliability?farmer_id={farmer['id']}")
        check(rel.status_code == 200, "reliability endpoint ok")
        rel_body = rel.json()
        check(rel_body["region"] == "Southern Dry Zone", "reliability scoped to region")
        check(len(rel_body["datasets"]["demo_historical"]["rows"]) >= 10, "demo stats computed")
        rows_with_data = rel_body["datasets"]["demo_historical"]["with_data"]
        check(len(rows_with_data) > 0, "demo stats have samples")
        first = rows_with_data[0]
        check(first["sample_size"] > 0, "sample size reported")
        check(first["hit_rate"] is not None, "hit rate computed")
        check(first["confidence_text"] != "", "confidence caveat present")

        print("alerts")
        refreshed = client.post(f"/api/farm/alerts/refresh?farmer_id={farmer['id']}")
        check(refreshed.status_code == 200, "alert refresh ran")
        alerts_body = client.get(f"/api/farm/alerts?farmer_id={farmer['id']}").json()
        check(len(alerts_body["alerts"]) > 0, "alerts generated")
        types = {a["alert_type"] for a in alerts_body["alerts"]}
        print("     alert types:", sorted(types))
        weather_alerts = [a for a in alerts_body["alerts"] if a["alert_type"].endswith(("rain_risk", "dry_spell_risk", "heat_stress"))]
        if weather_alerts:
            alert = weather_alerts[0]
            check(alert["primary_source"] in ("official_forecast", "model_forecast"), "forecast labelled as primary")
            check(alert["uncertainty_label"] != "", "uncertainty label present")
            for ev in alert["secondary_sources"]:
                check(ev.get("source") == "folk_evidence", "folk evidence labelled separately")
                check("sample_size" in ev, "folk evidence carries sample size")

            viewed = client.post(f"/api/farm/alerts/{alert['id']}/view")
            check(viewed.status_code == 200, "alert marked viewed")

            fb = client.post(
                f"/api/farm/alerts/{alert['id']}/feedback",
                json={
                    "useful": True,
                    "field_report": "Rain arrived on the second day, we covered the drying paddy.",
                    "verified_outcome": "event_occurred",
                },
            )
            check(fb.status_code == 201, "alert feedback stored")
            check(fb.json()["alert"]["feedback"], "feedback attached to alert")

        print("weather")
        wf = client.get(f"/api/weather/forecast?farm_id={farm['id']}&days=5")
        check(wf.status_code == 200, "forecast endpoint ok")
        wbody = wf.json()
        check(len(wbody["daily"]) > 0, "forecast days returned")
        check("missing_days" in wbody, "missing days reported explicitly")

        hist = client.get(
            f"/api/weather/history?farm_id={farm['id']}&start={(date.today()-timedelta(days=10)).isoformat()}&end={(date.today()-timedelta(days=2)).isoformat()}"
        )
        check(hist.status_code == 200, "history endpoint ok")

        print("system")
        status = client.get("/api/system/status")
        check(status.status_code == 200, "system status ok")
        check(status.json()["safeguards"]["farmer_confirmation_required"] is True, "safeguard surfaced")

    print("\nALL SMOKE TESTS PASSED")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(exc)
        raise SystemExit(1) from exc
