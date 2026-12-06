import { useI18n } from "../lib/i18n";
import { Badge, Banner, Card } from "./ui";

export type Advisory = {
  problem: string;
  likely_causes: string[];
  immediate_actions: string[];
  treatment: string[];
  prevention: string[];
  watch_for: string;
  when_to_consult: string;
  urgency: string;
  confidence: number;
  provider: string;
  language: string;
  language_name: string;
  disclaimer: string;
  note?: string;
  context?: {
    crop?: string;
    variety?: string;
    days_since_sowing?: number | null;
    rain_next_3_days_mm?: number | null;
    forecast_source?: string;
  };
};

const URGENCY: Record<string, { key: string; tone: string }> = {
  high: { key: "Act today", tone: "badge-red" },
  medium: { key: "Act this week", tone: "badge-amber" },
  low: { key: "Prepare", tone: "badge-green" },
};

function Steps({ title, items }: { title: string; items?: string[] }) {
  if (!items || items.length === 0) return null;
  return (
    <div style={{ marginTop: 14 }}>
      <div className="label">{title}</div>
      {items.map((item, index) => (
        <div
          key={`${title}-${index}`}
          className="row small"
          style={{ gap: 8, alignItems: "flex-start", marginTop: 6 }}
        >
          <span className="tiny muted" style={{ minWidth: 14 }}>
            {index + 1}.
          </span>
          <span>{item}</span>
        </div>
      ))}
    </div>
  );
}

type Props = {
  data: Advisory | null;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
};

export default function AdvisoryCard({ data, loading, error, onRetry }: Props) {
  const { t } = useI18n();
  const title = t("Solution for this observation");

  if (loading) {
    return (
      <Card
        title={title}
        sub={t("Reading your words, the crop stage and the forecast…")}
      >
        <div className="row" style={{ gap: 10 }}>
          <span className="spinner" />
          <span className="small muted">{t("Preparing advice in your language…")}</span>
        </div>
      </Card>
    );
  }

  if (error) {
    return (
      <Card title={title}>
        <Banner kind="error">{error}</Banner>
        {onRetry && (
          <button className="btn btn-sm" type="button" style={{ marginTop: 10 }} onClick={onRetry}>
            {t("Try again")}
          </button>
        )}
      </Card>
    );
  }

  if (!data) return null;

  const urgency = URGENCY[data.urgency] ?? URGENCY.medium;

  return (
    <Card
      title={title}
      sub={t("Written in {lang} from your own words and this field's forecast.", {
        lang: data.language_name,
      })}
    >
      <div className="row" style={{ gap: 6, marginBottom: 10 }}>
        <Badge tone={urgency.tone}>{t(urgency.key)}</Badge>
        <Badge tone="badge-blue">
          {data.provider === "gemini" ? t("AI solution") : t("Offline guide")}
        </Badge>
        {data.context?.crop && <Badge tone="badge-gray">{data.context.crop}</Badge>}
        {data.context?.days_since_sowing != null && (
          <Badge tone="badge-gray">day {data.context.days_since_sowing}</Badge>
        )}
      </div>

      {data.problem && (
        <div className="small" style={{ fontWeight: 600, lineHeight: 1.5 }}>
          {data.problem}
        </div>
      )}

      <Steps title={t("What to do now")} items={data.immediate_actions} />
      <Steps title={t("Other treatment options")} items={data.treatment} />
      <Steps title={t("Likely causes")} items={data.likely_causes} />
      <Steps title={t("Prevention for next time")} items={data.prevention} />

      {data.watch_for && (
        <div style={{ marginTop: 14 }}>
          <div className="label">{t("Watch for")}</div>
          <div className="small" style={{ marginTop: 4 }}>
            {data.watch_for}
          </div>
        </div>
      )}
      {data.when_to_consult && (
        <div style={{ marginTop: 14 }}>
          <div className="label">{t("When to ask an expert")}</div>
          <div className="small" style={{ marginTop: 4 }}>
            {data.when_to_consult}
          </div>
        </div>
      )}

      {data.context?.rain_next_3_days_mm != null && (
        <div className="tiny muted" style={{ marginTop: 14 }}>
          {t("Forecast used: {n} mm in the next 3 days", { n: data.context.rain_next_3_days_mm })}
          {data.context.forecast_source ? ` · ${data.context.forecast_source}` : ""}
        </div>
      )}

      {data.disclaimer && (
        <div className="tiny muted" style={{ marginTop: 10 }}>
          {data.disclaimer}
        </div>
      )}
      {data.note && (
        <div className="tiny" style={{ marginTop: 6, color: "var(--amber)" }}>
          {data.note}
        </div>
      )}
    </Card>
  );
}
