import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Badge,
  Banner,
  Card,
  Field,
  Spinner,
  useAsync,
  useToast,
} from "../components/ui";
import api from "../lib/api";
import { num, todayISO } from "../lib/format";
import { useStore } from "../lib/store";

export default function Fields() {
  const { farmer, meta, reloadFarmers } = useStore();
  const toast = useToast();
  const [params] = useSearchParams();
  const first = params.get("first") === "1";

  const data = useAsync(() => api.farms(farmer.id), [farmer.id]);
  const farms = data.data?.farms ?? [];

  const [form, setForm] = useState({
    name: "",
    area_acres: "",
    village: farmer.village ?? "",
    district: farmer.district ?? "",
    irrigation: "rainfed",
    soil_type: "",
    location_ref: "",
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>(null);

  const update = (key: string, value: any) => setForm((prev) => ({ ...prev, [key]: value }));

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    if (form.name.trim().length < 2) {
      setError("Give the field a short name, e.g. “North block”.");
      return;
    }
    if (!form.area_acres || Number(form.area_acres) <= 0) {
      setError("Enter the field area in acres.");
      return;
    }
    setSaving(true);
    try {
      await api.createFarm({
        farmer_id: farmer.id,
        name: form.name.trim(),
        area_acres: Number(form.area_acres),
        village: form.village,
        district: form.district || farmer.district,
        latitude: coords?.lat ?? null,
        longitude: coords?.lon ?? null,
        location_ref: form.location_ref,
        irrigation: form.irrigation,
        soil_type: form.soil_type,
      });
      toast("Field registered");
      setForm((prev) => ({ ...prev, name: "", area_acres: "", soil_type: "", location_ref: "" }));
      setCoords(null);
      await data.reload();
    } catch (err: any) {
      setError(err?.detail || "Could not register the field");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id: string) => {
    if (!window.confirm("Remove this field? This cannot be undone.")) return;
    try {
      await api.deleteFarm(id);
      toast("Field removed");
      await data.reload();
      await reloadFarmers();
    } catch (err: any) {
      toast(err?.detail || "Could not remove the field", "error");
    }
  };

  const locate = () => {
    if (!navigator.geolocation) {
      toast("Geolocation is not available in this browser", "error");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({ lat: pos.coords.latitude, lon: pos.coords.longitude });
        setLocating(false);
        toast("Field coordinates captured");
      },
      () => {
        setLocating(false);
        toast("Could not read location; the district centroid will be used", "error");
      },
      { timeout: 8000 },
    );
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="row-between">
        <div>
          <h1>Fields</h1>
          <div className="small muted">
            Fields carry the location used for weather lookups and the area used for crop
            records.
          </div>
        </div>
        {farms.length > 0 && (
          <Link className="btn btn-primary" to="/crops/new">
            + Add crop
          </Link>
        )}
      </div>

      {first && (
        <Banner kind="ok">
          Profile created. Step 2: register your first field so weather and crop records have a
          location.
        </Banner>
      )}

      {data.loading && <Spinner label="Loading fields…" />}
      {data.error && <Banner kind="error">{data.error}</Banner>}

      <div className="split">
        <div className="stack" style={{ gap: 12 }}>
          {!data.loading && farms.length === 0 && (
            <Card>
              <div className="empty">
                <div className="empty-title">No fields yet</div>
                <div className="small">Register your first field using the form.</div>
              </div>
            </Card>
          )}
          {farms.map((farm: any) => (
            <Card key={farm.id}>
              <div className="row-between" style={{ alignItems: "flex-start" }}>
                <div>
                  <h3>{farm.name}</h3>
                  <div className="small muted">
                    {num(farm.area_acres)} acres · {farm.village || "—"} · {farm.district}
                  </div>
                  <div className="row" style={{ gap: 6, marginTop: 8 }}>
                    <Badge tone="badge-green">{farm.region}</Badge>
                    <Badge tone="badge-gray">{farm.irrigation}</Badge>
                    {farm.soil_type && <Badge tone="badge-gray">{farm.soil_type}</Badge>}
                  </div>
                  {farm.location_ref && (
                    <div className="tiny muted" style={{ marginTop: 6 }}>
                      {farm.location_ref}
                    </div>
                  )}
                  <div className="tiny muted" style={{ marginTop: 4 }}>
                    {farm.latitude && farm.longitude
                      ? `Coordinates ${farm.latitude.toFixed(3)}, ${farm.longitude.toFixed(3)}`
                      : "Using district centroid for weather"}
                  </div>
                </div>
                <button className="btn btn-sm btn-danger" onClick={() => remove(farm.id)}>
                  Remove
                </button>
              </div>
            </Card>
          ))}
        </div>

        <Card title="Register a field" sub="Area and location are required for crop records.">
          {error && (
            <div style={{ marginBottom: 12 }}>
              <Banner kind="error">{error}</Banner>
            </div>
          )}
          <form onSubmit={submit}>
            <Field label="Field name">
              <input
                value={form.name}
                onChange={(e) => update("name", e.target.value)}
                placeholder="e.g. North block"
                required
              />
            </Field>
            <div className="grid grid-2">
              <Field label="Area (acres)">
                <input
                  type="number"
                  min="0.1"
                  step="0.1"
                  value={form.area_acres}
                  onChange={(e) => update("area_acres", e.target.value)}
                  required
                />
              </Field>
              <Field label="Irrigation">
                <select
                  value={form.irrigation}
                  onChange={(e) => update("irrigation", e.target.value)}
                >
                  {(meta?.irrigation_options ?? ["rainfed"]).map((opt: string) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Village">
                <input value={form.village} onChange={(e) => update("village", e.target.value)} />
              </Field>
              <Field label="District">
                <select value={form.district} onChange={(e) => update("district", e.target.value)}>
                  <option value="">Use profile district</option>
                  {(meta?.districts ?? []).map((d: string) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Soil type (optional)">
                <input
                  value={form.soil_type}
                  onChange={(e) => update("soil_type", e.target.value)}
                  placeholder="e.g. red sandy loam"
                />
              </Field>
              <Field label="Location reference (optional)">
                <input
                  value={form.location_ref}
                  onChange={(e) => update("location_ref", e.target.value)}
                  placeholder="e.g. near the tank"
                />
              </Field>
            </div>

            <button
              type="button"
              className="btn btn-sm"
              onClick={locate}
              disabled={locating}
              style={{ marginBottom: 12 }}
            >
              {locating ? <span className="spinner" /> : "◎"} Use my current location
            </button>
            {coords && (
              <div className="tiny muted" style={{ marginBottom: 10 }}>
                Coordinates: {coords.lat.toFixed(4)}, {coords.lon.toFixed(4)}
              </div>
            )}

            <button className="btn btn-primary btn-block" type="submit" disabled={saving}>
              {saving ? <span className="spinner" /> : "Register field"}
            </button>
          </form>
          <div className="tiny muted" style={{ marginTop: 10 }}>
            Reference date {todayISO()} · weather uses the field coordinates, falling back to the
            district centroid.
          </div>
        </Card>
      </div>
    </div>
  );
}
