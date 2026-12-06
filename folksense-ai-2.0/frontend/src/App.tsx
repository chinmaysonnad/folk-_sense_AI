import { useCallback, useEffect, useMemo, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { LoadingScreen } from "./components/ui";
import api, { authToken } from "./lib/api";
import { LanguageContext, LANGUAGE_OPTIONS, translate, type Lang } from "./lib/i18n";
import { StoreContext } from "./lib/store";
import AddCrop from "./pages/AddCrop";
import Alerts from "./pages/Alerts";
import Auth from "./pages/Auth";
import CropDetail from "./pages/CropDetail";
import Crops from "./pages/Crops";
import Dashboard from "./pages/Dashboard";
import Fields from "./pages/Fields";
import Onboarding from "./pages/Onboarding";
import Profile from "./pages/Profile";
import Remedies from "./pages/Remedies";
import Ask from "./pages/Ask";
import MyObservations from "./pages/MyObservations";
import Reliability from "./pages/Reliability";

const STORAGE_KEY = "folksense.activeFarmer";
const LANGUAGE_KEY = "folksense.language";

function readStoredLang(): Lang {
  try {
    const value = localStorage.getItem(LANGUAGE_KEY);
    if (value && LANGUAGE_OPTIONS.some((option) => option.code === value)) {
      return value as Lang;
    }
  } catch {
    /* storage can be blocked; fall back to English */
  }
  return "en";
}

export default function App() {
  const [meta, setMeta] = useState<any>(null);
  const [account, setAccount] = useState<any>(null);
  const [farmers, setFarmers] = useState<any[]>([]);
  const [farmerId, setFarmerId] = useState<string | null>(
    () => localStorage.getItem(STORAGE_KEY),
  );
  const [loading, setLoading] = useState(true);
  const [bootError, setBootError] = useState<string | null>(null);
  const [lang, setLangState] = useState<Lang>(readStoredLang);

  const load = useCallback(async () => {
    setBootError(null);
    if (!authToken.get()) {
      setAccount(null);
      setFarmers([]);
      setLoading(false);
      return;
    }
    try {
      const [me, metaRes, farmersRes] = await Promise.all([
        api.me(),
        api.meta(),
        api.farmers(),
      ]);
      setAccount(me.account);
      setMeta(metaRes);
      setFarmers(farmersRes.farmers);
      setFarmerId((current) => {
        if (current && farmersRes.farmers.some((f: any) => f.id === current)) return current;
        return farmersRes.farmers[0]?.id ?? null;
      });
    } catch (err: any) {
      if (err?.status === 401) {
        authToken.set(null);
        setAccount(null);
        setFarmers([]);
      } else {
        setBootError(err?.detail || err?.message || "Could not load the application");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    const onUnauthorized = () => {
      setAccount(null);
      setFarmers([]);
    };
    window.addEventListener("folksense:unauthorized", onUnauthorized);
    return () => window.removeEventListener("folksense:unauthorized", onUnauthorized);
  }, []);

  useEffect(() => {
    if (!farmerId) return;
    const exists = farmers.some((f) => f.id === farmerId);
    if (exists) localStorage.setItem(STORAGE_KEY, farmerId);
  }, [farmerId, farmers]);

  const signIn = useCallback(async () => {
    setLoading(true);
    await load();
  }, [load]);

  const signOut = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      /* the token is dropped locally even if the call fails */
    }
    authToken.set(null);
    localStorage.removeItem(STORAGE_KEY);
    setAccount(null);
    setFarmers([]);
    setFarmerId(null);
  }, []);

  const farmer = useMemo(
    () => farmers.find((f) => f.id === farmerId) ?? null,
    [farmers, farmerId],
  );

  const setFarmer = useCallback((next: any) => {
    setFarmerId(next?.id ?? null);
    if (next?.id) localStorage.setItem(STORAGE_KEY, next.id);
    else localStorage.removeItem(STORAGE_KEY);
  }, []);

  const reloadFarmers = useCallback(async () => {
    const res = await api.farmers();
    setFarmers(res.farmers);
    return res.farmers;
  }, []);

  const reloadMeta = useCallback(async () => {
    const res = await api.meta();
    setMeta(res);
  }, []);

  const season = meta?.current_season ?? "rabi";

  // The profile language is the source of truth; the stored copy covers the
  // gap before the farmer list has loaded and keeps sign-out screens in step.
  useEffect(() => {
    const next = farmer?.language as Lang | undefined;
    if (next && next !== lang && LANGUAGE_OPTIONS.some((option) => option.code === next)) {
      setLangState(next);
    }
    // Only follow the profile when the active farmer changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [farmer?.id]);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    try {
      localStorage.setItem(LANGUAGE_KEY, next);
    } catch {
      /* storage can be blocked; the choice still applies for this session */
    }
  }, []);

  const i18n = useMemo(
    () => ({
      lang,
      setLang,
      t: (text: string, vars?: Record<string, string | number>) => translate(lang, text, vars),
    }),
    [lang, setLang],
  );

  const store = useMemo(
    () => ({
      meta,
      account,
      farmer,
      farmers,
      setFarmer,
      reloadFarmers,
      reloadMeta,
      signOut,
      season,
    }),
    [meta, account, farmer, farmers, setFarmer, reloadFarmers, reloadMeta, signOut, season],
  );

  if (loading) return <LoadingScreen />;

  if (bootError) {
    return (
      <div className="loading-screen" style={{ display: "block", padding: "12vh 24px" }}>
        <div style={{ maxWidth: 560, margin: "0 auto" }}>
          <div className="card">
            <h2 style={{ marginBottom: 8 }}>The app cannot reach its API</h2>
            <p className="muted small">{bootError}</p>
            <p className="small">
              Make sure the FastAPI server is running on port 8000. In development the Vite
              server proxies <span className="kbd">/api</span> to it.
            </p>
            <button className="btn btn-primary" onClick={() => window.location.reload()}>
              Try again
            </button>
          </div>
        </div>
      </div>
    );
  }

  const authLink = (() => {
    try {
      const params = new URLSearchParams(window.location.search);
      if (params.has("verify") || params.has("reset")) return true;
      // Supabase confirmation/reset links return the session in the fragment.
      const hash = new URLSearchParams(window.location.hash.replace(/^#/, ""));
      return hash.has("access_token") || hash.has("error_description");
    } catch {
      return false;
    }
  })();

  if (!account || authLink) {
    return <Auth onAuthenticated={signIn} />;
  }

  if (!farmer) {
    return (
      <LanguageContext.Provider value={i18n}>
        <StoreContext.Provider value={store}>
          <Routes>
            <Route path="*" element={<Onboarding />} />
          </Routes>
        </StoreContext.Provider>
      </LanguageContext.Provider>
    );
  }

  return (
    <LanguageContext.Provider value={i18n}>
    <StoreContext.Provider value={store}>
      <Routes>
        <Route path="/onboarding" element={<Onboarding />} />
        <Route path="/login" element={<Navigate to="/" replace />} />
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="crops" element={<Crops />} />
          <Route path="crops/new" element={<AddCrop />} />
          <Route path="crops/:cropId" element={<CropDetail />} />
          <Route path="ask" element={<Ask />} />
          <Route path="observe" element={<Navigate to="/ask" replace />} />
          <Route path="remedies" element={<Remedies />} />
          <Route path="beliefs" element={<Navigate to="/remedies" replace />} />
          <Route path="observations" element={<MyObservations />} />
          <Route path="reliability" element={<Reliability />} />
          <Route path="alerts" element={<Alerts />} />
          <Route path="fields" element={<Fields />} />
          <Route path="profile" element={<Profile />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </StoreContext.Provider>
    </LanguageContext.Provider>
  );
}
