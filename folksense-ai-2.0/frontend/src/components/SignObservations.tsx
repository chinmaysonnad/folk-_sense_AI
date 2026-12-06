/* Observations saved automatically from Ask FolkSense: shared type, label
   badges and the event that tells the Observations tab to refresh. Only text
   is saved, never audio. */

export type SignObservation = {
  id: string;
  sign_code: string | null;
  sign_name: string;
  sign_source: "chat" | "catalogue" | "web";
  words: string;
  language: string;
  observed_at: string;
  zone: string;
  answer_label: "folk_collection" | "found_online" | "weather_science" | "no_evidence" | null;
  reading_headline: string;
  prediction_type: string | null;
  prediction_text: string;
  check_date: string | null;
  forecast: Record<string, any> | null;
};

/* Same colours as the chat answer badges. */
export const ANSWER_LABEL: Record<string, { label: string; tone: string }> = {
  folk_collection: { label: "In our folk collection", tone: "badge-green" },
  found_online: { label: "Found online", tone: "badge-amber" },
  weather_science: { label: "Weather science", tone: "badge-blue" },
  no_evidence: { label: "No evidence", tone: "badge-gray" },
};

/* Fired after every chat answer so an open Observations list reloads. */
export const OBSERVATIONS_CHANGED = "folksense:observations-changed";

export function fmtDateTimeShort(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function fmtDay(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}
