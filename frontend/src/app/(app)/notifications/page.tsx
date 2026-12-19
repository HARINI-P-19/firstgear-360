"use client";
import { Card, DataState, PageHeader } from "@/components/ui";
import { api, fmtDateTime, label } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export default function Notifications() {
  const q = useApi<any[]>("/notifications");
  async function read(id: number) { await api(`/notifications/${id}/read`, { method: "POST" }).catch(() => {}); q.reload(); }
  return (
    <>
      <PageHeader title="Notifications" />
      <Card>
        <DataState {...q} empty={(d) => (d.length ? null : "You're all caught up")}>
          {(d) => (
            <ul className="divide-y divide-slate-100">
              {d.map((n) => (
                <li key={n.id} className={`flex items-start justify-between gap-3 py-3 ${n.read ? "opacity-60" : ""}`}>
                  <div><div className="text-sm font-medium text-navy-900">{n.title}</div><div className="text-sm text-slate-600">{n.body}</div><div className="text-xs text-slate-400">{label(n.kind)} · {fmtDateTime(n.created_at)}</div></div>
                  {!n.read && <button className="btn-ghost !py-1 text-xs" onClick={() => read(n.id)}>Mark read</button>}
                </li>
              ))}
            </ul>
          )}
        </DataState>
      </Card>
    </>
  );
}
