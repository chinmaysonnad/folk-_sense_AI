import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import api from "../lib/api";
import { makeT } from "../lib/i18n";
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
  { to: "/", key: "nav.overview", icon: "⌂", end: true },
  { to: "/crops", key: "nav.crops", icon: "❖" },
  { to: "/observe", key: "nav.observe", icon: "✎" },
  { to: "/observations", key: "nav.observations", icon: "≡" },
  { to: "/reliability", key: "nav.reliability", icon: "▤" },
  { to: "/alerts", key: "nav.alerts", icon: "⚑", badge: true },
  { to: "/fields", key: "nav.fields", icon: "▦" },
  { to: "/profile", key: "nav.profile", icon: "◔" },
];

export default function Layout() {
  const { farmer, farmers, setFarmer, meta, season, account, signOut } = useStore();
  const t = makeT((farmer?.language as any) || "en");
  const location = useLocation();
  const [unread, setUnread] = useState(0);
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

  if (!farmer) return null;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Link to="/" className="brand" style={{ color: "inherit" }}>
          <div className="brand-mark">F</div>
          <div>
            <div className="brand-name">FolkSense AI</div>
            <div className="brand-sub">Farm intelligence</div>
          </div>
        </Link>

        <nav className="nav">
          <div className="nav-label">{t("nav.overview")}</div>
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            >
              <span className="nav-dot">{item.icon}</span>
              <span>{t(item.key)}</span>
              {item.badge && unread > 0 && <span className="nav-count">{unread}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-label">Active farmer</div>
          <select
            value={farmer.id}
            onChange={(e) => {
              const next = farmers.find((f) => f.id === e.target.value);
              if (next) setFarmer(next);
            }}
            aria-label="Switch farmer profile"
          >
            {farmers.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name} — {f.village || f.district || f.farmer_code}
              </option>
            ))}
          </select>
          <Link to="/onboarding" className="sidebar-foot-link">
            + Create another profile
          </Link>

          <div style={{ marginTop: 12, borderTop: "1px solid rgba(0,0,0,0.08)", paddingTop: 10 }}>
            <div className="sidebar-label">Signed in</div>
            <div className="tiny muted" style={{ wordBreak: "break-all", marginBottom: 8 }}>
              {account?.email ?? ""}
            </div>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                void signOut();
              }}
            >
              Sign out
            </button>
          </div>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div>
            <div className="topbar-title">{farmer.name}</div>
            <div className="topbar-sub">
              {[farmer.village, farmer.district, farmer.region].filter(Boolean).join(" · ")}
            </div>
          </div>
          <div className="topbar-actions">
            <span className="badge badge-green">{seasonLabel(season)}</span>
            <span className="badge badge-gray">{meta?.today ?? ""}</span>
            <Link className="btn btn-primary btn-sm" to="/observe">
              ✎ {t("action.record")}
            </Link>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                void signOut();
              }}
              title={account?.email ? `Signed in as ${account.email}` : "Sign out"}
            >
              Sign out
            </button>
          </div>
        </header>
        <main className="content">
          {account && !account.email_verified && (
            <div
              className="card card-tight"
              style={{
                marginBottom: 16,
                background: "#fff7e6",
                borderColor: "rgba(180, 120, 0, 0.25)",
              }}
            >
              <div className="row-between" style={{ gap: 12, alignItems: "flex-start" }}>
                <div className="small">
                  <strong>Verify your email.</strong> We sent a confirmation link to{" "}
                  {account.email}. Confirming it secures the account and lets you reset the
                  password by email.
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
                  {verifyBusy ? <span className="spinner" /> : "Resend link"}
                </button>
              </div>
            </div>
          )}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
