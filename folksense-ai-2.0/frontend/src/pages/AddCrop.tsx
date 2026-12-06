import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Banner, Card, Field, Spinner, useAsync, useToast } from "../components/ui";
import api from "../lib/api";
import { addDaysISO, fmtDate, num, todayISO } from "../lib/format";
import { useI18n } from "../lib/i18n";
import { useStore } from "../lib/store";

export default function AddCrop() {
  const { farmer } = useStore();
  const { t } = useI18n();
  const navigate = useNavigate();
  const toast = useToast();

  const data = useAsync(
    () =>
      Promise.all([
        api.catalogue(),
        api.farms(farmer.id),
      ]).then(([catalogue, farms]) => ({ catalogue, farms: farms.farms })),
    [farmer.id],
  );

  const [cropKey, setCropKey] = useState("");
  const [varietyId, setVarietyId] = useState("");
  const [farmId, setFarmId] = useState("");
  const [area, setArea] = useState("");
  const [plantingDate, setPlantingDate] = useState(todayISO());
  const [method, setMethod] = useState("sowing");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const crops = data.data?.catalogue?.crops ?? [];
  const farms = data.data?.farms ?? [];
  const selectedCrop = crops.find((c: any) => c.crop_key === cropKey);
  const varieties = selectedCrop?.varieties ?? [];
  const variety = varieties.find((v: any) => v.id === varietyId);
  const farm = farms.find((f: any) => f.id === farmId);

  const suitability = useMemo(() => {
    if (!variety || !farm) return null;
    if (!variety.regions?.length) return null;
    return variety.regions.includes(farm.region)
      ? { ok: true, text: `${variety.crop_name} ${variety.variety} is catalogued for ${farm.region}.` }
      : {
          ok: false,
          text: `${variety.crop_name} ${variety.variety} is catalogued for ${variety.regions.join(
            ", ",
          )} — not ${farm.region}. The timeline is still available but should be treated as indicative.`,
        };
  }, [variety, farm]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!cropKey || !varietyId) {
      setError("Choose a crop and variety from the curated catalogue.");
      return;
    }
    if (!farmId) {
      setError("Choose the field where this crop was planted.");
      return;
    }
    if (!area || Number(area) <= 0) {
      setError("Enter the planted area in acres.");
      return;
    }
    if (!plantingDate) {
      setError("Enter the sowing or transplanting date.");
      return;
    }
    setSaving(true);
    try {
      const res = await api.registerCrop({
        farmer_id: farmer.id,
        farm_id: farmId,
        variety_id: varietyId,
        area_acres: Number(area),
        planting_date: plantingDate,
        planting_method: method,
        farmer_notes: notes,
      });
      toast(
        res.suitability_warning
          ? "Crop registered. Note the region suitability warning."
          : `Crop registered. Estimated ${res.timeline.current_stage?.name ?? "stage"} calculated.`,
      );
      navigate(`/crops/${res.crop.id}`);
    } catch (err: any) {
      setError(err?.detail || "Could not register the crop");
    } finally {
      setSaving(false);
    }
  };

  if (data.loading) return <Spinner label={t("Loading the crop catalogue…")} />;
  if (data.error) return <Banner kind="error">{data.error}</Banner>;

  return (
    <div className="stack" style={{ gap: 18, maxWidth: 860 }}>
      <div>
        <h1>{t("Add a crop")}</h1>
        <div className="small muted">
          {t(
            "The lifecycle engine retrieves the stored duration range and stage schedule for the variety you choose.",
          )}
        </div>
      </div>

      {farms.length === 0 && (
        <Banner kind="warn">
          {t("You need a field before registering a crop.")}{" "}
          <Link to="/fields">{t("Register your first field →")}</Link>
        </Banner>
      )}

      {error && <Banner kind="error">{error}</Banner>}

      <Card>
        <form onSubmit={submit}>
          <div className="form-grid">
            <Field label={t("Crop")}>
              <select
                value={cropKey}
                onChange={(e) => {
                  setCropKey(e.target.value);
                  setVarietyId("");
                }}
                required
              >
                <option value="">{t("Select crop")}</option>
                {crops.map((c: any) => (
                  <option key={c.crop_key} value={c.crop_key}>
                    {c.crop_name}
                  </option>
                ))}
              </select>
            </Field>

            <Field
              label={t("Variety")}
              hint={
                selectedCrop?.season_notes ? selectedCrop.season_notes : undefined
              }
            >
              <select
                value={varietyId}
                onChange={(e) => setVarietyId(e.target.value)}
                disabled={!cropKey}
                required
              >
                <option value="">{t("Select variety")}</option>
                {varieties.map((v: any) => (
                  <option key={v.id} value={v.id}>
                    {v.variety} ({v.duration_min_days}–{v.duration_max_days} days)
                  </option>
                ))}
              </select>
            </Field>

            <Field label={t("Field")}>
              <select value={farmId} onChange={(e) => setFarmId(e.target.value)} required>
                <option value="">{t("Select field")}</option>
                {farms.map((f: any) => (
                  <option key={f.id} value={f.id}>
                    {f.name} · {num(f.area_acres)} acres
                  </option>
                ))}
              </select>
            </Field>

            <Field label={t("Planted area (acres)")}>
              <input
                type="number"
                min="0.1"
                step="0.1"
                value={area}
                onChange={(e) => setArea(e.target.value)}
                placeholder="e.g. 1.5"
                required
              />
            </Field>

            <Field label={t("Sowing / transplanting date")}>
              <input
                type="date"
                value={plantingDate}
                max={todayISO()}
                onChange={(e) => setPlantingDate(e.target.value)}
                required
              />
            </Field>

            <Field label={t("Method")}>
              <select value={method} onChange={(e) => setMethod(e.target.value)}>
                <option value="sowing">{t("Direct sowing")}</option>
                <option value="transplanting">{t("Transplanting")}</option>
              </select>
            </Field>

            <Field label={t("Notes (optional)")} full>
              <textarea
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Seed source, irrigation, anything the field team should know"
                style={{ minHeight: 70 }}
              />
            </Field>
          </div>

          {variety && (
            <div className="card card-tight" style={{ background: "var(--paper-2)", marginBottom: 14 }}>
              <div className="row" style={{ gap: 16, flexWrap: "wrap" }}>
                <span className="chip">
                  {t("Duration")} <strong>{variety.duration_min_days}–{variety.duration_max_days} {t("days")}</strong>
                </span>
                <span className="chip">
                  {t("Estimated maturity")}{" "}
                  <strong>
                    {fmtDate(
                      addDaysISO(
                        plantingDate,
                        Math.round((variety.duration_min_days + variety.duration_max_days) / 2),
                      ),
                    )}
                  </strong>
                </span>
                <span className="chip">
                  {t("Harvest window")}{" "}
                  <strong>
                    {fmtDate(addDaysISO(plantingDate, variety.duration_min_days))} –{" "}
                    {fmtDate(addDaysISO(plantingDate, variety.duration_max_days))}
                  </strong>
                </span>
              </div>
              <div className="tiny muted" style={{ marginTop: 8 }}>
                Source: {variety.source}. Harvest dates are estimates, not guarantees.
              </div>
              {suitability && (
                <div
                  className="tiny"
                  style={{ marginTop: 6, color: suitability.ok ? "var(--green-700)" : "var(--amber)" }}
                >
                  {suitability.text}
                </div>
              )}
            </div>
          )}

          <div className="row">
            <button className="btn btn-primary" type="submit" disabled={saving || farms.length === 0}>
              {saving ? <span className="spinner" /> : t("Register crop")}
            </button>
            <Link className="btn" to="/crops">
              {t("Cancel")}
            </Link>
          </div>
        </form>
      </Card>
    </div>
  );
}
