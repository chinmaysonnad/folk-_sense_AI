import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  Banner,
  Card,
  Field,
  Provenance,
  Spinner,
  useAsync,
  useToast,
} from "../components/ui";
import AdvisoryCard from "../components/AdvisoryCard";
import api from "../lib/api";
import { datetimeLocalValue, fmtDateTime, num } from "../lib/format";
import { LANGUAGE_OPTIONS, SPEECH_LOCALE, type Lang } from "../lib/i18n";
import { useStore } from "../lib/store";

type Step = "capture" | "confirm" | "saved";

export default function RecordObservation() {
  const { farmer, meta } = useStore();
  const toast = useToast();

  const options = useAsync(
    () =>
      Promise.all([api.catalogue(), api.farms(farmer.id), api.crops(farmer.id, "active")]).then(
        ([catalogue, farms, crops]) => ({
          indicators: catalogue.indicators,
          farms: farms.farms,
          crops: crops.crops,
        }),
      ),
    [farmer.id],
  );

  const [step, setStep] = useState<Step>("capture");
  const [mode, setMode] = useState<"voice" | "text">("voice");
  const [language, setLanguage] = useState<string>(farmer.language || "en");
  const [text, setText] = useState("");
  const [typedTranscript, setTypedTranscript] = useState("");
  const [liveTranscript, setLiveTranscript] = useState("");
  const [speechSupported, setSpeechSupported] = useState(true);
  const [recording, setRecording] = useState(false);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [audioRef, setAudioRef] = useState<string | null>(null);
  const [transcript, setTranscript] = useState("");
  const [originalText, setOriginalText] = useState("");
  const [draft, setDraft] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<any>(null);
  const [solution, setSolution] = useState<any>(null);
  const [solutionLoading, setSolutionLoading] = useState(false);
  const [solutionError, setSolutionError] = useState<string | null>(null);

  const [farmId, setFarmId] = useState("");
  const [cropId, setCropId] = useState("");
  const [observedAt, setObservedAt] = useState(datetimeLocalValue());
  const [consent, setConsent] = useState<boolean>(farmer.audio_consent ?? true);
  const [confirmed, setConfirmed] = useState(false);
  const [edited, setEdited] = useState<any>({});

  const recognitionRef = useRef<any>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const finalRef = useRef<string>("");

  const activeCrop = (options.data?.crops ?? []).find((c: any) => c.id === cropId);

  useEffect(() => {
    if (!farmId && options.data?.farms?.length) {
      setFarmId(options.data.farms[0].id);
    }
  }, [options.data?.farms, farmId]);

  useEffect(() => {
    setConsent(farmer.audio_consent ?? true);
    setLanguage(farmer.language || "en");
  }, [farmer.id]);

  const indicators = options.data?.indicators ?? [];
  const indicatorOptions = useMemo(
    () => indicators.filter((i: any) => i.code !== "unknown_sign"),
    [indicators],
  );

  const resetAll = () => {
    setStep("capture");
    setText("");
    setTypedTranscript("");
    setLiveTranscript("");
    setAudioBlob(null);
    setAudioRef(null);
    setTranscript("");
    setOriginalText("");
    setDraft(null);
    setSaved(null);
    setSolution(null);
    setSolutionError(null);
    setSolutionLoading(false);
    setConfirmed(false);
    setEdited({});
    setObservedAt(datetimeLocalValue());
    setError(null);
  };

  const startRecording = async () => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("This browser cannot record audio. Type your observation instead.");
      setMode("text");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        setAudioBlob(blob);
      };
      recorder.start();
      recorderRef.current = recorder;

      const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      if (SR) {
        finalRef.current = "";
        setLiveTranscript("");
        const recognition = new SR();
        recognition.lang = SPEECH_LOCALE[language as Lang] ?? "en-IN";
        recognition.interimResults = true;
        recognition.continuous = true;
        recognition.onresult = (event: any) => {
          let interim = "";
          for (let i = event.resultIndex; i < event.results.length; i += 1) {
            const result = event.results[i];
            if (result.isFinal) finalRef.current += `${result[0].transcript} `;
            else interim += result[0].transcript;
          }
          setLiveTranscript(`${finalRef.current}${interim}`.trim());
        };
        recognition.onerror = () => setSpeechSupported(false);
        recognition.start();
        recognitionRef.current = recognition;
        setSpeechSupported(true);
      } else {
        setSpeechSupported(false);
      }
      setRecording(true);
    } catch (err: any) {
      setError("Microphone permission was refused. You can type the observation instead.");
    }
  };

  const stopRecording = () => {
    try {
      recognitionRef.current?.stop();
    } catch {
      /* ignore */
    }
    try {
      recorderRef.current?.stop();
    } catch {
      /* ignore */
    }
    setRecording(false);
  };

  const processVoice = async () => {
    setError(null);
    const spoken = (liveTranscript || finalRef.current || typedTranscript).trim();
    setBusy(true);
    try {
      const form = new FormData();
      form.append("farmer_id", farmer.id);
      form.append("language", language);
      form.append("consent", consent ? "true" : "false");
      form.append("farm_id", farmId || "");
      form.append("crop_id", cropId || "");
      if (spoken) form.append("transcript", spoken);
      if (audioBlob) form.append("audio", audioBlob, "observation.webm");

      const res = await api.voice(form);
      setTranscript(res.transcript);
      setOriginalText(res.transcript);
      setAudioRef(res.audio_ref || null);
      setDraft(res.draft);
      setEdited({ ...res.draft });
      setConfirmed(false);
      setStep("confirm");
    } catch (err: any) {
      setError(err?.detail || "Could not process the recording");
    } finally {
      setBusy(false);
    }
  };

  const processText = async () => {
    setError(null);
    if (text.trim().length < 2) {
      setError("Please write what you observed.");
      return;
    }
    setBusy(true);
    try {
      const res = await api.interpret({ text: text.trim(), language });
      setTranscript(text.trim());
      setOriginalText(text.trim());
      setAudioRef(null);
      setDraft(res.draft);
      setEdited({ ...res.draft });
      setConfirmed(false);
      setStep("confirm");
    } catch (err: any) {
      setError(err?.detail || "Could not interpret the observation");
    } finally {
      setBusy(false);
    }
  };

  const chooseIndicator = (code: string) => {
    const option = indicators.find((i: any) => i.code === code);
    setEdited((prev: any) => ({
      ...prev,
      indicator_code: code,
      indicator_name: option?.name ?? prev.indicator_name,
      category: option?.category ?? prev.category,
      prediction_statement: option?.prediction_statement ?? prev.prediction_statement,
      prediction_window_hours: option?.window_hours ?? prev.prediction_window_hours,
      requires_pest_verification: option?.requires_pest_verification ?? false,
    }));
  };

  const loadSolution = async (observationId: string) => {
    setSolutionLoading(true);
    setSolutionError(null);
    try {
      const res = await api.advisory(observationId);
      setSolution(res);
    } catch (err: any) {
      setSolutionError(err?.detail || "Could not prepare a solution for this observation");
    } finally {
      setSolutionLoading(false);
    }
  };

  const save = async () => {
    setError(null);
    if (!confirmed) {
      setError("Please tick the box to confirm you reviewed the interpretation.");
      return;
    }
    setBusy(true);
    try {
      const observedISO = new Date(observedAt).toISOString();
      const res = await api.saveObservation({
        farmer_id: farmer.id,
        farm_id: farmId || null,
        crop_id: cropId || null,
        input_mode: mode === "voice" ? "voice" : "text",
        original_text: originalText || transcript,
        transcript,
        language,
        observed_at: observedISO,
        consent,
        audio_ref: audioRef,
        structure: {
          indicator_code: edited.indicator_code,
          organism: edited.organism || "",
          behaviour: edited.behaviour || transcript,
          category: edited.category || "weather",
          hypothesis: edited.hypothesis || "",
          prediction_statement: edited.prediction_statement || "",
          prediction_window_hours: Number(edited.prediction_window_hours || 48),
          ai_provider: draft?.ai_provider || "rules",
          ai_confidence: draft?.ai_confidence ?? 0,
          edited_by_farmer: true,
        },
        farmer_confirmed: true,
        matched_keywords: draft?.matched_keywords ?? [],
      });
      setSaved(res);
      setStep("saved");
      toast("Observation saved");
      void loadSolution(res.observation.id);
    } catch (err: any) {
      setError(err?.detail || "Could not save the observation");
    } finally {
      setBusy(false);
    }
  };

  const indicator = indicators.find((i: any) => i.code === edited.indicator_code);

  return (
    <div className="stack" style={{ gap: 18, maxWidth: 980 }}>
      <div className="row-between">
        <div>
          <h1>Record a folk observation</h1>
          <div className="small muted">
            Your words are stored separately from the AI interpretation, and nothing is saved
            until you confirm it.
          </div>
        </div>
        <div className="steps">
          <span className={`step-dot ${step === "capture" ? "active" : "done"}`}>1</span>
          <span className="small muted">Capture</span>
          <span className={`step-dot ${step === "confirm" ? "active" : step === "saved" ? "done" : ""}`}>
            2
          </span>
          <span className="small muted">Confirm</span>
          <span className={`step-dot ${step === "saved" ? "active" : ""}`}>3</span>
          <span className="small muted">Saved</span>
        </div>
      </div>

      {error && <Banner kind="error">{error}</Banner>}

      {step === "capture" && (
        <div className="split">
          <Card>
            <div className="row" style={{ marginBottom: 14 }}>
              <button
                className={`btn btn-sm ${mode === "voice" ? "btn-primary" : ""}`}
                onClick={() => setMode("voice")}
                type="button"
              >
                🎙 Voice
              </button>
              <button
                className={`btn btn-sm ${mode === "text" ? "btn-primary" : ""}`}
                onClick={() => setMode("text")}
                type="button"
              >
                ⌨ Text
              </button>
              <span className="spacer" />
              <select
                className="input input-sm"
                style={{ width: 170 }}
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                aria-label="Language"
              >
                {LANGUAGE_OPTIONS.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label}
                  </option>
                ))}
              </select>
            </div>

            {mode === "voice" ? (
              <div>
                <div className="center" style={{ padding: "14px 0 8px" }}>
                  <button
                    type="button"
                    className={`voice-orb ${recording ? "recording" : ""}`}
                    onClick={recording ? stopRecording : startRecording}
                    aria-label={recording ? "Stop recording" : "Start recording"}
                  >
                    {recording ? "■" : "🎙"}
                  </button>
                  <div className="small" style={{ marginTop: 12 }}>
                    {recording
                      ? "Listening… speak naturally, then press stop."
                      : audioBlob
                        ? "Recording captured. Review the transcript, then interpret."
                        : "Press to record what you saw in the field."}
                  </div>
                  {!speechSupported && (
                    <div className="tiny" style={{ marginTop: 6, color: "var(--amber)" }}>
                      Browser transcription is unavailable here. Record, then type what you said
                      below (the audio is still attached).
                    </div>
                  )}
                </div>

                <div className="transcript" style={{ marginTop: 12 }}>
                  {liveTranscript || (
                    <span className="muted small">
                      Your spoken words will appear here as a transcript…
                    </span>
                  )}
                </div>

                {audioBlob && !speechSupported && (
                  <Field label="Type what you said (transcript for the audio)" hint="Used because browser transcription is not available in this browser.">
                    <textarea
                      value={typedTranscript}
                      onChange={(e) => setTypedTranscript(e.target.value)}
                      placeholder="e.g. Ants were carrying eggs up the wall of the field bund"
                    />
                  </Field>
                )}

                <div className="row" style={{ marginTop: 12 }}>
                  <button
                    className="btn btn-primary"
                    type="button"
                    disabled={busy || recording || (!audioBlob && !liveTranscript)}
                    onClick={processVoice}
                  >
                    {busy ? <span className="spinner" /> : "Interpret this observation →"}
                  </button>
                  {(audioBlob || liveTranscript) && (
                    <button className="btn" type="button" onClick={resetAll}>
                      Start over
                    </button>
                  )}
                </div>

                <label className="row small" style={{ marginTop: 14, alignItems: "flex-start" }}>
                  <input
                    type="checkbox"
                    checked={consent}
                    onChange={(e) => setConsent(e.target.checked)}
                    style={{ marginTop: 3 }}
                  />
                  <span>
                    Keep the original audio with this observation. If unchecked only the
                    transcript is stored.
                  </span>
                </label>
              </div>
            ) : (
              <div>
                <Field
                  label="What did you observe?"
                  hint="Write in English, Kannada, Hindi or Marathi — e.g. “Ants were carrying eggs to higher ground near the bund”."
                >
                  <textarea
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    placeholder="Describe the sign, where you saw it, and when…"
                    style={{ minHeight: 140 }}
                  />
                </Field>
                <div className="row">
                  <button
                    className="btn btn-primary"
                    type="button"
                    disabled={busy || text.trim().length < 2}
                    onClick={processText}
                  >
                    {busy ? <span className="spinner" /> : "Interpret this observation →"}
                  </button>
                  <button
                    className="btn"
                    type="button"
                    onClick={() => setText("Ants were carrying eggs to higher ground near the field bund yesterday evening")}
                  >
                    Use an example
                  </button>
                </div>
              </div>
            )}
          </Card>

          <div className="stack" style={{ gap: 14 }}>
            <Card title="Where and when" sub="Optional, but improves validation accuracy.">
              <Field label="Field">
                <select value={farmId} onChange={(e) => setFarmId(e.target.value)}>
                  <option value="">Not specified</option>
                  {(options.data?.farms ?? []).map((f: any) => (
                    <option key={f.id} value={f.id}>
                      {f.name} · {f.village || f.district}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Related crop (optional)">
                <select
                  value={cropId}
                  onChange={(e) => {
                    setCropId(e.target.value);
                    const crop = (options.data?.crops ?? []).find((c: any) => c.id === e.target.value);
                    if (crop) setFarmId(crop.farm_id);
                  }}
                >
                  <option value="">Not crop-specific</option>
                  {(options.data?.crops ?? []).map((c: any) => (
                    <option key={c.id} value={c.id}>
                      {c.variety.crop_name} — {c.variety.variety}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Observed at">
                <input
                  type="datetime-local"
                  value={observedAt}
                  max={datetimeLocalValue()}
                  onChange={(e) => setObservedAt(e.target.value)}
                />
              </Field>
              {activeCrop && (
                <div className="tiny muted">
                  Current stage: {activeCrop.timeline.current_stage?.name} · day{" "}
                  {activeCrop.timeline.days_since_sowing}
                </div>
              )}
            </Card>

            <Banner kind="info">
              <strong>How this works.</strong> The AI service proposes structured fields. You
              confirm or correct them. Reliability is calculated later by a deterministic
              validator against measured weather — never by the language model.
            </Banner>
            <Card title="Try saying" flush>
              <div className="stack" style={{ gap: 8, padding: "4px 18px 18px" }}>
                {[
                  "Ants were carrying eggs up the side of the field bund",
                  "Frogs were croaking loudly even though it was dry",
                  "Aphids are all over the tender tomato shoots",
                ].map((example) => (
                  <button
                    key={example}
                    type="button"
                    className="btn btn-sm"
                    style={{ justifyContent: "flex-start", textAlign: "left" }}
                    onClick={() => {
                      setMode("text");
                      setText(example);
                    }}
                  >
                    “{example}”
                  </button>
                ))}
              </div>
            </Card>
          </div>
        </div>
      )}

      {step === "confirm" && draft && (
        <div className="split">
          <Card
            title="Confirm the interpretation"
            sub="Everything below is editable. The checkable rule always comes from the curated indicator catalogue."
            actions={<Provenance source="ai_interpretation" />}
          >
            <div className="label" style={{ marginBottom: 6 }}>
              Your original words
            </div>
            <div className="transcript" style={{ marginBottom: 14 }}>
              {transcript}
            </div>

            <div className="grid grid-2">
              <Field label="Indicator (required)">
                <select
                  value={edited.indicator_code || ""}
                  onChange={(e) => chooseIndicator(e.target.value)}
                >
                  <option value="">Select the closest indicator</option>
                  {indicatorOptions.map((i: any) => (
                    <option key={i.code} value={i.code}>
                      {i.name} ({i.category})
                    </option>
                  ))}
                </select>
              </Field>

              <Field label="Prediction window (hours)">
                <input
                  type="number"
                  min={1}
                  max={720}
                  value={edited.prediction_window_hours ?? 48}
                  onChange={(e) =>
                    setEdited((prev: any) => ({
                      ...prev,
                      prediction_window_hours: Number(e.target.value),
                    }))
                  }
                />
              </Field>

              <Field label="Organism / subject">
                <input
                  value={edited.organism ?? ""}
                  onChange={(e) => setEdited((prev: any) => ({ ...prev, organism: e.target.value }))}
                />
              </Field>

              <Field label="Category">
                <input value={edited.category ?? ""} readOnly className="input" />
              </Field>

              <Field label="Observed behaviour" full>
                <textarea
                  value={edited.behaviour ?? ""}
                  onChange={(e) => setEdited((prev: any) => ({ ...prev, behaviour: e.target.value }))}
                />
              </Field>

              <Field label="Traditional hypothesis / belief" full>
                <textarea
                  value={edited.hypothesis ?? ""}
                  onChange={(e) => setEdited((prev: any) => ({ ...prev, hypothesis: e.target.value }))}
                />
              </Field>

              <Field
                label="Checkable prediction"
                full
                hint={
                  indicator
                    ? `Validated as: ${indicator.prediction_statement}`
                    : "Choose the indicator to load its validation rule."
                }
              >
                <textarea
                  value={edited.prediction_statement ?? ""}
                  onChange={(e) =>
                    setEdited((prev: any) => ({ ...prev, prediction_statement: e.target.value }))
                  }
                />
              </Field>
            </div>

            {edited.requires_pest_verification && (
              <div style={{ marginBottom: 12 }}>
                <Banner kind="warn">
                  This is a pest claim. It will only be scored against <strong>verified pest
                  observations or official pest records</strong> — otherwise it stays “awaiting
                  verified pest record”, and is excluded from hit rate.
                </Banner>
              </div>
            )}

            <div className="row" style={{ marginBottom: 12 }}>
              <Provenance source="ai_interpretation" />
              <span className="tiny muted">
                Provider: {draft.ai_provider} · confidence {num(draft.ai_confidence * 100, 0)}% ·
                your edits override every field.
              </span>
            </div>
            {draft.note && <div className="tiny muted" style={{ marginBottom: 10 }}>{draft.note}</div>}

            <div className="divider" />

            <div className="grid grid-2">
              <Field label="Observed at">
                <input
                  type="datetime-local"
                  value={observedAt}
                  max={datetimeLocalValue()}
                  onChange={(e) => setObservedAt(e.target.value)}
                />
              </Field>
              <Field label="Field">
                <select value={farmId} onChange={(e) => setFarmId(e.target.value)}>
                  <option value="">Not specified</option>
                  {(options.data?.farms ?? []).map((f: any) => (
                    <option key={f.id} value={f.id}>
                      {f.name}
                    </option>
                  ))}
                </select>
              </Field>
            </div>

            <label className="row small" style={{ alignItems: "flex-start", margin: "6px 0 14px" }}>
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(e) => setConfirmed(e.target.checked)}
                style={{ marginTop: 3 }}
              />
              <span>
                I have read the interpretation above and confirm it matches what I observed.
                Saving stores my original words and this confirmed structure separately.
              </span>
            </label>

            <div className="row">
              <button className="btn btn-primary" onClick={save} disabled={busy || !confirmed}>
                {busy ? <span className="spinner" /> : "Confirm & save observation"}
              </button>
              <button className="btn" onClick={() => setStep("capture")} disabled={busy}>
                ← Back
              </button>
            </div>
          </Card>

          <div className="stack" style={{ gap: 14 }}>
            <Card title="What gets stored">
              <ul className="list-plain small">
                <li>Your original statement / transcript</li>
                <li>Confirmed indicator, behaviour, hypothesis and prediction window</li>
                <li>Field, location and observation timestamp</li>
                <li>Evaluation status set to <strong>pending</strong> until the window closes</li>
                <li>Audio reference only if you consented</li>
              </ul>
            </Card>
            <Banner kind="info">
              After the prediction window ends, the background worker fetches measured weather
              for this location and applies the deterministic rule. Missing weather is never
              counted as zero rainfall.
            </Banner>
            {indicator && (
              <Card title="Validation rule">
                <div className="small">{indicator.prediction_statement}</div>
                <div className="tiny muted" style={{ marginTop: 8 }}>
                  Category: {indicator.category} · window {indicator.window_hours}h
                </div>
              </Card>
            )}
          </div>
        </div>
      )}

      {step === "saved" && saved && (
        <>
        <Card>
          <div className="row" style={{ gap: 10 }}>
            <span style={{ fontSize: 22 }}>✓</span>
            <div>
              <h2>Observation saved</h2>
              <div className="small muted">{saved.message}</div>
            </div>
          </div>

          <div className="grid grid-3" style={{ marginTop: 16 }}>
            <div className="stat">
              <div className="stat-label">Status</div>
              <div className="stat-value" style={{ fontSize: 18 }}>
                {saved.observation.evaluation_status.replace(/_/g, " ")}
              </div>
            </div>
            <div className="stat">
              <div className="stat-label">Indicator</div>
              <div className="stat-value" style={{ fontSize: 18 }}>
                {saved.observation.indicator_name}
              </div>
            </div>
            <div className="stat">
              <div className="stat-label">Evaluation due</div>
              <div className="stat-value" style={{ fontSize: 16 }}>
                {fmtDateTime(saved.observation.evaluation_due_at)}
              </div>
            </div>
          </div>

          {saved.observation.outcome && (
            <div className="card card-tight" style={{ marginTop: 14, background: "var(--paper-2)" }}>
              <div className="label">Outcome</div>
              <div className="small" style={{ marginTop: 4 }}>
                {saved.observation.outcome.event_occurred === null
                  ? "Not scored yet"
                  : saved.observation.outcome.event_occurred
                    ? "The predicted event was measured"
                    : "The predicted event did not occur"}
                {saved.observation.outcome.measured_value !== null &&
                  ` · measured ${saved.observation.outcome.measured_value} ${saved.observation.outcome.metric.includes("rainfall") ? "mm" : ""}`}
              </div>
              <div className="tiny muted" style={{ marginTop: 4 }}>
                Source: {saved.observation.outcome.data_source} ·{" "}
                {saved.observation.outcome.verification_status.replace(/_/g, " ")}
                {saved.observation.outcome.missing_reason
                  ? ` · ${saved.observation.outcome.missing_reason}`
                  : ""}
              </div>
            </div>
          )}

          <div className="row" style={{ marginTop: 18 }}>
            <button className="btn btn-primary" onClick={resetAll}>
              Record another
            </button>
            <Link className="btn" to="/observations">
              View all observations
            </Link>
            <Link className="btn" to="/reliability">
              See reliability
            </Link>
          </div>
        </Card>

        <AdvisoryCard
          data={solution}
          loading={solutionLoading}
          error={solutionError}
          onRetry={() => loadSolution(saved.observation.id)}
        />
        </>
      )}

      {options.loading && <Spinner label="Loading indicator catalogue…" />}
    </div>
  );
}
