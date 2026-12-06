import { useMemo } from "react";
import { Badge, Card, useToast } from "./ui";
import { fmtDateShort, fmtRange, num, todayISO } from "../lib/format";
import { useI18n } from "../lib/i18n";

const DAY_MS = 86400000;

function daysUntil(iso?: string | null): number | null {
  if (!iso) return null;
  const target = new Date(`${iso}T00:00:00`).getTime();
  if (Number.isNaN(target)) return null;
  const today = new Date(`${todayISO()}T00:00:00`).getTime();
  return Math.round((target - today) / DAY_MS);
}

/**
 * Answers the three questions a farmer asks every morning, using only data the
 * app already has: is rain coming, what should I do on each crop today, and how
 * far away is harvest. Nothing here is invented - missing forecast days are
 * reported as missing instead of being counted as zero rain.
 */
export default function TodayPanel({
  farmer,
  crops,
  forecast,
}: {
  farmer: any;
  crops: any[];
  forecast: any;
}) {
  const { t } = useI18n();
  const toast = useToast();
  const days = forecast?.daily ?? [];

  const rain = useMemo(() => {
    const first = days.slice(0, 3);
    if (
      first.length < 3 ||
      first.some((d: any) => d.rainfall_mm === null || d.rainfall_mm === undefined)
    ) {
      return { tone: "badge-amber", label: t("Forecast incomplete — check again later"), detail: "" };
    }
    const total = first.reduce((sum: number, d: any) => sum + Number(d.rainfall_mm), 0);
    if (total <= 0)
      return { tone: "badge-green", label: t("No rain expected"), detail: "0 mm" };
    if (total < 5) {
      return { tone: "badge-blue", label: t("Light rain possible"), detail: `${num(total)} mm` };
    }
    if (total < 20) {
      return { tone: "badge-amber", label: t("Rain likely"), detail: `${num(total)} mm` };
    }
    return { tone: "badge-red", label: t("Heavy rain expected"), detail: `${num(total)} mm` };
  }, [days, t]);

  const plan = crops.map((crop: any) => {
    const timeline = crop.timeline ?? {};
    const tasks: any[] = timeline.upcoming_tasks ?? [];
    const overdue = tasks.find((task) => task.overdue);
    const current = tasks.find((task) => task.is_current_stage);
    const toHarvest = daysUntil(timeline.harvest_window?.start);
    const pastDays = -(daysUntil(timeline.harvest_window?.end) ?? 0);

    let action = t("No scheduled task for this stage");
    let tone = "badge-gray";
    if (overdue) {
      action = overdue.activity;
      tone = "badge-red";
    } else if (current) {
      action = current.activity;
      tone = "badge-amber";
    } else if (timeline.harvest_window?.in_window) {
      action = t("Harvest window is open");
      tone = "badge-blue";
    } else if (timeline.nearing_harvest) {
      action = t("Harvest approaching");
      tone = "badge-amber";
    }

    let harvest = "";
    if (pastDays > 0) harvest = t("{n} days past the expected harvest", { n: pastDays });
    else if (toHarvest !== null && toHarvest > 0)
      harvest = t("Harvest in {n} days", { n: toHarvest });
    else if (timeline.harvest_window?.in_window) harvest = t("Harvest window is open");

    return {
      id: crop.id,
      title: `${crop.variety?.crop_name ?? ""} · ${crop.variety?.variety ?? ""}`,
      detail: `${t("Stage")}: ${timeline.current_stage?.name ?? "—"} · ${t(
        "Days since sowing",
      )} ${timeline.days_since_sowing ?? "—"}`,
      window: `${t("Harvest window")}: ${fmtRange(
        timeline.harvest_window?.start,
        timeline.harvest_window?.end,
      )}`,
      action,
      tone,
      harvest,
      // Most urgent first: late harvest, then harvest in progress, then next up.
      rank:
        pastDays > 0
          ? 0
          : timeline.harvest_window?.in_window
            ? 1
            : timeline.nearing_harvest
              ? 2
              : 3,
    };
  }).sort((a, b) => a.rank - b.rank);

  const shareText = () => {
    const lines = [
      `${t("Today on your farm")} — ${fmtDateShort(todayISO())}`,
      [farmer?.name, farmer?.village].filter(Boolean).join(" · "),
      `${t("Rain in the next 3 days")}: ${rain.detail || rain.label}`,
      "",
      ...plan.map((row) => `• ${row.title}: ${row.window}. ${t("Do now")}: ${row.action}`),
      "",
      t("Stages and harvest dates are estimates, not guarantees."),
    ];
    return lines.filter((line) => line !== undefined).join("\n");
  };

  const share = async () => {
    const text = shareText();
    try {
      const shareFn = (navigator as any).share;
      if (typeof shareFn === "function") {
        await shareFn.call(navigator, { title: t("Today on your farm"), text });
        return;
      }
      await navigator.clipboard.writeText(text);
      toast(t("Summary copied — paste it into WhatsApp or SMS"));
    } catch (err: any) {
      if (err?.name === "AbortError") return;
      window.prompt(t("Copy summary"), text);
    }
  };

  return (
    <Card
      title={`☀ ${t("Today on your farm")} · ${fmtDateShort(todayISO())}`}
      actions={
        <button className="btn btn-sm" type="button" onClick={share}>
          ⧉ {t("Copy summary")}
        </button>
      }
    >
      <div className="row-between" style={{ marginBottom: 10 }}>
        <span className="small" style={{ fontWeight: 600 }}>
          {t("Rain in the next 3 days")}
        </span>
        <span className="row" style={{ gap: 8 }}>
          <Badge tone={rain.tone}>{rain.label}</Badge>
          {rain.detail && <span className="mono small">{rain.detail}</span>}
        </span>
      </div>

      {plan.length === 0 && (
        <div className="small muted">
          {t("No crops yet. Add your first crop to build its timeline.")}
        </div>
      )}

      <div className="stack" style={{ gap: 10 }}>
        {plan.map((row) => (
          <div
            key={row.id}
            className="row-between"
            style={{
              alignItems: "flex-start",
              borderTop: "1px solid var(--line)",
              paddingTop: 10,
            }}
          >
            <div>
              <div className="small" style={{ fontWeight: 650 }}>
                {row.title}
              </div>
              <div className="tiny muted">
                {row.detail} · {row.window}
              </div>
              <div className="small" style={{ marginTop: 3 }}>
                <span className="muted">{t("Do now")}: </span>
                {row.action}
              </div>
            </div>
            <div className="stack" style={{ gap: 4, alignItems: "flex-end" }}>
              {row.harvest && <Badge tone={row.tone}>{row.harvest}</Badge>}
            </div>
          </div>
        ))}
      </div>

      <div className="tiny muted" style={{ marginTop: 10 }}>
        {t("Stages and harvest dates are estimates, not guarantees.")}
      </div>
    </Card>
  );
}
