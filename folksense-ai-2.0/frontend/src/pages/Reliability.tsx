import { useState } from "react";
import { fmtDay } from "../components/SignObservations";
import { Banner, Card, Empty, Spinner, useAsync, useToast } from "../components/ui";
import api from "../lib/api";
import { useI18n } from "../lib/i18n";
import { useStore } from "../lib/store";

type Score = {
  k: number;
  n: number;
  early: boolean;
  percent: number | null;
  interval: [number, number] | null;
  not_sure?: number;
  unavailable?: number;
  applies?: boolean;
};

type SignRow = {
  code: string;
  name: string;
  source: string;
  time_scale: string;
  reports: number;
  farmer: Score;
  weather: Score;
  zones: { zone: string; farmer: Score; weather: Score }[];
  last_updated: string | null;
};

type Table = {
  signs: SignRow[];
  overall: {
    farmer_percent: number | null;
    farmer_signs: number;
    weather_percent: number | null;
    weather_signs: number;
    signs_total: number;
  };
  label?: string;
};

/* Score with the sample-size rules: under the minimum only "x of y" and the
   early-data label; from the minimum a percentage, a bar and a 95% Wilson
   interval in the tooltip. */
function ScoreCell({ score, kind, min }: { score: Score; kind: "farmer" | "weather"; min: number }) {
  const { t } = useI18n();
  if (kind === "weather" && score.applies === false) {
    return <span className="tiny muted">{t("Not a weather sign")}</span>;
  }
  if (score.n === 0) return <span className="tiny muted">{t("No verdicts yet")}</span>;
  const of = kind === "farmer"
    ? t("({k} of {n} farmer reports)", { k: score.k, n: score.n })
    : t("({k} of {n} weather checks)", { k: score.k, n: score.n });
  if (score.percent === null) {
    return (
      <div>
        <div className="small">{t("{k} of {n}", { k: score.k, n: score.n })}</div>
        <div className="tiny muted">{t("Early data, not enough reports yet")} ({t("needs {m}", { m: min })})</div>
      </div>
    );
  }
  const tip = score.interval
    ? t("95% range (Wilson): {lo}% to {hi}%", { lo: score.interval[0], hi: score.interval[1] })
    : "";
  return (
    <div title={tip}>
      <div className="row" style={{ gap: 8 }}>
        <b>{score.percent}%</b>
        <span className="tiny muted">{of}</span>
      </div>
      <div className="score-bar" role="img" aria-label={`${score.percent}% ${of}. ${tip}`}>
        <i style={{ width: `${score.percent}%` }} />
      </div>
    </div>
  );
}

function SignTable({ table, min }: { table: Table; min: number }) {
  const { t } = useI18n();
  if (table.signs.length === 0) {
    return <Empty title={t("No reports yet for these filters.")} />;
  }
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>{t("Sign")}</th>
            <th>{t("Reports")}</th>
            <th>{t("Farmer accuracy")}</th>
            <th>{t("Weather-check accuracy")}</th>
            <th>{t("Last updated")}</th>
          </tr>
        </thead>
        <tbody>
          {table.signs.map((s) => (
            <tr key={s.code}>
              <td>
                <b className="small">{s.name}</b>
                <div className="tiny muted">
                  {s.time_scale === "seasonal" ? t("Seasonal") : t("Short-term")}
                  {s.source === "web" && <> · {t("Found online, reviewed")}</>}
                  {(s.farmer.not_sure ?? 0) > 0 && <> · {t("{n} not sure", { n: s.farmer.not_sure ?? 0 })}</>}
                </div>
                {s.zones.length > 0 && (
                  <details className="tiny">
                    <summary>{t("By zone")}</summary>
                    <ul className="muted">
                      {s.zones.map((z) => (
                        <li key={z.zone}>
                          {z.zone}:{" "}
                          {z.farmer.percent !== null
                            ? t("farmers {p}% ({k} of {n})", { p: z.farmer.percent, k: z.farmer.k, n: z.farmer.n })
                            : t("{k} of {n}", { k: z.farmer.k, n: z.farmer.n })}
                          {z.weather.percent !== null &&
                            ` · ${t("weather {p}% ({k} of {n})", { p: z.weather.percent, k: z.weather.k, n: z.weather.n })}`}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </td>
              <td className="mono">{s.reports}</td>
              <td>
                <ScoreCell score={s.farmer} kind="farmer" min={min} />
              </td>
              <td>
                <ScoreCell score={s.weather} kind="weather" min={min} />
              </td>
              <td className="tiny muted">{fmtDay(s.last_updated)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Overall({ table }: { table: Table }) {
  const { t } = useI18n();
  const o = table.overall;
  return (
    <div className="dash-stats" style={{ position: "static" }}>
      <div className="dash-stat">
        <small>{t("Overall FolkSense score")}</small>
        <b className="accent">{o.farmer_percent === null ? "—" : `${o.farmer_percent}%`}</b>
        <span>{t("average over {n} signs with enough farmer reports", { n: o.farmer_signs })}</span>
      </div>
      <div className="dash-stat">
        <small>{t("Weather-check score")}</small>
        <b>{o.weather_percent === null ? "—" : `${o.weather_percent}%`}</b>
        <span>{t("average over {n} signs with enough weather checks", { n: o.weather_signs })}</span>
      </div>
      <div className="dash-stat">
        <small>{t("Signs reported")}</small>
        <b>{o.signs_total}</b>
        <span>{t("Sorted by number of reports")}</span>
      </div>
    </div>
  );
}

export default function Reliability() {
  const { farmer } = useStore();
  const { t } = useI18n();
  const toast = useToast();
  const [zone, setZone] = useState("");
  const [scale, setScale] = useState("");
  const [showDemo, setShowDemo] = useState(false);
  const [loadingDemo, setLoadingDemo] = useState(false);
  const res = useAsync(
    () => api.signReliability({ zone, scale, includeDemo: showDemo }),
    [zone, scale, showDemo],
  );
  const data = res.data;
  const min = data?.thresholds?.min_verdicts ?? 10;

  const loadDemo = async () => {
    setLoadingDemo(true);
    try {
      await api.loadDemo(farmer.id);
      setShowDemo(true);
      await res.reload();
      toast(t("Demo historical set loaded (labelled sample data)"));
    } catch (err: any) {
      toast(err?.detail || t("Could not load the demo set"), "error");
    } finally {
      setLoadingDemo(false);
    }
  };

  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="section-head">
        <div>
          <h1 className="section-title">{t("Reliability")}</h1>
          <div className="section-sub">{t("How often each folk sign came true, from saved observations.")}</div>
        </div>
      </div>

      <Banner kind="info">
        {t(
          "Scores show how often farmers say a sign came true and how often our weather data agrees. They are not scientific proof.",
        )}
      </Banner>

      <div className="row" style={{ gap: 10, flexWrap: "wrap", alignItems: "center" }}>
        <select className="input" value={zone} onChange={(e) => setZone(e.target.value)} aria-label={t("Zone")}>
          <option value="">{t("All zones")}</option>
          {(data?.zones ?? []).map((z: string) => (
            <option key={z} value={z}>
              {z}
            </option>
          ))}
        </select>
        <select className="input" value={scale} onChange={(e) => setScale(e.target.value)} aria-label={t("Kind of sign")}>
          <option value="">{t("Short-term and seasonal")}</option>
          <option value="short_term">{t("Short-term")}</option>
          <option value="seasonal">{t("Seasonal")}</option>
        </select>
        <label className="row small" style={{ gap: 6 }}>
          <input type="checkbox" checked={showDemo} onChange={(e) => setShowDemo(e.target.checked)} />
          {t("Show demo scores (presenter view)")}
        </label>
        <button type="button" className="btn btn-sm" onClick={loadDemo} disabled={loadingDemo}>
          {loadingDemo ? <span className="spinner" /> : "◇"} {t("Load demo historical set")}
        </button>
      </div>

      {res.loading && <Spinner label={t("Loading…")} />}
      {res.error && <Banner kind="error">{res.error}</Banner>}

      {data && (
        <Card
          title={t("Farmer reports")}
          sub={t("Real saved observations only. Demo data and unreviewed signs found online are never counted.")}
        >
          <Overall table={data.real} />
          <SignTable table={data.real} min={min} />
          <p className="tiny muted" style={{ marginTop: 8 }}>
            {t(
              "Below {m} verdicts a sign shows “x of y” only. Not sure answers are counted separately and not scored. The same farmer reporting the same sign on the same day counts once.",
              { m: min },
            )}{" "}
            {t("Weather check: a rainy day is {r} mm or more; heavy rain is a day of {d} mm or more or {s} mm in the window; drought is {n} days in a row without a rainy day.", {
              r: data.thresholds.rainy_day_mm,
              d: data.thresholds.heavy_rain_day_mm,
              s: data.thresholds.heavy_rain_total_mm,
              n: data.thresholds.drought_dry_spell_days,
            })}
          </p>
        </Card>
      )}

      {data?.demo && (
        <section className="demo-section">
          <Banner kind="demo">
            <b>{t("Sample data for demonstration")}</b> ·{" "}
            {t("Synthetic farmer answers; weather checks use real archived weather. Never real evidence, never used in chatbot answers.")}
          </Banner>
          <Card title={t("Sample data for demonstration")}>
            <Overall table={data.demo} />
            <SignTable table={data.demo} min={min} />
          </Card>
        </section>
      )}
    </div>
  );
}
