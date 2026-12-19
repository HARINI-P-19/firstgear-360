"use client";
import { useState } from "react";
import { Card, DataState, ErrorBox, Field, PageHeader, Success, Table } from "@/components/ui";
import { api, fmtDate, money, todayStr } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

export default function Payroll() {
  const q = useApi<any[]>("/instructors/payroll/list");
  const act = useAction();
  const first = todayStr().slice(0, 8) + "01";
  const [from, setFrom] = useState(first);
  const [to, setTo] = useState(todayStr());
  async function gen() {
    if (to < from) return act.setError("End date must be after start date");
    const r = await act.run(() => api("/instructors/payroll", { body: { period_start: from, period_end: to } }), "Payroll calculated from completed lessons");
    if (r) q.reload();
  }
  async function paid(id: number) { const r = await act.run(() => api(`/instructors/payroll/${id}/mark-paid`, { method: "POST" })); if (r) q.reload(); }
  return (
    <>
      <PageHeader title="Instructor payments" subtitle="Completed lessons × per-lesson rate" />
      {act.error && <div className="mb-4"><ErrorBox error={act.error} /></div>}{act.ok && <div className="mb-4"><Success text={act.ok} /></div>}
      <Card title="Calculate period">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="From"><input type="date" className="input" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
          <Field label="To"><input type="date" className="input" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
          <button className="btn-primary" onClick={gen} disabled={act.busy}>Calculate</button>
        </div>
      </Card>
      <Card title="Records" className="mt-6">
        <DataState {...q} empty={(d) => (d.length ? null : "No payroll records yet")}>
          {(d) => (
            <Table head={["Instructor", "Period", "Lessons", "Amount", "Status", ""]}>
              {d.map((p) => <tr key={p.id}><td className="td">{p.instructor_name}</td><td className="td text-xs">{fmtDate(p.period_start)} – {fmtDate(p.period_end)}</td><td className="td">{p.lessons_count}</td><td className="td">{money(p.amount)}</td><td className="td text-xs">{p.paid_at ? `Paid ${fmtDate(p.paid_at)}` : "Unpaid"}</td><td className="td">{!p.paid_at && Number(p.amount) > 0 && <button className="btn-secondary !py-1 text-xs" onClick={() => paid(p.id)}>Mark paid</button>}</td></tr>)}
            </Table>
          )}
        </DataState>
      </Card>
    </>
  );
}
