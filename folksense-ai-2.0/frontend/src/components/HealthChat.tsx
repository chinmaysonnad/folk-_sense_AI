import { useEffect, useRef, useState } from "react";
import api from "../lib/api";
import { useI18n } from "../lib/i18n";

/* Human-health assistant (Remedies page). Separate from the folk-sign chat:
   own endpoint, own session id, no shared message history. The server keeps
   only the extracted details, in memory, for 30 minutes. */

/* A plant card: "remedy" carries a household preparation copied word for
   word from home_remedies.json; "listing" has none ("a vaidya can tell you"). */
type PlantCard = {
  id: string;
  kind: "remedy" | "listing";
  /* heading: "English / Hindi (Botanical)", or the botanical name when no common name is recorded */
  name: string;
  common_missing?: string;
  also_called?: string[];
  botanical: string;
  parts: string[];
  uses: string[];
  matched_uses: string[];
  source: string;
  cautions: { key: string; label: string }[];
  caution_note: string;
  how: string;
  how_label: string;
  prep_note: string;
  stop_if: string;
  stop_label: string;
  topical: boolean;
  line: string;
  vaidya: string;
};

/* which answers can be changed; their values are shown once, in the "Checked against" line */
type Details = { medicines: boolean; allergies: boolean; aid: boolean };

type Action = "edit_medicines" | "edit_allergies" | "edit_aid";

type Escalation = { kind: string; numbers: string[] };

type HomeCard = { id: string; kind: "drink" | "care"; title: string; text: string; note: string; source: string };

type Reply = {
  stage: string;
  reply: string;
  question: { key: string; text: string; options: string[] } | null;
  quick_replies: string[];
  plants: PlantCard[];
  notes: string[];
  emergency: { kind: string; numbers: string[] } | null;
  excluded: string[];
  details: Details | null;
  escalation: Escalation | null;
  home_care: HomeCard[];
  checked: string;
  footer: string;
};

type Turn = { role: "user" } & { text: string } | ({ role: "assistant" } & Reply);

const LANGS = ["en", "hi", "kn"];

const OPENING: Record<string, string> = {
  en: "Namaste. What is bothering you, and who is it for: you, a child, or an elder?",
  hi: "नमस्ते। क्या तकलीफ़ है, और यह किसके लिए है: आपके, किसी बच्चे के, या किसी बुज़ुर्ग के लिए?",
  kn: "ನಮಸ್ಕಾರ. ಏನು ತೊಂದರೆ ಇದೆ, ಮತ್ತು ಇದು ಯಾರಿಗಾಗಿ: ನಿಮಗೆ, ಮಗುವಿಗೆ, ಅಥವಾ ಹಿರಿಯರಿಗೆ?",
};
const FOOTER: Record<string, string> = {
  en: "Traditional knowledge, for information only. Not medical advice. In an emergency call 108 or 112.",
  hi: "पारंपरिक ज्ञान, केवल जानकारी के लिए। यह चिकित्सा सलाह नहीं है। आपातकाल में 108 या 112 पर कॉल करें।",
  kn: "ಸಾಂಪ್ರದಾಯಿಕ ಜ್ಞಾನ, ಮಾಹಿತಿಗಾಗಿ ಮಾತ್ರ. ಇದು ವೈದ್ಯಕೀಯ ಸಲಹೆಯಲ್ಲ. ತುರ್ತು ಸಂದರ್ಭದಲ್ಲಿ 108 ಅಥವಾ 112 ಗೆ ಕರೆ ಮಾಡಿ.",
};
const START_OVER = ["Start over", "फिर से शुरू करें", "ಮತ್ತೆ ಪ್ರಾರಂಭಿಸಿ"];

function newSessionId(): string {
  const c: any = typeof crypto !== "undefined" ? crypto : null;
  if (c?.randomUUID) return c.randomUUID();
  return `s-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

function PlantView({ plant }: { plant: PlantCard }) {
  const { t } = useI18n();
  return (
    <div className={`sign-card hc-plant hc-${plant.kind}`}>
      <div className="sign-head plant-name">
        <b>{plant.name}</b>
        {plant.common_missing && <span className="tiny muted"> · {plant.common_missing}</span>}
      </div>
      {plant.cautions.length > 0 && (
        <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
          {plant.cautions.map((c) => (
            <span key={c.key} className={`badge ${c.key === "endangered" ? "badge-amber" : "badge-red"}`}>
              ⚠ {c.label}
            </span>
          ))}
        </div>
      )}
      {plant.kind === "remedy" ? (
        <>
          {plant.topical && plant.stop_if && (
            <div className="banner banner-warn small hc-stop" role="note">
              <b>⚠ {plant.stop_label}:</b> {plant.stop_if}
            </div>
          )}
          <div className="small hc-how">
            <b>{plant.how_label}</b>
            <p>{plant.how}</p>
          </div>
          {!plant.topical && plant.stop_if && (
            <p className="small hc-caution">
              ⚠ <b>{plant.stop_label}:</b> {plant.stop_if}
            </p>
          )}
          <p className="tiny muted">{plant.prep_note}</p>
        </>
      ) : (
        <>
          <p className="small">{plant.line}</p>
          <p className="small hc-vaidya">{plant.vaidya}</p>
        </>
      )}
      {plant.parts.length > 0 && (
        <p className="tiny muted">
          {t("Part used")}: {plant.parts.join(", ")}
        </p>
      )}
      {plant.caution_note && <p className="tiny hc-caution">⚠ {plant.caution_note}</p>}
      {(plant.also_called ?? []).length > 0 && (
        <p className="tiny muted plant-also">
          {t("Also called")}: {(plant.also_called ?? []).join(", ")}
        </p>
      )}
    </div>
  );
}

function HomeCardView({ card }: { card: HomeCard }) {
  return (
    <div className="sign-card hc-home">
      <b>
        {card.kind === "drink" ? "💧" : "🏠"} {card.title}
      </b>
      {card.note && <p className="tiny hc-caution">{card.note}</p>}
      <p className="small">{card.text}</p>
      <p className="tiny muted">{card.source}</p>
    </div>
  );
}

export default function HealthChat() {
  const { t, lang } = useI18n() as any;
  const language: string = LANGS.includes(lang) ? lang : "en";
  const [sessionId, setSessionId] = useState(newSessionId);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (turns.length) endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns, busy]);

  const startOver = async () => {
    const old = sessionId;
    setTurns([]);
    setInput("");
    setError(null);
    setSessionId(newSessionId());
    try {
      await api.healthChatReset({ session_id: old, language });
    } catch {
      /* the old session also expires by itself after 30 minutes */
    }
  };

  const ask = async (text: string, action?: Action) => {
    setError(null);
    setBusy(true);
    try {
      const res: Reply = await api.healthChat({ session_id: sessionId, message: text, language, action });
      setTurns((prev) => [
        ...prev,
        {
          role: "assistant",
          stage: res.stage,
          reply: res.reply,
          question: res.question ?? null,
          quick_replies: res.quick_replies ?? [],
          plants: res.plants ?? [],
          notes: res.notes ?? [],
          emergency: res.emergency ?? null,
          excluded: res.excluded ?? [],
          details: res.details ?? null,
          escalation: res.escalation ?? null,
          home_care: res.home_care ?? [],
          checked: res.checked ?? "",
          footer: res.footer ?? "",
        },
      ]);
    } catch (err: any) {
      setError(err?.detail || t("The health assistant could not answer. Try again."));
    } finally {
      setBusy(false);
    }
  };

  const send = async (raw: string) => {
    const text = raw.trim();
    if (!text || busy) return;
    if (START_OVER.includes(text)) {
      void startOver();
      return;
    }
    setTurns((prev) => [...prev, { role: "user", text }]);
    setInput("");
    await ask(text);
  };

  /* "Change" on a details chip: the server asks that question again and
     re-runs every filter once it is answered. */
  const change = (action: Action) => {
    if (busy) return;
    void ask("", action);
  };

  const last = [...turns].reverse().find((x) => x.role === "assistant") as (Reply & { role: "assistant" }) | undefined;
  const withDetails = [...turns]
    .reverse()
    .find((x): x is Reply & { role: "assistant" } => x.role === "assistant" && !!x.details && !x.emergency);
  const details: Details | undefined = withDetails?.details ?? undefined;

  return (
    <div className="chat hc">
      <div className="row-between hc-head">
        <div>
          <b>🩺 {t("Health assistant")}</b>
          <div className="tiny muted">{t("For people's health only. Separate from the folk-sign chat.")}</div>
        </div>
        <button type="button" className="btn btn-ghost" onClick={() => void startOver()} disabled={busy}>
          ↺ {t("Start over")}
        </button>
      </div>

      <div className="chat-list" aria-live="polite">
        <div className="chat-msg assistant">
          <div className="chat-bubble">{OPENING[language]}</div>
        </div>
        {turns.map((turn, i) =>
          turn.role === "user" ? (
            <div key={i} className="chat-msg user">
              <div className="chat-bubble">{turn.text}</div>
            </div>
          ) : (
            <div key={i} className="chat-msg assistant">
              {turn.emergency ? (
                <div className="banner banner-error hc-emergency" role="alert">
                  <strong>{turn.reply}</strong>
                  <div className="row" style={{ gap: 8, marginTop: 8, flexWrap: "wrap" }}>
                    {turn.emergency.numbers.map((n) => (
                      <a key={n} className="btn btn-danger" href={`tel:${n}`}>
                        📞 {n}
                      </a>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="chat-bubble">{turn.reply}</div>
              )}
              {turn.escalation && (
                <div className="row hc-call" style={{ gap: 8, flexWrap: "wrap" }}>
                  {turn.escalation.numbers.map((n) => (
                    <a
                      key={n}
                      className={`btn ${turn.escalation?.kind === "red_flag" ? "btn-danger" : "btn-ghost"} btn-sm`}
                      href={`tel:${n}`}
                    >
                      📞 {n}
                    </a>
                  ))}
                </div>
              )}
              {turn.home_care.map((c) => (
                <HomeCardView key={c.id} card={c} />
              ))}
              {turn.plants.map((p) => (
                <PlantView key={p.id} plant={p} />
              ))}
              {turn.excluded.length > 0 && (
                <ul className="hc-notes hc-excluded small">
                  {turn.excluded.map((n, k) => (
                    <li key={k}>{n}</li>
                  ))}
                </ul>
              )}
              {turn.notes.length > 0 && (
                <ul className="hc-notes small">
                  {turn.notes.map((n, k) => (
                    <li key={k}>{n}</li>
                  ))}
                </ul>
              )}
              {turn.checked && <p className="small muted hc-checked">{turn.checked}</p>}
              {turn.footer && <p className="tiny muted hc-answer-footer">{turn.footer}</p>}
            </div>
          ),
        )}
        {busy && (
          <div className="chat-msg assistant">
            <div className="chat-bubble">
              <span className="chat-typing" aria-hidden="true">
                <span />
                <span />
                <span />
              </span>
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      {details && (details.medicines || details.allergies || details.aid) && (
        <div className="hc-details row" aria-label={t("Change an answer")}>
          {details.medicines && (
            <button type="button" className="btn-link tiny" disabled={busy} onClick={() => change("edit_medicines")}>
              {t("Change medicines")}
            </button>
          )}
          {details.allergies && (
            <button type="button" className="btn-link tiny" disabled={busy} onClick={() => change("edit_allergies")}>
              {t("Change allergies")}
            </button>
          )}
          {details.aid && (
            <button type="button" className="btn-link tiny" disabled={busy} onClick={() => change("edit_aid")}>
              {t("Change help nearby")}
            </button>
          )}
        </div>
      )}

      {last && last.quick_replies.length > 0 && (
        <div className="chat-related">
          {last.quick_replies.map((q) => (
            <button key={q} type="button" className="rm-chip" disabled={busy} onClick={() => void send(q)}>
              {q}
            </button>
          ))}
        </div>
      )}

      {error && (
        <div className="banner banner-error small" role="alert">
          {error}
        </div>
      )}

      <form
        className="chat-input"
        onSubmit={(e) => {
          e.preventDefault();
          void send(input);
        }}
      >
        <input
          className="input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={t("Describe the problem, or answer the question…")}
          aria-label={t("Message")}
          maxLength={1000}
        />
        <button type="submit" className="btn btn-lime" disabled={busy || !input.trim()}>
          {t("Send")}
        </button>
      </form>
      {!turns.some((x) => x.role === "assistant" && !!x.footer) && (
        <div className="hc-footer small" role="note">
          {FOOTER[language]}
        </div>
      )}
    </div>
  );
}
