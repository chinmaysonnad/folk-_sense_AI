import { useI18n } from "../lib/i18n";

type Props = {
  value: boolean | null | undefined;
  onChange: (next: boolean | null) => void;
  busy?: boolean;
  label?: string;
  hint?: string;
};

/** The farmer's own report of whether a predicted event happened. */
export default function OccurrenceChoice({
  value,
  onChange,
  busy = false,
  label,
  hint,
}: Props) {
  const { t } = useI18n();
  const shownLabel = label ?? t("Did the predicted sign come true?");
  const options: { key: string; text: string; next: boolean | null }[] = [
    { key: "yes", text: t("Yes, it happened"), next: true },
    { key: "no", text: t("No, it did not"), next: false },
    { key: "unsure", text: t("Not sure"), next: null },
  ];

  return (
    <div>
      <div className="label">{shownLabel}</div>
      <div className="row" style={{ gap: 8, marginTop: 6, flexWrap: "wrap" }}>
        {options.map((option) => {
          const active = option.next === null ? value == null : value === option.next;
          return (
            <button
              key={option.key}
              type="button"
              className={`btn btn-sm ${active ? "btn-primary" : ""}`}
              disabled={busy}
              onClick={() => onChange(option.next)}
            >
              {busy && active ? <span className="spinner" /> : null}
              {option.text}
            </button>
          );
        })}
      </div>
      {hint && (
        <div className="tiny muted" style={{ marginTop: 6 }}>
          {hint}
        </div>
      )}
    </div>
  );
}
