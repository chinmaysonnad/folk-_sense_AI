import { useEffect, useState } from "react";
import { Banner, Field } from "../components/ui";
import api, { authToken } from "../lib/api";

type View = "login" | "register" | "forgot" | "verify" | "reset";

const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "kn", label: "ಕನ್ನಡ (Kannada)" },
  { code: "hi", label: "हिन्दी (Hindi)" },
  { code: "mr", label: "मराठी (Marathi)" },
];

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/;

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
  return { view: "login", token: "" };
}

export default function Auth({ onAuthenticated }: { onAuthenticated: (session: any) => void }) {
  const initial = readTokenParam();
  const [view, setView] = useState<View>(initial.view);
  const [token] = useState(initial.token);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [language, setLanguage] = useState("en");
  const [village, setVillage] = useState("");
  const [district, setDistrict] = useState("");
  const [districts, setDistricts] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [devLink, setDevLink] = useState<string | null>(null);

  useEffect(() => {
    api
      .meta()
      .then((meta) => setDistricts(meta.districts ?? []))
      .catch(() => setDistricts([]));
  }, []);

  // Opening the emailed verification link confirms it immediately.
  useEffect(() => {
    if (initial.view !== "verify" || !initial.token) return;
    let cancelled = false;
    setBusy(true);
    api
      .verifyEmail(initial.token)
      .then((res: any) => {
        if (!cancelled) setNotice(`Email confirmed for ${res.email}. You can sign in now.`);
      })
      .catch((err: any) => {
        if (!cancelled) {
          setError(
            err?.detail || "This verification link is invalid, already used or has expired.",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setBusy(false);
      });
    return () => {
      cancelled = true;
    };
  }, [initial.view, initial.token]);

  const goHome = () => {
    window.location.replace("/");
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

  const signIn = async () => {
    setError(null);
    if (!EMAIL_RE.test(email.trim())) {
      setError("Enter a valid email address, for example name@example.com.");
      return;
    }
    if (!password) {
      setError("Enter your password.");
      return;
    }
    setBusy(true);
    try {
      const session = await api.login({ email: email.trim(), password });
      authToken.set(session.token);
      onAuthenticated(session);
    } catch (err: any) {
      setError(err?.detail || "Email or password is incorrect.");
    } finally {
      setBusy(false);
    }
  };

  const register = async () => {
    setError(null);
    if (name.trim().length < 2) {
      setError("Enter your name.");
      return;
    }
    if (!EMAIL_RE.test(email.trim())) {
      setError("Enter a valid email address, for example name@example.com.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    setBusy(true);
    try {
      const session = await api.register({
        name: name.trim(),
        email: email.trim(),
        password,
        language,
        village: village.trim(),
        district,
      });
      authToken.set(session.token);
      onAuthenticated(session);
    } catch (err: any) {
      setError(err?.detail || "Could not create the account. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const requestReset = async () => {
    setError(null);
    setDevLink(null);
    if (!EMAIL_RE.test(email.trim())) {
      setError("Enter a valid email address, for example name@example.com.");
      return;
    }
    setBusy(true);
    try {
      const res = await api.requestPasswordReset(email.trim());
      setNotice(
        res?.message ||
          "If that email has an account, a password reset link has been sent.",
      );
      if (res?.link) setDevLink(res.link);
      setView("forgot");
    } catch (err: any) {
      setError(err?.detail || "Could not send the reset link. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const submitReset = async () => {
    setError(null);
    if (newPassword.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("The two passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      await api.resetPassword(token, newPassword);
      clearLinkParam();
      setNotice("Password updated. Sign in with your new password — every device was signed out.");
      setNewPassword("");
      setConfirmPassword("");
      setView("login");
    } catch (err: any) {
      setError(err?.detail || "Could not reset the password.");
    } finally {
      setBusy(false);
    }
  };

  const heading =
    view === "register"
      ? "Create your account"
      : view === "forgot"
        ? "Reset your password"
        : view === "reset"
          ? "Choose a new password"
          : view === "verify"
            ? "Confirm your email"
            : "Sign in";

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        padding: "32px 18px",
        background: "var(--paper-2, #f3ede1)",
      }}
    >
      <div className="stack" style={{ gap: 16, width: 460, maxWidth: "100%" }}>
        <div className="row" style={{ gap: 12, alignItems: "center" }}>
          <div className="brand-mark">F</div>
          <div>
            <div className="brand-name" style={{ fontSize: 20 }}>
              FolkSense AI
            </div>
            <div className="brand-sub">Farm intelligence that shows its evidence</div>
          </div>
        </div>

        <div className="card">
          {view === "login" && (
            <div className="row" style={{ gap: 8, marginBottom: 16 }}>
              <button
                type="button"
                className="btn btn-sm btn-primary"
                onClick={() => {
                  setView("login");
                  setError(null);
                  setNotice(null);
                }}
              >
                Sign in
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  setView("register");
                  setError(null);
                  setNotice(null);
                }}
              >
                Create account
              </button>
            </div>
          )}

          <h2 style={{ marginBottom: 12, fontSize: 20 }}>{heading}</h2>

          {error && (
            <div style={{ marginBottom: 12 }}>
              <Banner kind="error">{error}</Banner>
            </div>
          )}
          {notice && (
            <div style={{ marginBottom: 12 }}>
              <Banner kind="info">{notice}</Banner>
            </div>
          )}
          {devLink && (
            <div className="tiny" style={{ marginBottom: 12, wordBreak: "break-all" }}>
              Local mail mode — open this link:{" "}
              <a href={sameOriginLink(devLink)}>{devLink}</a>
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
                <button className="btn btn-primary" type="button" onClick={goHome}>
                  Continue to my farm
                </button>
              )}
            </div>
          ) : view === "reset" ? (
            <div className="stack" style={{ gap: 12 }}>
              <Field label="New password" hint="At least 8 characters.">
                <input
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  autoComplete="new-password"
                />
              </Field>
              <Field label="Repeat new password">
                <input
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  autoComplete="new-password"
                  onKeyDown={(e) => {
                    if (e.key === "Enter") submitReset();
                  }}
                />
              </Field>
              <button
                className="btn btn-primary"
                type="button"
                onClick={submitReset}
                disabled={busy}
              >
                {busy ? <span className="spinner" /> : null} Set new password
              </button>
              <button
                className="btn btn-sm"
                type="button"
                onClick={() => {
                  clearLinkParam();
                  setView("login");
                  setNotice(null);
                  setError(null);
                }}
              >
                Back to sign in
              </button>
            </div>
          ) : view === "forgot" ? (
            <div className="stack" style={{ gap: 12 }}>
              {!notice && (
                <Field
                  label="Email"
                  hint="We send a one-time link that expires in 1 hour."
                >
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
                <button
                  className="btn btn-primary"
                  type="button"
                  onClick={requestReset}
                  disabled={busy}
                >
                  {busy ? <span className="spinner" /> : null} Send reset link
                </button>
              )}
              <button
                className="btn btn-sm"
                type="button"
                onClick={() => {
                  clearLinkParam();
                  setView("login");
                  setNotice(null);
                  setError(null);
                  setDevLink(null);
                }}
              >
                Back to sign in
              </button>
            </div>
          ) : (
            <div className="stack" style={{ gap: 12 }}>
              {view === "register" && (
                <Field label="Your name">
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Lakshmi Gowda"
                    autoComplete="name"
                  />
                </Field>
              )}

              <Field label="Email">
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  autoComplete="email"
                  onKeyDown={(e) => {
                    if (e.key === "Enter") (view === "register" ? register() : signIn());
                  }}
                />
              </Field>

              <Field
                label="Password"
                hint={view === "register" ? "At least 8 characters." : undefined}
              >
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  autoComplete={view === "register" ? "new-password" : "current-password"}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") (view === "register" ? register() : signIn());
                  }}
                />
              </Field>

              {view === "login" && (
                <button
                  type="button"
                  className="btn btn-sm"
                  style={{ alignSelf: "flex-start" }}
                  onClick={() => {
                    setView("forgot");
                    setError(null);
                    setNotice(null);
                    setDevLink(null);
                  }}
                >
                  Forgot your password?
                </button>
              )}

              {view === "register" && (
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
                className="btn btn-primary"
                type="button"
                onClick={view === "register" ? register : signIn}
                disabled={busy}
                style={{ marginTop: 4 }}
              >
                {busy ? <span className="spinner" /> : null}
                {view === "register" ? "Create account & sign in" : "Sign in"}
              </button>
            </div>
          )}

          <div className="tiny muted" style={{ marginTop: 14, lineHeight: 1.6 }}>
            {view === "register"
              ? "We send a verification link to your email. Your account gets its own farmer profile, fields, crops and observations."
              : view === "login"
                ? "Use the email and password you signed up with. Each account sees only its own farm profiles."
                : "Links are single-use. A password reset signs out every device that was using the account."}
          </div>
        </div>

        <div className="tiny muted" style={{ textAlign: "center" }}>
          Sessions last 30 days on this device. Sign out when you are done on a shared phone.
        </div>
      </div>
    </div>
  );
}
