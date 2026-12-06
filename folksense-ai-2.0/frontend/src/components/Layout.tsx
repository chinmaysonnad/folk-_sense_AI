import { useEffect, useRef, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import api from "../lib/api";
import Botanicals from "./Botanicals";
import FieldScene from "./FieldScene";
import InkNav from "./InkNav";
import { LogoMark, Wordmark } from "./Logo";
import { useI18n } from "../lib/i18n";
import { useStore } from "../lib/store";
import { seasonLabel } from "../lib/store";

function sameOriginLink(link: string): string {
  try {
    return link.replace(/^https?:\/\/[^/]+/, window.location.origin);
  } catch {
    return link;
  }
}

const NAV = [
  { to: "/", label: "My Farm", end: true },
  { to: "/crops", label: "Crops" },
  { to: "/ask", label: "Ask FolkSense" },
  { to: "/observations", label: "Observations" },
  { to: "/reliability", label: "Reliability" },
  { to: "/remedies", label: "Remedies" },
  { to: "/alerts", label: "Alerts", badge: true },
  { to: "/fields", label: "Fields" },
  { to: "/profile", label: "Profile" },
];

export default function Layout() {
  const { farmer, farmers, setFarmer, meta, season, account, signOut } = useStore();
  const { t } = useI18n();
  const location = useLocation();
  const [unread, setUnread] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);
  const acctRef = useRef<HTMLDivElement>(null);
  const [verifyBusy, setVerifyBusy] = useState(false);
  const [verifyMsg, setVerifyMsg] = useState<string | null>(null);
  const [verifyLink, setVerifyLink] = useState<string | null>(null);

  const resendVerification = async () => {
    if (!account?.email) return;
    setVerifyBusy(true);
    try {
      const res = await api.verifyEmailRequest(account.email);
      setVerifyMsg(res?.message ?? null);
      setVerifyLink(res?.link ?? null);
    } catch (err: any) {
      setVerifyMsg(err?.detail || "Could not send the verification email");
    } finally {
      setVerifyBusy(false);
    }
  };

  useEffect(() => {
    let cancelled = false;
    if (!farmer) return;
    api
      .alerts(farmer.id)
      .then((res) => {
        if (!cancelled) setUnread(res.unread ?? 0);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [farmer?.id, location.pathname]);

  // close the account menu on navigation, outside click or Escape
  useEffect(() => setMenuOpen(false), [location.pathname]);
  useEffect(() => {
    if (!menuOpen) return;
    const onDown = (e: MouseEvent) => {
      if (acctRef.current && !acctRef.current.contains(e.target as Node)) setMenuOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  if (!farmer) return null;

  const isHome = location.pathname === "/";
  const signedInAs = account?.email || account?.phone || "";
  const initials = (farmer.name || "?")
    .split(/\s+/)
    .map((w) => w[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

  return (
    <div className={`app-shell v3 ${isHome ? "is-home" : "is-page"}`}>
      {!isHome && (
        <div className="page-band" aria-hidden="true">
          <FieldScene variant="hero" />
        </div>
      )}

      <header className="v3-nav">
        <Link to="/" className="brand">
          <LogoMark size={36} />
          <Wordmark suffix="AI" />
        </Link>

        <InkNav
          label={t("My Farm")}
          items={NAV.map((item) => ({
            to: item.to,
            end: item.end,
            label: t(item.label),
            count: item.badge ? unread : 0,
          }))}
        />

        <div className="acct" ref={acctRef}>
          <button
            type="button"
            className="avatar"
            aria-haspopup="true"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
            title={t("Account and farmer profile")}
          >
            {initials}
          </button>
          <button
            type="button"
            className="btn btn-sm btn-white"
            onClick={() => {
              void signOut();
            }}
            title={signedInAs ? `Signed in as ${signedInAs}` : t("Sign out")}
          >
            {t("Sign out")}
          </button>
          {menuOpen && (
            <div className="acct-menu" role="dialog" aria-label={t("Account and farmer profile")}>
              <b>{farmer.name}</b>
              <div className="acct-meta">
                {[farmer.village, farmer.district, farmer.region].filter(Boolean).join(" · ")}
              </div>
              <div className="acct-meta">
                {seasonLabel(season)}
                {meta?.today ? ` · ${meta.today}` : ""}
              </div>
              {signedInAs && (
                <div className="acct-meta">
                  {t("Signed in")} {signedInAs}
                </div>
              )}
              <label className="acct-label" htmlFor="farmer-switch">
                {t("Active farmer")}
              </label>
              <select
                id="farmer-switch"
                className="farmer-switch"
                value={farmer.id}
                onChange={(e) => {
                  const next = farmers.find((f) => f.id === e.target.value);
                  if (next) setFarmer(next);
                }}
                aria-label={t("Switch farmer profile")}
              >
                {farmers.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} — {f.village || f.district || f.farmer_code}
                  </option>
                ))}
              </select>
              <Link to="/onboarding" className="btn btn-sm btn-glass">
                + {t("Create another profile")}
              </Link>
            </div>
          )}
        </div>
      </header>

      <main className="v3-flow">
        <Botanicals />
        <div className="content">
          {account?.email && !account.email_verified && (
            <div className="card card-tight verify-card">
              <div className="row-between" style={{ gap: 12, alignItems: "flex-start" }}>
                <div className="small">
                  <strong>{t("Verify your email.")}</strong>{" "}
                  {t(
                    "We sent a confirmation link to {email}. Confirming it secures the account and lets you reset the password by email.",
                    { email: account.email },
                  )}
                  {verifyMsg && (
                    <div className="tiny muted" style={{ marginTop: 4 }}>
                      {verifyMsg}
                    </div>
                  )}
                  {verifyLink && (
                    <div className="tiny" style={{ marginTop: 4, wordBreak: "break-all" }}>
                      Local mail mode: <a href={sameOriginLink(verifyLink)}>{verifyLink}</a>
                    </div>
                  )}
                </div>
                <button
                  className="btn btn-sm"
                  type="button"
                  onClick={resendVerification}
                  disabled={verifyBusy}
                >
                  {verifyBusy ? <span className="spinner" /> : t("Resend link")}
                </button>
              </div>
            </div>
          )}
          <Outlet />
        </div>
        <div className="field-end" aria-hidden="true">
          <FieldScene variant="footer" />
        </div>
      </main>

      <footer className="v3-footer">
        <span className="v3-footer-brand">
          <LogoMark size={22} />
          FolkSense AI
        </span>
        <span>{t("Evidence-checked farm signs")}</span>
      </footer>
    </div>
  );
}
