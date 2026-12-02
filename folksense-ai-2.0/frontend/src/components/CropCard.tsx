import { Link } from "react-router-dom";
import { fmtRange, num } from "../lib/format";
import { Badge } from "./ui";

export default function CropCard({ crop }: { crop: any }) {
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
              {crop.status}
            </Badge>
          </div>
          <div className="small muted" style={{ marginTop: 2 }}>
            {crop.variety.variety} · {num(crop.area_acres)} acres · {timeline.farm_name}
          </div>
        </div>
        <Link className="btn btn-sm" to={`/crops/${crop.id}`}>
          Timeline →
        </Link>
      </div>

      <div style={{ marginTop: 14 }}>
        <div className="row-between tiny muted">
          <span>Estimated stage</span>
          <span className="mono">{progress}% of typical duration</span>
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
          {timeline.nearing_harvest && <Badge tone="badge-amber">Near harvest</Badge>}
          {timeline.harvest_window.in_window && <Badge tone="badge-blue">In harvest window</Badge>}
        </div>
      </div>

      <div className="stack" style={{ gap: 6, marginTop: 12 }}>
        <div className="row-between small">
          <span className="muted">Days since sowing</span>
          <span className="mono">{timeline.days_since_sowing} days</span>
        </div>
        <div className="row-between small">
          <span className="muted">Harvest window (estimate)</span>
          <span className="mono">
            {fmtRange(timeline.harvest_window.start, timeline.harvest_window.end)}
          </span>
        </div>
        <div className="row-between small">
          <span className="muted">Monitoring tasks</span>
          <span className="mono">{tasks.length}</span>
        </div>
      </div>

      {tasks.length > 0 && (
        <div className="tiny muted" style={{ marginTop: 10, borderTop: "1px solid var(--line)", paddingTop: 8 }}>
          Next: {tasks[0].activity}
        </div>
      )}
    </article>
  );
}
