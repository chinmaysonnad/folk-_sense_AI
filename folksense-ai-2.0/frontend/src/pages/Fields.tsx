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
import { useI18n } from "../lib/i18n";
import { useStore } from "../lib/store";

export default function Fields() {
  const { farmer, meta, reloadFarmers } = useStore();
  const { t } = useI18n();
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
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");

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
    const latitude = lat.trim() === "" ? null : Number(lat);
    const longitude = lon.trim() === "" ? null : Number(lon);
    if ((latitude === null) !== (longitude === null)) {
      setError("Enter both latitude and longitude, or leave both empty.");
      return;
    }
    if (latitude !== null && (Number.isNaN(latitude) || latitude < -90 || latitude > 90)) {
      setError("Latitude must be a number between -90 and 90.");
      return;
    }
    if (longitude !== null && (Number.isNaN(longitude) || longitude < -180 || longitude > 180)) {
      setError("Longitude must be a number between -180 and 180.");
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
        latitude,
        longitude,
        location_ref: form.location_ref,
        irrigation: form.irrigation,
        soil_type: form.soil_type,
      });
      toast("Field registered");
      setForm((prev) => ({ ...prev, name: "", area_acres: "", soil_type: "", location_ref: "" }));
      setLat("");
      setLon("");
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
      toast("This browser has no location support. Type the coordinates below.", "error");
      return;
    }
    if (!window.isSecureContext) {
      toast(
        "Location only works over HTTPS or on localhost. Type the coordinates below instead.",
        "error",
      );
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(pos.coords.latitude.toFixed(6));
        setLon(pos.coords.longitude.toFixed(6));
        setLocating(false);
        toast("Location captured — check the coordinates before saving");
      },
      (err) => {
        setLocating(false);
        const message =
          err.code === 1
            ? "Location permission was blocked. Allow it in the browser, or type the coordinates below."
            : err.code === 2
              ? "The device could not get a position fix. Go outdoors and retry, or type the coordinates below."
              : "Getting the location timed out. Retry, or type the coordinates below.";
        toast(message, "error");
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 },
    );
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="row-between">
        <div>
          <h1>{t("Fields")}</h1>
          <div className="small muted">
            {t(
              "Fields carry the location used for weather lookups and the area used for crop records.",
            )}
          </div>
        </div>
        {farms.length > 0 && (
          <Link className="btn btn-primary" to="/crops/new">
            + {t("Add crop")}
          </Link>
        )}
      </div>

      {first && (
        <Banner kind="ok">
          Profile created. Step 2: register your first field so weather and crop records have a
          location.
        </Banner>
      )}

      {data.loading && <Spinner label={t("Loading fields…")} />}
      {data.error && <Banner kind="error">{data.error}</Banner>}

      <div className="split">
        <div className="stack" style={{ gap: 12 }}>
          {!data.loading && farms.length === 0 && (
            <Card>
              <div className="empty">
                <div className="empty-title">{t("No fields yet")}</div>
                <div className="small">{t("Register your first field using the form.")}</div>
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
                      ? t("Coordinates {lat}, {lng}", {
                          lat: farm.latitude.toFixed(3),
                          lng: farm.longitude.toFixed(3),
                        })
                      : t("Using district centroid for weather")}
                  </div>
                </div>
                <button className="btn btn-sm btn-danger" onClick={() => remove(farm.id)}>
                  {t("Remove")}
                </button>
              </div>
            </Card>
          ))}
        </div>

        <Card
          title={t("Register a field")}
          sub={t("Area and location are required for crop records.")}
        >
          {error && (
            <div style={{ marginBottom: 12 }}>
              <Banner kind="error">{error}</Banner>
            </div>
          )}
          <form onSubmit={submit}>
            <Field label={t("Field name")}>
              <input
                value={form.name}
                onChange={(e) => update("name", e.target.value)}
                placeholder="e.g. North block"
                required
              />
            </Field>
            <div className="grid grid-2">
              <Field label={t("Area (acres)")}>
                <input
                  type="number"
                  min="0.1"
                  step="0.1"
                  value={form.area_acres}
                  onChange={(e) => update("area_acres", e.target.value)}
                  required
                />
              </Field>
              <Field label={t("Irrigation")}>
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
              <Field label={t("Village")}>
                <input value={form.village} onChange={(e) => update("village", e.target.value)} />
              </Field>
              <Field label={t("District")}>
                <select value={form.district} onChange={(e) => update("district", e.target.value)}>
                  <option value="">{t("Use profile district")}</option>
                  {(meta?.districts ?? []).map((d: string) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label={t("Soil type (optional)")}>
                <input
                  value={form.soil_type}
                  onChange={(e) => update("soil_type", e.target.value)}
                  placeholder="e.g. red sandy loam"
                />
              </Field>
              <Field label={t("Location reference (optional)")}>
                <input
                  value={form.location_ref}
                  onChange={(e) => update("location_ref", e.target.value)}
                  placeholder="e.g. near the tank"
                />
              </Field>
            </div>

            <div className="grid grid-2">
              <Field label={t("Latitude (optional)")}>
                <input
                  value={lat}
                  onChange={(e) => setLat(e.target.value)}
                  inputMode="decimal"
                  placeholder="e.g. 15.3173"
                />
              </Field>
              <Field label={t("Longitude (optional)")}>
                <input
                  value={lon}
                  onChange={(e) => setLon(e.target.value)}
                  inputMode="decimal"
                  placeholder="e.g. 75.7139"
                />
              </Field>
            </div>

            <div className="row" style={{ marginBottom: 10 }}>
              <button type="button" className="btn btn-sm" onClick={locate} disabled={locating}>
                {locating ? <span className="spinner" /> : "◎"} {t("Use my current location")}
              </button>
              {(lat || lon) && (
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    setLat("");
                    setLon("");
                  }}
                >
                  {t("Clear")}
                </button>
              )}
            </div>
            <div className="tiny muted" style={{ marginBottom: 12 }}>
              Leave both empty to use the district centre. You can type the coordinates from
              Google Maps (right-click the spot → copy the two numbers).
            </div>

            <button className="btn btn-primary btn-block" type="submit" disabled={saving}>
              {saving ? <span className="spinner" /> : t("Register field")}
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
