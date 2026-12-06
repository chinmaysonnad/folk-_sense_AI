/** Typed-ish API client for the FolkSense backend. */

const BASE = "/api";

const TOKEN_KEY = "folksense.token";

export const authToken = {
  get: (): string | null => {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set: (token: string | null) => {
    try {
      if (token) localStorage.setItem(TOKEN_KEY, token);
      else localStorage.removeItem(TOKEN_KEY);
    } catch {
      /* storage can be blocked; the session then lasts for this page only */
    }
  },
};

export class ApiError extends Error {
  status: number;
  detail: string;
  /** Machine-readable reason from auth endpoints, e.g. "no_account". */
  code: string;
  /** Extra fields the server sent with a coded error (email, phone…). */
  extra: Record<string, any>;
  constructor(status: number, detail: string, code = "", extra: Record<string, any> = {}) {
    super(detail);
    this.status = status;
    this.detail = detail;
    this.code = code;
    this.extra = extra;
  }
}

async function request<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { ...(options.headers as any) };
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  const token = authToken.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  let resp: Response;
  try {
    resp = await fetch(`${BASE}${path}`, { ...options, headers });
  } catch (err) {
    throw new ApiError(0, "Cannot reach the backend. Check that the API server is running.");
  }
  const text = await resp.text();
  let data: any = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }
  if (!resp.ok) {
    if (resp.status === 401 && !path.startsWith("/auth/")) {
      authToken.set(null);
      window.dispatchEvent(new Event("folksense:unauthorized"));
    }
    let detail = data?.detail ?? `Request failed (${resp.status})`;
    let code = "";
    let extra: Record<string, any> = {};
    if (Array.isArray(detail)) {
      detail = detail
        .map((d: any) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`)
        .join("; ");
    } else if (detail && typeof detail === "object") {
      const { code: c, message, ...rest } = detail;
      code = String(c || "");
      extra = rest;
      detail = message ?? JSON.stringify(detail);
    }
    throw new ApiError(resp.status, String(detail), code, extra);
  }
  return data as T;
}

const get = <T = any>(path: string) => request<T>(path);
const post = <T = any>(path: string, body?: any) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
const patch = <T = any>(path: string, body: any) =>
  request<T>(path, { method: "PATCH", body: JSON.stringify(body) });
const del = <T = any>(path: string) => request<T>(path, { method: "DELETE" });

export const api = {
  meta: () => get("/meta"),

  register: (body: {
    name: string;
    email: string;
    password: string;
    language: string;
    village?: string;
    district?: string;
  }) => post("/auth/register", body),
  login: (body: { email: string; password: string }) => post("/auth/login", body),
  me: () => get("/auth/me"),
  authConfig: () =>
    get<{ provider: string; email_codes: boolean; phone: boolean }>("/auth/config"),
  verifyEmailCode: (email: string, code: string) => post("/auth/email/verify", { email, code }),
  phoneStart: (body: { phone: string; mode: "login" | "register"; name?: string }) =>
    post("/auth/phone/start", body),
  phoneVerify: (body: {
    phone: string;
    code: string;
    name?: string;
    language?: string;
    village?: string;
    district?: string;
  }) => post("/auth/phone/verify", body),
  logout: () => post("/auth/logout"),
  verifyEmailRequest: (email: string) => post("/auth/verify-email/request", { email }),
  verifyEmail: (token: string) => post("/auth/verify-email/confirm", { token }),
  requestPasswordReset: (email: string) => post("/auth/password-reset/request", { email }),
  resetPassword: (token: string, password: string) =>
    post("/auth/password-reset/confirm", { token, password }),
  health: () => get("/health"),
  systemStatus: () => get("/system/status"),

  farmers: () => get("/farmers"),
  farmer: (id: string) => get(`/farmers/${id}`),
  createFarmer: (body: any) => post("/farmers", body),
  updateFarmer: (id: string, body: any) => patch(`/farmers/${id}`, body),

  farms: (farmerId: string) => get(`/farmers/${farmerId}/farms`),
  createFarm: (body: any) => post("/farms", body),
  updateFarm: (id: string, body: any) => patch(`/farms/${id}`, body),
  deleteFarm: (id: string) => del(`/farms/${id}`),

  catalogue: () => get("/catalogue"),
  variety: (id: string) => get(`/catalogue/varieties/${id}`),

  crops: (farmerId: string, status?: string) =>
    get(`/crops?farmer_id=${encodeURIComponent(farmerId)}${status ? `&status=${status}` : ""}`),
  crop: (id: string) => get(`/crops/${id}`),
  registerCrop: (body: any) => post("/crops", body),
  updateCrop: (id: string, body: any) => patch(`/crops/${id}`, body),
  archiveCrop: (id: string) => del(`/crops/${id}`),

  interpret: (body: { text: string; language: string }) =>
    post("/observations/interpret", body),
  folkChat: (body: {
    farmer_id: string;
    language: string;
    messages: { role: "user" | "assistant"; text: string }[];
    pending?: {
      question: string;
      sign_codes: string[];
      topic: string;
      pair?: string;
      observation_id?: string;
    } | null;
  }) => post("/observations/chat", body),
  voice: (form: FormData) => request("/observations/voice", { method: "POST", body: form }),
  saveObservation: (body: any) => post("/observations", body),
  observations: (farmerId: string, includeDemo = true) =>
    get(`/observations?farmer_id=${encodeURIComponent(farmerId)}&include_demo=${includeDemo}`),
  observation: (id: string) => get(`/observations/${id}`),
  deleteObservation: (id: string) => del(`/observations/${id}`),
  reportOccurrence: (id: string, occurred: boolean | null) =>
    patch(`/observations/${id}/occurrence`, { occurred }),
  advisory: (id: string, language?: string) =>
    post(`/observations/${id}/advisory`, language ? { language } : {}),
  evaluateObservation: (id: string) => post(`/observations/${id}/evaluate`),
  loadDemo: (farmerId: string, force = false) =>
    post("/observations/demo-set", { farmer_id: farmerId, force }),

  // Observations saved automatically from Ask FolkSense (the signed-in farmer's own)
  signObservations: (farmerId: string, language = "en") =>
    get(`/sign-observations?farmer_id=${encodeURIComponent(farmerId)}&language=${language}`),
  signVerdict: (id: string, verdict: "yes" | "no" | "not_sure", language = "en") =>
    patch(`/sign-observations/${id}/verdict`, { verdict, language }),
  signCheckDate: (id: string, checkDate: string, language = "en") =>
    patch(`/sign-observations/${id}/check-date`, { check_date: checkDate, language }),
  deleteSignObservation: (id: string) => del(`/sign-observations/${id}`),
  signReliability: (params: { zone?: string; scale?: string; includeDemo?: boolean }) => {
    const q = new URLSearchParams();
    if (params.zone) q.set("zone", params.zone);
    if (params.scale) q.set("scale", params.scale);
    if (params.includeDemo) q.set("include_demo", "true");
    return get(`/sign-reliability?${q.toString()}`);
  },

  reliability: (farmerId: string, season?: string, refresh = false) =>
    get(
      `/analytics/reliability?farmer_id=${encodeURIComponent(farmerId)}${
        season ? `&season=${season}` : ""
      }${refresh ? "&refresh=true" : ""}`,
    ),
  indicatorDetail: (code: string, farmerId: string, season?: string) =>
    get(
      `/analytics/indicators/${encodeURIComponent(code)}?farmer_id=${encodeURIComponent(
        farmerId,
      )}${season ? `&season=${season}` : ""}`,
    ),
  overview: (farmerId: string) =>
    get(`/analytics/overview?farmer_id=${encodeURIComponent(farmerId)}`),

  alerts: (farmerId: string, refresh = false) =>
    get(`/farm/alerts?farmer_id=${encodeURIComponent(farmerId)}${refresh ? "&refresh=true" : ""}`),
  refreshAlerts: (farmerId: string) =>
    post(`/farm/alerts/refresh?farmer_id=${encodeURIComponent(farmerId)}`),
  viewAlert: (id: string) => post(`/farm/alerts/${id}/view`),
  alertFeedback: (id: string, body: any) => post(`/farm/alerts/${id}/feedback`, body),

  weatherForecast: (params: { farmerId?: string; farmId?: string; days?: number }) => {
    const q = new URLSearchParams();
    if (params.farmId) q.set("farm_id", params.farmId);
    else if (params.farmerId) q.set("farmer_id", params.farmerId);
    q.set("days", String(params.days ?? 7));
    return get(`/weather/forecast?${q.toString()}`);
  },
  weatherHistory: (farmId: string, start: string, end: string) =>
    get(`/weather/history?farm_id=${farmId}&start=${start}&end=${end}`),

  runEvaluation: () => post("/admin/run-evaluation"),
  runAlerts: () => post("/admin/run-alerts"),

  pests: () => get("/pests"),
  createPest: (body: any) => post("/pests", body),

  // Belief check (FolkLens)
  folklensOverview: () => get("/folklens/overview"),
  folklensBeliefs: (q = "") => get(`/folklens/beliefs?q=${encodeURIComponent(q)}`),
  folklensEvidence: (indicatorId: string, location: string) =>
    get(
      `/folklens/beliefs/${encodeURIComponent(indicatorId)}/evidence?location=${encodeURIComponent(
        location,
      )}`,
    ),
  folklensRemedies: () => get("/folklens/remedies"),
  folklensRemedy: (id: string) => get(`/folklens/remedies/${encodeURIComponent(id)}`),
  folklensProblems: () => get("/folklens/remedies/problems"),
  folklensRemedySearch: (params: { q?: string; problem?: string; region?: string }) => {
    const q = new URLSearchParams();
    if (params.q) q.set("q", params.q);
    if (params.problem) q.set("problem", params.problem);
    q.set("region", params.region || "All");
    return get(`/folklens/remedies/search?${q.toString()}`);
  },
  folklensReference: () => get("/folklens/reference"),

  // Human-health assistant (Remedies page): separate session, no shared history.
  healthChat: (body: {
    session_id: string;
    message: string;
    language: string;
    action?: "edit_medicines" | "edit_allergies" | "edit_aid";
  }) =>
    post("/remedies/health-chat", body),
  healthChatReset: (body: { session_id: string; language: string }) => post("/remedies/health-chat/reset", body),
};

export default api;
