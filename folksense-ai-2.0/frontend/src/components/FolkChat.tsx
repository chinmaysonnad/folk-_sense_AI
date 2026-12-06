import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { OBSERVATIONS_CHANGED } from "./SignObservations";
import api from "../lib/api";
import { LanguageContext, translate, useI18n } from "../lib/i18n";
import {
  VOICE_LANGS,
  type VoiceLang,
  isVoiceLang,
  loadChatLang,
  saveChatLang,
  useSpeechInput,
  useSpeechOutput,
  voiceText,
} from "../lib/voice";

type Chart = {
  label: string;
  place: string;
  years: string;
  months: { month: string; percent: number | null }[];
  peak_months: string[];
  current_month: string;
  source: string;
};

type SignCard = {
  code: string;
  name: string;
  local_name: string;
  kind?: string;
  readings: { type: string; text: string }[];
  science?: {
    support: string;
    note: string;
    origin: string;
    label: string;
    sources: { title: string; url: string }[];
  };
  source_paper?: { cited_work: string | null; explanation: string | null; label: string } | null;
  group?: {
    count: number;
    label: string;
    also: { code: string; name: string; meaning: string; proverb_text: string | null; cited_work: string | null }[];
  } | null;
  weather: { verdict: string; text: string; numbers?: string; window?: string };
  reliability: { measured: boolean; text: string };
  conflict_note?: string;
  conflict_kind?: string;
  period_note?: string;
  related?: { code: string; name: string }[];
  legend?: {
    proverb_text: string | null;
    meaning_en: string;
    meaning_local: string;
    time_scale: string;
    category: string;
    source: string;
    status: string;
    record_type?: string;
    lead_time?: string | null;
  } | null;
};

type Pending = { question: string; sign_codes: string[]; topic: string; pair?: string };

type Turn = {
  role: "user" | "assistant";
  text: string;
  kind?: string;
  topic?: string;
  signs?: SignCard[];
  signs_repeat?: boolean;
  bottom_line?: string;
  pending?: Pending | null;
  related?: { code: string; name: string }[];
  follow_up?: string;
  notice?: string;
  folk?: { name: string; how: string; evidence: string }[];
  prevention?: string[];
  actions?: string[];
  chart?: Chart | null;
  tier?: string;
  label?: string;
  label_text?: string;
  weather_now?: { text: string; stale?: boolean } | null;
  weather_comment?: string;
  sources?: { title: string; url: string }[];
  footer?: string;
  /* the observation saved for this turn (sent back with an answer to its question) */
  observation_id?: string | null;
};

/* Answer badge colours: green = our folk collection, amber = found online,
   blue = weather science (not a folk sign), grey = no evidence / unreachable. */
const LABEL_TONE: Record<string, string> = {
  IN_FOLK_COLLECTION: "badge-green",
  CROP_PROBLEM: "badge-green",
  FOLK_SIGN_FOUND_ONLINE: "badge-amber",
  NOT_A_FOLK_SIGN: "badge-blue",
  NO_EVIDENCE: "badge-gray",
  SOURCES_UNREACHABLE: "badge-gray",
};

/* Science support badge: strong = green, partial = amber, none / unknown = grey. */
const SUPPORT: Record<string, { label: string; tone: string }> = {
  strong: { label: "Strong support", tone: "badge-green" },
  partial: { label: "Partial support", tone: "badge-amber" },
  none: { label: "No evidence found", tone: "badge-gray" },
  unknown: { label: "Not checked yet", tone: "badge-gray" },
};

const READING_LABEL: Record<string, string> = {
  rain: "🌧 Rain sign",
  heavy_rain: "⛈ Heavy-rain sign",
  yield: "🌾 Harvest sign",
  dry: "☀ Dry-spell sign",
  heat: "🌡 Heat sign",
  pest: "🐛 Pest sign",
  season: "📅 Season sign",
};

const VERDICT: Record<string, { label: string; tone: string }> = {
  agrees: { label: "Forecast agrees", tone: "badge-green" },
  disagrees: { label: "Forecast does not agree", tone: "badge-amber" },
  partly: { label: "Forecast partly agrees", tone: "badge-amber" },
  seasonal: { label: "Long-range belief", tone: "badge-gray" },
  unclear: { label: "Cannot compare", tone: "badge-gray" },
  not_applicable: { label: "Not a weather sign", tone: "badge-gray" },
};

const GREETING: Record<string, string> = {
  en: "Namaste! Tell me what you noticed in nature — birds, animals, insects, clouds, wind or trees — or on your crop. I'll tell you what folk tradition reads from it, whether your forecast agrees, how reliable the sign has been, and what to do.",
  hi: "नमस्ते! प्रकृति में आपने क्या देखा — पक्षी, जानवर, कीड़े, बादल, हवा या पेड़ — या फसल पर कुछ, बताइए। मैं बताऊँगा कि लोक परंपरा इसका क्या अर्थ मानती है, आपका मौसम पूर्वानुमान सहमत है या नहीं, और क्या करें।",
  kn: "ನಮಸ್ಕಾರ! ಪ್ರಕೃತಿಯಲ್ಲಿ ನೀವು ಏನು ಗಮನಿಸಿದಿರಿ — ಹಕ್ಕಿ, ಪ್ರಾಣಿ, ಕೀಟ, ಮೋಡ, ಗಾಳಿ ಅಥವಾ ಮರ — ಹೇಳಿ. ಜನಪದ ಪರಂಪರೆ ಅದನ್ನು ಹೇಗೆ ಓದುತ್ತದೆ, ಹವಾಮಾನ ಮುನ್ಸೂಚನೆ ಒಪ್ಪುತ್ತದೆಯೇ, ಮತ್ತು ಏನು ಮಾಡಬೇಕು ಎಂದು ಹೇಳುತ್ತೇನೆ.",
  mr: "नमस्कार! निसर्गात तुम्ही काय पाहिलं — पक्षी, प्राणी, कीटक, ढग, वारा किंवा झाडं — सांगा. लोकपरंपरा त्याचा काय अर्थ लावते, हवामान अंदाज सहमत आहे का, आणि काय करावं ते सांगेन.",
};

function SignView({ sign }: { sign: SignCard }) {
  const { t } = useI18n();
  const v = VERDICT[sign.weather.verdict] ?? VERDICT.unclear;
  const hasPest = sign.readings.some((r) => r.type === "pest");
  return (
    <div className="sign-card">
      <div className="sign-head">
        <b>{sign.name}</b>
        {sign.local_name && <span className="tiny muted">{sign.local_name}</span>}
      </div>
      {sign.conflict_note && sign.conflict_kind !== "missing_text" && sign.conflict_kind !== "ask_which" && (
        <div className="sign-conflict small" role="note">
          {sign.conflict_kind === "unconfirmed" ? (
            <>
              ❔ {t("Unconfirmed detail:")} {sign.conflict_note} {t("Please check with an elder in your village.")}
            </>
          ) : (
            <>
              ⚖ {t("The traditional sayings disagree:")} {sign.conflict_note}
            </>
          )}
        </div>
      )}
      <section>
        <h5>📜 {t("Folk reading")}</h5>
        {sign.legend ? (
          <>
            {sign.legend.record_type === "observation" ? (
              <p className="tiny muted">{t("Recorded observation from a published study (no proverb).")}</p>
            ) : sign.legend.proverb_text ? (
              <blockquote className="sign-proverb">“{sign.legend.proverb_text}”</blockquote>
            ) : (
              <p className="tiny muted">{t("The original wording of this saying is not recorded yet.")}</p>
            )}
            <p className="small">
              <span className="sign-tag">{t(READING_LABEL[sign.readings[0]?.type] ?? "Meaning")}</span>{" "}
              {sign.legend.meaning_local || sign.legend.meaning_en}
            </p>
            <p className="tiny muted">
              {sign.legend.time_scale === "seasonal" ? t("Long-range (seasonal) saying") : t("Short-term saying")} ·{" "}
              {t("Source")}: {t(sign.legend.source)}
              {sign.legend.lead_time && (
                <>
                  {" · "}
                  {t("Lead time")}: {sign.legend.lead_time}
                </>
              )}
            </p>
          </>
        ) : (
          sign.readings.map((r, k) => (
            <p key={k} className="small">
              <span className="sign-tag">{t(READING_LABEL[r.type] ?? r.type)}</span> {r.text}
            </p>
          ))
        )}
        {sign.period_note && <p className="tiny muted">📅 {sign.period_note}</p>}
        {sign.group && (
          <details className="tiny">
            <summary>
              <span className="badge badge-gray">{t("Recorded in several sources")} ({sign.group.count})</span>
            </summary>
            <ul className="muted">
              {sign.group.also.map((a) => (
                <li key={a.code}>
                  {a.name}: {a.meaning}
                  {a.cited_work && <> ({a.cited_work})</>}
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>
      {sign.science && (
        <section>
          <h5>
            🔬 {t("Why it might work")}{" "}
            <span className={`badge ${(SUPPORT[sign.science.support] ?? SUPPORT.unknown).tone}`}>
              {t((SUPPORT[sign.science.support] ?? SUPPORT.unknown).label)}
            </span>
          </h5>
          {sign.science.note && <p className="small">{sign.science.note}</p>}
          <p className="tiny muted">
            {t(sign.science.label)}
            {sign.science.sources.length > 0 && (
              <>
                {" · "}
                {sign.science.sources.map((src, k) => (
                  <span key={k}>
                    {k > 0 && ", "}
                    <a href={src.url} target="_blank" rel="noopener noreferrer nofollow">
                      {src.title || src.url}
                    </a>
                  </span>
                ))}
              </>
            )}
          </p>
        </section>
      )}
      {sign.source_paper && (
        <section>
          <h5>📄 {t("Explanation given in the source paper (not independently verified)")}</h5>
          {sign.source_paper.explanation && <p className="small">{sign.source_paper.explanation}</p>}
          {sign.source_paper.cited_work && (
            <p className="tiny muted">
              {t("Cited work")}: {sign.source_paper.cited_work}
            </p>
          )}
        </section>
      )}
      <section>
        <h5>
          🌦 {t("What your weather data says now")} <span className={`badge ${v.tone}`}>{t(v.label)}</span>
        </h5>
        {sign.weather.numbers && <p className="small">{sign.weather.numbers}</p>}
        <p className="small">{sign.weather.text}</p>
      </section>
      <section>
        <h5>
          📊 {t("Reliability")}{" "}
          <span className={`badge ${sign.reliability.measured ? "badge-green" : "badge-gray"}`}>
            {sign.reliability.measured ? t("Measured") : t("Traditional belief")}
          </span>
        </h5>
        <p className="small">{sign.reliability.text}</p>
      </section>
      {(sign.related?.length ?? 0) > 0 && (
        <p className="tiny muted">
          🔗 {t("Related sayings")}: {sign.related!.map((r) => r.name).join(" · ")}
        </p>
      )}
      {hasPest && (
        <Link className="btn btn-sm" to="/remedies">
          🌿 {t("Pest remedies")}
        </Link>
      )}
    </div>
  );
}

function RiskChart({ chart }: { chart: Chart }) {
  const { t } = useI18n();
  const max = Math.max(10, ...chart.months.map((m) => m.percent ?? 0));
  return (
    <figure className="risk-chart">
      <figcaption>
        <b>{t("When it usually occurs")}</b>
        <span className="tiny muted">
          {chart.label} · {chart.place} · {chart.years}
        </span>
      </figcaption>
      <div className="risk-bars" role="img" aria-label={`${chart.label}: ${chart.months.map((m) => `${m.month} ${m.percent ?? "no data"}%`).join(", ")}`}>
        {chart.months.map((m) => {
          const pct = m.percent ?? 0;
          const peak = chart.peak_months.includes(m.month);
          const now = m.month === chart.current_month;
          return (
            <div key={m.month} className={`risk-col${peak ? " peak" : ""}${now ? " now" : ""}`} title={`${m.month}: ${m.percent ?? "—"}% of days`}>
              <span className="risk-val">{m.percent === null ? "—" : `${m.percent}%`}</span>
              <div className="risk-track">
                <i style={{ height: `${(pct / max) * 100}%` }} />
              </div>
              <span className="risk-month">{m.month}</span>
            </div>
          );
        })}
      </div>
      <div className="tiny muted">
        {t("Share of days in each month, from measured weather.")} {t("Highest risk")}: {chart.peak_months.join(", ")} · {t("Source")}: {chart.source}
      </div>
    </figure>
  );
}

/* FolkSense chatbot: replies, prevention, actions and a monthly risk chart. */
/* The chat language comes from the picker next to the mic (saved on this
   device). Replies, card labels and voice all use it; the rest of the app keeps
   its own language. */
export default function FolkChat({ farmerId, language: appLanguage }: { farmerId: string; language: string }) {
  const app = useI18n();
  const [language, setLanguage] = useState<VoiceLang>(() => loadChatLang(appLanguage));
  const i18n = useMemo(
    () => ({ ...app, lang: language, t: (text: string, vars?: Record<string, string | number>) => translate(language, text, vars) }),
    [app, language],
  );
  return (
    <LanguageContext.Provider value={i18n}>
      <ChatBody farmerId={farmerId} language={language} setLanguage={setLanguage} />
    </LanguageContext.Provider>
  );
}

function ChatBody({
  farmerId,
  language,
  setLanguage,
}: {
  farmerId: string;
  language: VoiceLang;
  setLanguage: (l: VoiceLang) => void;
}) {
  const { t } = useI18n();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const first = useRef(true);
  const mic = useSpeechInput(language, setInput);
  const voice = useSpeechOutput(language);
  // "Reading aloud is not available" is shown once per language, on the first answer
  const [ttsNote, setTtsNote] = useState<{ lang: VoiceLang; turn: number } | null>(null);
  const ttsNoted = useRef<Set<VoiceLang>>(new Set());

  const pickLanguage = (code: string) => {
    if (!isVoiceLang(code)) return;
    if (mic.listening) mic.stop();
    voice.stop();
    mic.clearError();
    saveChatLang(code);
    setLanguage(code);
  };

  const toggleMic = () => {
    if (mic.listening) mic.stop();
    else {
      voice.stop();
      mic.start(input);
    }
  };

  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns, busy]);

  const send = async (raw: string) => {
    const text = raw.trim();
    if (!text || busy) return;
    if (mic.listening) mic.stop();
    voice.stop(); // a new message stops any answer being read aloud
    mic.clearError();
    const next: Turn[] = [...turns, { role: "user", text }];
    setTurns(next);
    setInput("");
    setError(null);
    setBusy(true);
    try {
      const res = await api.folkChat({
        farmer_id: farmerId,
        language,
        // the follow-up question goes back too, so the bot knows what "evening" answers
        // only the last 3 exchanges (for language); signs are never carried forward
        messages: next.slice(-6).map(({ role, text: tx, follow_up }) => ({
          role,
          text: role === "assistant" && follow_up ? `${tx}\n${follow_up}` : tx,
        })),
        // the clarifying question the bot left open last turn, if any, with the
        // observation it belongs to (an answer updates it instead of saving another)
        pending: (() => {
          const last = [...turns].reverse().find((x) => x.role === "assistant");
          if (!last?.pending) return null;
          return { ...last.pending, observation_id: last.observation_id ?? "" };
        })(),
      });
      setTurns([
        ...next,
        {
          role: "assistant",
          text: res.reply,
          kind: res.kind,
          topic: res.topic,
          signs: res.signs ?? [],
          signs_repeat: res.signs_repeat ?? false,
          bottom_line: res.bottom_line ?? "",
          pending: res.pending ?? null,
          related: res.related ?? [],
          follow_up: res.follow_up ?? "",
          notice: res.notice ?? "",
          folk: res.folk ?? [],
          prevention: res.prevention ?? [],
          actions: res.actions ?? [],
          chart: res.chart,
          tier: res.tier,
          label: res.label,
          label_text: res.label_text,
          weather_now: res.weather_now ?? null,
          weather_comment: res.weather_comment ?? "",
          sources: res.sources ?? [],
          footer: res.footer ?? "",
          observation_id: res.observation_id ?? null,
        },
      ]);
      // the search was saved on the server; an open Observations list reloads
      if (res.observation_id) window.dispatchEvent(new Event(OBSERVATIONS_CHANGED));
      if ((!voice.supported || voice.voicesKnown) && !voice.canSpeak && !ttsNoted.current.has(language)) {
        ttsNoted.current.add(language);
        setTtsNote({ lang: language, turn: next.length });
      }
    } catch (err: any) {
      setError(err?.detail || "The chatbot could not answer. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="chat">
      <div className="chat-list" aria-live="polite">
        <div className="chat-msg assistant">
          <div className="chat-bubble">{GREETING[language] ?? GREETING.en}</div>
        </div>
        {turns.map((turn, i) => (
          <div key={i} className={`chat-msg ${turn.role}`}>
            <div className="chat-bubble">
              {turn.label_text && (
                <div style={{ marginBottom: 6 }}>
                  <span className={`badge ${LABEL_TONE[turn.label ?? ""] ?? "badge-gray"}`}>{t(turn.label_text)}</span>
                </div>
              )}
              {turn.topic && <div className="chat-topic">{turn.topic}</div>}
              {turn.text}
              {turn.role === "assistant" && voice.canSpeak && turn.text && (
                <button
                  type="button"
                  className={`chat-voice-btn chat-speak${voice.speakingId === String(i) ? " speaking" : ""}`}
                  aria-label={voiceText(voice.speakingId === String(i) ? "stop_speaking" : "speak", language)}
                  title={voiceText(voice.speakingId === String(i) ? "stop_speaking" : "speak", language)}
                  aria-pressed={voice.speakingId === String(i)}
                  onClick={() => voice.toggle(String(i), turn.text)}
                >
                  {voice.speakingId === String(i) ? "⏹" : "🔊"}
                </button>
              )}
              {turn.bottom_line && language === "en" && (
                <div className="small" style={{ marginTop: 6 }}>
                  <b>{turn.bottom_line}</b>
                </div>
              )}
              {turn.notice && <div className="tiny muted" style={{ marginTop: 6 }}>{turn.notice}</div>}
            </div>
            {turn.signs_repeat
              ? (turn.signs?.length ?? 0) > 0 && (
                  <div className="tiny muted">
                    📜 {t("About")}: {turn.signs!.map((s) => s.name).join(" · ")}
                  </div>
                )
              : (turn.signs ?? []).map((s) => <SignView key={s.code} sign={s} />)}
            {turn.weather_now && (turn.signs?.length ?? 0) === 0 && (
              <div className="sign-card">
                <h5>🌦 {t("What your weather data says now")}</h5>
                <p className="small">{turn.weather_now.text}</p>
                {turn.weather_comment && <p className="small">{turn.weather_comment}</p>}
                {turn.weather_now.stale && <p className="tiny muted">{t("Live weather was unavailable; these are the last saved numbers.")}</p>}
              </div>
            )}
            {(turn.sources?.length ?? 0) > 0 && (
              <details className="sign-card">
                <summary className="small">
                  🔎 {t("Sources")} ({turn.sources!.length}) · {t("found online, not verified by our local data")}
                </summary>
                <ul className="small">
                  {turn.sources!.map((src, k) => (
                    <li key={k}>
                      <a href={src.url} target="_blank" rel="noopener noreferrer nofollow">
                        {src.title || src.url}
                      </a>
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {(turn.related?.length ?? 0) > 0 && (
              <div className="chat-related">
                <span className="tiny muted">{t("Related folk signs I know:")}</span>
                {turn.related!.map((r) => (
                  <button key={r.code} type="button" className="rm-chip" disabled={busy} onClick={() => void send(r.name)}>
                    {r.name}
                  </button>
                ))}
              </div>
            )}
            {(turn.folk?.length ?? 0) > 0 && (
              <div className="chat-folk">
                <h4>🌿 {t("Folk wisdom")}</h4>
                {turn.folk!.map((f, k) => (
                  <div key={k} className="chat-folk-item">
                    <div className="row-between" style={{ gap: 8 }}>
                      <b>{f.name}</b>
                      <span className={`badge ${f.evidence === "studied" ? "badge-green" : "badge-amber"}`}>
                        {f.evidence === "studied" ? t("Backed by studies") : t("Traditional")}
                      </span>
                    </div>
                    {f.how && <div className="small muted">{f.how}</div>}
                  </div>
                ))}
              </div>
            )}
            {turn.chart && <RiskChart chart={turn.chart} />}
            {((turn.prevention?.length ?? 0) > 0 || (turn.actions?.length ?? 0) > 0) && (
              <div className={`chat-advice${(turn.prevention?.length ?? 0) > 0 ? "" : " single"}`}>
                {(turn.prevention?.length ?? 0) > 0 && (
                  <section>
                    <h4>🛡 {t("Prevention")}</h4>
                    <ul>
                      {turn.prevention!.map((p, k) => (
                        <li key={k}>{p}</li>
                      ))}
                    </ul>
                  </section>
                )}
                {(turn.actions?.length ?? 0) > 0 && (
                  <section>
                    <h4>✅ {t("What to do now")}</h4>
                    <ol>
                      {turn.actions!.map((a, k) => (
                        <li key={k}>{a}</li>
                      ))}
                    </ol>
                  </section>
                )}
              </div>
            )}
            {turn.follow_up && <div className="chat-bubble chat-followup">❓ {turn.follow_up}</div>}
            {turn.footer && <div className="tiny muted">{turn.footer}</div>}
            {ttsNote && ttsNote.turn === i && ttsNote.lang === language && (
              <div className="tiny muted" role="note">
                {voiceText("no_tts", language)}
              </div>
            )}
          </div>
        ))}
        {busy && (
          <div className="chat-msg assistant">
            <div className="chat-bubble">
              <span className="chat-typing" aria-hidden="true">
                <span />
                <span />
                <span />
              </span>{" "}
              <span className="small muted">{t("Checking your weather data and sources...")}</span>
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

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
          placeholder={mic.listening ? voiceText("listening", language) : t("Describe your farm problem…")}
          aria-label={t("Message")}
          maxLength={1000}
          lang={language}
        />
        <select
          className="input chat-lang"
          value={language}
          onChange={(e) => pickLanguage(e.target.value)}
          aria-label={voiceText("language", language)}
          title={voiceText("language", language)}
        >
          {VOICE_LANGS.map((l) => (
            <option key={l.code} value={l.code}>
              {l.label}
            </option>
          ))}
        </select>
        {mic.supported && (
          <button
            type="button"
            className={`chat-voice-btn chat-mic${mic.listening ? " listening" : ""}`}
            onClick={toggleMic}
            aria-label={voiceText(mic.listening ? "mic_stop" : "mic_start", language)}
            title={voiceText(mic.listening ? "mic_stop" : "mic_start", language)}
            aria-pressed={mic.listening}
            disabled={busy}
          >
            🎤
          </button>
        )}
        <button type="submit" className="btn btn-lime" disabled={busy || !input.trim()}>
          {t("Send")}
        </button>
      </form>
      {mic.listening && (
        <div className="tiny muted chat-listening" aria-live="polite">
          {voiceText("listening", language)}
        </div>
      )}
      {!mic.supported && <div className="tiny muted">{voiceText("unsupported", language)}</div>}
      {mic.error && (
        <div className="banner banner-warn small" role="alert">
          {voiceText(mic.error, language)}
        </div>
      )}
      <div className="tiny muted">
        {t("Each answer says where it came from. Check with your Krishi Vigyan Kendra before using any chemical.")}
      </div>
    </div>
  );
}
