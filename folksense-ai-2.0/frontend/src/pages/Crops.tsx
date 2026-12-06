import { useState } from "react";
import { Link } from "react-router-dom";
import CropCard from "../components/CropCard";
import { Banner, Card, Empty, Spinner, Tabs, useAsync } from "../components/ui";
import api from "../lib/api";
import { useI18n } from "../lib/i18n";
import { useStore } from "../lib/store";

export default function Crops() {
  const { farmer } = useStore();
  const { t } = useI18n();
  const [status, setStatus] = useState("active");
  const crops = useAsync(
    () => api.crops(farmer.id, status === "all" ? undefined : status),
    [farmer.id, status],
  );

  const rows = crops.data?.crops ?? [];

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="row-between">
        <div>
          <h1>{t("Crops")}</h1>
          <div className="small muted">
            {t(
              "Every crop carries a curated variety schedule. Durations are never invented by an AI model.",
            )}
          </div>
        </div>
        <div className="row">
          <Tabs
            value={status}
            onChange={setStatus}
            items={[
              { value: "active", label: t("Active") },
              { value: "all", label: t("All") },
              { value: "harvested", label: t("Harvested") },
              { value: "abandoned", label: t("Archived") },
            ]}
          />
          <Link className="btn btn-primary" to="/crops/new">
            + {t("Add crop")}
          </Link>
        </div>
      </div>

      {crops.loading && <Spinner label={t("Loading crops…")} />}
      {crops.error && <Banner kind="error">{crops.error}</Banner>}

      {!crops.loading && rows.length === 0 && (
        <Card title={t("No crops in this view")}>
          <Empty
            title={t("Nothing here yet")}
            action={
              <Link className="btn btn-primary" to="/crops/new">
                {t("Register a crop")}
              </Link>
            }
          >
            {t("Add a crop to calculate its estimated stage and harvest window.")}
          </Empty>
        </Card>
      )}

      <div className="grid grid-auto">
        {rows.map((crop: any) => (
          <CropCard key={crop.id} crop={crop} />
        ))}
      </div>
    </div>
  );
}
