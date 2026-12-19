// Single API client. The base URL comes from NEXT_PUBLIC_API_URL so the frontend on Machine 2 can reach
// the backend on Machine 3 over the LAN. Never hardcode hosts.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";
const TOKEN_KEY = "fg360.token";
const USER_KEY = "fg360.user";

export type Role = "ADMIN" | "STAFF" | "INSTRUCTOR" | "STUDENT";
export interface Me { id: number; email: string; full_name: string; role: Role; student_id: number | null; instructor_id: number | null }

export class ApiError extends Error {
  constructor(public status: number, message: string, public details?: unknown) { super(message); }
}

export function getToken(): string | null { return typeof window === "undefined" ? null : localStorage.getItem(TOKEN_KEY); }
export function getStoredUser(): Me | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(USER_KEY);
  return raw ? (JSON.parse(raw) as Me) : null;
}
export function saveSession(token: string, user: Me) { localStorage.setItem(TOKEN_KEY, token); localStorage.setItem(USER_KEY, JSON.stringify(user)); }
export function clearSession() { localStorage.removeItem(TOKEN_KEY); localStorage.removeItem(USER_KEY); }

/** Turns FastAPI error bodies into one readable message. */
export function errorMessage(body: any, status: number): { message: string; details?: unknown } {
  const d = body?.detail;
  if (body?.errors) return { message: body.errors.map((e: any) => `${e.field ? e.field + ": " : ""}${e.message}`).join(" · "), details: body.errors };
  if (typeof d === "string") return { message: d };
  if (d?.violations) return { message: `${d.message}: ${d.violations.join("; ")}`, details: d };
  if (d?.message) return { message: d.message + (d.problems ? `: ${d.problems.join("; ")}` : ""), details: d };
  return { message: `Request failed (${status})` };
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: opts.method ?? (opts.body !== undefined || opts.form ? "POST" : "GET"), headers,
      body: opts.form ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined),
    });
  } catch {
    throw new ApiError(0, `Cannot reach the FirstGear API at ${API_URL}. Is the backend running?`);
  }
  if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/login")) {
    clearSession();
    window.location.href = "/login";
  }
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => ({}));
  if (!res.ok) { const e = errorMessage(body, res.status); throw new ApiError(res.status, e.message, e.details); }
  return body as T;
}

export const money = (v: number | string | null | undefined) =>
  v === null || v === undefined ? "—" : `₹${Number(v).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
// All times are shown in the school's timezone, whatever the viewing machine is set to.
export const TZ = process.env.NEXT_PUBLIC_TZ ?? "Asia/Kolkata";
export const fmtDateTime = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
export const fmtTime = (iso: string) => new Date(iso).toLocaleTimeString("en-IN", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hour12: false });
export const fmtDate = (iso: string) => new Date(iso.length === 10 ? iso + "T00:00:00+05:30" : iso).toLocaleDateString("en-IN", { timeZone: TZ, day: "2-digit", month: "short", year: "numeric" });
export const label = (s: string) => s.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
export const isoLocal = (date: string, time: string) => `${date}T${time}:00+05:30`;
export const todayStr = (offsetDays = 0) => { const d = new Date(Date.now() + offsetDays * 86400000); return d.toLocaleDateString("en-CA", { timeZone: TZ }); };
