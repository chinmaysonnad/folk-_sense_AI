import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  Banner,
  Card,
  Empty,
  Provenance,
  Spinner,
  Tabs,
  useAsync,
  useToast,
} from "../components/ui";
import api from "../lib/api";
import { fmtDateShort, fmtRange, num, pct, sourceLabel } from "../lib/format";
import { severityLabel, useI18n } from "../lib/i18n";
import { useStore } from "../lib/store";

const SEVERITY_TONE: Record<string, string> = {
  high: "badge-red",
  medium: "badge-amber",
  low: "badge-gray",
};

export default function Alerts() {
  const { farmer } = useStore();
  const { t, lang } = useI18n();
  const toast = useToast();
  const [filter, setFilter] = useState("all");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<Record<string, any>>({});

  const data = useAsync(() => api.alerts(farmer.id), [farmer.id]);
  const alerts = data.data?.alerts ?? [];

  const filtered = useMemo(
    () => alerts.filter((a: any) => (filter === "all" ? true : a.severity === filter)),
    [alerts, filter],
  );

  const refresh = async () => {
    setBusy("refresh");
    try {
      const res = await api.refreshAlerts(farmer.id);
      toast(`Alert rules re-evaluated (${res.refreshed} active alerts).`);
      await data.reload();
    } catch (err: any) {
      toast(err?.detail || "Could not refresh alerts", "error");
    } finally {
      setBusy(null);
    }
  };

  const toggle = async (alert: any) => {
    if (expanded === alert.id) {
      setExpanded(null);
      return;
    }
    setExpanded(alert.id);
    if (!alert.viewed) {
      try {
        await api.viewAlert(alert.id);
        await data.reload();
      } catch {
        /* non-blocking */
      }
    }
  };

  const sendFeedback = async (alertId: string, useful: boolean | null) => {
    const entry = feedback[alertId] ?? {};
    setBusy(alertId);
    try {
      await api.alertFeedback(alertId, {
        useful,
        field_report: entry.field_report ?? "",
        verified_outcome: entry.verified_outcome ?? "",
      });
      toast("Feedback saved as a new field record.");
      await data.reload();
    } catch (err: any) {
      toast(err?.detail || "Could not save feedback", "error");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="row-between">
        <div>
          <h1>{t("Farm alerts")}</h1>
          <div className="small muted">
            {t(
              "Each alert names its primary source and keeps official forecasts apart from folk evidence.",
            )}
          </div>
        </div>
        <div className="row">
          <button className="btn" onClick={refresh} disabled={busy === "refresh"}>
            {busy === "refresh" ? <span className="spinner" /> : "↻"} {t("Re-run alert rules")}
          </button>
          <Link className="btn btn-primary" to="/ask">
            💬 {t("Ask FolkSense")}
          </Link>
        </div>
      </div>

      <Banner kind="info">
        <strong>{t("Source legend.")}</strong> {data.data?.legend?.official_forecast ?? ""} ·{" "}
        {data.data?.legend?.model_forecast ?? ""} · {data.data?.legend?.folk_evidence ?? ""}
      </Banner>

      <div className="grid grid-4">
        <div className="stat">
          <div className="stat-label">{t("All alerts")}</div>
          <div className="stat-value">{alerts.length}</div>
        </div>
        <div className="stat">
          <div className="stat-label">{t("High")}</div>
          <div className="stat-value">{data.data?.by_severity?.high ?? 0}</div>
        </div>
        <div className="stat">
          <div className="stat-label">{t("Medium")}</div>
          <div className="stat-value">{data.data?.by_severity?.medium ?? 0}</div>
        </div>
        <div className="stat">
          <div className="stat-label">{t("Unread")}</div>
          <div className="stat-value">{data.data?.unread ?? 0}</div>
        </div>
      </div>

      <div className="row">
        <Tabs
          value={filter}
          onChange={setFilter}
          items={[
            { value: "all", label: `${t("All")} (${alerts.length})` },
            {
              value: "high",
              label: `${t("High")} (${alerts.filter((a: any) => a.severity === "high").length})`,
            },
            {
              value: "medium",
              label: `${t("Medium")} (${
                alerts.filter((a: any) => a.severity === "medium").length
              })`,
            },
            {
              value: "low",
              label: `${t("Low")} (${alerts.filter((a: any) => a.severity === "low").length})`,
            },
          ]}
        />
        <span className="spacer" />
        <span className="tiny muted">Generated {data.data?.generated_at ? "just now" : ""}</span>
      </div>

      {data.loading && <Spinner label={t("Loading alerts…")} />}
      {data.error && <Banner kind="error">{data.error}</Banner>}

      {!data.loading && filtered.length === 0 && (
        <Card>
          <Empty title={t("No alerts in this view")}>
            Alerts appear only when a configured rule is met by the current forecast, verified
            records or crop stage.
          </Empty>
        </Card>
      )}

      <div className="stack" style={{ gap: 12 }}>
        {filtered.map((alert: any) => {
          const evidence = alert.evidence ?? {};
          const forecastDays = evidence.forecast?.daily ?? [];
          const folk = (alert.secondary_sources ?? []).filter(
            (s: any) => s.source === "folk_evidence",
          );
          const pests = (alert.secondary_sources ?? []).find(
            (s: any) => s.source === "verified_pest_records",
          );
          const open = expanded === alert.id;
          const fb = feedback[alert.id] ?? {};

          return (
            <article key={alert.id} className={`alert-card sev-${alert.severity}`}>
              <div className="row-between" style={{ alignItems: "flex-start" }}>
                <div>
                  <div className="row" style={{ gap: 6, marginBottom: 6 }}>
                    <Badge tone={SEVERITY_TONE[alert.severity]}>
                      {severityLabel(lang, alert.severity)}
                    </Badge>
                    <Provenance source={alert.primary_source} />
                    {!alert.viewed && <Badge tone="badge-blue">{t("new")}</Badge>}
                    <span className="tiny muted">
                      {alert.crop_name} {alert.crop_variety ? `· ${alert.crop_variety}` : ""}
                    </span>
                  </div>
                  <div className="alert-title">{alert.title}</div>
                  <div className="tiny muted" style={{ marginTop: 3 }}>
                    {alert.alert_type.replace(/_/g, " ")} · window{" "}
                    {fmtRange(alert.window_start, alert.window_end)}
                  </div>
                </div>
                <button className="btn btn-sm" onClick={() => toggle(alert)}>
                  {open ? t("Close") : t("Details")}
                </button>
              </div>

              <div className="alert-reason">{alert.reason}</div>

              <div className="row tiny muted" style={{ gap: 12 }}>
                <span>Primary: {sourceLabel(alert.primary_source)}</span>
                <span>{alert.uncertainty_label}</span>
              </div>

              {open && (
                <div className="stack" style={{ gap: 12, marginTop: 14 }}>
                  <div className="grid grid-2">
                    <div className="source-box">
                      <h4>Primary source · {sourceLabel(alert.primary_source)}</h4>
                      {forecastDays.length > 0 ? (
                        <table className="table">
                          <thead>
                            <tr>
                              <th>{t("Date")}</th>
                              <th>{t("Rain")}</th>
                              <th>{t("Chance")}</th>
                              <th>{t("Max °C")}</th>
                            </tr>
                          </thead>
                          <tbody>
                            {forecastDays.map((day: any) => (
                              <tr key={day.date}>
                                <td>{fmtDateShort(day.date)}</td>
                                <td className="mono">
                                  {day.rainfall_mm === null ? "—" : `${num(day.rainfall_mm)} mm`}
                                </td>
                                <td className="mono">
                                  {day.rainfall_probability === null
                                    ? "—"
                                    : `${num(day.rainfall_probability, 0)}%`}
                                </td>
                                <td className="mono">
                                  {day.temp_max_c === null ? "—" : num(day.temp_max_c, 0)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      ) : (
                        <div className="small">
                          {evidence.forecast?.source
                            ? `Source: ${evidence.forecast.source}`
                            : "No forecast table for this alert type."}
                        </div>
                      )}
                      <div className="tiny muted" style={{ marginTop: 6 }}>
                        Stage: {evidence.stage || "—"} · day {evidence.days_since_sowing ?? "—"} ·
                        harvest {evidence.harvest_window?.start} → {evidence.harvest_window?.end}
                      </div>
                      {evidence.forecast?.missing_days?.length > 0 && (
                        <div className="tiny" style={{ color: "var(--amber)", marginTop: 4 }}>
                          Missing forecast days: {evidence.forecast.missing_days.join(", ")}
                        </div>
                      )}
                    </div>

                    <div className="source-box">
                      <h4>{t("Folk indicator evidence · supporting context only")}</h4>
                      {folk.length === 0 && (
                        <div className="small muted">
                          No local indicator has enough evaluated evidence for this zone yet.
                        </div>
                      )}
                      {folk.map((item: any) => (
                        <div className="folk-item" key={item.indicator_code}>
                          <div className="row-between">
                            <div className="small" style={{ fontWeight: 600 }}>
                              {item.indicator_name}
                            </div>
                            <Badge
                              tone={item.usable_as_context ? "badge-purple" : "badge-gray"}
                            >
                              {item.usable_as_context ? "context only" : "not enough evidence"}
                            </Badge>
                          </div>
                          <div className="tiny muted" style={{ marginTop: 3 }}>
                            {item.claim}
                          </div>
                          <div className="tiny" style={{ marginTop: 4 }}>
                            n={item.sample_size} · hit {pct(item.hit_rate, 0)} · baseline{" "}
                            {pct(item.baseline_rate, 0)} ·{" "}
                            {item.skill_score === null
                              ? "no skill estimate"
                              : `${item.skill_score > 0 ? "+" : ""}${Math.round(
                                  item.skill_score * 100,
                                )} pts`}
                          </div>
                          <div className="tiny muted" style={{ marginTop: 3 }}>
                            {item.note}
                          </div>
                        </div>
                      ))}

                      {pests && (
                        <div style={{ marginTop: 10 }}>
                          <div className="label">{t("Verified pest records")}</div>
                          {(pests.records ?? []).map((p: any) => (
                            <div className="tiny" key={`${p.pest_name}-${p.observed_on}`}>
                              {p.pest_name} · {p.severity} · {fmtDateShort(p.observed_on)} ·{" "}
                              {p.source}
                            </div>
                          ))}
                          <div className="tiny muted" style={{ marginTop: 3 }}>
                            {pests.note}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="source-box">
                    <h4>{t("Was this useful? Tell us what happened")}</h4>
                    <div className="row" style={{ marginBottom: 8 }}>
                      <button
                        className="btn btn-sm"
                        disabled={busy === alert.id}
                        onClick={() => sendFeedback(alert.id, true)}
                      >
                        👍 {t("Useful")}
                      </button>
                      <button
                        className="btn btn-sm"
                        disabled={busy === alert.id}
                        onClick={() => sendFeedback(alert.id, false)}
                      >
                        👎 {t("Not useful")}
                      </button>
                      <select
                        className="input input-sm"
                        style={{ width: 210 }}
                        value={fb.verified_outcome ?? ""}
                        onChange={(e) =>
                          setFeedback((prev) => ({
                            ...prev,
                            [alert.id]: { ...prev[alert.id], verified_outcome: e.target.value },
                          }))
                        }
                      >
                        <option value="">{t("Outcome in the field…")}</option>
                        <option value="event_occurred">{t("The event happened")}</option>
                        <option value="no_event">{t("It did not happen")}</option>
                        <option value="unsure">{t("Not sure")}</option>
                      </select>
                    </div>
                    <textarea
                      className="input"
                      placeholder={t("What actually happened in the field? (optional)")}
                      value={fb.field_report ?? ""}
                      onChange={(e) =>
                        setFeedback((prev) => ({
                          ...prev,
                          [alert.id]: { ...prev[alert.id], field_report: e.target.value },
                        }))
                      }
                      style={{ minHeight: 60, marginBottom: 8 }}
                    />
                    <button
                      className="btn btn-sm btn-primary"
                      disabled={busy === alert.id}
                      onClick={() => sendFeedback(alert.id, fb.useful ?? null)}
                    >
                      {busy === alert.id ? <span className="spinner" /> : t("Save feedback")}
                    </button>

                    {(alert.feedback ?? []).length > 0 && (
                      <div style={{ marginTop: 10 }}>
                        <div className="label">{t("Previous feedback")}</div>
                        {alert.feedback.map((f: any) => (
                          <div className="tiny muted" key={f.id}>
                            {f.useful === true ? "useful" : f.useful === false ? "not useful" : "feedback"}
                            {f.verified_outcome ? ` · ${f.verified_outcome.replace(/_/g, " ")}` : ""}
                            {f.field_report ? ` · “${f.field_report}”` : ""}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </article>
          );
        })}
      </div>
    </div>
  );
}
