import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  ANSWER_LABEL,
  OBSERVATIONS_CHANGED,
  fmtDateTimeShort,
  type SignObservation,
} from "../components/SignObservations";
import { Badge, Banner, Card, Empty, Spinner, useAsync, useToast } from "../components/ui";
import api from "../lib/api";
import { useI18n } from "../lib/i18n";
import { useStore } from "../lib/store";

const LABEL_FILTERS = ["all", "folk_collection", "found_online", "weather_science", "no_evidence"] as const;

/* Observations tab: every real search the signed-in farmer made in Ask
   FolkSense, saved automatically. Real data only: the server never returns
   demo rows or another farmer's rows. */
export default function MyObservations() {
  const { farmer } = useStore();
  const { t, lang } = useI18n();
  const toast = useToast();
  const res = useAsync(() => api.signObservations(farmer.id, lang), [farmer.id, lang]);
  const [rows, setRows] = useState<SignObservation[]>([]);
  const [query, setQuery] = useState("");
  const [label, setLabel] = useState<(typeof LABEL_FILTERS)[number]>("all");
  const [confirming, setConfirming] = useState<string | null>(null);

  useEffect(() => {
    setRows(res.data?.observations ?? []);
  }, [res.data]);

  // a new chat answer was saved: reload without a page refresh
  useEffect(() => {
    const reload = () => void res.reload();
    window.addEventListener(OBSERVATIONS_CHANGED, reload);
    return () => window.removeEventListener(OBSERVATIONS_CHANGED, reload);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return rows.filter((r) => {
      if (label !== "all" && r.answer_label !== label) return false;
      if (!q) return true;
      return [r.words, r.sign_name, r.reading_headline].some((v) => (v || "").toLowerCase().includes(q));
    });
  }, [rows, query, label]);

  const remove = async (id: string) => {
    try {
      await api.deleteSignObservation(id);
      setRows((prev) => prev.filter((r) => r.id !== id));
      toast(t("Observation deleted"));
    } catch (err: any) {
      toast(err?.detail || t("Could not delete"), "error");
    } finally {
      setConfirming(null);
    }
  };

  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="section-head">
        <div>
          <h1 className="section-title">{t("Observations")}</h1>
          <div className="section-sub">{t("Every search you make in Ask FolkSense is saved here automatically.")}</div>
        </div>
        <Link className="btn btn-sm" to="/ask">
          💬 {t("Ask FolkSense")}
        </Link>
      </div>

      <Banner kind="info">
        {t("Only your own words are saved as text, never audio. Only you can see your observations.")}
      </Banner>

      <div className="obs-tools">
        <input
          className="input"
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t("Search your observations")}
          aria-label={t("Search your observations")}
        />
        <select
          className="input"
          value={label}
          onChange={(e) => setLabel(e.target.value as (typeof LABEL_FILTERS)[number])}
          aria-label={t("Filter by label")}
        >
          {LABEL_FILTERS.map((f) => (
            <option key={f} value={f}>
              {f === "all" ? t("All labels") : t(ANSWER_LABEL[f].label)}
            </option>
          ))}
        </select>
      </div>

      {res.loading && rows.length === 0 && <Spinner label={t("Loading…")} />}
      {res.error && <Banner kind="error">{res.error}</Banner>}

      {!res.loading && !res.error && rows.length === 0 && (
        <Card>
          <Empty title={t("Your searches in Ask FolkSense will appear here.")}>
            <Link className="btn btn-primary" to="/ask">
              💬 {t("Ask FolkSense")}
            </Link>
          </Empty>
        </Card>
      )}
      {rows.length > 0 && shown.length === 0 && (
        <div className="small muted">{t("No observations match your search.")}</div>
      )}

      <div className="stack" style={{ gap: 10 }}>
        {shown.map((obs) => {
          const badge = obs.answer_label ? ANSWER_LABEL[obs.answer_label] : null;
          const forecast = [obs.forecast?.numbers, obs.forecast?.text].filter(Boolean).join(" ");
          return (
            <article key={obs.id} className="card card-tight obs-card">
              <div className="row-between" style={{ gap: 8, flexWrap: "wrap" }}>
                <span className="tiny muted">{fmtDateTimeShort(obs.observed_at)}</span>
                {badge ? (
                  <Badge tone={badge.tone}>{t(badge.label)}</Badge>
                ) : (
                  <Badge tone="badge-gray">{t("Question asked, no answer yet")}</Badge>
                )}
              </div>
              <p className="obs-words">“{obs.words}”</p>
              {obs.sign_name && (
                <p className="small">
                  <b>{obs.sign_name}</b>
                </p>
              )}
              {obs.reading_headline && <p className="small">{obs.reading_headline}</p>}
              {forecast && (
                <p className="tiny muted">
                  🌦 {t("Forecast shown")}: {forecast}
                </p>
              )}
              <div className="row" style={{ gap: 8, marginTop: 6, flexWrap: "wrap" }}>
                {confirming === obs.id ? (
                  <>
                    <span className="small">{t("Delete this observation? This cannot be undone.")}</span>
                    <button type="button" className="btn btn-sm obs-tap" onClick={() => void remove(obs.id)}>
                      {t("Yes, delete")}
                    </button>
                    <button type="button" className="btn btn-sm obs-tap" onClick={() => setConfirming(null)}>
                      {t("Cancel")}
                    </button>
                  </>
                ) : (
                  <button type="button" className="btn btn-sm obs-tap" onClick={() => setConfirming(obs.id)}>
                    🗑 {t("Delete")}
                  </button>
                )}
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
