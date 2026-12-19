"use client";
import { AlertTriangle, CheckCircle2, Inbox, Loader2, X } from "lucide-react";
import type { ReactNode } from "react";
import { label } from "@/lib/api";

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-navy-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Card({ title, actions, children, className = "" }: { title?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
          {title && <h2 className="text-sm font-semibold text-navy-900">{title}</h2>}
          {actions}
        </div>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function Stat({ label: l, value, hint, tone = "default" }: { label: string; value: ReactNode; hint?: string; tone?: "default" | "warn" | "good" }) {
  const color = tone === "warn" ? "text-amber-600" : tone === "good" ? "text-emerald-600" : "text-navy-900";
  return (
    <div className="card p-4">
      <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{l}</div>
      <div className={`mt-1 text-2xl font-semibold ${color}`}>{value}</div>
      {hint && <div className="mt-0.5 text-xs text-slate-400">{hint}</div>}
    </div>
  );
}

const TONES: Record<string, string> = {
  AVAILABLE: "bg-emerald-50 text-emerald-700 ring-emerald-600/20", HEALTHY: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  COMPLETED: "bg-emerald-50 text-emerald-700 ring-emerald-600/20", PASS: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  VERIFIED: "bg-emerald-50 text-emerald-700 ring-emerald-600/20", CONVERTED: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  APPROVED: "bg-emerald-50 text-emerald-700 ring-emerald-600/20", APPLIED: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  ON_LESSON: "bg-sky-50 text-sky-700 ring-sky-600/20", ASSIGNED: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  SCHEDULED: "bg-sky-50 text-sky-700 ring-sky-600/20", RETURNING: "bg-violet-50 text-violet-700 ring-violet-600/20",
  PROPOSED: "bg-sky-50 text-sky-700 ring-sky-600/20", NEW: "bg-sky-50 text-sky-700 ring-sky-600/20", ACTIVE: "bg-sky-50 text-sky-700 ring-sky-600/20",
  INSPECTION_REQUIRED: "bg-amber-50 text-amber-700 ring-amber-600/20", MAINTENANCE_DUE: "bg-amber-50 text-amber-800 ring-amber-600/20",
  MAINTENANCE: "bg-amber-50 text-amber-800 ring-amber-600/20", PENDING: "bg-amber-50 text-amber-800 ring-amber-600/20",
  FOLLOW_UP: "bg-amber-50 text-amber-800 ring-amber-600/20", CONTACTED: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  LATE_CANCELLED: "bg-amber-50 text-amber-800 ring-amber-600/20", EXTRACTED: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  UNSAFE: "bg-rose-50 text-rose-700 ring-rose-600/20", UNDER_REPAIR: "bg-rose-50 text-rose-700 ring-rose-600/20",
  FAIL: "bg-rose-50 text-rose-700 ring-rose-600/20", REJECTED: "bg-rose-50 text-rose-700 ring-rose-600/20", LOST: "bg-slate-100 text-slate-600 ring-slate-500/20",
  OFFLINE: "bg-slate-100 text-slate-600 ring-slate-500/20", CANCELLED: "bg-slate-100 text-slate-600 ring-slate-500/20",
  NO_SHOW: "bg-rose-50 text-rose-700 ring-rose-600/20", DISCARDED: "bg-slate-100 text-slate-600 ring-slate-500/20",
  SIMULATED: "bg-fuchsia-50 text-fuchsia-700 ring-fuchsia-600/20", DEMO: "bg-fuchsia-50 text-fuchsia-700 ring-fuchsia-600/20",
};

export function Badge({ value, text }: { value: string; text?: string }) {
  return <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[value] ?? "bg-slate-100 text-slate-700 ring-slate-500/20"}`}>{text ?? label(value)}</span>;
}

export function Loading({ text = "Loading…" }: { text?: string }) {
  return <div className="flex items-center gap-2 py-8 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" />{text}</div>;
}
export function Empty({ text }: { text: string }) {
  return <div className="flex flex-col items-center gap-2 py-10 text-sm text-slate-400"><Inbox className="h-6 w-6" />{text}</div>;
}
export function ErrorBox({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700" role="alert">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="flex-1">{error}</div>
      {onRetry && <button className="btn-ghost !py-0.5 text-rose-700" onClick={onRetry}>Retry</button>}
    </div>
  );
}
export function Success({ text }: { text: string }) {
  return <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700" role="status"><CheckCircle2 className="h-4 w-4" />{text}</div>;
}

/** Standard data wrapper: loading, error, empty and content states. */
export function DataState<T>({ data, loading, error, reload, empty, children }: {
  data: T | null; loading: boolean; error: string | null; reload?: () => void; empty?: (d: T) => string | null; children: (d: T) => ReactNode;
}) {
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (loading && data === null) return <Loading />;
  if (data === null) return null;
  const e = empty?.(data);
  if (e) return <Empty text={e} />;
  return <>{children(data)}</>;
}

export function Field({ label: l, error, children, hint }: { label: string; error?: string | null; children: ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="label">{l}</span>
      {children}
      {hint && !error && <span className="mt-1 block text-xs text-slate-400">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-rose-600">{error}</span>}
    </label>
  );
}

export function Modal({ title, open, onClose, children, wide }: { title: string; open: boolean; onClose: () => void; children: ReactNode; wide?: boolean }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-[1000] flex items-start justify-center overflow-y-auto bg-navy-950/50 p-4 pt-16" role="dialog" aria-modal="true" aria-label={title}>
      <div className={`card w-full ${wide ? "max-w-3xl" : "max-w-lg"}`}>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
          <h2 className="font-semibold text-navy-900">{title}</h2>
          <button className="btn-ghost !p-1" onClick={onClose} aria-label="Close"><X className="h-4 w-4" /></button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}

export function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-100">
        <thead className="bg-slate-50/60"><tr>{head.map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
      </table>
    </div>
  );
}

export function ScoreBar({ value }: { value: number }) {
  const color = value >= 70 ? "bg-emerald-500" : value >= 45 ? "bg-amber-500" : "bg-rose-500";
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-24 overflow-hidden rounded-full bg-slate-100"><div className={`h-full ${color}`} style={{ width: `${Math.max(0, Math.min(100, value))}%` }} /></div>
      <span className="w-9 text-right text-xs tabular-nums text-slate-600">{Math.round(value)}</span>
    </div>
  );
}
