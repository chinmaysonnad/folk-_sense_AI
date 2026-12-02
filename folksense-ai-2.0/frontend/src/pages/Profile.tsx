import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  Banner,
  Card,
  Field,
  Spinner,
  useAsync,
  useToast,
} from "../components/ui";
import api from "../lib/api";
import { fmtDateTime, num } from "../lib/format";
import { LANGUAGE_OPTIONS } from "../lib/i18n";
import { useStore } from "../lib/store";

export default function Profile() {
  const { farmer, farmers, setFarmer, meta, reloadFarmers } = useStore();
  const toast = useToast();
  const [form, setForm] = useState({
    name: "",
    language: "en",
    village: "",
    district: "",
    latitude: "",
    longitude: "",
    phone: "",
    audio_consent: true,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const status = useAsync(() => api.systemStatus(), []);

  useEffect(() => {
    setForm({
      name: farmer.name ?? "",
      language: farmer.language ?? "en",
      village: farmer.village ?? "",
      district: farmer.district ?? "",
      latitude: farmer.latitude != null ? String(farmer.latitude) : "",
      longitude: farmer.longitude != null ? String(farmer.longitude) : "",
      phone: farmer.phone ?? "",
      audio_consent: Boolean(farmer.audio_consent),
    });
  }, [farmer.id]);

  const update = (key: string, value: any) => setForm((prev) => ({ ...prev, [key]: value }));

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    if (form.name.trim().length < 2) {
      setError("Name must be at least 2 characters.");
      return;
    }
    setSaving(true);
    try {
      const res = await api.updateFarmer(farmer.id, {
        name: form.name.trim(),
        language: form.language,
        village: form.village,
        district: form.district,
        latitude: form.latitude ? Number(form.latitude) : null,
        longitude: form.longitude ? Number(form.longitude) : null,
        phone: form.phone,
        audio_consent: form.audio_consent,
      });
      await reloadFarmers();
      setFarmer(res.farmer);
      toast("Profile updated");
    } catch (err: any) {
      setError(err?.detail || "Could not update the profile");
    } finally {
      setSaving(false);
    }
  };

  const run = async (kind: "evaluation" | "alerts" | "demo") => {
    setBusy(kind);
    try {
      if (kind === "evaluation") {
        const res = await api.runEvaluation();
        toast(`Evaluation cycle: ${res.evaluated} evaluated, ${res.retried} retried.`);
      } else if (kind === "alerts") {
        const res = await api.runAlerts();
        toast(`Alert cycle complete for ${res.farmers} farmer(s).`);
      } else {
        const res = await api.loadDemo(farmer.id, true);
        toast(`Demo set regenerated: ${res.result.created} labelled records.`);
      }
      await status.reload();
    } catch (err: any) {
      toast(err?.detail || "Action failed", "error");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="row-between">
        <div>
          <h1>Profile & system</h1>
          <div className="small muted">
            Farmer ID {farmer.farmer_code} · {farmer.region}
          </div>
        </div>
        <Link className="btn" to="/onboarding">
          + New farmer profile
        </Link>
      </div>

      <div className="split">
        <Card title="Farmer profile" sub="Language controls the interface labels and voice recognition.">
          {error && (
            <div style={{ marginBottom: 12 }}>
              <Banner kind="error">{error}</Banner>
            </div>
          )}
          <form onSubmit={save}>
            <div className="grid grid-2">
              <Field label="Name or farmer ID">
                <input value={form.name} onChange={(e) => update("name", e.target.value)} />
              </Field>
              <Field label="Preferred language">
                <select value={form.language} onChange={(e) => update("language", e.target.value)}>
                  {LANGUAGE_OPTIONS.map((l) => (
                    <option key={l.code} value={l.code}>
                      {l.label}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Village">
                <input value={form.village} onChange={(e) => update("village", e.target.value)} />
              </Field>
              <Field label="District">
                <select value={form.district} onChange={(e) => update("district", e.target.value)}>
                  <option value="">Select district</option>
                  {(meta?.districts ?? []).map((d: string) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Latitude">
                <input
                  value={form.latitude}
                  onChange={(e) => update("latitude", e.target.value)}
                  inputMode="decimal"
                />
              </Field>
              <Field label="Longitude">
                <input
                  value={form.longitude}
                  onChange={(e) => update("longitude", e.target.value)}
                  inputMode="decimal"
                />
              </Field>
              <Field label="Phone">
                <input value={form.phone} onChange={(e) => update("phone", e.target.value)} />
              </Field>
            </div>
            <label className="row small" style={{ alignItems: "flex-start", margin: "4px 0 14px" }}>
              <input
                type="checkbox"
                checked={form.audio_consent}
                onChange={(e) => update("audio_consent", e.target.checked)}
                style={{ marginTop: 3 }}
              />
              <span>Keep original voice recordings when recording observations.</span>
            </label>
            <button className="btn btn-primary" type="submit" disabled={saving}>
              {saving ? <span className="spinner" /> : "Save profile"}
            </button>
          </form>

          <div className="divider" />
          <div className="label" style={{ marginBottom: 6 }}>
            Switch profile
          </div>
          <div className="stack" style={{ gap: 6 }}>
            {farmers.map((f) => (
              <button
                key={f.id}
                type="button"
                className={`btn btn-sm ${f.id === farmer.id ? "btn-primary" : ""}`}
                style={{ justifyContent: "space-between" }}
                onClick={() => setFarmer(f)}
              >
                <span>{f.name}</span>
                <span className="tiny">{f.farmer_code}</span>
              </button>
            ))}
          </div>
        </Card>

        <div className="stack" style={{ gap: 14 }}>
          <Card
            title="System status"
            sub="Providers, worker and safeguards"
            actions={
              <button className="btn btn-sm" onClick={() => status.reload()}>
                ↻
              </button>
            }
          >
            {status.loading && <Spinner />}
            {status.error && <Banner kind="error">{status.error}</Banner>}
            {status.data && (
              <div className="stack" style={{ gap: 8 }}>
                <div className="row-between small">
                  <span className="muted">Database</span>
                  <Badge tone="badge-green">{status.data.database}</Badge>
                </div>
                <div className="row-between small">
                  <span className="muted">AI interpretation</span>
                  <Badge tone="badge-blue">{status.data.providers.ai_interpretation}</Badge>
                </div>
                <div className="row-between small">
                  <span className="muted">Speech</span>
                  <Badge tone="badge-gray">{status.data.providers.speech}</Badge>
                </div>
                <div className="row-between small">
                  <span className="muted">Worker</span>
                  <Badge tone={status.data.worker.enabled ? "badge-green" : "badge-gray"}>
                    {status.data.worker.enabled ? "running" : "disabled"}
                  </Badge>
                </div>
                <div className="tiny muted">
                  Last evaluation: {fmtDateTime(status.data.worker.last_evaluation_run)}
                  <br />
                  Last alerts: {fmtDateTime(status.data.worker.last_alert_run)}
                </div>
                <div className="divider" />
                <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                  {Object.entries(status.data.counts).map(([key, value]) => (
                    <span className="chip" key={key}>
                      {key} <strong>{num(value as number, 0)}</strong>
                    </span>
                  ))}
                </div>
              </div>
            )}
          </Card>

          <Card title="Manual cycles" sub="The worker runs these automatically; run them now to demo.">
            <div className="row">
              <button
                className="btn btn-sm"
                onClick={() => run("evaluation")}
                disabled={busy !== null}
              >
                {busy === "evaluation" ? <span className="spinner" /> : "Run evaluation"}
              </button>
              <button className="btn btn-sm" onClick={() => run("alerts")} disabled={busy !== null}>
                {busy === "alerts" ? <span className="spinner" /> : "Refresh alerts"}
              </button>
              <button className="btn btn-sm" onClick={() => run("demo")} disabled={busy !== null}>
                {busy === "demo" ? <span className="spinner" /> : "Regenerate demo set"}
              </button>
            </div>
          </Card>

          <Banner kind="demo">
            Demo records are labelled and computed against real archived weather. They exist to
            show the validation maths, never to imply real farmer evidence.
          </Banner>

          <Card title="Safeguards in force">
            <ul className="list-plain small">
              <li>Curated crop durations only — no AI-invented schedules</li>
              <li>Harvest shown as a window with an explicit estimate disclaimer</li>
              <li>Original words stored separately from the AI interpretation</li>
              <li>Farmer confirmation required before saving any observation</li>
              <li>No reliability claim on small samples; sample size always shown</li>
              <li>Missing weather excluded, never counted as zero rainfall</li>
              <li>Pest claims scored only against verified pest records</li>
              <li>Official forecasts, measurements, farmer reports and AI output kept distinct</li>
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}
