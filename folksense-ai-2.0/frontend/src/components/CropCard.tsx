import { Link } from "react-router-dom";
import { fmtRange, num } from "../lib/format";
import { useI18n } from "../lib/i18n";
import { Badge } from "./ui";

export default function CropCard({ crop }: { crop: any }) {
  const { t } = useI18n();
  const timeline = crop.timeline;
  const stage = timeline.current_stage;
  const progress = Math.round((timeline.progress ?? 0) * 100);
  const tasks = timeline.upcoming_tasks ?? [];

  return (
    <article className="card">
      <div className="row-between" style={{ alignItems: "flex-start" }}>
        <div>
          <div className="row" style={{ gap: 8 }}>
            <h3>{crop.variety.crop_name}</h3>
            <Badge tone={crop.status === "active" ? "badge-green" : "badge-gray"}>
              {t(
                crop.status === "active"
                  ? "Active"
                  : crop.status === "harvested"
                    ? "Harvested"
                    : "Archived",
              )}
            </Badge>
          </div>
          <div className="small muted" style={{ marginTop: 2 }}>
            {crop.variety.variety} · {num(crop.area_acres)} acres · {timeline.farm_name}
          </div>
        </div>
        <Link className="btn btn-sm" to={`/crops/${crop.id}`}>
          {t("Timeline →")}
        </Link>
      </div>

      <div style={{ marginTop: 14 }}>
        <div className="row-between tiny muted">
          <span>{t("Estimated stage")}</span>
          <span className="mono">
            {t("{n}% of typical duration", { n: progress })}
          </span>
        </div>
        <div style={{ margin: "5px 0 10px" }}>
          <div className="progress">
            <div className="progress-bar" style={{ width: `${Math.min(100, progress)}%` }} />
          </div>
        </div>
        <div className="row" style={{ gap: 8 }}>
          <Badge tone={stage?.is_sensitive ? "badge-amber" : "badge-green"}>
            {stage?.name ?? "—"}
          </Badge>
          {timeline.nearing_harvest && <Badge tone="badge-amber">{t("Near harvest")}</Badge>}
          {timeline.harvest_window.in_window && (
            <Badge tone="badge-blue">{t("In harvest window")}</Badge>
          )}
        </div>
      </div>

      <div className="stack" style={{ gap: 6, marginTop: 12 }}>
        <div className="row-between small">
          <span className="muted">{t("Days since sowing")}</span>
          <span className="mono">{timeline.days_since_sowing} days</span>
        </div>
        <div className="row-between small">
          <span className="muted">{t("Harvest window (estimate)")}</span>
          <span className="mono">
            {fmtRange(timeline.harvest_window.start, timeline.harvest_window.end)}
          </span>
        </div>
        <div className="row-between small">
          <span className="muted">{t("Monitoring tasks")}</span>
          <span className="mono">{tasks.length}</span>
        </div>
      </div>

      {tasks.length > 0 && (
        <div className="tiny muted" style={{ marginTop: 10, borderTop: "1px solid var(--line)", paddingTop: 8 }}>
          {t("Next:")} {tasks[0].activity}
        </div>
      )}
    </article>
  );
}
