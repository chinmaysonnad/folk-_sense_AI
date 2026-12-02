import { Link } from "react-router-dom";
import CropCard from "../components/CropCard";
import TodayPanel from "../components/TodayPanel";
import {
  Badge,
  Banner,
  Card,
  Empty,
  Provenance,
  Spinner,
  Stat,
  useAsync,
} from "../components/ui";
import api from "../lib/api";
import { fmtDateShort, fmtDateTime, num, pct, sourceLabel } from "../lib/format";
import { makeT } from "../lib/i18n";
import { seasonLabel, useStore } from "../lib/store";

export default function Dashboard() {
  const { farmer, season } = useStore();
  const t = makeT(farmer?.language || "en");

  const crops = useAsync(() => api.crops(farmer.id, "active"), [farmer.id]);
  const alerts = useAsync(() => api.alerts(farmer.id), [farmer.id]);
  const overview = useAsync(() => api.overview(farmer.id), [farmer.id]);
  const forecast = useAsync(
    () => api.weatherForecast({ farmerId: farmer.id, days: 5 }),
    [farmer.id],
  );

  const activeCrops = crops.data?.crops ?? [];
  const alertList = alerts.data?.alerts ?? [];
  const topAlerts = [...alertList]
    .sort((a: any, b: any) => {
      const order: Record<string, number> = { high: 0, medium: 1, low: 2 };
      return (order[a.severity] ?? 3) - (order[b.severity] ?? 3);
    })
    .slice(0, 3);

  const weather = forecast.data;
  const weatherDays = (weather?.daily ?? []).slice(0, 5);

  return (
    <div className="stack" style={{ gap: 22 }}>
      <section className="hero">
        <h1>
          {t("dashboard.greeting")} — {farmer.village || farmer.district}
        </h1>
        <p>
          {seasonLabel(season)} · {farmer.region} ·{" "}
          {overview.loading ? "…" : `${overview.data?.active_crops ?? 0} active crops`}
        </p>
        <div className="hero-actions">
          <Link className="btn btn-solid" to="/crops/new">
            + {t("action.addCrop")}
          </Link>
          <Link className="btn" to="/observe">
            ✎ {t("action.record")}
          </Link>
          <Link className="btn" to="/alerts">
            ⚑ {t("nav.alerts")} {alerts.data?.unread ? `(${alerts.data.unread})` : ""}
          </Link>
        </div>
      </section>

      <TodayPanel farmer={farmer} crops={activeCrops} forecast={weather} />

      <div className="grid grid-4">
        <Stat
          label={t("dashboard.activeCrops")}
          value={overview.loading ? "…" : overview.data?.active_crops ?? 0}
          note={`${farmer.region}`}
        />
        <Stat
          label={t("dashboard.pendingObs")}
          value={overview.loading ? "…" : overview.data?.pending_observations ?? 0}
          note={`${overview.data?.evaluated_observations ?? 0} evaluated`}
        />
        <Stat
          label={t("dashboard.unreadAlerts")}
          value={alerts.loading ? "…" : alerts.data?.unread ?? 0}
          note={`${alertList.length} total alerts`}
        />
        <Stat
          label={t("dashboard.overallHit")}
          value={overview.loading ? "…" : pct(overview.data?.overall_hit_rate)}
          note={
            overview.data?.scored_observations
              ? `${overview.data.scored_observations} scored observations`
              : "Needs evaluated observations"
          }
        />
      </div>

      <div className="split">
        <div className="stack" style={{ gap: 20 }}>
          <section>
            <div className="section-head">
              <div>
                <div className="section-title">{t("nav.crops")}</div>
                <div className="section-sub">
                  Estimated stage, days since sowing and expected harvest window.
                </div>
              </div>
              <Link className="btn btn-sm" to="/crops">
                {t("action.viewAll")}
              </Link>
            </div>

            {crops.loading && <Spinner label="Loading crops…" />}
            {crops.error && <Banner kind="error">{crops.error}</Banner>}
            {!crops.loading && activeCrops.length === 0 && (
              <Card>
                <Empty
                  title={t("empty.crops")}
                  action={
                    <Link className="btn btn-primary" to="/crops/new">
                      + {t("action.addCrop")}
                    </Link>
                  }
                >
                  The crop lifecycle engine needs a crop, variety and sowing date.
                </Empty>
              </Card>
            )}
            <div className="grid grid-auto">
              {activeCrops.map((crop: any) => (
                <CropCard key={crop.id} crop={crop} />
              ))}
            </div>
          </section>

          <Card
            title={t("label.tasks")}
            sub="Derived from the current stage of each crop and the curated schedule."
          >
            {activeCrops.length === 0 && <div className="small muted">No active crops yet.</div>}
            <div className="stack" style={{ gap: 10 }}>
              {activeCrops.flatMap((crop: any) =>
                (crop.timeline.upcoming_tasks ?? []).slice(0, 2).map((task: any, i: number) => (
                  <div key={`${crop.id}-${i}`} className="row-between">
                    <div>
                      <div className="small" style={{ fontWeight: 600 }}>
                        {task.activity}
                      </div>
                      <div className="tiny muted">
                        {crop.variety.crop_name} · {task.stage} · due {fmtDateShort(task.due_date)}
                      </div>
                    </div>
                    {task.overdue ? (
                      <Badge tone="badge-red">Overdue</Badge>
                    ) : task.is_current_stage ? (
                      <Badge tone="badge-amber">Now</Badge>
                    ) : (
                      <Badge tone="badge-gray">Upcoming</Badge>
                    )}
                  </div>
                )),
              )}
            </div>
          </Card>
        </div>

        <div className="stack" style={{ gap: 20 }}>
          <Card
            title={t("dashboard.weatherContext")}
            sub={
              weather ? (
                <span className="row" style={{ gap: 6 }}>
                  <Provenance source={weather.provenance} />
                  <span>{weather.daily?.[0]?.source ?? ""}</span>
                </span>
              ) : (
                "Open-Meteo"
              )
            }
          >
            {forecast.loading && <Spinner />}
            {forecast.error && (
              <Banner kind="warn">
                Forecast unavailable right now. Missing weather is never treated as zero
                rainfall.
              </Banner>
            )}
            {weather && (
              <>
                <div className="stack" style={{ gap: 6 }}>
                  {weatherDays.map((day: any) => (
                    <div key={day.date} className="row-between small">
                      <span>{fmtDateShort(day.date)}</span>
                      <span className="row" style={{ gap: 10 }}>
                        <span className="mono">
                          {day.rainfall_mm === null ? "—" : `${num(day.rainfall_mm)} mm`}
                        </span>
                        <span className="mono muted">
                          {day.temp_max_c === null ? "—" : `${num(day.temp_max_c, 0)}°C`}
                        </span>
                      </span>
                    </div>
                  ))}
                </div>
                {weather.missing_days?.length > 0 && (
                  <div className="tiny" style={{ marginTop: 8, color: "var(--amber)" }}>
                    Missing days: {weather.missing_days.join(", ")}
                  </div>
                )}
                <div className="tiny muted" style={{ marginTop: 10 }}>
                  Source: {weather.daily?.[0]?.source ?? "Open-Meteo"} · retrieved{" "}
                  {fmtDateTime(new Date().toISOString())}
                </div>
              </>
            )}
          </Card>

          <Card
            title={t("label.alerts")}
            sub={`${alerts.data?.by_severity?.high ?? 0} high · ${
              alerts.data?.by_severity?.medium ?? 0
            } medium`}
            actions={
              <Link className="btn btn-sm" to="/alerts">
                {t("action.viewAll")}
              </Link>
            }
          >
            {alerts.loading && <Spinner />}
            {!alerts.loading && topAlerts.length === 0 && (
              <div className="small muted">{t("empty.alerts")}</div>
            )}
            <div className="stack" style={{ gap: 10 }}>
              {topAlerts.map((alert: any) => (
                <Link
                  key={alert.id}
                  to="/alerts"
                  style={{ color: "inherit", textDecoration: "none" }}
                >
                  <div className="card card-tight" style={{ background: "var(--paper-2)" }}>
                    <div className="row" style={{ gap: 6, marginBottom: 4 }}>
                      <Badge
                        tone={
                          alert.severity === "high"
                            ? "badge-red"
                            : alert.severity === "medium"
                              ? "badge-amber"
                              : "badge-gray"
                        }
                      >
                        {alert.severity}
                      </Badge>
                      <span className="tiny muted">{alert.crop_name}</span>
                    </div>
                    <div className="small" style={{ fontWeight: 650 }}>
                      {alert.title}
                    </div>
                    <div className="tiny muted" style={{ marginTop: 3 }}>
                      Primary source: {sourceLabel(alert.primary_source)} ·{" "}
                      {alert.viewed ? "viewed" : "new"}
                    </div>
                  </div>
                </Link>
              ))}
            </div>
          </Card>

          {!overview.loading && !overview.data?.has_demo_dataset && (
            <Banner kind="demo">
              Want to see how reliability is calculated? Load the clearly labelled historical
              demo set from the{" "}
              <Link to="/observations">observations page</Link>.
            </Banner>
          )}
        </div>
      </div>
    </div>
  );
}
