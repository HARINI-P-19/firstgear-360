"use client";
import { useState } from "react";
import Link from "next/link";
import { RoleOnly } from "@/components/auth";
import { Card, DataState, Empty, ErrorBox, Field, KeyValue, Modal, PageHeader, Stat, Table, Tabs } from "@/components/ui";
import { DataTable } from "@/components/ui/DataTable";
import { api, fmtDate, fmtDateTime, label, money, todayStr } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import Payroll from "@/views/OldPayrollPage";

function Summary() {
  const [from, setFrom] = useState(todayStr().slice(0, 8) + "01");
  const [to, setTo] = useState(todayStr());
  const q = useApi<any>(`/finance/summary?date_from=${from}&date_to=${to}`, [from, to]);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-3">
        <Field label="From"><input type="date" className="input" value={from} max={to} onChange={(e) => setFrom(e.target.value)} /></Field>
        <Field label="To"><input type="date" className="input" value={to} min={from} max={todayStr()} onChange={(e) => setTo(e.target.value)} /></Field>
      </div>
      <DataState {...q}>{(d) => (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Stat label="Income received" value={money(d.income_total)} tone="good" />
            <Stat label="Refunds" value={money(d.refunds_total)} />
            <Stat label="Costs" value={money(d.costs_total)} hint="Expenses + maintenance + instructor pay paid" />
            <Stat label="Operating result" value={money(d.operating_result)} tone={d.operating_result >= 0 ? "good" : "bad"} />
          </div>
          <div className="grid gap-6 lg:grid-cols-3">
            <Card title="Income by purpose" bodyClass=""><Table head={["Purpose", "Amount"]}>{Object.entries(d.income_by_purpose).map(([k, v]: any) => <tr key={k}><td className="td">{label(k)}</td><td className="td tabular-nums">{money(v)}</td></tr>)}</Table></Card>
            <Card title="Income by method" bodyClass=""><Table head={["Method", "Amount"]}>{Object.entries(d.income_by_method).map(([k, v]: any) => <tr key={k}><td className="td">{label(k)}</td><td className="td tabular-nums">{money(v)}</td></tr>)}</Table></Card>
            <Card title="Income by course" bodyClass=""><Table head={["Course", "Amount"]}>{d.income_by_course.map((r: any) => <tr key={r.course}><td className="td">{r.course}</td><td className="td tabular-nums">{money(r.amount)}</td></tr>)}</Table></Card>
            <Card title="Expenses" bodyClass=""><Table head={["Category", "Amount"]}>{Object.entries(d.expenses_by_category).map(([k, v]: any) => <tr key={k}><td className="td">{label(k)}</td><td className="td tabular-nums">{money(v)}</td></tr>)}</Table></Card>
            <Card title="Maintenance" bodyClass=""><Table head={["Kind", "Amount"]}>{Object.entries(d.maintenance_by_kind).map(([k, v]: any) => <tr key={k}><td className="td">{label(k)}</td><td className="td tabular-nums">{money(v)}</td></tr>)}</Table></Card>
            <Card title="Instructor compensation"><KeyValue cols={1} items={[["Paid in period", money(d.instructor_pay_paid)], ["Approved, not yet paid", money(d.instructor_pay_unpaid)]]} /></Card>
          </div>
          <p className="text-xs text-slate-400">{d.notes} GST: course prices are GST-inclusive; invoices show the taxable value and CGST/SGST split.</p>
        </>
      )}</DataState>
    </div>
  );
}

function Payments() {
  const q = useApi<any[]>("/payments");
  const act = useAction();
  const [refund, setRefund] = useState<any>(null);
  const [f, setF] = useState({ amount: "", method: "CASH", reason: "", reference: "" });
  async function save() {
    const amt = Number(f.amount);
    if (!amt || amt <= 0) return act.setError("Enter the refund amount");
    if (f.reason.trim().length < 3) return act.setError("Give the reason");
    if (await act.run(() => api("/refunds", { body: { payment_id: refund.id, amount: f.amount, method: f.method, reason: f.reason.trim(), reference: f.reference.trim() || null } }), "Refund recorded")) { setRefund(null); q.reload(); }
  }
  return (
    <Card bodyClass="" title="Payments" subtitle="Record new payments from the learner's profile (cash, UPI, card, partial payments)">
      <DataTable rows={q.data} loading={q.loading} rowKey={(p) => p.id} search={(p) => `${p.student_name} ${p.reference ?? ""} ${p.course}`}
        filters={[{ key: "m", label: "Method", options: ["CASH", "UPI", "CARD", "BANK_TRANSFER"].map((m) => ({ value: m, label: label(m) })), match: (p, v) => p.method === v },
          { key: "p", label: "Purpose", options: ["COURSE_FEE", "EXTRA_LESSON", "TEST_FEE", "LICENCE_ASSISTANCE", "OTHER"].map((m) => ({ value: m, label: label(m) })), match: (p, v) => p.purpose === v }]}
        columns={[
          { key: "paid_at", header: "Date", sort: (p) => p.paid_at, render: (p) => fmtDateTime(p.paid_at) },
          { key: "student", header: "Learner", sort: (p) => p.student_name, render: (p) => <Link className="link" href={`/management/students/${p.student_id}`}>{p.student_name}</Link> },
          { key: "course", header: "Course" }, { key: "purpose", header: "Purpose", render: (p) => label(p.purpose) },
          { key: "method", header: "Method", render: (p) => `${label(p.method)}${p.reference ? ` · ${p.reference}` : ""}` },
          { key: "amount", header: "Amount", align: "right", sort: (p) => Number(p.amount), render: (p) => <span className="tabular-nums">{money(p.amount)}{Number(p.refunded) > 0 && <span className="block text-xs text-rose-600">−{money(p.refunded)} refunded</span>}</span> },
          { key: "act", header: "", render: (p) => <RoleOnly roles={["ADMIN"]}><button className="btn-ghost btn-sm" disabled={Number(p.refunded) >= Number(p.amount)} onClick={() => { act.setError(null); setF({ amount: "", method: p.method, reason: "", reference: "" }); setRefund(p); }}>Refund</button></RoleOnly> },
        ]} />
      <Modal title={refund ? `Refund ${refund.student_name}'s payment of ${money(refund.amount)}` : ""} open={!!refund} onClose={() => setRefund(null)}>
        <div className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <div className="grid grid-cols-2 gap-3">
            <Field label="Amount (₹)"><input className="input" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field>
            <Field label="Method"><select className="input" value={f.method} onChange={(e) => setF({ ...f, method: e.target.value })}><option>CASH</option><option>UPI</option><option>CARD</option><option value="BANK_TRANSFER">Bank transfer</option></select></Field>
          </div>
          {f.method !== "CASH" && <Field label="Transaction reference"><input className="input" value={f.reference} onChange={(e) => setF({ ...f, reference: e.target.value })} /></Field>}
          <Field label="Reason"><input className="input" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></Field>
          <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => setRefund(null)}>Cancel</button><button className="btn-primary" disabled={act.busy} onClick={save}>Record refund</button></div>
        </div>
      </Modal>
    </Card>
  );
}

function Outstanding() {
  const q = useApi<any[]>("/finance/outstanding");
  return (
    <Card bodyClass="" title="Outstanding balances" subtitle="Active enrolments with money still due">
      <DataTable rows={q.data} loading={q.loading} rowKey={(r) => r.enrollment_id} search={(r) => `${r.student_name} ${r.phone}`} empty="No outstanding balances."
        columns={[
          { key: "student", header: "Learner", sort: (r) => r.student_name, render: (r) => <Link className="link" href={`/management/students/${r.student_id}`}>{r.student_name}</Link> },
          { key: "phone", header: "Phone" }, { key: "course", header: "Course" }, { key: "enrolled_on", header: "Enrolled", render: (r) => fmtDate(r.enrolled_on) },
          { key: "billed", header: "Billed", align: "right", render: (r) => money(r.billed) }, { key: "paid", header: "Paid", align: "right", render: (r) => money(r.paid) },
          { key: "balance", header: "Balance", align: "right", sort: (r) => Number(r.balance), render: (r) => <span className="font-semibold text-amber-700">{money(r.balance)}</span> },
        ]} />
    </Card>
  );
}

function Expenses() {
  const q = useApi<any[]>("/expenses");
  const vehicles = useApi<any[]>("/vehicles");
  const act = useAction();
  const [f, setF] = useState({ category: "FUEL", amount: "", spent_on: todayStr(), description: "", vehicle_id: "", litres: "", odometer_km: "", reference: "" });
  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!Number(f.amount)) return act.setError("Enter the amount");
    if (f.description.trim().length < 3) return act.setError("Describe the expense");
    const body: any = { ...f, description: f.description.trim(), vehicle_id: f.vehicle_id ? Number(f.vehicle_id) : null, litres: f.litres || null,
      odometer_km: f.odometer_km ? Number(f.odometer_km) : null, reference: f.reference || null };
    if (await act.run(() => api("/expenses", { body }), "Expense recorded")) { setF({ ...f, amount: "", description: "", litres: "", odometer_km: "", reference: "" }); q.reload(); }
  }
  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_2fr]">
      <Card title="Record an expense" subtitle="Repairs and servicing go in the maintenance register instead">
        <form onSubmit={save} className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <div className="grid grid-cols-2 gap-3">
            <Field label="Category"><select className="input" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{["FUEL", "INSURANCE", "RENT", "UTILITIES", "MARKETING", "EQUIPMENT", "OTHER"].map((c) => <option key={c} value={c}>{label(c)}</option>)}</select></Field>
            <Field label="Amount (₹)"><input className="input" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field>
            <Field label="Date"><input type="date" className="input" max={todayStr()} value={f.spent_on} onChange={(e) => setF({ ...f, spent_on: e.target.value })} /></Field>
            <Field label="Vehicle (optional)"><select className="input" value={f.vehicle_id} onChange={(e) => setF({ ...f, vehicle_id: e.target.value })}><option value="">—</option>{(vehicles.data ?? []).map((v) => <option key={v.id} value={v.id}>{v.code}</option>)}</select></Field>
            {f.category === "FUEL" && <><Field label="Litres"><input className="input" value={f.litres} onChange={(e) => setF({ ...f, litres: e.target.value })} /></Field>
              <Field label="Odometer (km)"><input className="input" type="number" value={f.odometer_km} onChange={(e) => setF({ ...f, odometer_km: e.target.value })} /></Field></>}
          </div>
          <Field label="Description"><input className="input" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
          <Field label="Bill / reference (optional)"><input className="input" value={f.reference} onChange={(e) => setF({ ...f, reference: e.target.value })} /></Field>
          <button className="btn-primary" disabled={act.busy}>Record expense</button>
        </form>
      </Card>
      <Card title="Expenses (last 180 days)" bodyClass="">
        <DataTable rows={q.data} loading={q.loading} rowKey={(x) => x.id} search={(x) => `${x.description} ${x.vehicle_code ?? ""}`}
          filters={[{ key: "c", label: "Category", options: ["FUEL", "INSURANCE", "RENT", "UTILITIES", "MARKETING", "EQUIPMENT", "OTHER"].map((c) => ({ value: c, label: label(c) })), match: (x, v) => x.category === v }]}
          columns={[{ key: "spent_on", header: "Date", sort: (x) => x.spent_on, render: (x) => fmtDate(x.spent_on) }, { key: "category", header: "Category", render: (x) => label(x.category) },
            { key: "description", header: "Description" }, { key: "vehicle", header: "Vehicle", render: (x) => x.vehicle_code ?? "—" },
            { key: "litres", header: "Litres", render: (x) => x.litres ?? "—" }, { key: "amount", header: "Amount", align: "right", sort: (x) => Number(x.amount), render: (x) => money(x.amount) }]} />
      </Card>
    </div>
  );
}

function Refunds() {
  const q = useApi<any[]>("/refunds");
  return <Card title="Refunds" bodyClass=""><DataState {...q}>{(rows) => rows.length ? <Table head={["Date", "Learner", "Amount", "Method", "Reason"]}>{rows.map((r) => <tr key={r.id}><td className="td">{fmtDateTime(r.refunded_at)}</td><td className="td">{r.student_name}</td><td className="td tabular-nums">{money(r.amount)}</td><td className="td">{label(r.method)}{r.reference ? ` · ${r.reference}` : ""}</td><td className="td">{r.reason}</td></tr>)}</Table> : <Empty text="No refunds recorded." />}</DataState></Card>;
}

export default function Finance() {
  return (
    <div>
      <PageHeader title="Finance & payments" subtitle="Payments, partial payments, balances, refunds, GST invoices, expenses and instructor compensation." />
      <Tabs tabs={[{ key: "summary", label: "Summary", content: () => <Summary /> }, { key: "payments", label: "Payments", content: () => <Payments /> },
        { key: "outstanding", label: "Outstanding", content: () => <Outstanding /> }, { key: "expenses", label: "Expenses", content: () => <Expenses /> },
        { key: "refunds", label: "Refunds", content: () => <Refunds /> }, { key: "payroll", label: "Instructor pay", content: () => <Payroll /> }]} />
    </div>
  );
}
