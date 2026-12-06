import {
  createContext,
  ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { sourceLabel } from "../lib/format";
import { LogoMark } from "./Logo";

/* ------------------------------------------------------------------ toasts */

type ToastKind = "ok" | "error";
type ToastItem = { id: number; message: string; kind: ToastKind };
type ToastFn = (message: string, kind?: ToastKind) => void;

const ToastContext = createContext<ToastFn>(() => undefined);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const counter = useRef(0);

  const push = useCallback<ToastFn>((message, kind = "ok") => {
    const id = ++counter.current;
    setItems((prev) => [...prev, { id, message, kind }]);
    setTimeout(() => setItems((prev) => prev.filter((t) => t.id !== id)), 5200);
  }, []);

  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`}>
            {t.message}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);

/* ------------------------------------------------------------------- cards */

export function Card({
  title,
  sub,
  actions,
  children,
  className = "",
  flush = false,
  style,
}: {
  title?: ReactNode;
  sub?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  className?: string;
  flush?: boolean;
  style?: React.CSSProperties;
}) {
  return (
    <section className={`card ${flush ? "flush" : ""} ${className}`} style={style}>
      {(title || actions) && (
        <div className={`card-head ${flush ? "card-tight" : ""}`}>
          <div>
            {title && <div className="card-title">{title}</div>}
            {sub && <div className="card-sub">{sub}</div>}
          </div>
          {actions && <div className="row">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function Stat({
  label,
  value,
  note,
}: {
  label: string;
  value: ReactNode;
  note?: ReactNode;
}) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {note && <div className="stat-note">{note}</div>}
    </div>
  );
}

export function Badge({
  children,
  tone = "gray",
  title,
}: {
  children: ReactNode;
  tone?: string;
  title?: string;
}) {
  return (
    <span className={`badge ${tone}`} title={title}>
      {children}
    </span>
  );
}

const PROVENANCE_TONE: Record<string, string> = {
  official_forecast: "official",
  model_forecast: "model",
  historical_measurement: "historical",
  folk_evidence: "folk",
  ai_interpretation: "ai",
  crop_schedule: "crop",
  verified_pest_records: "verified",
};

export function Provenance({ source }: { source?: string }) {
  if (!source) return null;
  const tone = PROVENANCE_TONE[source] ?? "official";
  return <span className={`provenance prov-${tone}`}>{sourceLabel(source)}</span>;
}

export function Empty({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <div className="empty-title">{title}</div>
      {children && <div className="small">{children}</div>}
      {action && <div style={{ marginTop: 14 }}>{action}</div>}
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="row" style={{ gap: 8 }}>
      <span className="spinner" />
      {label && <span className="small muted">{label}</span>}
    </span>
  );
}

export function LoadingScreen({ label = "Loading your farm…" }: { label?: string }) {
  return (
    <div className="loading-screen">
      <LogoMark size={48} />
      <div className="small">{label}</div>
    </div>
  );
}

export function Field({
  label,
  hint,
  children,
  full,
}: {
  label?: string;
  hint?: ReactNode;
  children: ReactNode;
  full?: boolean;
}) {
  return (
    <div className={`field ${full ? "full" : ""}`}>
      {label && <label>{label}</label>}
      {children}
      {hint && <div className="field-hint">{hint}</div>}
    </div>
  );
}

export function Banner({
  kind = "info",
  icon,
  children,
}: {
  kind?: "info" | "demo" | "warn" | "ok" | "error";
  icon?: string;
  children: ReactNode;
}) {
  const defaultIcon =
    kind === "error" ? "!" : kind === "warn" ? "△" : kind === "demo" ? "◇" : kind === "ok" ? "✓" : "i";
  return (
    <div className={`banner banner-${kind}`}>
      <span className="banner-icon">{icon ?? defaultIcon}</span>
      <div>{children}</div>
    </div>
  );
}

export function Tabs({
  items,
  value,
  onChange,
}: {
  items: { value: string; label: string }[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="tabs" role="tablist">
      {items.map((item) => (
        <button
          key={item.value}
          role="tab"
          aria-selected={value === item.value}
          className={`tab ${value === item.value ? "active" : ""}`}
          onClick={() => onChange(item.value)}
          type="button"
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}

/** Runs an async loader with consistent loading/error state. */
export function useAsync<T>(loader: () => Promise<T>, deps: any[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    loader()
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((err) => {
        if (!cancelled) setError(err?.detail || err?.message || "Something went wrong");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce]);

  return { data, error, loading, reload: () => setNonce((n) => n + 1), setData };
}

export function useNow(intervalMs = 60000) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return useMemo(() => now, [now]);
}
