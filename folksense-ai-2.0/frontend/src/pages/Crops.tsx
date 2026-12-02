import { useState } from "react";
import { Link } from "react-router-dom";
import CropCard from "../components/CropCard";
import { Banner, Card, Empty, Spinner, Tabs, useAsync } from "../components/ui";
import api from "../lib/api";
import { useStore } from "../lib/store";

export default function Crops() {
  const { farmer } = useStore();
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
          <h1>Crops</h1>
          <div className="small muted">
            Every crop carries a curated variety schedule. Durations are never invented by an
            AI model.
          </div>
        </div>
        <div className="row">
          <Tabs
            value={status}
            onChange={setStatus}
            items={[
              { value: "active", label: "Active" },
              { value: "all", label: "All" },
              { value: "harvested", label: "Harvested" },
              { value: "abandoned", label: "Archived" },
            ]}
          />
          <Link className="btn btn-primary" to="/crops/new">
            + Add crop
          </Link>
        </div>
      </div>

      {crops.loading && <Spinner label="Loading crops…" />}
      {crops.error && <Banner kind="error">{crops.error}</Banner>}

      {!crops.loading && rows.length === 0 && (
        <Card title="No crops in this view">
          <Empty
            title="Nothing here yet"
            action={
              <Link className="btn btn-primary" to="/crops/new">
                Register a crop
              </Link>
            }
          >
            Add a crop to calculate its estimated stage and harvest window.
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
