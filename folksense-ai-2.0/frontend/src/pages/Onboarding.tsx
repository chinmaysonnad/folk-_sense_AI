import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Banner, Field, useToast } from "../components/ui";
import { LogoMark, Wordmark } from "../components/Logo";
import api from "../lib/api";
import { LANGUAGE_OPTIONS, useI18n } from "../lib/i18n";
import { useStore } from "../lib/store";

export default function Onboarding() {
  const { meta, farmers, setFarmer, reloadFarmers } = useStore();
  const { t } = useI18n();
  const navigate = useNavigate();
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
  const [locating, setLocating] = useState(false);

  const update = (key: string, value: any) => setForm((prev) => ({ ...prev, [key]: value }));

  const useMyLocation = () => {
    if (!navigator.geolocation) {
      toast("Location is not available in this browser. You can skip it.", "error");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        update("latitude", pos.coords.latitude.toFixed(4));
        update("longitude", pos.coords.longitude.toFixed(4));
        setLocating(false);
        toast("Coordinates captured for weather lookups");
      },
      () => {
        setLocating(false);
        toast("Could not read your location. Weather will use your district centroid.", "error");
      },
      { timeout: 8000 },
    );
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    if (form.name.trim().length < 2) {
      setError("Please enter your name or farmer ID (at least 2 characters).");
      return;
    }
    if (!form.district) {
      setError("Choose your district so the app can pick the right agro-climatic zone.");
      return;
    }
    setSaving(true);
    try {
      const res = await api.createFarmer({
        name: form.name.trim(),
        language: form.language,
        village: form.village.trim(),
        district: form.district,
        latitude: form.latitude ? Number(form.latitude) : null,
        longitude: form.longitude ? Number(form.longitude) : null,
        phone: form.phone.trim(),
        audio_consent: form.audio_consent,
      });
      await reloadFarmers();
      setFarmer(res.farmer);
      toast(`Welcome, ${res.farmer.name}. Your farmer ID is ${res.farmer.farmer_code}.`);
      navigate("/fields?first=1");
    } catch (err: any) {
      setError(err?.detail || "Could not create the profile");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="onboarding-wrap">
      <aside className="onboarding-aside">
        <div>
          <div className="row" style={{ gap: 10, marginBottom: 26 }}>
            <LogoMark tone="glass" />
            <div>
              <div style={{ color: "#fff" }}>
                <Wordmark suffix="AI 2.0" />
              </div>
              <div className="brand-sub">Folk knowledge · crop lifecycle · alerts</div>
            </div>
          </div>
          <h1>{t("Your field knowledge, checked against the weather.")}</h1>
          <p style={{ marginTop: 14 }}>
            Track each crop's stage and harvest window, record the signs you observe in
            Kannada, Hindi, Marathi or English, and see how often those signs actually held up -
            with official forecasts kept separate from folk evidence.
          </p>
          <ul className="list-plain" style={{ marginTop: 22, maxWidth: 420, color: "rgba(238, 242, 234, 0.88)" }}>
            <li>✓ Curated crop-variety durations, shown as a harvest window</li>
            <li>✓ Voice or text observations, confirmed by you before saving</li>
            <li>✓ Honest reliability: sample size, false alarms and seasonal baseline</li>
            <li>✓ Alerts that label forecast and folk evidence separately</li>
          </ul>
        </div>
        <div className="tiny" style={{ color: "rgba(238, 242, 234, 0.6)", maxWidth: 420 }}>
          Harvest dates and stages are estimates from curated catalogue data, not guarantees.
          Folk indicators are never treated as a forecast until enough real observations have
          been evaluated.
        </div>
      </aside>

      <main className="onboarding-main">
        <div className="onboarding-card">
          <div className="steps">
            <span className="step-dot active">1</span>
            <span className="small muted">{t("Profile")}</span>
            <span className="step-dot">2</span>
            <span className="small muted">{t("Field")}</span>
            <span className="step-dot">3</span>
            <span className="small muted">{t("Crop")}</span>
          </div>
          <h2 style={{ marginBottom: 4 }}>{t("Create your farmer profile")}</h2>
          <p className="small muted" style={{ marginBottom: 18 }}>
            {t("Used for your farm records and to pick the right agro-climatic zone.")}
          </p>

          {error && (
            <div style={{ marginBottom: 14 }}>
              <Banner kind="error">{error}</Banner>
            </div>
          )}

          <form onSubmit={submit}>
            <Field label={t("Name or farmer ID")}>
              <input
                value={form.name}
                onChange={(e) => update("name", e.target.value)}
                placeholder="e.g. Lakshmamma"
                required
              />
            </Field>

            <div className="form-grid">
              <Field label={t("Website language")}>
                <select value={form.language} onChange={(e) => update("language", e.target.value)}>
                  {LANGUAGE_OPTIONS.map((l) => (
                    <option key={l.code} value={l.code}>
                      {l.native}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label={t("District")}>
                <select
                  value={form.district}
                  onChange={(e) => update("district", e.target.value)}
                  required
                >
                  <option value="">Select district</option>
                  {(meta?.districts ?? []).map((d: string) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label={t("Village / location")}>
                <input
                  value={form.village}
                  onChange={(e) => update("village", e.target.value)}
                  placeholder="e.g. Siddapura"
                />
              </Field>
              <Field label={t("Phone (optional)")}>
                <input
                  value={form.phone}
                  onChange={(e) => update("phone", e.target.value)}
                  placeholder="Optional"
                />
              </Field>
              <Field label={t("Latitude (optional)")}>
                <input
                  value={form.latitude}
                  onChange={(e) => update("latitude", e.target.value)}
                  placeholder="Auto from district"
                  inputMode="decimal"
                />
              </Field>
              <Field label={t("Longitude (optional)")}>
                <input
                  value={form.longitude}
                  onChange={(e) => update("longitude", e.target.value)}
                  placeholder="Auto from district"
                  inputMode="decimal"
                />
              </Field>
            </div>

            <button
              type="button"
              className="btn btn-sm"
              onClick={useMyLocation}
              disabled={locating}
              style={{ marginBottom: 14 }}
            >
              {locating ? <span className="spinner" /> : "◎"} {t("Use my current location")}
            </button>

            <label className="row small" style={{ alignItems: "flex-start", marginBottom: 18 }}>
              <input
                type="checkbox"
                checked={form.audio_consent}
                onChange={(e) => update("audio_consent", e.target.checked)}
                style={{ marginTop: 3 }}
              />
              <span>
                {t(
                  "Keep my original voice recordings alongside the transcript. If you turn this off, only the text is stored.",
                )}
              </span>
            </label>

            <button className="btn btn-primary btn-lg btn-block" type="submit" disabled={saving}>
              {saving ? <span className="spinner" /> : t("Create profile")}
            </button>
          </form>

          {farmers.length > 0 && (
            <div style={{ marginTop: 22 }}>
              <div className="divider" />
              <div className="label" style={{ marginBottom: 8 }}>
                {t("Or continue with an existing profile")}
              </div>
              <div className="stack" style={{ gap: 8 }}>
                {farmers.slice(0, 4).map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    className="btn btn-sm"
                    style={{ justifyContent: "space-between" }}
                    onClick={() => {
                      setFarmer(f);
                      navigate("/");
                    }}
                  >
                    <span>{f.name}</span>
                    <span className="tiny muted">
                      {f.village || f.district} · {f.farmer_code}
                    </span>
                  </button>
                ))}
              </div>
              <div className="tiny muted" style={{ marginTop: 10 }}>
                <Link to="/">{t("Back to the dashboard")}</Link>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
