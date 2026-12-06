import { useState } from "react";
import FolkChat from "../components/FolkChat";
import { LANGUAGE_OPTIONS, useI18n } from "../lib/i18n";
import { useStore } from "../lib/store";

export default function Ask() {
  const { farmer } = useStore();
  const { t } = useI18n();
  const [language, setLanguage] = useState<string>(farmer.language || "en");

  return (
    <div className="stack" style={{ gap: 18, maxWidth: 980 }}>
      <div className="row-between" style={{ alignItems: "flex-end", gap: 12, flexWrap: "wrap" }}>
        <div>
          <span className="eyebrow">{t("Ask FolkSense")}</span>
          <h1>{t("What's troubling your farm?")}</h1>
          <div className="small muted">
            {t("Describe a pest, disease, weather worry or field sign. Get prevention tips, actions and when it usually strikes in your area.")}
          </div>
        </div>
        <select
          className="input"
          style={{ width: 170 }}
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          aria-label="Language"
        >
          {LANGUAGE_OPTIONS.map((l) => (
            <option key={l.code} value={l.code}>
              {l.native}
            </option>
          ))}
        </select>
      </div>
      <div className="card">
        <FolkChat key={`${farmer.id}-${language}`} farmerId={farmer.id} language={language} />
      </div>
    </div>
  );
}
