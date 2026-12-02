import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  Banner,
  Card,
  Empty,
  Spinner,
  Stat,
  useAsync,
  useToast,
} from "../components/ui";
import AdvisoryCard from "../components/AdvisoryCard";
import api from "../lib/api";
import { fmtDateShort, fmtDateTime, num } from "../lib/format";
import { CONFIDENCE_LABEL, STATUS_LABEL, statusTone } from "../lib/i18n";
import { useStore } from "../lib/store";

export default function Observations() {
  const { farmer } = useStore();
  const toast = useToast();
  const [tab, setTab] = useState("all");
  const [busy, setBusy] = useState<string | null>(null);
  const [solutions, setSolutions] = useState<Record<string, any>>({});
  const [solutionBusy, setSolutionBusy] = useState<string | null>(null);

  const data = useAsync(() => api.observations(farmer.id, true), [farmer.id]);
  const rows = data.data?.observations ?? [];
  const summary = data.data?.summary;

  const filtered = rows.filter((obs: any) => {
    if (tab === "mine") return obs.source_kind === "farmer";
    if (tab === "demo") return obs.source_kind === "demo_historical";
    if (tab === "pending") return obs.evaluation_status === "pending";
    return true;
  });

  const loadDemo = async () => {
    setBusy("demo");
    try {
      const res = await api.loadDemo(farmer.id, false);
      if (res.result.status === "exists") {
        toast("The demo historical set is already loaded.");
      } else {
        toast(`${res.result.created} labelled demo observations created and evaluated.`);
      }
      await data.reload();
    } catch (err: any) {
      toast(err?.detail || "Could not load the demo set", "error");
    } finally {
      setBusy(null);
    }
  };

  const evaluateNow = async (id: string) => {
    setBusy(id);
    try {
      await api.evaluateObservation(id);
      toast("Evaluation re-run with the latest weather data.");
      await data.reload();
    } catch (err: any) {
      toast(err?.detail || "Evaluation failed", "error");
    } finally {
      setBusy(null);
    }
  };

  const deleteObservation = async (id: string) => {
    if (!window.confirm("Delete this observation permanently? This cannot be undone.")) {
      return;
    }
    setBusy(`delete:${id}`);
    try {
      await api.deleteObservation(id);
      toast("Observation deleted");
      setSolutions((prev) => {
        const next = { ...prev };
        delete next[id];
        return next;
      });
      await data.reload();
    } catch (err: any) {
      toast(err?.detail || "Could not delete the observation", "error");
    } finally {
      setBusy(null);
    }
  };

  const getSolution = async (id: string) => {
    setSolutionBusy(id);
    try {
      const res = await api.advisory(id);
      setSolutions((prev) => ({ ...prev, [id]: res }));
    } catch (err: any) {
      toast(err?.detail || "Could not prepare a solution", "error");
    } finally {
      setSolutionBusy(null);
    }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="row-between">
        <div>
          <h1>Observations</h1>
          <div className="small muted">
            Original words, the confirmed interpretation, and the measured outcome of each
            prediction.
          </div>
        </div>
        <div className="row">
          <Link className="btn btn-primary" to="/observe">
            ✎ New observation
          </Link>
          <button className="btn" onClick={loadDemo} disabled={busy === "demo"}>
            {busy === "demo" ? <span className="spinner" /> : "◇"} Load demo historical set
          </button>
        </div>
      </div>

      <Banner kind="demo">
        {data.data?.demo_banner ??
          "Records marked 'historical demo' are generated for this walkthrough and evaluated against real archived weather. They are never shown as real farmer evidence."}
      </Banner>

      <div className="grid grid-4">
        <Stat label="All records" value={summary?.total ?? "…"} />
        <Stat label="Your observations" value={summary?.farmer_records ?? "…"} />
        <Stat label="Demo historical" value={summary?.demo_records ?? "…"} />
        <Stat label="Pending evaluation" value={summary?.pending ?? "…"} />
      </div>

      <div className="row">
        <div className="tabs">
          {[
            { key: "all", label: `All (${rows.length})` },
            { key: "mine", label: `Mine (${summary?.farmer_records ?? 0})` },
            { key: "demo", label: `Demo (${summary?.demo_records ?? 0})` },
            { key: "pending", label: `Pending (${summary?.pending ?? 0})` },
          ].map((t) => (
            <button
              key={t.key}
              className={`tab ${tab === t.key ? "active" : ""}`}
              onClick={() => setTab(t.key)}
              type="button"
            >
              {t.label}
            </button>
          ))}
        </div>
        <span className="spacer" />
        <button className="btn btn-sm" onClick={() => data.reload()}>
          ↻ Refresh
        </button>
      </div>

      {data.loading && <Spinner label="Loading observations…" />}
      {data.error && <Banner kind="error">{data.error}</Banner>}

      {!data.loading && filtered.length === 0 && (
        <Card>
          <Empty
            title="No observations in this view"
            action={
              <Link className="btn btn-primary" to="/observe">
                Record your first observation
              </Link>
            }
          >
            Voice or text, confirmed by you before it is stored.
          </Empty>
        </Card>
      )}

      <div className="stack" style={{ gap: 12 }}>
        {filtered.map((obs: any) => {
          const outcome = obs.outcome;
          return (
            <div key={obs.id} className="stack" style={{ gap: 10 }}>
            <Card className="card">
              <div className="row-between" style={{ alignItems: "flex-start" }}>
                <div className="row" style={{ gap: 6 }}>
                  <Badge tone={statusTone(obs.evaluation_status)}>
                    {STATUS_LABEL[obs.evaluation_status] ?? obs.evaluation_status}
                  </Badge>
                  <Badge tone={obs.source_kind === "farmer" ? "badge-green" : "badge-purple"}>
                    {obs.source_kind === "farmer" ? "Your record" : "Historical demo"}
                  </Badge>
                  <Badge tone="badge-gray">{obs.input_mode}</Badge>
                  {obs.structure?.category && (
                    <Badge tone="badge-blue">{obs.structure.category}</Badge>
                  )}
                </div>
                <span className="tiny muted">{fmtDateTime(obs.observed_at)}</span>
              </div>

              <div className="transcript" style={{ marginTop: 10, fontSize: 16 }}>
                {obs.original_text}
              </div>

              <div className="grid grid-2" style={{ marginTop: 12 }}>
                <div>
                  <div className="label">Confirmed interpretation</div>
                  <div className="small" style={{ fontWeight: 600, marginTop: 4 }}>
                    {obs.structure?.indicator_name ?? "—"}
                  </div>
                  <div className="small muted">
                    {obs.structure?.behaviour ?? "No structured fields"}
                  </div>
                  <div className="tiny" style={{ marginTop: 6 }}>
                    Prediction: {obs.structure?.prediction_statement ?? "—"}
                  </div>
                  <div className="tiny muted" style={{ marginTop: 4 }}>
                    Window {obs.structure?.prediction_window_hours}h · provider{" "}
                    {obs.structure?.ai_provider} ·{" "}
                    {obs.structure?.edited_by_farmer ? "edited by farmer" : "confirmed as extracted"}
                  </div>
                  {obs.structure?.hypothesis && (
                    <div className="tiny muted" style={{ marginTop: 4 }}>
                      Belief: {obs.structure.hypothesis}
                    </div>
                  )}
                </div>

                <div>
                  <div className="label">Measured outcome</div>
                  {outcome ? (
                    <div style={{ marginTop: 4 }}>
                      <div className="row" style={{ gap: 6 }}>
                        <Badge
                          tone={
                            outcome.event_occurred === true
                              ? "badge-green"
                              : outcome.event_occurred === false
                                ? "badge-red"
                                : "badge-amber"
                          }
                        >
                          {outcome.event_occurred === true
                            ? "Predicted event occurred"
                            : outcome.event_occurred === false
                              ? "Did not occur"
                              : "Not scored"}
                        </Badge>
                        <Badge tone="badge-gray">
                          {outcome.verification_status.replace(/_/g, " ")}
                        </Badge>
                      </div>
                      <div className="small" style={{ marginTop: 6 }}>
                        Rule: {outcome.metric_label} {outcome.operator} {num(outcome.threshold, 1)}{" "}
                        within the window
                      </div>
                      <div className="small">
                        Measured:{" "}
                        {outcome.measured_value === null ? "—" : num(outcome.measured_value, 2)}
                        {outcome.measured_value !== null &&
                          ` ${
                            obs.structure?.expected_unit ??
                            (outcome.metric.includes("rainfall") ? "mm" : "°C")
                          }`}
                      </div>
                      <div className="tiny muted" style={{ marginTop: 4 }}>
                        Source: {outcome.data_source || "—"} · {outcome.days_observed}/
                        {outcome.days_expected} days with data
                      </div>
                      {outcome.missing_reason && (
                        <div className="tiny" style={{ marginTop: 4, color: "var(--amber)" }}>
                          {outcome.missing_reason}
                        </div>
                      )}
                      <div className="tiny muted" style={{ marginTop: 4 }}>
                        Evaluated {fmtDateTime(outcome.evaluated_at)}
                      </div>
                    </div>
                  ) : (
                    <div className="small muted" style={{ marginTop: 4 }}>
                      Evaluation starts after the prediction window closes
                      {obs.evaluation_due_at ? ` (${fmtDateTime(obs.evaluation_due_at)})` : ""}.
                    </div>
                  )}
                  {obs.evaluation_status === "pending" && (
                    <button
                      className="btn btn-sm"
                      style={{ marginTop: 8 }}
                      onClick={() => evaluateNow(obs.id)}
                      disabled={busy === obs.id}
                    >
                      {busy === obs.id ? <span className="spinner" /> : "Evaluate now"}
                    </button>
                  )}
                </div>
              </div>

              <div className="row tiny muted" style={{ marginTop: 10, gap: 14 }}>
                <span>{fmtDateShort(obs.observed_at)}</span>
                {obs.audio_retained && <span>audio retained</span>}
                {obs.district && <span>{obs.district}</span>}
                {obs.structure?.requires_pest_verification && <span>pest claim: verified records only</span>}
                {obs.source_kind === "demo_historical" && <span>dataset {obs.dataset_tag}</span>}
              </div>

              <div className="row" style={{ marginTop: 10 }}>
                {!solutions[obs.id] && (
                  <button
                    className="btn btn-sm"
                    type="button"
                    onClick={() => getSolution(obs.id)}
                    disabled={solutionBusy === obs.id}
                  >
                    {solutionBusy === obs.id ? <span className="spinner" /> : "◎"} Get a solution
                  </button>
                )}
                <button
                  className="btn btn-sm"
                  type="button"
                  onClick={() => deleteObservation(obs.id)}
                  disabled={busy === `delete:${obs.id}`}
                  title="Delete this observation"
                >
                  {busy === `delete:${obs.id}` ? <span className="spinner" /> : "🗑"} Delete
                </button>
              </div>
            </Card>

            {solutions[obs.id] && (
              <AdvisoryCard data={solutions[obs.id]} loading={false} error={null} />
            )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
