import type {
  CartonView,
  CloseOrderItem,
  CloseOrderWeek,
  CloseOrderWeekView,
  DailyReport,
  DailyReportInput,
  Holiday,
  DashboardResponse,
  Line,
  LineTargetRow,
  LinePart,
  LineWithReport,
  ProgressNote,
  ProgressNoteUpdate,
  ProgressQtyField,
  ProgressResponse,
  ReportHistoryEntry,
  ShortageChange,
  ShortageOptions,
  ShortageView,
  TrimAssignRow,
  TrimAssignView,
  User,
  UserRole,
  WeeklyResponse,
} from "./types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const TOKEN_KEY = "duy1_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: HeadersInit = {
    ...(options.body ? { "Content-Type": "application/json" } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers ?? {}),
  };

  const res = await fetch(`${API_URL}${path}`, { ...options, headers });

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = data.detail ?? detail;
    } catch {
      // ignore body parse failure
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  login: (username: string, password: string) =>
    request<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  me: () => request<User>("/api/auth/me"),
  changePassword: (currentPassword: string, newPassword: string) =>
    request<User>("/api/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),

  listUsers: (role?: UserRole) =>
    request<User[]>(`/api/users${role ? `?role=${role}` : ""}`),
  createUser: (payload: { username: string; password: string; full_name: string; role: UserRole; executive_name?: string | null }) =>
    request<User>("/api/users", { method: "POST", body: JSON.stringify(payload) }),
  updateUser: (
    id: number,
    payload: Partial<{
      role: UserRole;
      username: string;
      full_name: string;
      password: string;
      executive_name: string;
      is_active: boolean;
    }>
  ) =>
    request<User>(`/api/users/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteUser: (id: number) => request<void>(`/api/users/${id}`, { method: "DELETE" }),

  listLines: (includeInactive = false) =>
    request<Line[]>(`/api/lines${includeInactive ? "?include_inactive=true" : ""}`),
  createLine: (payload: Omit<Line, "id" | "to_truong_name">) =>
    request<Line>("/api/lines", { method: "POST", body: JSON.stringify(payload) }),
  updateLine: (id: number, payload: Partial<Omit<Line, "id" | "to_truong_name">>) =>
    request<Line>(`/api/lines/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deactivateLine: (id: number) => request<void>(`/api/lines/${id}`, { method: "DELETE" }),
  deleteLinePermanently: (id: number) => request<void>(`/api/lines/${id}/hard`, { method: "DELETE" }),

  myLines: (reportDate: string) =>
    request<LineWithReport[]>(`/api/reports/my-lines?report_date=${reportDate}`),
  getLineReport: (lineId: number, reportDate: string, part?: LinePart) =>
    request<LineWithReport>(`/api/reports/lines/${lineId}?report_date=${reportDate}${part ? `&part=${part}` : ""}`),
  submitReport: (lineId: number, reportDate: string, payload: DailyReportInput, part: LinePart = "AB") =>
    request<DailyReport>(`/api/reports/lines/${lineId}?report_date=${reportDate}&part=${part}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listTargets: (asOf: string) => request<LineTargetRow[]>(`/api/targets?as_of=${asOf}`),
  setTarget: (lineId: number, payload: { target_output: number; target_eff: number; effective_from: string }) =>
    request<LineTargetRow>(`/api/targets/${lineId}`, { method: "PUT", body: JSON.stringify(payload) }),
  setLockByLine: (lineId: number, reportDate: string, isLocked: boolean, part: LinePart = "AB") =>
    request<DailyReport>(
      `/api/reports/lines/${lineId}/lock?report_date=${reportDate}&part=${part}`,
      { method: "PATCH", body: JSON.stringify({ is_locked: isLocked }) }
    ),
  setLockById: (reportId: number, isLocked: boolean) =>
    request<DailyReport>(`/api/reports/${reportId}/lock`, {
      method: "PATCH",
      body: JSON.stringify({ is_locked: isLocked }),
    }),
  deleteReport: (lineId: number, reportDate: string, part: LinePart = "AB") =>
    request<void>(`/api/reports/lines/${lineId}?report_date=${reportDate}&part=${part}`, { method: "DELETE" }),
  getReportHistory: (lineId: number, reportDate: string, part: LinePart = "AB") =>
    request<ReportHistoryEntry[]>(`/api/reports/lines/${lineId}/history?report_date=${reportDate}&part=${part}`),
  getRecentReports: (lineId: number, limit = 30) =>
    request<DailyReport[]>(`/api/reports/lines/${lineId}/recent?limit=${limit}`),

  dashboardSummary: (reportDate: string) =>
    request<DashboardResponse>(`/api/dashboard/summary?report_date=${reportDate}`),

  dashboardWeekly: (weekOf: string) => request<WeeklyResponse>(`/api/dashboard/weekly?week_of=${weekOf}`),

  getProgress: (includeClosed = false) =>
    request<ProgressResponse>(`/api/progress${includeClosed ? "?include_closed=true" : ""}`),
  setProgressNumber: (payload: { order_key: string; field: ProgressQtyField; value: number | null }) =>
    request<void>("/api/progress/numbers", { method: "PUT", body: JSON.stringify(payload) }),
  updateProgressNote: (payload: ProgressNoteUpdate) =>
    request<ProgressNote>("/api/progress/notes", { method: "PUT", body: JSON.stringify(payload) }),

  getCartons: () => request<CartonView | null>("/api/cartons"),
  getShortages: () => request<ShortageView>("/api/shortages"),
  getTrimAssign: () => request<TrimAssignView | null>("/api/trim-assign"),
  getTrimAssignJo: (jo: string) => request<TrimAssignRow[]>(`/api/trim-assign/jo/${encodeURIComponent(jo)}`),
  searchTrimAssign: (q: string) => request<TrimAssignRow[]>(`/api/trim-assign/search?q=${encodeURIComponent(q)}`),
  getShortageOptions: () => request<ShortageOptions>("/api/shortages/options"),
  getShortageHistory: (id: number) => request<ShortageChange[]>(`/api/shortages/${id}/history`),
  createShortages: (rows: object[]) => request<{ so: number }>("/api/shortages", { method: "POST", body: JSON.stringify(rows) }),
  updateShortage: (id: number, changes: object) =>
    request<{ doi: number }>(`/api/shortages/${id}`, { method: "PATCH", body: JSON.stringify(changes) }),
  deleteShortage: (id: number) => request<void>(`/api/shortages/${id}`, { method: "DELETE" }),
  importShortages: (file: File) =>
    request<{ doc: number; moi: number; da_co: number }>("/api/shortages/import", {
      method: "POST",
      body: file,
      headers: { "Content-Type": "application/octet-stream" },
    }),
  downloadShortagesExcel: () => downloadDated("/api/shortages/excel", "TheoDoi_ThieuPL"),
  downloadCtCartonsExcel: () => downloadDated("/api/cartons/ct-excel", "ThungCT_Du"),
  listCloseOrderWeeks: () => request<CloseOrderWeek[]>("/api/close-order/weeks"),
  getCloseOrderWeek: (weekStart: string) => request<CloseOrderWeekView>(`/api/close-order?week_start=${weekStart}`),
  updateCloseOrderItem: (id: number, patch: CloseOrderPatch) =>
    request<CloseOrderItem>(`/api/close-order/items/${id}`, { method: "PUT", body: JSON.stringify(patch) }),
  listHolidays: () => request<Holiday[]>("/api/close-order/holidays"),
  addHoliday: (day: string, name: string) =>
    request<Holiday>("/api/close-order/holidays", { method: "POST", body: JSON.stringify({ day, name }) }),
  deleteHoliday: (id: number) => request<void>(`/api/close-order/holidays/${id}`, { method: "DELETE" }),

  async downloadCloseOrderExcel(weekStart: string) {
    const token = getToken();
    const res = await fetch(`${API_URL}/api/close-order/excel?week_start=${weekStart}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new ApiError(res.status, "Không xuất được file Excel");
    saveBlob(await res.blob(), `CloseOrder_${weekStart.replace(/-/g, "")}.xlsx`);
  },

  async downloadProgressExcel() {
    const token = getToken();
    const res = await fetch(`${API_URL}/api/progress/excel`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new ApiError(res.status, "Không xuất được file Excel");
    saveBlob(await res.blob(), `TienDoDonHang_${new Date().toLocaleDateString("sv-SE").replace(/-/g, "")}.xlsx`);
  },

  async downloadExcel(reportDate: string) {
    const token = getToken();
    const res = await fetch(`${API_URL}/api/export/excel?report_date=${reportDate}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new ApiError(res.status, "Không xuất được file Excel");
    saveBlob(await res.blob(), `BaoCaoSanLuong_${reportDate.replace(/-/g, "")}.xlsx`);
  },
};

async function downloadDated(path: string, name: string) {
  const token = getToken();
  const res = await fetch(`${API_URL}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new ApiError(res.status, "Không xuất được file Excel");
  saveBlob(await res.blob(), `${name}_${new Date().toLocaleDateString("sv-SE").replace(/-/g, "")}.xlsx`);
}

function saveBlob(blob: Blob, filename: string) {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

export type CloseOrderPatch = {
  wf?: boolean | null;
  remark?: string;
  department?: string;
  late_duration?: number | null;
  /** "YYYY-MM-DD", or null to go back to the trackers' date. */
  end_sew?: string | null;
  end_pack?: string | null;
  /** May be negative; null goes back to the trackers' Pack-Cut. */
  pack_cut?: number | null;
  /** Pack-Cut then follows (Pack - Cut); null goes back to the trackers' Pack. */
  pack_qty?: number | null;
  is_late?: boolean | null;
  removed?: boolean;
};

export { API_URL };
