/**
 * Voice typing (speech to text) and reading aloud (text to speech) with the
 * browser's own Web Speech API. No paid service, no API key, no recording
 * library: audio never leaves the browser through our code and is never
 * stored. Only the recognised text is handed back to the caller.
 *
 * Kept separate from any one chat so the Health assistant can reuse it later.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { SPEECH_LOCALE } from "./i18n";

export type VoiceLang = "en" | "hi" | "kn" | "mr";

export const VOICE_LANGS: { code: VoiceLang; label: string }[] = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिन्दी" },
  { code: "kn", label: "ಕನ್ನಡ" },
  { code: "mr", label: "मराठी" },
];

const STORAGE_KEY = "folksense.chatLanguage";

export function isVoiceLang(x: unknown): x is VoiceLang {
  return x === "en" || x === "hi" || x === "kn" || x === "mr";
}

/** The saved chat / voice language, else the app's language, else English. */
export function loadChatLang(fallback?: string): VoiceLang {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (isVoiceLang(saved)) return saved;
  } catch {
    /* storage blocked: use the fallback */
  }
  return isVoiceLang(fallback) ? fallback : "en";
}

export function saveChatLang(lang: VoiceLang): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    /* not saved; the choice still applies for this visit */
  }
}

export const localeFor = (lang: VoiceLang): string => SPEECH_LOCALE[lang] ?? "en-IN";

/* ------------------------------------------------------------------ texts -- */

type VoiceText =
  | "mic_start"
  | "mic_stop"
  | "listening"
  | "denied"
  | "no_speech"
  | "network"
  | "unsupported"
  | "speak"
  | "stop_speaking"
  | "no_tts"
  | "language";

const TEXT: Record<VoiceText, Record<VoiceLang, string>> = {
  mic_start: { en: "Speak your message", hi: "बोलकर लिखें", kn: "ಮಾತನಾಡಿ ಬರೆಯಿರಿ", mr: "बोलून लिहा" },
  mic_stop: { en: "Stop listening", hi: "सुनना बंद करें", kn: "ಕೇಳುವುದನ್ನು ನಿಲ್ಲಿಸಿ", mr: "ऐकणं थांबवा" },
  listening: { en: "Listening… tap the mic to stop", hi: "सुन रहा हूँ… रोकने के लिए माइक दबाएँ", kn: "ಕೇಳುತ್ತಿದ್ದೇನೆ… ನಿಲ್ಲಿಸಲು ಮೈಕ್ ಒತ್ತಿ", mr: "ऐकत आहे… थांबवण्यासाठी माइक दाबा" },
  denied: {
    en: "Microphone access is blocked. Tap the lock icon next to the web address, allow the microphone, then try again.",
    hi: "माइक्रोफ़ोन की अनुमति बंद है। वेब पते के पास ताले वाले निशान पर टैप करें, माइक्रोफ़ोन की अनुमति दें, फिर दोबारा कोशिश करें।",
    kn: "ಮೈಕ್ರೊಫೋನ್ ಅನುಮತಿ ನಿರ್ಬಂಧಿಸಲಾಗಿದೆ. ವೆಬ್ ವಿಳಾಸದ ಪಕ್ಕದ ಬೀಗದ ಗುರುತನ್ನು ಒತ್ತಿ, ಮೈಕ್ರೊಫೋನ್ ಅನುಮತಿಸಿ, ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
    mr: "मायक्रोफोनची परवानगी बंद आहे. वेब पत्त्याजवळील कुलपाच्या चिन्हावर टॅप करा, मायक्रोफोनला परवानगी द्या आणि पुन्हा प्रयत्न करा.",
  },
  no_speech: {
    en: "I didn't hear anything. Tap the mic and speak again.",
    hi: "मुझे कुछ सुनाई नहीं दिया। माइक दबाकर फिर से बोलें।",
    kn: "ನನಗೆ ಏನೂ ಕೇಳಿಸಲಿಲ್ಲ. ಮೈಕ್ ಒತ್ತಿ ಮತ್ತೆ ಮಾತನಾಡಿ.",
    mr: "मला काहीच ऐकू आलं नाही. माइक दाबून पुन्हा बोला.",
  },
  network: {
    en: "Voice typing needs an internet connection. Please type, or try again when you are online.",
    hi: "बोलकर लिखने के लिए इंटरनेट चाहिए। कृपया टाइप करें, या इंटरनेट मिलने पर फिर कोशिश करें।",
    kn: "ಮಾತನಾಡಿ ಬರೆಯಲು ಇಂಟರ್ನೆಟ್ ಬೇಕು. ದಯವಿಟ್ಟು ಟೈಪ್ ಮಾಡಿ, ಅಥವಾ ಇಂಟರ್ನೆಟ್ ಸಿಕ್ಕಾಗ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
    mr: "बोलून लिहिण्यासाठी इंटरनेट लागतं. कृपया टाइप करा, किंवा इंटरनेट मिळाल्यावर पुन्हा प्रयत्न करा.",
  },
  unsupported: {
    en: "Voice input is not supported in this browser, please use Chrome or Edge.",
    hi: "इस ब्राउज़र में बोलकर लिखना उपलब्ध नहीं है, कृपया Chrome या Edge इस्तेमाल करें।",
    kn: "ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಧ್ವನಿ ಇನ್‌ಪುಟ್ ಬೆಂಬಲಿತವಿಲ್ಲ, ದಯವಿಟ್ಟು Chrome ಅಥವಾ Edge ಬಳಸಿ.",
    mr: "या ब्राउझरमध्ये बोलून लिहिता येत नाही, कृपया Chrome किंवा Edge वापरा.",
  },
  speak: { en: "Read this answer aloud", hi: "यह जवाब सुनें", kn: "ಈ ಉತ್ತರವನ್ನು ಕೇಳಿ", mr: "हे उत्तर ऐका" },
  stop_speaking: { en: "Stop reading aloud", hi: "पढ़ना बंद करें", kn: "ಓದುವುದನ್ನು ನಿಲ್ಲಿಸಿ", mr: "वाचन थांबवा" },
  no_tts: {
    en: "Reading aloud is not available for this language on this device.",
    hi: "इस डिवाइस पर इस भाषा में पढ़कर सुनाना उपलब्ध नहीं है।",
    kn: "ಈ ಸಾಧನದಲ್ಲಿ ಈ ಭಾಷೆಯಲ್ಲಿ ಓದಿ ಹೇಳುವುದು ಲಭ್ಯವಿಲ್ಲ.",
    mr: "या डिव्हाइसवर या भाषेत वाचून दाखवणं उपलब्ध नाही.",
  },
  language: { en: "Chat and voice language", hi: "बातचीत और आवाज़ की भाषा", kn: "ಸಂಭಾಷಣೆ ಮತ್ತು ಧ್ವನಿಯ ಭಾಷೆ", mr: "संवाद आणि आवाजाची भाषा" },
};

export const voiceText = (key: VoiceText, lang: VoiceLang): string => TEXT[key][lang] ?? TEXT[key].en;

/* --------------------------------------------------------- speech to text -- */

type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onresult: ((e: any) => void) | null;
  onerror: ((e: any) => void) | null;
  onend: (() => void) | null;
};

function recognitionCtor(): (new () => Recognition) | null {
  if (typeof window === "undefined") return null;
  const w = window as any;
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

export const speechInputSupported = (): boolean => recognitionCtor() !== null;

export type VoiceError = "denied" | "no_speech" | "network" | "unsupported" | null;

/**
 * Tap-to-start / tap-to-stop dictation. `onText` receives the full input text
 * (what was already typed + what is being heard, partial results included).
 * Nothing is sent anywhere: the caller decides when to send.
 */
export function useSpeechInput(lang: VoiceLang, onText: (text: string) => void) {
  const supported = speechInputSupported();
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<VoiceError>(null);
  const rec = useRef<Recognition | null>(null);
  const onTextRef = useRef(onText);
  onTextRef.current = onText;

  const stop = useCallback(() => {
    rec.current?.stop();
  }, []);

  const start = useCallback(
    (baseText: string) => {
      const Ctor = recognitionCtor();
      if (!Ctor) {
        setError("unsupported");
        return;
      }
      rec.current?.abort();
      const r = new Ctor();
      r.lang = localeFor(lang);
      r.continuous = true;
      r.interimResults = true;
      r.maxAlternatives = 1;
      const base = baseText.trim();
      let heardAnything = false;
      r.onresult = (e: any) => {
        let said = "";
        for (let i = 0; i < e.results.length; i += 1) said += e.results[i][0]?.transcript ?? "";
        said = said.replace(/\s+/g, " ").trim();
        if (said) heardAnything = true;
        onTextRef.current(base && said ? `${base} ${said}` : base || said);
      };
      r.onerror = (e: any) => {
        const code = String(e?.error || "");
        if (code === "not-allowed" || code === "service-not-allowed" || code === "audio-capture") setError("denied");
        else if (code === "no-speech") setError("no_speech");
        else if (code === "network") setError("network");
        /* "aborted": the person stopped it; no message */
      };
      r.onend = () => {
        setListening(false);
        if (rec.current === r) rec.current = null;
        if (!heardAnything) setError((prev) => prev ?? "no_speech");
      };
      setError(null);
      rec.current = r;
      try {
        r.start();
        setListening(true);
      } catch {
        rec.current = null;
        setListening(false);
      }
    },
    [lang],
  );

  // a new language or leaving the page stops listening
  useEffect(() => () => rec.current?.abort(), [lang]);

  return { supported, listening, error, clearError: () => setError(null), start, stop };
}

/* --------------------------------------------------------- text to speech -- */

const URL_RX = /(https?:\/\/|www\.)\S+/gi;

/** Text fit for reading aloud: no web addresses, no emoji or symbols. */
export function speakableText(text: string): string {
  return (text || "")
    .replace(URL_RX, " ")
    .replace(/[\p{Extended_Pictographic}‍️]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function synth(): SpeechSynthesis | null {
  return typeof window !== "undefined" && "speechSynthesis" in window ? window.speechSynthesis : null;
}

function pickVoice(voices: SpeechSynthesisVoice[], lang: VoiceLang): SpeechSynthesisVoice | null {
  const locale = localeFor(lang).toLowerCase();
  const base = locale.split("-")[0];
  return (
    voices.find((v) => v.lang.toLowerCase().replace("_", "-") === locale) ||
    voices.find((v) => v.lang.toLowerCase().startsWith(`${base}-`) || v.lang.toLowerCase() === base) ||
    null
  );
}

/**
 * Read answers aloud. `canSpeak` is false when the browser has no voice for
 * the language (the caller hides the button and shows the note once).
 * Reading stops on `stop()`, on a new language and when the page is left.
 */
export function useSpeechOutput(lang: VoiceLang) {
  const s = synth();
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>(() => s?.getVoices() ?? []);
  const [speakingId, setSpeakingId] = useState<string | null>(null);

  useEffect(() => {
    if (!s) return;
    const load = () => setVoices(s.getVoices());
    load();
    s.addEventListener?.("voiceschanged", load);
    return () => s.removeEventListener?.("voiceschanged", load);
  }, [s]);

  const stop = useCallback(() => {
    synth()?.cancel();
    setSpeakingId(null);
  }, []);

  useEffect(() => {
    const leave = () => synth()?.cancel();
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      leave();
    };
  }, []);

  useEffect(() => stop, [lang, stop]);

  const voice = pickVoice(voices, lang);
  // voices load late in some browsers: undecided until the list arrives
  const voicesKnown = voices.length > 0;

  const speak = useCallback(
    (id: string, text: string) => {
      const engine = synth();
      const clean = speakableText(text);
      if (!engine || !voice || !clean) return;
      engine.cancel();
      const u = new SpeechSynthesisUtterance(clean);
      u.voice = voice;
      u.lang = voice.lang;
      u.rate = 0.95;
      u.onend = () => setSpeakingId((cur) => (cur === id ? null : cur));
      u.onerror = () => setSpeakingId((cur) => (cur === id ? null : cur));
      setSpeakingId(id);
      engine.speak(u);
    },
    [voice],
  );

  const toggle = useCallback(
    (id: string, text: string) => {
      if (speakingId === id) stop();
      else speak(id, text);
    },
    [speakingId, speak, stop],
  );

  return { supported: !!s, canSpeak: !!s && !!voice, voicesKnown, speakingId, speak, stop, toggle };
}
