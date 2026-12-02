import { useCallback, useEffect, useMemo, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { LoadingScreen } from "./components/ui";
import api, { authToken } from "./lib/api";
import { StoreContext } from "./lib/store";
import AddCrop from "./pages/AddCrop";
import Alerts from "./pages/Alerts";
import Auth from "./pages/Auth";
import CropDetail from "./pages/CropDetail";
import Crops from "./pages/Crops";
import Dashboard from "./pages/Dashboard";
import Fields from "./pages/Fields";
import Observations from "./pages/Observations";
import Onboarding from "./pages/Onboarding";
import Profile from "./pages/Profile";
import RecordObservation from "./pages/RecordObservation";
import Reliability from "./pages/Reliability";

const STORAGE_KEY = "folksense.activeFarmer";

export default function App() {
  const [meta, setMeta] = useState<any>(null);
  const [account, setAccount] = useState<any>(null);
  const [farmers, setFarmers] = useState<any[]>([]);
  const [farmerId, setFarmerId] = useState<string | null>(
    () => localStorage.getItem(STORAGE_KEY),
  );
  const [loading, setLoading] = useState(true);
  const [bootError, setBootError] = useState<string | null>(null);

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
      return params.has("verify") || params.has("reset");
    } catch {
      return false;
    }
  })();

  if (!account || authLink) {
    return <Auth onAuthenticated={signIn} />;
  }

  if (!farmer) {
    return (
      <StoreContext.Provider value={store}>
        <Routes>
          <Route path="*" element={<Onboarding />} />
        </Routes>
      </StoreContext.Provider>
    );
  }

  return (
    <StoreContext.Provider value={store}>
      <Routes>
        <Route path="/onboarding" element={<Onboarding />} />
        <Route path="/login" element={<Navigate to="/" replace />} />
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="crops" element={<Crops />} />
          <Route path="crops/new" element={<AddCrop />} />
          <Route path="crops/:cropId" element={<CropDetail />} />
          <Route path="observe" element={<RecordObservation />} />
          <Route path="observations" element={<Observations />} />
          <Route path="reliability" element={<Reliability />} />
          <Route path="alerts" element={<Alerts />} />
          <Route path="fields" element={<Fields />} />
          <Route path="profile" element={<Profile />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </StoreContext.Provider>
  );
}
