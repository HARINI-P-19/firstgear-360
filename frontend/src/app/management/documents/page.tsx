"use client";
import { useState } from "react";
import Link from "next/link";
import { Badge, Card, DataState, Empty, ErrorBox, Field, PageHeader, Table, Tabs } from "@/components/ui";
import { useConfirm } from "@/components/ui/ConfirmDialog";
import { api, fmtDate, label, todayStr } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import Documents from "@/views/OldDocumentsPage";
import Licences from "@/views/OldLicencesPage";

function Missing() {
  const q = useApi<any>("/documents/missing");
  return (
    <Card title="Missing documents" subtitle="Active licence-course learners without the required document types (set in Settings)" bodyClass="">
      <DataState {...q}>{(d) => d.learners.length ? (
        <Table head={["Learner", "Phone", "Course", "Missing"]}>{d.learners.map((r: any) => (
          <tr key={r.student_id}><td className="td"><Link className="link" href={`/management/students/${r.student_id}`}>{r.student_name}</Link></td><td className="td">{r.phone}</td><td className="td">{r.course}</td>
            <td className="td"><div className="flex flex-wrap gap-1">{r.missing.map((m: string) => <Badge key={m} value="PENDING" text={label(m)} />)}</div></td></tr>))}</Table>
      ) : <Empty text={`Every licence learner has ${d.required.map(label).join(", ")}.`} />}</DataState>
    </Card>
  );
}

function Bookings() {
  const q = useApi<any[]>("/tests/bookings");
  const students = useApi<any>("/students?limit=200");
  const act = useAction();
  const confirm = useConfirm();
  const [f, setF] = useState({ student_id: "", test_type: "DRIVING", scheduled_on: todayStr(7), slot_time: "", rto_office: "", application_no: "" });
  async function book(e: React.FormEvent) {
    e.preventDefault();
    if (!f.student_id) return act.setError("Choose the learner");
    const body = { ...f, student_id: Number(f.student_id), slot_time: f.slot_time || null, rto_office: f.rto_office || null, application_no: f.application_no || null };
    if (await act.run(() => api("/tests/bookings", { body }), "Test booking recorded and the learner notified")) { q.reload(); setF({ ...f, student_id: "", application_no: "" }); }
  }
  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_2fr]">
      <Card title="Record a test booking" subtitle="Book the slot with the RTO first; this records it. Nothing is submitted to any government system.">
        <form onSubmit={book} className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <Field label="Learner"><select className="input" value={f.student_id} onChange={(e) => setF({ ...f, student_id: e.target.value })}><option value="">Choose…</option>{(students.data?.items ?? []).map((s: any) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</select></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Test"><select className="input" value={f.test_type} onChange={(e) => setF({ ...f, test_type: e.target.value })}><option value="LEARNER">Learner’s</option><option value="DRIVING">Driving</option></select></Field>
            <Field label="Date"><input type="date" className="input" min={todayStr()} value={f.scheduled_on} onChange={(e) => setF({ ...f, scheduled_on: e.target.value })} /></Field>
            <Field label="Time"><input type="time" className="input" value={f.slot_time} onChange={(e) => setF({ ...f, slot_time: e.target.value })} /></Field>
            <Field label="Application no."><input className="input" value={f.application_no} onChange={(e) => setF({ ...f, application_no: e.target.value })} /></Field>
          </div>
          <Field label="RTO office"><input className="input" value={f.rto_office} onChange={(e) => setF({ ...f, rto_office: e.target.value })} /></Field>
          <button className="btn-primary" disabled={act.busy}>Record booking</button>
        </form>
      </Card>
      <Card title="Test bookings" bodyClass="">
        <DataState {...q}>{(rows) => rows.length ? (
          <Table head={["Learner", "Test", "Date", "RTO", "Status", ""]}>{rows.map((b) => (
            <tr key={b.id}><td className="td">{b.student_name}</td><td className="td">{label(b.test_type)}</td><td className="td">{fmtDate(b.scheduled_on)}{b.slot_time ? ` ${b.slot_time}` : ""}</td><td className="td text-xs">{b.rto_office ?? "—"}</td><td className="td"><Badge value={b.status} /></td>
              <td className="td">{b.status === "BOOKED" && <button className="btn-ghost btn-sm" onClick={async () => { if (await confirm({ title: "Cancel this test booking?", confirmLabel: "Cancel booking", tone: "danger" }) && await act.run(() => api(`/tests/bookings/${b.id}/cancel`, { method: "POST" }), "Booking cancelled")) q.reload(); }}>Cancel</button>}</td></tr>))}</Table>
        ) : <Empty text="No test bookings yet." />}</DataState>
        <p className="px-5 pb-4 text-xs text-slate-400">Record the result (pass/fail, failure reasons) from the learner’s Tests tab; the booking is then marked attended.</p>
      </Card>
    </div>
  );
}

export default function DocumentsLicences() {
  return (
    <div>
      <PageHeader title="Documents & licence management" subtitle="OCR + local Gemma extraction with human verification, licence records, deadlines, test bookings and retests." />
      <Tabs tabs={[{ key: "documents", label: "Documents & AI extraction", content: () => <Documents /> }, { key: "missing", label: "Missing documents", content: () => <Missing /> },
        { key: "licences", label: "Licence tracker", content: () => <Licences /> }, { key: "bookings", label: "Test bookings", content: () => <Bookings /> }]} />
    </div>
  );
}
