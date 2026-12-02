import type {
  ApplicationItem,
  AuditLogItem,
  CVDocument,
  CVProfile,
  DashboardOverview,
  GlobalSettings,
  InvitationItem,
  JobDetail,
  JobMatch,
  JobSource,
  JobSummary,
  NotificationItem,
  SavedJob,
  SystemHealth,
  TokenResponse,
  User,
  UserAIUsage,
  UserSource,
} from "@/types/api";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("jbh_token");
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      // ignore json parse failure
    }
    throw new ApiError(res.status, message);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  // Auth
  bootstrapStatus: () => request<{ needs_bootstrap: boolean }>("/auth/bootstrap-status"),
  bootstrap: (body: { email: string; full_name: string; password: string }) =>
    request<TokenResponse>("/auth/bootstrap", { method: "POST", body: JSON.stringify(body) }),
  login: (body: { email: string; password: string; totp_code?: string }) =>
    request<TokenResponse>("/auth/login", { method: "POST", body: JSON.stringify(body) }),
  acceptInvite: (body: { code: string; email: string; full_name: string; password: string }) =>
    request<TokenResponse>("/auth/accept-invite", { method: "POST", body: JSON.stringify(body) }),
  me: () => request<User>("/auth/me"),

  // Overview & Analytics
  overview: () => request<DashboardOverview>("/analytics/overview"),

  // Jobs & Matches
  jobs: (params = "") => request<JobSummary[]>(`/jobs${params}`),
  jobDetail: (id: string) => request<JobDetail>(`/jobs/${id}`),
  matches: (eligibleOnly = true) => request<JobMatch[]>(`/matches?eligible_only=${eligibleOnly}`),
  runMatching: () => request<{ evaluated: number; eligible_count: number; above_threshold_count: number }>("/matches/run", { method: "POST" }),

  // Saved Jobs & Applications
  savedJobs: () => request<SavedJob[]>("/saved-jobs"),
  saveJob: (jobId: string, notes = "") =>
    request<SavedJob>(`/jobs/${jobId}/save`, { method: "POST", body: JSON.stringify({ notes }) }),
  unsaveJob: (jobId: string) => request<void>(`/jobs/${jobId}/save`, { method: "DELETE" }),
  applications: () => request<ApplicationItem[]>("/applications"),
  createApplication: (jobId: string, status = "applied", notes = "") =>
    request<ApplicationItem>("/applications", {
      method: "POST",
      body: JSON.stringify({ job_id: jobId, status, notes }),
    }),
  updateApplication: (id: string, status: string, notes: string) =>
    request<ApplicationItem>(`/applications/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status, notes }),
    }),

  // CV & Profiles
  uploadCV: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ document: CVDocument; profile: CVProfile; extracted_text_preview: string }>(
      "/cv/upload",
      { method: "POST", body: fd }
    );
  },
  cvDocuments: () => request<CVDocument[]>("/cv/documents"),
  deleteCvDocument: (id: string) => request<void>(`/cv/documents/${id}`, { method: "DELETE" }),
  cvProfile: () => request<CVProfile>("/cv/profile"),
  updateCvProfile: (body: Partial<CVProfile>) =>
    request<CVProfile>("/cv/profile", { method: "PUT", body: JSON.stringify(body) }),

  // Settings, Sources & Telegram
  mySources: () => request<UserSource[]>("/me/sources"),
  updateMySources: (sources: Array<{ source_id: string; enabled: boolean; keyword_filters: string[] }>) =>
    request<UserSource[]>("/me/sources", { method: "PUT", body: JSON.stringify({ sources }) }),
  telegramLinkCode: () =>
    request<{ code: string; expires_at: string }>("/telegram/link-code", { method: "POST" }),
  notifications: () => request<NotificationItem[]>("/notifications"),

  // Admin
  adminUsers: () => request<User[]>("/admin/users"),
  createInvite: (body: { email?: string; role: string }) =>
    request<InvitationItem>("/admin/invitations", { method: "POST", body: JSON.stringify(body) }),
  setUserActive: (userId: string, is_active: boolean) =>
    request<User>(`/admin/users/${userId}`, { method: "PATCH", body: JSON.stringify({ is_active }) }),
  adminSources: () => request<JobSource[]>("/sources"),
  createSource: (body: { name: string; source_type: string; identifier: string; keyword_filters: string[] }) =>
    request<JobSource>("/sources", { method: "POST", body: JSON.stringify(body) }),
  patchSource: (id: string, body: { enabled?: boolean; keyword_filters?: string[] }) =>
    request<JobSource>(`/sources/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  systemHealth: () => request<SystemHealth>("/admin/system-health"),

  // Super Admin
  createAdmin: (body: { email: string; full_name: string; password: string }) =>
    request<User>("/superadmin/admins", { method: "POST", body: JSON.stringify(body) }),
  demoteAdmin: (userId: string) => request<User>(`/superadmin/admins/${userId}`, { method: "DELETE" }),
  globalSettings: () => request<GlobalSettings>("/superadmin/settings"),
  updateGlobalSettings: (body: Partial<GlobalSettings>) =>
    request<GlobalSettings>("/superadmin/settings", { method: "PUT", body: JSON.stringify(body) }),
  aiUsage: () => request<UserAIUsage[]>("/superadmin/ai-usage"),
  auditLogs: () => request<AuditLogItem[]>("/superadmin/audit-logs"),
};
