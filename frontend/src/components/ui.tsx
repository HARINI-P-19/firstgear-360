"use client";
import { AlertTriangle, Inbox, Loader2, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { createContext, useContext, type ReactNode } from "react";
import { label } from "@/lib/api";

/** Inside a tab of a larger page, page headers render as compact section headers. */
const Embedded = createContext(false);
export const EmbeddedSection = ({ children }: { children: ReactNode }) => <Embedded.Provider value={true}>{children}</Embedded.Provider>;

export function PageHeader({ title, subtitle, actions, badge }: { title: string; subtitle?: ReactNode; actions?: ReactNode; badge?: ReactNode }) {
  const embedded = useContext(Embedded);
  if (embedded) {
    return (
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-navy-900">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    );
  }
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <div className="flex items-center gap-2"><h1 className="text-xl font-semibold tracking-tight text-navy-900 sm:text-2xl">{title}</h1>{badge}</div>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Card({ title, actions, children, className = "", bodyClass = "p-5", subtitle }: {
  title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; bodyClass?: string; subtitle?: ReactNode;
}) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
          <div>{title && <h2 className="text-sm font-semibold text-navy-900">{title}</h2>}{subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}</div>
          {actions}
        </div>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

type Tone = "default" | "warn" | "good" | "bad" | "brand";
const TONE_TEXT: Record<Tone, string> = { default: "text-navy-900", warn: "text-amber-600", good: "text-emerald-600", bad: "text-rose-600", brand: "text-brand-700" };
const TONE_ICON: Record<Tone, string> = { default: "bg-navy-50 text-navy-700", warn: "bg-amber-50 text-amber-600", good: "bg-emerald-50 text-emerald-600", bad: "bg-rose-50 text-rose-600", brand: "bg-brand-50 text-brand-700" };

export function Stat({ label: l, value, hint, tone = "default", icon: Icon, href }: {
  label: string; value: ReactNode; hint?: ReactNode; tone?: Tone; icon?: any; href?: string;
}) {
  const body = (
    <div className="card flex h-full items-start gap-3 p-4 transition hover:border-slate-300">
      {Icon && <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${TONE_ICON[tone]}`}><Icon className="h-4 w-4" aria-hidden /></div>}
      <div className="min-w-0">
        <div className="text-xs font-medium text-slate-500">{l}</div>
        <div className={`mt-0.5 text-2xl font-semibold tabular-nums ${TONE_TEXT[tone]}`}>{value}</div>
        {hint && <div className="mt-0.5 truncate text-xs text-slate-400">{hint}</div>}
      </div>
    </div>
  );
  return href ? <Link href={href} className="block focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 rounded-xl">{body}</Link> : body;
}
export const StatCard = Stat;

const G = "bg-emerald-50 text-emerald-700 ring-emerald-600/20", B = "bg-brand-50 text-brand-700 ring-brand-600/20",
  A = "bg-amber-50 text-amber-800 ring-amber-600/20", R = "bg-rose-50 text-rose-700 ring-rose-600/20", S = "bg-slate-100 text-slate-600 ring-slate-500/20",
  V = "bg-violet-50 text-violet-700 ring-violet-600/20", F = "bg-fuchsia-50 text-fuchsia-700 ring-fuchsia-600/20";
const TONES: Record<string, string> = {
  AVAILABLE: G, HEALTHY: G, COMPLETED: G, PASS: G, VERIFIED: G, CONVERTED: G, APPROVED: G, APPLIED: G, ACCEPTED: G, BOOKED: G, OK: G, ATTENDED: G, LICENSED: G,
  ON_LESSON: B, ASSIGNED: B, SCHEDULED: B, PROPOSED: B, NEW: B, ACTIVE: B, OPEN: B, OFFERED: B, WAITING: B, LL_ACTIVE: B, DL_TEST_ELIGIBLE: B, CONTACTED: B, EXTRACTED: B,
  RETURNING: V, INSPECTION_REQUIRED: A, MAINTENANCE_DUE: A, MAINTENANCE: A, PENDING: A, FOLLOW_UP: A, LATE_CANCELLED: A, ATTENTION: A, NEEDS_SERVICE: A, LL_PENDING: A, UPLOADED: A,
  UNSAFE: R, UNDER_REPAIR: R, FAIL: R, FAILED: R, REJECTED: R, NO_SHOW: R, EXPIRED: S, LOST: S, OFFLINE: S, CANCELLED: S, DISCARDED: S, WITHDRAWN: S, DECLINED: S, ABSENT: S,
  SIMULATED: F, DEMO: F, DEMO_SIM: F, CARLA_SIM: F, SYNTHETIC_DEMO: F, GPS: G,
};

export function Badge({ value, text }: { value: string; text?: string }) {
  return <span className={`inline-flex items-center whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[value] ?? "bg-slate-100 text-slate-700 ring-slate-500/20"}`}>{text ?? label(value)}</span>;
}
export const StatusBadge = Badge;
export const DemoBadge = ({ show = true }: { show?: boolean }) => show ? <Badge value="DEMO" text="Demo data" /> : null;

export function Skeleton({ className = "h-4 w-full" }: { className?: string }) {
  return <div className={`skeleton ${className}`} aria-hidden />;
}
export function LoadingSkeleton({ rows = 5, cards = 0 }: { rows?: number; cards?: number }) {
  return (
    <div className="space-y-4" role="status" aria-label="Loading">
      {cards > 0 && <div className="grid grid-cols-2 gap-4 md:grid-cols-4">{Array.from({ length: cards }, (_, i) => <div key={i} className="card space-y-2 p-4"><Skeleton className="h-3 w-24" /><Skeleton className="h-7 w-16" /></div>)}</div>}
      <div className="card space-y-3 p-5">{Array.from({ length: rows }, (_, i) => <Skeleton key={i} className={`h-4 ${i % 3 === 2 ? "w-2/3" : "w-full"}`} />)}</div>
      <span className="sr-only">Loading…</span>
    </div>
  );
}
export function Loading({ text = "Loading…" }: { text?: string }) {
  return <div className="flex items-center gap-2 py-8 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" />{text}</div>;
}
export function Empty({ text, action, icon: Icon = Inbox }: { text: ReactNode; action?: ReactNode; icon?: any }) {
  return (
    <div className="flex flex-col items-center gap-2 px-4 py-10 text-center text-sm text-slate-500">
      <div className="flex h-10 w-10 items-center justify-center rounded-full bg-slate-100"><Icon className="h-5 w-5 text-slate-400" aria-hidden /></div>
      <div className="max-w-sm">{text}</div>
      {action}
    </div>
  );
}
export const EmptyState = Empty;
export function ErrorBox({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700" role="alert">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="flex-1">{error}</div>
      {onRetry && <button className="btn-ghost btn-sm text-rose-700" onClick={onRetry}>Retry</button>}
    </div>
  );
}
/** Success feedback is shown as a toast (useAction); kept for older call sites. */
export function Success(props: { text: string }) { void props; return null; }
export function Notice({ children, tone = "info" }: { children: ReactNode; tone?: "info" | "warn" }) {
  return <div className={`rounded-lg border px-3 py-2 text-sm ${tone === "warn" ? "border-amber-200 bg-amber-50 text-amber-800" : "border-brand-100 bg-brand-50 text-navy-800"}`}>{children}</div>;
}

/** Standard data wrapper: loading skeleton, error, empty and content states. */
export function DataState<T>({ data, loading, error, reload, empty, children, skeleton }: {
  data: T | null; loading: boolean; error: string | null; reload?: () => void; empty?: (d: T) => string | null;
  children: (d: T) => ReactNode; skeleton?: ReactNode;
}) {
  if (error && data === null) return <ErrorBox error={error} onRetry={reload} />;
  if (loading && data === null) return <>{skeleton ?? <LoadingSkeleton />}</>;
  if (data === null) return null;
  const e = empty?.(data);
  if (e) return <Empty text={e} />;
  return <>{children(data)}</>;
}

export function Field({ label: l, error, children, hint, className = "" }: { label: string; error?: string | null; children: ReactNode; hint?: ReactNode; className?: string }) {
  return (
    <label className={`block ${className}`}>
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
    <div className="fixed inset-0 z-[1000] flex items-start justify-center overflow-y-auto bg-navy-950/50 p-4 pt-16" role="dialog" aria-modal="true" aria-label={title}
      onKeyDown={(e) => { if (e.key === "Escape") onClose(); }}>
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

export function Table({ head, children }: { head: ReactNode[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-100">
        <thead className="bg-slate-50/70"><tr>{head.map((h, i) => <th key={i} className="th">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
      </table>
    </div>
  );
}

export function ScoreBar({ value, max = 100 }: { value: number; max?: number }) {
  const pct = Math.max(0, Math.min(100, (100 * value) / max));
  const color = pct >= 70 ? "bg-emerald-500" : pct >= 45 ? "bg-amber-500" : "bg-rose-500";
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-24 overflow-hidden rounded-full bg-slate-100"><div className={`h-full ${color}`} style={{ width: `${pct}%` }} /></div>
      <span className="w-9 text-right text-xs tabular-nums text-slate-600">{Math.round(value)}</span>
    </div>
  );
}
export function ProgressBar({ value, label: l }: { value: number; label?: string }) {
  return (
    <div>
      {l && <div className="mb-1 flex justify-between text-xs text-slate-500"><span>{l}</span><span className="tabular-nums">{Math.round(value)}%</span></div>}
      <div className="h-2 overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-valuenow={Math.round(value)} aria-valuemin={0} aria-valuemax={100}>
        <div className="h-full rounded-full bg-brand-600" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
      </div>
    </div>
  );
}

export function KeyValue({ items, cols = 2 }: { items: [string, ReactNode][]; cols?: 1 | 2 | 3 }) {
  return (
    <dl className={`grid gap-x-6 gap-y-3 ${cols === 1 ? "" : cols === 2 ? "sm:grid-cols-2" : "sm:grid-cols-3"}`}>
      {items.map(([k, v]) => <div key={k}><dt className="text-xs text-slate-500">{k}</dt><dd className="mt-0.5 text-sm font-medium text-slate-800">{v ?? "—"}</dd></div>)}
    </dl>
  );
}

export function Avatar({ name, src, size = 40 }: { name: string; src?: string | null; size?: number }) {
  const initials = name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();
  return src
    // eslint-disable-next-line @next/next/no-img-element
    ? <img src={src} alt="" width={size} height={size} className="rounded-full object-cover ring-2 ring-white" style={{ width: size, height: size }} />
    : <div className="flex items-center justify-center rounded-full bg-brand-100 font-semibold text-brand-800 ring-2 ring-white" style={{ width: size, height: size, fontSize: size / 2.8 }} aria-hidden>{initials}</div>;
}

/** URL-synced tabs (?tab=) so a tab can be linked to from alerts and notifications. */
export function Tabs({ tabs, param = "tab" }: { tabs: { key: string; label: string; count?: number; content: () => ReactNode }[]; param?: string }) {
  const sp = useSearchParams();
  const router = useRouter();
  const path = usePathname();
  const active = tabs.find((t) => t.key === sp.get(param)) ?? tabs[0];
  return (
    <div>
      <div className="mb-5 flex gap-1 overflow-x-auto border-b border-slate-200" role="tablist">
        {tabs.map((t) => (
          <button key={t.key} role="tab" aria-selected={t.key === active.key}
            onClick={() => { const q = new URLSearchParams(sp.toString()); q.set(param, t.key); router.replace(`${path}?${q.toString()}`, { scroll: false }); }}
            className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm transition ${t.key === active.key ? "border-brand-600 font-medium text-brand-700" : "border-transparent text-slate-500 hover:text-slate-700"}`}>
            {t.label}{t.count ? <span className="ml-1.5 rounded-full bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">{t.count}</span> : null}
          </button>
        ))}
      </div>
      <EmbeddedSection>{active.content()}</EmbeddedSection>
    </div>
  );
}
