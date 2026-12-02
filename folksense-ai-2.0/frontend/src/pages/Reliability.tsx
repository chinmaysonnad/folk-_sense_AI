import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  Banner,
  Card,
  Empty,
  Spinner,
  Tabs,
  useAsync,
} from "../components/ui";
import api from "../lib/api";
import { fmtDateTime, num, pct } from "../lib/format";
import { CONFIDENCE_LABEL, confidenceTone } from "../lib/i18n";
import { seasonLabel, useStore } from "../lib/store";

export default function Reliability() {
  const { farmer, meta } = useStore();
  const [season, setSeason] = useState(meta?.current_season ?? "rabi");
  const [dataset, setDataset] = useState("farmer");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [detail, setDetail] = useState<any>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const autoSwitched = useRef(false);

  const data = useAsync(
    () => api.reliability(farmer.id, season),
    [farmer.id, season],
  );

  // On first load, if the farmer has no scored observations yet, open the
  // clearly labelled demo set so the validation maths is visible immediately.
  useEffect(() => {
    if (autoSwitched.current || !data.data) return;
    const farmerScored = (data.data.datasets?.farmer?.rows ?? []).reduce(
      (sum: number, row: any) => sum + row.sample_size,
      0,
    );
    const demoScored = (data.data.datasets?.demo_historical?.rows ?? []).reduce(
      (sum: number, row: any) => sum + row.sample_size,
      0,
    );
    if (farmerScored === 0 && demoScored > 0) setDataset("demo_historical");
    autoSwitched.current = true;
  }, [data.data]);

  const rows =
    dataset === "farmer"
      ? data.data?.datasets?.farmer?.rows ?? []
      : data.data?.datasets?.demo_historical?.rows ?? [];

  const visible = [...rows].sort((a: any, b: any) => {
    if (b.sample_size !== a.sample_size) return b.sample_size - a.sample_size;
    return (b.hit_rate ?? -1) - (a.hit_rate ?? -1);
  });

  const openDetail = async (code: string) => {
    if (expanded === code) {
      setExpanded(null);
      setDetail(null);
      return;
    }
    setExpanded(code);
    setDetail(null);
    setDetailLoading(true);
    try {
      const res = await api.indicatorDetail(code, farmer.id, season);
      setDetail(res);
    } catch {
      setDetail(null);
    } finally {
      setDetailLoading(false);
    }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="row-between">
        <div>
          <h1>Indicator reliability</h1>
          <div className="small muted">
            Deterministic statistics over evaluated observations in {farmer.region} ·{" "}
            {seasonLabel(season)}.
          </div>
        </div>
        <div className="row">
          <select
            className="input input-sm"
            style={{ width: 180 }}
            value={season}
            onChange={(e) => setSeason(e.target.value)}
          >
            {["kharif", "rabi", "summer"].map((s) => (
              <option key={s} value={s}>
                {seasonLabel(s)}
              </option>
            ))}
          </select>
          <button className="btn btn-sm" onClick={() => data.reload()}>
            ↻ Recompute
          </button>
        </div>
      </div>

      <Banner kind="warn">
        <strong>Read this first.</strong> A hit rate is only meaningful next to the seasonal
        baseline and the sample size. Indicators are never called reliable on a handful of
        records, and missing weather is excluded rather than counted as a miss.
      </Banner>

      <div className="row-between">
        <Tabs
          value={dataset}
          onChange={(v) => {
            setDataset(v);
            setExpanded(null);
          }}
          items={[
            {
              value: "farmer",
              label: `Your observations (${data.data?.datasets?.farmer?.rows?.reduce(
                (sum: number, r: any) => sum + r.sample_size,
                0,
              ) ?? 0} scored)`,
            },
            {
              value: "demo_historical",
              label: `Demo historical (${data.data?.datasets?.demo_historical?.rows?.reduce(
                (sum: number, r: any) => sum + r.sample_size,
                0,
              ) ?? 0} scored)`,
            },
          ]}
        />
        <span className="tiny muted">
          Baseline: {data.data?.baseline_source ?? "—"}
        </span>
      </div>

      {dataset === "demo_historical" && (
        <Banner kind="demo">
          This tab is the clearly labelled historical demo set, evaluated against real archived
          weather. It is not evidence from your own field.
        </Banner>
      )}

      {data.loading && <Spinner label="Computing statistics…" />}
      {data.error && <Banner kind="error">{data.error}</Banner>}

      {!data.loading && visible.length === 0 && (
        <Card>
          <Empty title="No statistics yet" action={<Link className="btn" to="/observations">Load the demo set</Link>}>
            Observations are scored after their prediction window closes. Pest claims wait for
            verified pest records.
          </Empty>
        </Card>
      )}

      <div className="stack" style={{ gap: 10 }}>
        {visible.map((row: any) => (
          <Card key={row.indicator_code} className="card">
            <div className="row-between" style={{ alignItems: "flex-start" }}>
              <div style={{ maxWidth: 620 }}>
                <div className="row" style={{ gap: 8 }}>
                  <h3>{row.indicator_name}</h3>
                  <Badge tone={confidenceTone(row.confidence_label)}>
                    {CONFIDENCE_LABEL[row.confidence_label] ?? row.confidence_label}
                  </Badge>
                  <Badge tone={row.category === "pest" ? "badge-purple" : "badge-blue"}>
                    {row.category}
                  </Badge>
                </div>
                <div className="small muted" style={{ marginTop: 4 }}>
                  {row.claim}
                </div>
                <div className="tiny muted" style={{ marginTop: 4 }}>
                  {row.local_names?.kn} · {row.local_names?.hi}
                </div>
              </div>
              <button className="btn btn-sm" onClick={() => openDetail(row.indicator_code)}>
                {expanded === row.indicator_code ? "Hide detail" : "Detail"}
              </button>
            </div>

            <div className="grid grid-4" style={{ marginTop: 12, gap: 10 }}>
              <div className="stat" style={{ padding: "10px 12px" }}>
                <div className="stat-label">Sample size</div>
                <div className="stat-value" style={{ fontSize: 21 }}>
                  {row.sample_size}
                </div>
                <div className="stat-note">
                  {row.correct_predictions} correct · {row.false_alarms} false alarms
                </div>
              </div>
              <div className="stat" style={{ padding: "10px 12px" }}>
                <div className="stat-label">Hit rate</div>
                <div className="stat-value" style={{ fontSize: 21 }}>
                  {pct(row.hit_rate, 0)}
                </div>
                <div className="stat-note">of scored observations</div>
              </div>
              <div className="stat" style={{ padding: "10px 12px" }}>
                <div className="stat-label">Seasonal baseline</div>
                <div className="stat-value" style={{ fontSize: 21 }}>
                  {pct(row.baseline_rate, 0)}
                </div>
                <div className="stat-note">
                  {row.baseline_sample ? `${row.baseline_sample} historical windows` : "unavailable"}
                </div>
              </div>
              <div className="stat" style={{ padding: "10px 12px" }}>
                <div className="stat-label">Skill vs baseline</div>
                <div className="stat-value" style={{ fontSize: 21 }}>
                  {row.skill_score === null || row.skill_score === undefined
                    ? "—"
                    : `${row.skill_score > 0 ? "+" : ""}${Math.round(row.skill_score * 100)} pts`}
                </div>
                <div className="stat-note">
                  {row.skill_score === null
                    ? "needs baseline"
                    : row.skill_score > 0
                      ? "beats local climatology"
                      : "no edge over climatology"}
                </div>
              </div>
            </div>

            <div className="stack" style={{ gap: 6, marginTop: 12 }}>
              <div className="metric-row">
                <span className="muted">Hit rate</span>
                <div className="metric-track">
                  <div
                    className="metric-fill"
                    style={{ width: `${Math.round((row.hit_rate ?? 0) * 100)}%` }}
                  />
                </div>
                <span className="mono">{pct(row.hit_rate, 0)}</span>
              </div>
              <div className="metric-row">
                <span className="muted">Baseline</span>
                <div className="metric-track">
                  <div
                    className="metric-fill base"
                    style={{ width: `${Math.round((row.baseline_rate ?? 0) * 100)}%` }}
                  />
                </div>
                <span className="mono">{pct(row.baseline_rate, 0)}</span>
              </div>
            </div>

            <div className="row-between tiny muted" style={{ marginTop: 10 }}>
              <span>{row.confidence_text}</span>
              <span>
                {row.unverifiable_count} unverifiable · {row.awaiting_pest_count} awaiting pest
                records
              </span>
            </div>

            {expanded === row.indicator_code && (
              <div className="card card-tight" style={{ marginTop: 12, background: "var(--paper-2)" }}>
                {detailLoading && <Spinner label="Loading indicator detail…" />}
                {detail && (
                  <div className="stack" style={{ gap: 8 }}>
                    <div className="small">
                      <strong>Rule:</strong> {detail.indicator.rule.metric_label}{" "}
                      {detail.indicator.rule.operator} {num(detail.indicator.rule.threshold, 1)}{" "}
                      {detail.indicator.rule.unit} within {detail.indicator.window_hours}h
                    </div>
                    <div className="small muted">
                      <strong>Traditional belief:</strong> {detail.indicator.hypothesis || "—"}
                    </div>
                    <div className="small muted">
                      <strong>Baseline:</strong> {detail.baseline?.description ?? "—"}
                    </div>
                    <div className="tiny muted">
                      Updated {fmtDateTime(row.computed_at)} · dataset {row.dataset} · {row.region}
                    </div>
                    <div className="small" style={{ marginTop: 4 }}>
                      <strong>Recent evaluated outcomes</strong>
                    </div>
                    {(detail.recent_outcomes ?? []).length === 0 && (
                      <div className="tiny muted">No evaluated outcomes for this indicator.</div>
                    )}
                    <div className="table-wrap">
                      {(detail.recent_outcomes ?? []).slice(0, 8).length > 0 && (
                        <table className="table">
                          <thead>
                            <tr>
                              <th>Observed</th>
                              <th>Measured</th>
                              <th>Outcome</th>
                              <th>Source</th>
                              <th>Data</th>
                            </tr>
                          </thead>
                          <tbody>
                            {(detail.recent_outcomes ?? []).slice(0, 8).map((o: any) => (
                              <tr key={o.id}>
                                <td>{fmtDateTime(o.observed_at)}</td>
                                <td className="mono">
                                  {o.outcome?.measured_value === null
                                    ? "—"
                                    : num(o.outcome?.measured_value, 1)}
                                </td>
                                <td>
                                  {o.outcome?.event_occurred === true
                                    ? "occurred"
                                    : o.outcome?.event_occurred === false
                                      ? "not occurred"
                                      : "unscored"}
                                </td>
                                <td className="small">{o.outcome?.data_source ?? "—"}</td>
                                <td className="small">
                                  {o.source_kind === "farmer" ? "yours" : "demo"}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      )}
                    </div>
                  </div>
                )}
                {!detailLoading && !detail && (
                  <div className="small muted">Detail unavailable right now.</div>
                )}
              </div>
            )}
          </Card>
        ))}
      </div>

      <Card title="Method notes" sub="How these numbers are produced">
        <ul className="list-plain small">
          {(data.data?.caveats ?? []).map((caveat: string) => (
            <li key={caveat}>• {caveat}</li>
          ))}
          <li>
            • Indicators are marked “insufficient evidence” below {data.data?.min_sample ?? 10}{" "}
            scored observations.
          </li>
          <li>• Seasonal baselines come from measured archive weather for the same zone and season.</li>
          <li>• Pest indicators are scored only against verified pest records.</li>
        </ul>
      </Card>
    </div>
  );
}
