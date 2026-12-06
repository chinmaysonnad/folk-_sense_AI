import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Badge,
  Banner,
  Card,
  Field,
  Provenance,
  Spinner,
  useAsync,
  useToast,
} from "../components/ui";
import api from "../lib/api";
import { fmtDate, fmtDateShort, fmtRange, num, pct, todayISO } from "../lib/format";
import { useI18n } from "../lib/i18n";
import { useStore } from "../lib/store";

export default function CropDetail() {
  const { cropId } = useParams();
  const { farmer } = useStore();
  const { t } = useI18n();
  const toast = useToast();

  const cropRes = useAsync(() => api.crop(cropId as string), [cropId]);
  const alertsRes = useAsync(() => api.alerts(farmer.id), [farmer.id]);
  const farmId = cropRes.data?.crop?.farm_id;
  const forecast = useAsync(
    () => (farmId ? api.weatherForecast({ farmId, days: 6 }) : Promise.resolve(null)),
    [farmId],
  );

  const crop = cropRes.data?.crop;
  const timeline = crop?.timeline;
  // The API returns the stage schedule beside the crop, not inside it.
  const stages = cropRes.data?.stages ?? [];

  const [stageName, setStageName] = useState("");
  const [stageDate, setStageDate] = useState(todayISO());
  const [plantingDate, setPlantingDate] = useState("");
  const [savingStage, setSavingStage] = useState(false);
  const [savingPlanting, setSavingPlanting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (crop) {
      setStageName(crop.timeline.farmer_stage_update?.stage_name ?? "");
      setStageDate(crop.timeline.farmer_stage_update?.stage_date ?? todayISO());
      setPlantingDate(crop.planting_date);
    }
    // Re-sync the editable fields whenever the saved record changes.
  }, [
    crop?.id,
    crop?.planting_date,
    crop?.timeline?.farmer_stage_update?.stage_name,
    crop?.timeline?.farmer_stage_update?.stage_date,
  ]);

  if (cropRes.loading) return <Spinner label={t("Loading the crop timeline…")} />;
  if (cropRes.error) return <Banner kind="error">{cropRes.error}</Banner>;
  if (!crop || !timeline) return <Banner kind="warn">{t("Crop not found.")}</Banner>;

  const cropAlerts = (alertsRes.data?.alerts ?? []).filter((a: any) => a.crop_id === crop.id);
  const weather = forecast.data;
  const current = timeline.current_stage;

  const patch = async (body: any, setBusy: (b: boolean) => void, message: string) => {
    setError(null);
    setBusy(true);
    try {
      await api.updateCrop(crop.id, body);
      await cropRes.reload();
      toast(message);
    } catch (err: any) {
      setError(err?.detail || "Could not update the crop");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="row-between">
        <div>
          <div className="row" style={{ gap: 8 }}>
            <h1>{crop.variety.crop_name}</h1>
            <Badge tone={crop.status === "active" ? "badge-green" : "badge-gray"}>
              {crop.status}
            </Badge>
          </div>
          <div className="small muted">
            {crop.variety.variety} · {timeline.farm_name} · {num(crop.area_acres)} acres · planted{" "}
            {fmtDate(crop.planting_date)} ({crop.planting_method})
          </div>
        </div>
        <div className="row">
          <Link className="btn" to="/crops">
            ← {t("All crops")}
          </Link>
          <Link className="btn btn-primary" to="/ask">
            💬 {t("Ask FolkSense")}
          </Link>
        </div>
      </div>

      {error && <Banner kind="error">{error}</Banner>}

      <div className="split">
        <div className="stack" style={{ gap: 16 }}>
          <Card
            title={t("Estimated growth timeline")}
            sub={`${timeline.days_since_sowing} days since sowing · catalogue: ${crop.variety.duration_min_days}–${crop.variety.duration_max_days} days`}
          >
            <div className="progress" style={{ marginBottom: 16 }}>
              <div
                className="progress-bar"
                style={{ width: `${Math.min(100, Math.round(timeline.progress * 100))}%` }}
              />
            </div>

            <div className="timeline">
              {timeline.stages.map((stage: any) => (
                <div key={stage.seq} className={`timeline-item ${stage.state}`}>
                  <span className="timeline-dot" />
                  <div className="row-between">
                    <div>
                      <div className="timeline-name">
                        {stage.name}{" "}
                        {stage.state === "current" && <Badge tone="badge-green">current</Badge>}
                      </div>
                      <div className="timeline-meta">
                        Day {stage.start_day}–{stage.end_day} · {fmtRange(stage.start_date, stage.end_date)}
                      </div>
                    </div>
                    {stage.is_sensitive && <Badge tone="badge-amber">sensitive period</Badge>}
                  </div>
                  {stage.sensitivity_note && (
                    <div className="timeline-note">△ {stage.sensitivity_note}</div>
                  )}
                  {stage.state !== "completed" && stage.activities?.length > 0 && (
                    <ul className="timeline-activities">
                      {stage.activities.map((activity: string) => (
                        <li key={activity}>{activity}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>

            <div className="tiny muted" style={{ marginTop: 14 }}>
              {timeline.estimate_disclaimer}
            </div>
          </Card>

          <Card
            title={t("Weather at this field")}
            sub={
              weather ? (
                <span className="row" style={{ gap: 6 }}>
                  <Provenance source={weather.provenance} />
                  <span>{weather.daily?.[0]?.source}</span>
                </span>
              ) : undefined
            }
          >
            {forecast.loading && <Spinner />}
            {forecast.error && (
              <Banner kind="warn">
                Forecast unavailable. Missing weather is reported, never counted as zero rain.
              </Banner>
            )}
            {weather && (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{t("Date")}</th>
                      <th>{t("Rain")}</th>
                      <th>{t("Chance")}</th>
                      <th>{t("Max temp")}</th>
                      <th>{t("Min temp")}</th>
                      <th>{t("Type")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(weather.daily ?? []).slice(0, 6).map((day: any) => (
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
                          {day.temp_max_c === null ? "—" : `${num(day.temp_max_c, 0)}°C`}
                        </td>
                        <td className="mono">
                          {day.temp_min_c === null ? "—" : `${num(day.temp_min_c, 0)}°C`}
                        </td>
                        <td>
                          <Badge tone={day.is_forecast ? "badge-blue" : "badge-amber"}>
                            {day.is_forecast ? t("forecast") : t("measured")}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {weather?.missing_days?.length > 0 && (
              <div className="tiny" style={{ marginTop: 8, color: "var(--amber)" }}>
                {t("Missing days")}: {weather.missing_days.join(", ")}
              </div>
            )}
          </Card>

          <Card
            title={t("Alerts for this crop")}
            sub={`${cropAlerts.length} alert(s) generated from forecast, verified records and your crop stage`}
            actions={
              <Link className="btn btn-sm" to="/alerts">
                {t("Open alerts")}
              </Link>
            }
          >
            {cropAlerts.length === 0 && (
              <div className="small muted">
                No alert currently meets a configured rule for this crop.
              </div>
            )}
            <div className="stack" style={{ gap: 10 }}>
              {cropAlerts.map((alert: any) => (
                <div key={alert.id} className={`alert-card sev-${alert.severity}`}>
                  <div className="row-between">
                    <div className="alert-title" style={{ fontSize: 15.5 }}>
                      {alert.title}
                    </div>
                    <Badge tone={alert.severity === "high" ? "badge-red" : "badge-amber"}>
                      {alert.severity}
                    </Badge>
                  </div>
                  <div className="small" style={{ marginTop: 6 }}>
                    {alert.reason}
                  </div>
                  <div className="tiny muted" style={{ marginTop: 8 }}>
                    Primary: {alert.primary_source_label} · window{" "}
                    {fmtRange(alert.window_start, alert.window_end)}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </div>

        <div className="stack" style={{ gap: 16 }}>
          <Card title={t("Estimated harvest window")}>
            <div className="stat-value" style={{ fontSize: 24 }}>
              {fmtRange(timeline.harvest_window.start, timeline.harvest_window.end)}
            </div>
            <div className="small muted" style={{ marginTop: 6 }}>
              Estimated maturity: {fmtDate(timeline.estimated_maturity_date)}
            </div>
            <div className="row" style={{ marginTop: 10 }}>
              {timeline.harvest_window.in_window && <Badge tone="badge-blue">in window now</Badge>}
              {timeline.nearing_harvest && <Badge tone="badge-amber">approaching</Badge>}
              {timeline.past_harvest && <Badge tone="badge-red">past expected window</Badge>}
            </div>
            <div className="tiny muted" style={{ marginTop: 10 }}>
              A range, not a guarantee. Based on curated variety duration (
              {crop.variety.duration_min_days}–{crop.variety.duration_max_days} days).
            </div>
          </Card>

          <Card title={t("Current stage")}>
            <div className="stat-value" style={{ fontSize: 20 }}>
              {current?.name ?? "—"}
            </div>
            <div className="small muted" style={{ marginTop: 4 }}>
              {current ? `Day ${current.start_day}–${current.end_day} of the schedule` : ""}
            </div>
            {timeline.stage_anchor === "observed_stage" && (
              <div className="tiny" style={{ marginTop: 8, color: "var(--green-700)" }}>
                Timeline re-anchored on your observed stage
                {timeline.stage_shift_days !== 0
                  ? ` (shifted ${timeline.stage_shift_days > 0 ? "+" : ""}${
                      timeline.stage_shift_days
                    } days)`
                  : ""}
                .
              </div>
            )}
            <div className="divider" />
            <div className="tiny muted">
              {timeline.upcoming_tasks?.length ?? 0} monitoring task(s) in the next 3 weeks.
            </div>
          </Card>

          <Card
            title={t("Update the field record")}
            sub={t("You know the field best: correct the stage or date.")}
          >
            <Field label={t("Observed stage")}>
              <select value={stageName} onChange={(e) => setStageName(e.target.value)}>
                <option value="">{t("No correction (use calculated stage)")}</option>
                {stages.map((s: any) => (
                  <option key={s.seq} value={s.name}>
                    {s.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label={t("Stage observed on")}>
              <input
                type="date"
                value={stageDate}
                max={todayISO()}
                onChange={(e) => setStageDate(e.target.value)}
              />
            </Field>
            <div className="row">
              <button
                className="btn btn-primary btn-sm"
                disabled={savingStage || !stageName}
                onClick={() =>
                  patch(
                    { observed_stage_name: stageName, observed_stage_date: stageDate },
                    setSavingStage,
                    "Stage updated and timeline recalculated",
                  )
                }
              >
                {savingStage ? <span className="spinner" /> : t("Save stage")}
              </button>
              {timeline.farmer_stage_update?.stage_name && (
                <button
                  className="btn btn-sm"
                  disabled={savingStage}
                  onClick={() =>
                    patch({ observed_stage_name: "" }, setSavingStage, "Stage correction cleared")
                  }
                >
                  {t("Clear correction")}
                </button>
              )}
            </div>

            <div className="divider" />

            <Field label={t("Correct the planting date")}>
              <input
                type="date"
                value={plantingDate}
                max={todayISO()}
                onChange={(e) => setPlantingDate(e.target.value)}
              />
            </Field>
            <button
              className="btn btn-sm"
              disabled={savingPlanting || !plantingDate}
              onClick={() =>
                patch({ planting_date: plantingDate }, setSavingPlanting, "Planting date updated")
              }
            >
              {savingPlanting ? <span className="spinner" /> : t("Save planting date")}
            </button>

            <div className="divider" />

            <div className="row">
              <button
                className="btn btn-sm"
                onClick={() => patch({ status: "harvested" }, setSavingPlanting, "Crop marked harvested")}
              >
                {t("Mark harvested")}
              </button>
              <button
                className="btn btn-sm btn-danger"
                onClick={() =>
                  patch({ status: "abandoned" }, setSavingPlanting, "Crop archived")
                }
              >
                {t("Archive crop")}
              </button>
            </div>
          </Card>

          <Card title={t("Upcoming monitoring")} sub={t("From the curated stage schedule")}>
            {(timeline.upcoming_tasks ?? []).length === 0 && (
              <div className="small muted">No tasks scheduled for the current stage.</div>
            )}
            <div className="stack" style={{ gap: 8 }}>
              {(timeline.upcoming_tasks ?? []).map((task: any, i: number) => (
                <div key={i} className="row-between">
                  <div className="small">{task.activity}</div>
                  <span className="tiny muted">{fmtDateShort(task.due_date)}</span>
                </div>
              ))}
            </div>
            <div className="tiny muted" style={{ marginTop: 10 }}>
              Weeding, spraying and harvest labour are decisions for you and your extension
              officer; the app only schedules reminders.
            </div>
          </Card>

          <Card title={t("Catalogue source")}>
            <div className="small">{crop.variety.source}</div>
            <div className="tiny muted" style={{ marginTop: 8 }}>
              Suitable zones: {(crop.variety.regions ?? []).join(", ") || "not specified"}
            </div>
            <div className="tiny muted" style={{ marginTop: 4 }}>
              Season notes: {crop.variety.season_notes || "—"}
            </div>
            <div className="tiny muted" style={{ marginTop: 4 }}>
              Progress: {pct(timeline.progress)}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
