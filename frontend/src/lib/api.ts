// Single API client. The browser calls this Next.js server at /api/v1, which proxies to FastAPI
// (next.config.mjs). The session lives in an httpOnly cookie that scripts cannot read; nothing sensitive is
// stored in localStorage. Every write carries the X-FG-Client header the backend requires for cookie sessions.
export const API_URL = "/api/v1";

export type Role = "ADMIN" | "STAFF" | "INSTRUCTOR" | "STUDENT";
export type Dashboard = "MANAGEMENT" | "INSTRUCTOR" | "CLIENT";
export interface Me {
  id: number; email: string; full_name: string; role: Role; dashboard: Dashboard; home: string;
  student_id: number | null; instructor_id: number | null;
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public details?: unknown) { super(message); }
}

/** Turns FastAPI error bodies into one readable message. */
export function errorMessage(body: any, status: number): { message: string; details?: unknown } {
  const d = body?.detail;
  if (body?.errors) return { message: body.errors.map((e: any) => `${e.field ? e.field + ": " : ""}${e.message}`).join(" · "), details: body.errors };
  if (typeof d === "string") return { message: d };
  if (d?.violations) return { message: `${d.message}: ${d.violations.join("; ")}`, details: d };
  if (d?.message) return { message: d.message + (d.problems ? `: ${d.problems.join("; ")}` : "") + (d.excluded ? "" : ""), details: d };
  if (status === 429) return { message: "Too many attempts. Please wait a few minutes." };
  return { message: `Request failed (${status})` };
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: (() => void) | null) { onUnauthorized = fn; }

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const method = opts.method ?? (opts.body !== undefined || opts.form ? "POST" : "GET");
  const headers: Record<string, string> = {};
  if (method !== "GET") headers["X-FG-Client"] = "web";
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method, headers, credentials: "same-origin", cache: "no-store",
      body: opts.form ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined),
    });
  } catch {
    throw new ApiError(0, "Cannot reach the FIRSTGEAR 360 server. Check the network connection and that the backend is running.");
  }
  if (res.status === 401 && !path.startsWith("/auth/")) onUnauthorized?.();
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => ({}));
  if (!res.ok) { const e = errorMessage(body, res.status); throw new ApiError(res.status, e.message, e.details); }
  return body as T;
}

/** URL of a file served by the API (images, CSV exports). The session cookie authorises the request. */
export const fileUrl = (path: string) => `${API_URL}${path}`;

export const money = (v: number | string | null | undefined) => {
  if (v === null || v === undefined || v === "") return "—";
  const n = Number(v);
  return `${n < 0 ? "−" : ""}₹${Math.abs(n).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
};
// All times are shown in the school's timezone, whatever the viewing machine is set to.
export const TZ = process.env.NEXT_PUBLIC_TZ ?? "Asia/Kolkata";
export const fmtDateTime = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
export const fmtTime = (iso: string) => new Date(iso).toLocaleTimeString("en-IN", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hour12: false });
export const fmtDate = (iso: string) => new Date(iso.length === 10 ? iso + "T00:00:00+05:30" : iso).toLocaleDateString("en-IN", { timeZone: TZ, day: "2-digit", month: "short", year: "numeric" });
export const fmtDay = (iso: string) => new Date(iso.length === 10 ? iso + "T00:00:00+05:30" : iso).toLocaleDateString("en-IN", { timeZone: TZ, weekday: "short", day: "2-digit", month: "short" });
export const label = (s: string) => s.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
export const isoLocal = (date: string, time: string) => `${date}T${time}:00+05:30`;
export const todayStr = (offsetDays = 0) => { const d = new Date(Date.now() + offsetDays * 86400000); return d.toLocaleDateString("en-CA", { timeZone: TZ }); };
export const addDays = (day: string, n: number) => { const d = new Date(day + "T12:00:00+05:30"); d.setDate(d.getDate() + n); return d.toLocaleDateString("en-CA", { timeZone: TZ }); };
export const localDay = (iso: string) => new Date(iso).toLocaleDateString("en-CA", { timeZone: TZ });
export const localHour = (iso: string) => Number(new Date(iso).toLocaleString("en-GB", { timeZone: TZ, hour: "2-digit", hour12: false }));
export const ago = (iso: string) => {
  const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${Math.max(s, 0)}s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return fmtDate(iso);
};
