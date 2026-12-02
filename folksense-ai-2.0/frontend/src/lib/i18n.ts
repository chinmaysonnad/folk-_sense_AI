/** Minimal UI dictionary for the four supported farmer languages. */

export type Lang = "en" | "kn" | "hi" | "mr";

type Dict = Record<string, string>;

const en: Dict = {
  "nav.overview": "My Farm",
  "nav.crops": "Crops",
  "nav.observe": "Record observation",
  "nav.observations": "Observations",
  "nav.reliability": "Reliability",
  "nav.alerts": "Alerts",
  "nav.fields": "Fields",
  "nav.profile": "Profile",
  "action.addCrop": "Add crop",
  "action.record": "Record observation",
  "action.save": "Save",
  "action.cancel": "Cancel",
  "action.confirm": "Confirm",
  "action.refresh": "Refresh",
  "action.viewAll": "View all",
  "label.stage": "Stage",
  "label.harvestWindow": "Harvest window",
  "label.daysSinceSowing": "Days since sowing",
  "label.field": "Field",
  "label.area": "Area",
  "label.alerts": "Alerts",
  "label.evidence": "Evidence",
  "label.sample": "Sample size",
  "label.hitRate": "Hit rate",
  "label.baseline": "Seasonal baseline",
  "label.confidence": "Confidence",
  "label.uncertainty": "Uncertainty",
  "label.originalWords": "Your original words",
  "label.interpretation": "AI interpretation",
  "label.pending": "Pending evaluation",
  "label.tasks": "Monitoring tasks",
  "dashboard.greeting": "Your farm at a glance",
  "dashboard.weatherContext": "Forecast at your field",
  "dashboard.activeCrops": "Active crops",
  "dashboard.pendingObs": "Pending observations",
  "dashboard.unreadAlerts": "Unread alerts",
  "dashboard.overallHit": "Overall hit rate",
  "empty.crops": "No crops yet. Add your first crop to build its timeline.",
  "empty.alerts": "No alerts right now. Your crops and forecast are being watched.",
  "note.estimate": "Stages and harvest dates are estimates, not guarantees.",
  "today.title": "Today on your farm",
  "today.rain3": "Rain in the next 3 days",
  "today.noRain": "No rain expected",
  "today.lightRain": "Light rain possible",
  "today.rainLikely": "Rain likely",
  "today.heavyRain": "Heavy rain expected",
  "today.incomplete": "Forecast incomplete — check again later",
  "today.doNow": "Do now",
  "today.harvestIn": "Harvest in {n} days",
  "today.pastHarvest": "{n} days past the expected harvest",
  "today.harvestOpen": "Harvest window is open",
  "today.harvestSoon": "Harvest approaching",
  "today.noTask": "No scheduled task for this stage",
  "today.share": "Copy summary",
  "today.copied": "Summary copied — paste it into WhatsApp or SMS",
  "today.copyHint": "Copy this summary",
};

const kn: Dict = {
  "nav.overview": "ನನ್ನ ಹೊಲ",
  "nav.crops": "ಬೆಳೆಗಳು",
  "nav.observe": "ವೀಕ್ಷಣೆ ದಾಖಲಿಸಿ",
  "nav.observations": "ವೀಕ್ಷಣೆಗಳು",
  "nav.reliability": "ವಿಶ್ವಾಸಾರ್ಹತೆ",
  "nav.alerts": "ಎಚ್ಚರಿಕೆಗಳು",
  "nav.fields": "ಜಮೀನುಗಳು",
  "nav.profile": "ಪ್ರೊಫೈಲ್",
  "action.addCrop": "ಬೆಳೆ ಸೇರಿಸಿ",
  "action.record": "ವೀಕ್ಷಣೆ ದಾಖಲಿಸಿ",
  "action.save": "ಉಳಿಸಿ",
  "action.cancel": "ರದ್ದು",
  "action.confirm": "ದೃಢೀಕರಿಸಿ",
  "action.refresh": "ನವೀಕರಿಸಿ",
  "action.viewAll": "ಎಲ್ಲವನ್ನೂ ನೋಡಿ",
  "label.stage": "ಹಂತ",
  "label.harvestWindow": "ಕೊಯ್ಲು ಅವಧಿ",
  "label.daysSinceSowing": "ಬಿತ್ತನೆಯಿಂದ ದಿನಗಳು",
  "label.field": "ಜಮೀನು",
  "label.area": "ವಿಸ್ತೀರ್ಣ",
  "label.alerts": "ಎಚ್ಚರಿಕೆಗಳು",
  "label.evidence": "ಸಾಕ್ಷ್ಯ",
  "label.sample": "ಮಾದರಿ ಗಾತ್ರ",
  "label.hitRate": "ಸರಿಯಾದ ಮುನ್ಸೂಚನೆ ದರ",
  "label.baseline": "ಋತುಮಾನ ಆಧಾರ",
  "label.confidence": "ವಿಶ್ವಾಸ",
  "label.uncertainty": "ಅನಿಶ್ಚಿತತೆ",
  "label.originalWords": "ನಿಮ್ಮ ಮೂಲ ಮಾತು",
  "label.interpretation": "AI ವಿಶ್ಲೇಷಣೆ",
  "label.pending": "ಮೌಲ್ಯಮಾಪನ ಬಾಕಿ",
  "label.tasks": "ಕಾವಲು ಕೆಲಸಗಳು",
  "dashboard.greeting": "ನಿಮ್ಮ ಹೊಲದ ಸ್ಥಿತಿ",
  "dashboard.weatherContext": "ನಿಮ್ಮ ಜಮೀನಿನ ಮುನ್ಸೂಚನೆ",
  "dashboard.activeCrops": "ಸಕ್ರಿಯ ಬೆಳೆಗಳು",
  "dashboard.pendingObs": "ಬಾಕಿ ವೀಕ್ಷಣೆಗಳು",
  "dashboard.unreadAlerts": "ಓದದ ಎಚ್ಚರಿಕೆಗಳು",
  "dashboard.overallHit": "ಒಟ್ಟು ಸರಿಯಾದ ದರ",
  "empty.crops": "ಇನ್ನೂ ಬೆಳೆ ಇಲ್ಲ. ಮೊದಲ ಬೆಳೆ ಸೇರಿಸಿ.",
  "empty.alerts": "ಈಗ ಎಚ್ಚರಿಕೆಗಳಿಲ್ಲ.",
  "note.estimate": "ಹಂತಗಳು ಮತ್ತು ಕೊಯ್ಲು ದಿನಾಂಕಗಳು ಅಂದಾಜು, ಖಚಿತವಲ್ಲ.",
  "today.title": "ಇಂದು ನಿಮ್ಮ ಹೊಲದಲ್ಲಿ",
  "today.rain3": "ಮುಂದಿನ 3 ದಿನಗಳ ಮಳೆ",
  "today.noRain": "ಮಳೆ ನಿರೀಕ್ಷಿಸಿಲ್ಲ",
  "today.lightRain": "ಸ್ವಲ್ಪ ಮಳೆ ಸಾಧ್ಯ",
  "today.rainLikely": "ಮಳೆ ಸಾಧ್ಯತೆ ಇದೆ",
  "today.heavyRain": "ಭಾರೀ ಮಳೆ ನಿರೀಕ್ಷಿಸಲಾಗಿದೆ",
  "today.incomplete": "ಮುನ್ಸೂಚನೆ ಅಪೂರ್ಣ — ನಂತರ ನೋಡಿ",
  "today.doNow": "ಈಗ ಮಾಡಬೇಕಾದದ್ದು",
  "today.harvestIn": "ಕೊಯ್ಲು ಇನ್ನೂ {n} ದಿನ",
  "today.pastHarvest": "ನಿರೀಕ್ಷಿತ ಕೊಯ್ಲಿನ {n} ದಿನ ನಂತರ",
  "today.harvestOpen": "ಕೊಯ್ಲು ಅವಧಿ ಪ್ರಾರಂಭವಾಗಿದೆ",
  "today.harvestSoon": "ಕೊಯ್ಲು ಸಮೀಪಿಸಿದೆ",
  "today.noTask": "ಈ ಹಂತಕ್ಕೆ ನಿಗದಿತ ಕೆಲಸವಿಲ್ಲ",
  "today.share": "ಸಾರಾಂಶ ನಕಲಿಸಿ",
  "today.copied": "ಸಾರಾಂಶ ನಕಲಾಗಿದೆ — WhatsApp ಅಥವಾ SMS ಗೆ ಹಾಕಿ",
  "today.copyHint": "ಈ ಸಾರಾಂಶವನ್ನು ನಕಲಿಸಿ",
};

const hi: Dict = {
  "nav.overview": "मेरा खेत",
  "nav.crops": "फसलें",
  "nav.observe": "अवलोकन दर्ज करें",
  "nav.observations": "अवलोकन",
  "nav.reliability": "विश्वसनीयता",
  "nav.alerts": "चेतावनी",
  "nav.fields": "खेत",
  "nav.profile": "प्रोफ़ाइल",
  "action.addCrop": "फसल जोड़ें",
  "action.record": "अवलोकन दर्ज करें",
  "action.save": "सहेजें",
  "action.cancel": "रद्द करें",
  "action.confirm": "पुष्टि करें",
  "action.refresh": "ताज़ा करें",
  "action.viewAll": "सब देखें",
  "label.stage": "अवस्था",
  "label.harvestWindow": "कटाई अवधि",
  "label.daysSinceSowing": "बोआई से दिन",
  "label.field": "खेत",
  "label.area": "क्षेत्र",
  "label.alerts": "चेतावनी",
  "label.evidence": "प्रमाण",
  "label.sample": "नमूना आकार",
  "label.hitRate": "सही दर",
  "label.baseline": "मौसमी आधार",
  "label.confidence": "विश्वास",
  "label.uncertainty": "अनिश्चितता",
  "label.originalWords": "आपके मूल शब्द",
  "label.interpretation": "AI व्याख्या",
  "label.pending": "मूल्यांकन लंबित",
  "label.tasks": "निगरानी कार्य",
  "dashboard.greeting": "आपके खेत की स्थिति",
  "dashboard.weatherContext": "आपके खेत का पूर्वानुमान",
  "dashboard.activeCrops": "सक्रिय फसलें",
  "dashboard.pendingObs": "लंबित अवलोकन",
  "dashboard.unreadAlerts": "अपठित चेतावनी",
  "dashboard.overallHit": "कुल सही दर",
  "empty.crops": "अभी कोई फसल नहीं। पहली फसल जोड़ें।",
  "empty.alerts": "अभी कोई चेतावनी नहीं।",
  "note.estimate": "अवस्थाएँ और कटाई तिथियाँ अनुमान हैं, गारंटी नहीं।",
  "today.title": "आज आपके खेत में",
  "today.rain3": "अगले 3 दिन की बारिश",
  "today.noRain": "बारिश की संभावना नहीं",
  "today.lightRain": "हल्की बारिश संभव",
  "today.rainLikely": "बारिश की संभावना है",
  "today.heavyRain": "भारी बारिश की संभावना",
  "today.incomplete": "पूर्वानुमान अधूरा — बाद में देखें",
  "today.doNow": "अभी करें",
  "today.harvestIn": "कटाई {n} दिन में",
  "today.pastHarvest": "अनुमानित कटाई से {n} दिन बाद",
  "today.harvestOpen": "कटाई का समय आ गया है",
  "today.harvestSoon": "कटाई निकट है",
  "today.noTask": "इस अवस्था के लिए कोई काम तय नहीं",
  "today.share": "सारांश कॉपी करें",
  "today.copied": "सारांश कॉपी हो गया — WhatsApp या SMS में भेजें",
  "today.copyHint": "यह सारांश कॉपी करें",
};

const mr: Dict = {
  "nav.overview": "माझे शेत",
  "nav.crops": "पिके",
  "nav.observe": "निरीक्षण नोंदवा",
  "nav.observations": "निरीक्षणे",
  "nav.reliability": "विश्वासार्हता",
  "nav.alerts": "सूचना",
  "nav.fields": "शेत",
  "nav.profile": "प्रोफाइल",
  "action.addCrop": "पीक जोडा",
  "action.record": "निरीक्षण नोंदवा",
  "action.save": "जतन करा",
  "action.cancel": "रद्द करा",
  "action.confirm": "पुष्टी करा",
  "action.refresh": "रिफ्रेश करा",
  "action.viewAll": "सर्व पहा",
  "label.stage": "अवस्था",
  "label.harvestWindow": "काढणीचा कालावधी",
  "label.daysSinceSowing": "पेरणीपासून दिवस",
  "label.field": "शेत",
  "label.area": "क्षेत्र",
  "label.alerts": "सूचना",
  "label.evidence": "पुरावा",
  "label.sample": "नमुना आकार",
  "label.hitRate": "अचूक दर",
  "label.baseline": "हंगामी आधार",
  "label.confidence": "विश्वास",
  "label.uncertainty": "अनिश्चितता",
  "label.originalWords": "तुमचे मूळ शब्द",
  "label.interpretation": "AI विश्लेषण",
  "label.pending": "मूल्यांकन प्रलंबित",
  "label.tasks": "देखरेख कामे",
  "dashboard.greeting": "तुमच्या शेताची स्थिती",
  "dashboard.weatherContext": "तुमच्या शेताचा अंदाज",
  "dashboard.activeCrops": "सक्रिय पिके",
  "dashboard.pendingObs": "प्रलंबित निरीक्षणे",
  "dashboard.unreadAlerts": "न वाचलेल्या सूचना",
  "dashboard.overallHit": "एकूण अचूक दर",
  "empty.crops": "अजून पीक नाही. पहिले पीक जोडा.",
  "empty.alerts": "सध्या सूचना नाहीत.",
  "note.estimate": "अवस्था आणि काढणीच्या तारखा अंदाज आहेत, हमी नाही.",
  "today.title": "आज तुमच्या शेतात",
  "today.rain3": "पुढील 3 दिवसांत पाऊस",
  "today.noRain": "पावसाची शक्यता नाही",
  "today.lightRain": "हलका पाऊस शक्य",
  "today.rainLikely": "पावसाची शक्यता आहे",
  "today.heavyRain": "मुसळधार पावसाची शक्यता",
  "today.incomplete": "अंदाज अपूर्ण — नंतर पहा",
  "today.doNow": "आता करायचे",
  "today.harvestIn": "काढणी {n} दिवसांत",
  "today.pastHarvest": "अपेक्षित काढणीनंतर {n} दिवस",
  "today.harvestOpen": "काढणीची वेळ आली आहे",
  "today.harvestSoon": "काढणी जवळ आली",
  "today.noTask": "या अवस्थेसाठी काम ठरलेले नाही",
  "today.share": "सारांश कॉपी करा",
  "today.copied": "सारांश कॉपी झाला — WhatsApp किंवा SMS मध्ये पाठवा",
  "today.copyHint": "हा सारांश कॉपी करा",
};

const dicts: Record<Lang, Dict> = { en, kn, hi, mr };

export function makeT(lang: Lang) {
  return (key: string, vars?: Record<string, string | number>): string => {
    let text = dicts[lang]?.[key] ?? dicts.en[key] ?? key;
    if (vars) {
      for (const [name, value] of Object.entries(vars)) {
        text = text.split(`{${name}}`).join(String(value));
      }
    }
    return text;
  };
}

export const LANGUAGE_OPTIONS: { code: Lang; label: string }[] = [
  { code: "en", label: "English" },
  { code: "kn", label: "ಕನ್ನಡ (Kannada)" },
  { code: "hi", label: "हिन्दी (Hindi)" },
  { code: "mr", label: "मराठी (Marathi)" },
];

/** BCP-47 locale used for browser speech recognition per farmer language. */
export const SPEECH_LOCALE: Record<Lang, string> = {
  en: "en-IN",
  kn: "kn-IN",
  hi: "hi-IN",
  mr: "mr-IN",
};

export const CONFIDENCE_LABEL: Record<string, string> = {
  insufficient_evidence: "Insufficient evidence",
  low: "Low confidence",
  moderate: "Moderate confidence",
  higher: "Higher confidence",
};

export function confidenceTone(label: string): string {
  if (label === "insufficient_evidence") return "badge-gray";
  if (label === "low") return "badge-amber";
  if (label === "moderate") return "badge-blue";
  return "badge-green";
}

export const SEVERITY_LABEL: Record<string, string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
};

export const STATUS_LABEL: Record<string, string> = {
  pending: "Pending evaluation",
  evaluated: "Evaluated",
  unverifiable: "Unverifiable (missing weather)",
  awaiting_pest_verification: "Awaiting verified pest record",
};

export function statusTone(status: string): string {
  if (status === "evaluated") return "badge-green";
  if (status === "pending") return "badge-blue";
  if (status === "awaiting_pest_verification") return "badge-purple";
  return "badge-amber";
}
