import { useEffect, useRef, useState } from "react";
import { Banner, Field } from "../components/ui";
import { LogoMark, Wordmark } from "../components/Logo";
import api, { authToken } from "../lib/api";

/**
 * Sign-in / sign-up screen.
 *
 *  mode    "login" | "register"      (the two top tabs)
 *  method  "email" | "phone"         (email + password, or SMS code)
 *  view    "form" | "code" | "forgot" | "verify" | "reset"
 *
 * Email sign-up ends on the "code" view (6-digit code from the email). Phone
 * sign-in and sign-up always go through the "code" view (6-digit SMS code).
 */

type Mode = "login" | "register";
type Method = "email" | "phone";
type View = "form" | "code" | "forgot" | "verify" | "reset";

type AuthErr = { message: string; code?: string };
type CodeInfo = {
  channel: Method;
  target: string; // email address or E.164 phone number
  mode: Mode;
};

const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "kn", label: "ಕನ್ನಡ (Kannada)" },
  { code: "hi", label: "हिन्दी (Hindi)" },
  { code: "mr", label: "मराठी (Marathi)" },
];

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/;
const RESEND_SECONDS = 45;

function PasswordInput({
  value,
  onChange,
  placeholder,
  autoComplete,
  onEnter,
  invalid,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  autoComplete?: string;
  onEnter?: () => void;
  invalid?: boolean;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="password-wrap">
      <input
        type={visible ? "text" : "password"}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        autoComplete={autoComplete}
        aria-invalid={invalid || undefined}
        onKeyDown={(e) => {
          if (e.key === "Enter" && onEnter) onEnter();
        }}
      />
      <button
        type="button"
        className="password-toggle"
        onClick={() => setVisible((v) => !v)}
        aria-label={visible ? "Hide password" : "Show password"}
        aria-pressed={visible}
        title={visible ? "Hide password" : "Show password"}
      >
        {visible ? "Hide" : "Show"}
      </button>
    </div>
  );
}

function sameOriginLink(link: string): string {
  try {
    return link.replace(/^https?:\/\/[^/]+/, window.location.origin);
  } catch {
    return link;
  }
}

function readTokenParam(): { view: View; token: string } {
  const params = new URLSearchParams(window.location.search);
  const verify = params.get("verify");
  const reset = params.get("reset");
  if (verify) return { view: "verify", token: verify };
  if (reset) return { view: "reset", token: reset };
  return { view: "form", token: "" };
}

/**
 * Supabase sends the user back with the session in the URL fragment, e.g.
 * `#access_token=…&type=signup` for a confirmation link and `type=recovery`
 * for a password reset.
 */
function readHashLink(): { view: View; token: string; error: string | null } | null {
  const raw = window.location.hash.replace(/^#/, "");
  if (!raw) return null;
  const params = new URLSearchParams(raw);
  const type = (params.get("type") || "").toLowerCase();
  const accessToken = params.get("access_token") || "";
  const error = params.get("error_description") || params.get("error") || "";
  if (error) return { view: "form", token: "", error: error.replace(/\+/g, " ") };
  if (!accessToken) return null;
  if (type === "recovery") return { view: "reset", token: accessToken, error: null };
  return { view: "verify", token: accessToken, error: null };
}

function readStart(): { view: View; token: string; error: string | null } {
  const fromHash = readHashLink();
  if (fromHash) return fromHash;
  const { view, token } = readTokenParam();
  return { view, token, error: null };
}

function phoneDigits(value: string): string {
  return value.replace(/\D/g, "");
}

export default function Auth({ onAuthenticated }: { onAuthenticated: (session: any) => void }) {
  const [initial] = useState(readStart);
  const [mode, setMode] = useState<Mode>("login");
  const [method, setMethod] = useState<Method>("email");
  const [view, setView] = useState<View>(initial.view);
  const [token] = useState(initial.token);

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [language, setLanguage] = useState("en");
  const [village, setVillage] = useState("");
  const [district, setDistrict] = useState("");
  const [districts, setDistricts] = useState<string[]>([]);
  const [config, setConfig] = useState<{
    provider: string;
    email_codes: boolean;
    phone: boolean;
    email_mode?: string;
  }>({ provider: "local", email_codes: false, phone: false, email_mode: "link" });

  const [code, setCode] = useState("");
  const [codeInfo, setCodeInfo] = useState<CodeInfo | null>(null);
  const [cooldown, setCooldown] = useState(0);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<AuthErr | null>(
    initial.error ? { message: initial.error } : null,
  );
  const [notice, setNotice] = useState<string | null>(null);
  const [devLink, setDevLink] = useState<string | null>(null);
  const codeRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api
      .meta()
      .then((meta) => setDistricts(meta.districts ?? []))
      .catch(() => setDistricts([]));
    api
      .authConfig()
      .then(setConfig)
      .catch(() => undefined);
  }, []);

  // Resend countdown.
  useEffect(() => {
    if (cooldown <= 0) return;
    const id = window.setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => window.clearTimeout(id);
  }, [cooldown]);

  useEffect(() => {
    if (view === "code") codeRef.current?.focus();
  }, [view]);

  // The fragment carries the session tokens once; drop it so a refresh does
  // not replay a used link.
  useEffect(() => {
    if (!window.location.hash) return;
    const params = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    if (params.has("access_token") || params.has("error")) {
      window.history.replaceState({}, "", window.location.pathname + window.location.search);
    }
  }, []);

  // Opening an emailed verification link confirms it immediately.
  useEffect(() => {
    if (initial.view !== "verify" || !initial.token) return;
    let cancelled = false;
    setBusy(true);
    api
      .verifyEmail(initial.token)
      .then((res: any) => {
        if (cancelled) return;
        if (res?.token) {
          // Supabase link: the confirmation also signs the user in.
          authToken.set(res.token);
          onAuthenticated(res);
          return;
        }
        setNotice(`Email confirmed for ${res.email}. You can sign in now.`);
      })
      .catch((err: any) => {
        if (!cancelled) {
          setError({
            message:
              err?.detail || "This verification link is invalid, already used or has expired.",
          });
        }
      })
      .finally(() => {
        if (!cancelled) setBusy(false);
      });
    return () => {
      cancelled = true;
    };
  }, [initial.view, initial.token]);

  const clearMessages = () => {
    setError(null);
    setNotice(null);
    setDevLink(null);
  };

  const switchMode = (next: Mode) => {
    setMode(next);
    setView("form");
    setPassword("");
    clearMessages();
  };

  const switchMethod = (next: Method) => {
    setMethod(next);
    clearMessages();
  };

  // Drop ?verify=/?reset= so the app does not keep forcing this screen after
  // the link has been used.
  const clearLinkParam = () => {
    try {
      if (window.location.search) {
        window.history.replaceState({}, "", window.location.pathname || "/");
      }
    } catch {
      /* ignore */
    }
  };

  const finish = (session: any) => {
    authToken.set(session.token);
    onAuthenticated(session);
  };

  const openCode = (info: CodeInfo, message: string) => {
    setCodeInfo(info);
    setCode("");
    setError(null);
    setNotice(message);
    setCooldown(RESEND_SECONDS);
    setView("code");
  };

  const handleError = (err: any, fallback: string) => {
    if (err?.code === "email_not_verified") {
      openCode(
        { channel: "email", target: err.extra?.email || email.trim(), mode: "login" },
        err.detail,
      );
      return;
    }
    setError({ message: err?.detail || fallback, code: err?.code });
  };

  /* -------------------------------------------------------------- email -- */

  const emailSignIn = async () => {
    clearMessages();
    if (!EMAIL_RE.test(email.trim())) {
      setError({ message: "Enter a valid email address, for example name@example.com.", code: "invalid_email" });
      return;
    }
    if (!password) {
      setError({ message: "Enter your password.", code: "missing_password" });
      return;
    }
    setBusy(true);
    try {
      finish(await api.login({ email: email.trim(), password }));
    } catch (err: any) {
      handleError(err, "Could not sign in. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const emailRegister = async () => {
    clearMessages();
    if (name.trim().length < 2) {
      setError({ message: "Enter your name.", code: "invalid_name" });
      return;
    }
    if (!EMAIL_RE.test(email.trim())) {
      setError({ message: "Enter a valid email address, for example name@example.com.", code: "invalid_email" });
      return;
    }
    if (password.length < 8) {
      setError({ message: "Password must be at least 8 characters.", code: "weak_password" });
      return;
    }
    setBusy(true);
    try {
      const res = await api.register({
        name: name.trim(),
        email: email.trim(),
        password,
        language,
        village: village.trim(),
        district,
      });
      if (res?.token) {
        finish(res);
      } else if (res?.verification_required) {
        openCode({ channel: "email", target: res.email, mode: "register" }, res.message);
      }
    } catch (err: any) {
      handleError(err, "Could not create the account. Try again.");
    } finally {
      setBusy(false);
    }
  };

  /* -------------------------------------------------------------- phone -- */

  const phoneSend = async () => {
    clearMessages();
    if (phoneDigits(phone).length < 10) {
      setError({ message: "Enter your 10-digit mobile number.", code: "invalid_phone" });
      return;
    }
    if (mode === "register" && name.trim().length < 2) {
      setError({ message: "Enter your name.", code: "invalid_name" });
      return;
    }
    setBusy(true);
    try {
      const res = await api.phoneStart({ phone: phone.trim(), mode, name: name.trim() });
      openCode({ channel: "phone", target: res.phone, mode: res.mode }, res.message);
    } catch (err: any) {
      handleError(err, "Could not send the code. Try again.");
    } finally {
      setBusy(false);
    }
  };

  /* --------------------------------------------------------------- code -- */

  const submitCode = async () => {
    if (!codeInfo) return;
    setError(null);
    const digits = code.replace(/\D/g, "");
    if (digits.length < 6) {
      setError({ message: "Enter all 6 digits of the code.", code: "invalid_code" });
      return;
    }
    setBusy(true);
    try {
      const session =
        codeInfo.channel === "email"
          ? await api.verifyEmailCode(codeInfo.target, digits)
          : await api.phoneVerify({
              phone: codeInfo.target,
              code: digits,
              name: name.trim(),
              language,
              village: village.trim(),
              district,
            });
      finish(session);
    } catch (err: any) {
      setError({ message: err?.detail || "That code did not work. Try again.", code: err?.code });
    } finally {
      setBusy(false);
    }
  };

  const resendCode = async () => {
    if (!codeInfo || cooldown > 0) return;
    setError(null);
    setBusy(true);
    try {
      const res =
        codeInfo.channel === "email"
          ? await api.verifyEmailRequest(codeInfo.target)
          : await api.phoneStart({ phone: codeInfo.target, mode: codeInfo.mode, name: name.trim() });
      setNotice(res?.message || "We sent a new code.");
      setCooldown(RESEND_SECONDS);
      setCode("");
    } catch (err: any) {
      setError({ message: err?.detail || "Could not send a new code.", code: err?.code });
    } finally {
      setBusy(false);
    }
  };

  /* ----------------------------------------------------- password reset -- */

  const requestReset = async () => {
    clearMessages();
    if (!EMAIL_RE.test(email.trim())) {
      setError({ message: "Enter a valid email address, for example name@example.com." });
      return;
    }
    setBusy(true);
    try {
      const res = await api.requestPasswordReset(email.trim());
      setNotice(res?.message || "If that email has an account, a password reset link has been sent.");
      if (res?.link) setDevLink(res.link);
    } catch (err: any) {
      setError({ message: err?.detail || "Could not send the reset link. Try again." });
    } finally {
      setBusy(false);
    }
  };

  const submitReset = async () => {
    setError(null);
    if (newPassword.length < 8) {
      setError({ message: "Password must be at least 8 characters." });
      return;
    }
    if (newPassword !== confirmPassword) {
      setError({ message: "The two passwords do not match." });
      return;
    }
    setBusy(true);
    try {
      await api.resetPassword(token, newPassword);
      clearLinkParam();
      setNotice("Password updated. Sign in with your new password — every device was signed out.");
      setNewPassword("");
      setConfirmPassword("");
      setMode("login");
      setView("form");
    } catch (err: any) {
      setError({ message: err?.detail || "Could not reset the password." });
    } finally {
      setBusy(false);
    }
  };

  /* ------------------------------------------------------------- render -- */

  const submitForm = () => {
    if (method === "phone") return phoneSend();
    return mode === "register" ? emailRegister() : emailSignIn();
  };

  const backToForm = () => {
    clearLinkParam();
    setView("form");
    clearMessages();
  };

  const fieldInvalid = (...codes: string[]) => Boolean(error?.code && codes.includes(error.code));

  const heading =
    view === "code"
      ? codeInfo?.channel === "phone"
        ? "Enter the SMS code"
        : "Check your email"
      : view === "forgot"
        ? "Reset your password"
        : view === "reset"
          ? "Choose a new password"
          : view === "verify"
            ? "Confirm your email"
            : mode === "register"
              ? "Create your account"
              : "Welcome back";

  const errorActions = (() => {
    switch (error?.code) {
      case "no_account":
        return (
          <button type="button" className="btn btn-sm btn-primary" onClick={() => switchMode("register")}>
            Create an account
          </button>
        );
      case "wrong_password":
        return (
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              clearMessages();
              setView("forgot");
            }}
          >
            Reset password
          </button>
        );
      case "invalid_credentials":
        return (
          <>
            <button type="button" className="btn btn-sm btn-primary" onClick={() => switchMode("register")}>
              Create an account
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                clearMessages();
                setView("forgot");
              }}
            >
              Reset password
            </button>
          </>
        );
      case "account_exists":
        return (
          <button type="button" className="btn btn-sm btn-primary" onClick={() => switchMode("login")}>
            Sign in instead
          </button>
        );
      case "invalid_code":
        return codeInfo && cooldown === 0 ? (
          <button type="button" className="btn btn-sm" onClick={resendCode}>
            Send a new code
          </button>
        ) : null;
      default:
        return null;
    }
  })();

  const errorKind = error?.code === "no_account" || error?.code === "account_exists" ? "warn" : "error";

  return (
    <div className="auth-screen auth-split">
      <aside className="auth-aside" aria-hidden="true">
        <div className="brand">
          <LogoMark size={36} />
          <Wordmark suffix="AI" />
        </div>
        <div>
          <h1>
            Rooted in<br />
            <span>what you see.</span>
          </h1>
          <p>Folk knowledge meets the forecast. Every advisory shows its evidence.</p>
        </div>
        <div className="auth-aside-ghost">folksense</div>
      </aside>
      <div className="auth-main">
      <div className="stack" style={{ gap: 16, width: 460, maxWidth: "100%" }}>
        <div className="row" style={{ gap: 12, alignItems: "center" }}>
          <LogoMark size={44} />
          <div>
            <div style={{ fontSize: 21 }}>
              <Wordmark suffix="AI" />
            </div>
            <div className="brand-sub">Farm intelligence that shows its evidence</div>
          </div>
        </div>

        <div className="card">
          {view === "form" && (
            <div className="tabs tabs-block" role="tablist" style={{ marginBottom: 18 }}>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "login"}
                className={`tab ${mode === "login" ? "active" : ""}`}
                onClick={() => switchMode("login")}
              >
                Sign in
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "register"}
                className={`tab ${mode === "register" ? "active" : ""}`}
                onClick={() => switchMode("register")}
              >
                Create account
              </button>
            </div>
          )}

          <h2 style={{ marginBottom: 6, fontSize: 21 }}>{heading}</h2>
          {view === "form" && (
            <div className="small muted" style={{ marginBottom: 14 }}>
              {mode === "register"
                ? "Your account gets its own farmer profile, fields, crops and observations."
                : "Sign in with your email and password, or with a code sent to your phone."}
            </div>
          )}

          {error && (
            <div style={{ marginBottom: 12 }} role="alert">
              <Banner kind={errorKind}>
                {error.message}
                {errorActions && <div className="banner-actions">{errorActions}</div>}
              </Banner>
            </div>
          )}
          {notice && (
            <div style={{ marginBottom: 12 }} role="status">
              <Banner kind={view === "code" ? "ok" : "info"}>{notice}</Banner>
            </div>
          )}
          {devLink && (
            <div className="tiny" style={{ marginBottom: 12, wordBreak: "break-all" }}>
              Local mail mode — open this link: <a href={sameOriginLink(devLink)}>{devLink}</a>
            </div>
          )}

          {view === "verify" ? (
            <div className="stack" style={{ gap: 12 }}>
              <div className="small muted">
                {busy
                  ? "Confirming your email address…"
                  : "Open the link from the verification email to confirm this address."}
              </div>
              {!error && !busy && (
                <button className="btn btn-primary" type="button" onClick={() => window.location.replace("/")}>
                  Continue to sign in
                </button>
              )}
            </div>
          ) : view === "code" && codeInfo && codeInfo.channel === "email" && config.email_mode !== "code" ? (
            <div className="stack" style={{ gap: 14 }}>
              <div className="small">
                Open the email we sent to <strong>{codeInfo.target}</strong> and click{" "}
                <strong>Confirm your mail</strong>. This page signs you in once you do. Open the
                link in this browser.
              </div>
              <div className="small muted">
                Not there? Check spam, wait a minute, then resend.
              </div>
              <div className="row-between">
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  style={{ paddingLeft: 0 }}
                  onClick={backToForm}
                >
                  ← Change email
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={resendCode}
                  disabled={busy || cooldown > 0}
                >
                  {cooldown > 0 ? `Resend link in ${cooldown}s` : "Resend link"}
                </button>
              </div>
            </div>
          ) : view === "code" && codeInfo ? (
            <div className="stack" style={{ gap: 14 }}>
              <div className="small">
                Enter the 6-digit code we sent to <strong>{codeInfo.target}</strong>.
                {codeInfo.channel === "email" && (
                  <span className="muted"> Check your spam folder if it hasn't arrived.</span>
                )}
              </div>
              <input
                ref={codeRef}
                className="otp-input"
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 10))}
                inputMode="numeric"
                autoComplete="one-time-code"
                placeholder="••••••"
                aria-label="Verification code"
                aria-invalid={fieldInvalid("invalid_code") || undefined}
                onKeyDown={(e) => {
                  if (e.key === "Enter") submitCode();
                }}
              />
              <button className="btn btn-primary btn-lg" type="button" onClick={submitCode} disabled={busy}>
                {busy ? <span className="spinner" /> : null}
                {codeInfo.mode === "register" ? "Verify & create account" : "Verify & sign in"}
              </button>
              <div className="row-between">
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  style={{ paddingLeft: 0 }}
                  onClick={backToForm}
                >
                  ← Change {codeInfo.channel === "email" ? "email" : "number"}
                </button>
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  onClick={resendCode}
                  disabled={busy || cooldown > 0}
                >
                  {cooldown > 0 ? `Resend code in ${cooldown}s` : "Resend code"}
                </button>
              </div>
            </div>
          ) : view === "reset" ? (
            <div className="stack" style={{ gap: 12 }}>
              <Field label="New password" hint="At least 8 characters.">
                <PasswordInput value={newPassword} onChange={setNewPassword} autoComplete="new-password" />
              </Field>
              <Field label="Repeat new password">
                <PasswordInput
                  value={confirmPassword}
                  onChange={setConfirmPassword}
                  autoComplete="new-password"
                  onEnter={submitReset}
                />
              </Field>
              <button className="btn btn-primary" type="button" onClick={submitReset} disabled={busy}>
                {busy ? <span className="spinner" /> : null} Set new password
              </button>
              <button className="btn btn-sm btn-ghost" type="button" onClick={backToForm}>
                ← Back to sign in
              </button>
            </div>
          ) : view === "forgot" ? (
            <div className="stack" style={{ gap: 12 }}>
              {!notice && (
                <Field label="Email" hint="We send a one-time link that expires in 1 hour.">
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    autoComplete="email"
                    onKeyDown={(e) => {
                      if (e.key === "Enter") requestReset();
                    }}
                  />
                </Field>
              )}
              {!notice && (
                <button className="btn btn-primary" type="button" onClick={requestReset} disabled={busy}>
                  {busy ? <span className="spinner" /> : null} Send reset link
                </button>
              )}
              <button
                className="btn btn-sm btn-ghost"
                style={{ alignSelf: "flex-start", paddingLeft: 0 }}
                type="button"
                onClick={backToForm}
              >
                ← Back to sign in
              </button>
            </div>
          ) : (
            <div className="stack" style={{ gap: 12 }}>
              <div className="tabs" role="tablist" aria-label="Sign-in method">
                <button
                  type="button"
                  role="tab"
                  aria-selected={method === "email"}
                  className={`tab ${method === "email" ? "active" : ""}`}
                  onClick={() => switchMethod("email")}
                >
                  ✉ Email
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={method === "phone"}
                  className={`tab ${method === "phone" ? "active" : ""}`}
                  onClick={() => switchMethod("phone")}
                >
                  ☏ Phone
                </button>
              </div>

              {mode === "register" && (
                <Field label="Your name">
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Lakshmi Gowda"
                    autoComplete="name"
                    aria-invalid={fieldInvalid("invalid_name") || undefined}
                  />
                </Field>
              )}

              {method === "email" ? (
                <>
                  <Field label="Email">
                    <input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="you@example.com"
                      autoComplete="email"
                      aria-invalid={fieldInvalid("invalid_email", "no_account", "account_exists") || undefined}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") submitForm();
                      }}
                    />
                  </Field>
                  <Field label="Password" hint={mode === "register" ? "At least 8 characters." : undefined}>
                    <PasswordInput
                      value={password}
                      onChange={setPassword}
                      placeholder="••••••••"
                      autoComplete={mode === "register" ? "new-password" : "current-password"}
                      invalid={fieldInvalid("wrong_password", "missing_password", "weak_password")}
                      onEnter={submitForm}
                    />
                  </Field>
                  {mode === "login" && (
                    <button
                      type="button"
                      className="btn btn-sm btn-ghost"
                      style={{ alignSelf: "flex-start", paddingLeft: 0, marginTop: -4 }}
                      onClick={() => {
                        clearMessages();
                        setView("forgot");
                      }}
                    >
                      Forgot your password?
                    </button>
                  )}
                </>
              ) : (
                <>
                  <Field
                    label="Mobile number"
                    hint="We text you a 6-digit code. No password needed."
                  >
                    <div className="phone-wrap">
                      <span className="phone-prefix">+91</span>
                      <input
                        type="tel"
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        placeholder="98765 43210"
                        autoComplete="tel-national"
                        inputMode="tel"
                        aria-invalid={fieldInvalid("invalid_phone", "no_account") || undefined}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") submitForm();
                        }}
                      />
                    </div>
                  </Field>
                  {!config.phone && (
                    <Banner kind="demo">
                      Phone sign-in isn't switched on for this app yet. The administrator needs to
                      enable the Phone provider and an SMS service in Supabase.
                    </Banner>
                  )}
                </>
              )}

              {mode === "register" && (
                <>
                  <Field label="Language you speak">
                    <select value={language} onChange={(e) => setLanguage(e.target.value)}>
                      {LANGUAGES.map((l) => (
                        <option key={l.code} value={l.code}>
                          {l.label}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <div className="grid grid-2">
                    <Field label="Village (optional)">
                      <input value={village} onChange={(e) => setVillage(e.target.value)} />
                    </Field>
                    <Field label="District (optional)">
                      {districts.length ? (
                        <select value={district} onChange={(e) => setDistrict(e.target.value)}>
                          <option value="">Not set</option>
                          {districts.map((d) => (
                            <option key={d} value={d}>
                              {d}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <input value={district} onChange={(e) => setDistrict(e.target.value)} />
                      )}
                    </Field>
                  </div>
                </>
              )}

              <button
                className="btn btn-primary btn-lg"
                type="button"
                onClick={submitForm}
                disabled={busy || (method === "phone" && !config.phone)}
                style={{ marginTop: 4 }}
              >
                {busy ? <span className="spinner" /> : null}
                {method === "phone"
                  ? "Send code"
                  : mode === "register"
                    ? config.email_codes
                      ? "Create account"
                      : "Create account & sign in"
                    : "Sign in"}
              </button>
            </div>
          )}

          <div className="tiny muted" style={{ marginTop: 14, lineHeight: 1.6 }}>
            {view === "code"
              ? "Codes expire after a few minutes and work once."
              : mode === "register" && view === "form"
                ? method === "email" && config.email_codes
                  ? "We email you a 6-digit code to confirm the address before your account opens."
                  : "Each account sees only its own farm profiles."
                : view === "form"
                  ? "Each account sees only its own farm profiles."
                  : "Links are single-use. A password reset signs out every device that was using the account."}
          </div>
        </div>

        <div className="tiny muted" style={{ textAlign: "center" }}>
          You stay signed in on this device for 30 days. Sign out when you are done on a shared phone.
        </div>
      </div>
      </div>
    </div>
  );
}
