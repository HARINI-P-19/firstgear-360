"use client";
import { useState } from "react";
import { useAuth } from "@/components/auth";
import { Badge, Card, DataState, ErrorBox, PageHeader, Success, Table } from "@/components/ui";
import { api, money } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

export default function Courses() {
  const { user } = useAuth();
  const q = useApi<any[]>("/courses");
  const act = useAction();
  const [price, setPrice] = useState<Record<number, string>>({});
  async function save(c: any) {
    const v = Number(price[c.id]);
    if (!price[c.id] || Number.isNaN(v) || v < 0) return act.setError("Enter a valid price");
    const body = c.lesson_count ? { price: v } : { price: v, per_lesson_price: v };
    const r = await act.run(() => api(`/courses/${c.id}`, { method: "PATCH", body }), `${c.name} updated`);
    if (r) q.reload();
  }
  async function toggle(c: any) { const r = await act.run(() => api(`/courses/${c.id}`, { method: "PATCH", body: { is_active: !c.is_active } })); if (r) q.reload(); }
  return (
    <>
      <PageHeader title="Courses" subtitle="Course-specific lesson counts and durations drive booking and billing" />
      {act.error && <div className="mb-4"><ErrorBox error={act.error} /></div>}{act.ok && <div className="mb-4"><Success text={act.ok} /></div>}
      <Card>
        <DataState {...q}>
          {(d) => (
            <Table head={["Course", "Vehicle", "Lessons", "Duration", "Price", "Licence", "Status", ...(user?.role === "ADMIN" ? [""] : [])]}>
              {d.map((c) => (
                <tr key={c.id}>
                  <td className="td font-medium">{c.name} <span className="text-xs text-slate-400">{c.code}</span></td><td className="td">{c.vehicle_type}</td>
                  <td className="td">{c.lesson_count || "pay per lesson"}</td><td className="td">{c.lesson_minutes} min</td>
                  <td className="td">{money(c.price)}{c.lesson_count ? "" : " / lesson"}</td><td className="td">{c.includes_licence ? "Included" : "—"}</td>
                  <td className="td"><Badge value={c.is_active ? "ACTIVE" : "OFFLINE"} text={c.is_active ? "Active" : "Inactive"} /></td>
                  {user?.role === "ADMIN" && <td className="td"><div className="flex gap-1"><input className="input !w-24 !py-1 text-xs" placeholder="New price" value={price[c.id] ?? ""} onChange={(e) => setPrice({ ...price, [c.id]: e.target.value })} /><button className="btn-secondary !py-1 text-xs" onClick={() => save(c)}>Save</button><button className="btn-ghost !py-1 text-xs" onClick={() => toggle(c)}>{c.is_active ? "Disable" : "Enable"}</button></div></td>}
                </tr>
              ))}
            </Table>
          )}
        </DataState>
      </Card>
    </>
  );
}
