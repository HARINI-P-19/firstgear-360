"use client";
import { Bell } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ago, api } from "@/lib/api";
import { useApi } from "@/lib/useApi";

/** Bell with unread count and the latest notifications; polls every 60 s while the tab is visible. */
export function NotificationDropdown({ allHref }: { allHref: string }) {
  const [open, setOpen] = useState(false);
  const count = useApi<{ unread: number }>("/notifications/unread-count", [], 60000);
  const list = useApi<any[]>(open ? "/notifications?limit=8" : null, [open]);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  const unread = count.data?.unread ?? 0;
  async function readAll() { await api("/notifications/read-all", { method: "POST" }); count.reload(); list.reload(); }
  return (
    <div className="relative" ref={box}>
      <button className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100" aria-label={`Notifications, ${unread} unread`} aria-expanded={open} onClick={() => setOpen(!open)}>
        <Bell className="h-5 w-5" />
        {unread > 0 && <span className="absolute -right-0.5 -top-0.5 min-w-[18px] rounded-full bg-rose-500 px-1 text-center text-[10px] font-semibold leading-[18px] text-white">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-[min(92vw,360px)] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-pop">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
            <span className="text-sm font-semibold text-navy-900">Notifications</span>
            {unread > 0 && <button className="text-xs font-medium text-brand-700 hover:underline" onClick={readAll}>Mark all read</button>}
          </div>
          <div className="max-h-80 overflow-y-auto">
            {list.loading && !list.data ? <div className="p-4 text-sm text-slate-400">Loading…</div> :
              (list.data ?? []).length === 0 ? <div className="p-6 text-center text-sm text-slate-400">You are all caught up.</div> :
                (list.data ?? []).map((n) => (
                  <div key={n.id} className={`border-b border-slate-50 px-4 py-2.5 text-sm ${n.read ? "" : "bg-brand-50/40"}`}>
                    <div className="flex justify-between gap-2"><span className="font-medium text-slate-800">{n.title}</span><span className="shrink-0 text-[11px] text-slate-400">{ago(n.created_at)}</span></div>
                    <div className="mt-0.5 line-clamp-2 text-xs text-slate-500">{n.body}</div>
                  </div>
                ))}
          </div>
          <Link href={allHref} onClick={() => setOpen(false)} className="block border-t border-slate-100 px-4 py-2.5 text-center text-xs font-medium text-brand-700 hover:bg-slate-50">View all</Link>
        </div>
      )}
    </div>
  );
}
