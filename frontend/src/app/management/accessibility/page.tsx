"use client";
import { useState } from "react";
import AccessibilityPanel, { ADAPT } from "@/components/AccessibilityPanel";
import { useAuth } from "@/components/auth";
import { Badge, Card, DataState, Empty, ErrorBox, Field, Modal, Notice, PageHeader, Table, Tabs } from "@/components/ui";
import { api, fmtDate, label, todayStr } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

function Requests() {
  const { user } = useAuth();
  const q = useApi<any[]>("/accessibility/requests");
  const [open, setOpen] = useState<any>(null);
  return (
    <Card title="Accessibility profiles" subtitle="Review requests, record the professional's verification and see compatible vehicles and instructors" bodyClass="">
      <DataState {...q}>{(rows) => rows.length ? (
        <Table head={["Learner", "Needs", "Status", "Verified by", "Updated", ""]}>{rows.map((p) => (
          <tr key={p.student_id}><td className="td font-medium">{p.student_name}</td><td className="td text-xs">{p.needs.map(label).join(", ")}</td><td className="td"><Badge value={p.status} /></td>
            <td className="td text-xs">{p.verifier_name ?? "—"}</td><td className="td text-xs">{fmtDate(p.updated_at)}</td>
            <td className="td"><button className="btn-secondary btn-sm" onClick={() => setOpen(p)}>{p.status === "PENDING" ? "Review" : "Open"}</button></td></tr>))}</Table>
      ) : <Empty text="No accessibility requests." />}</DataState>
      <Modal title={open ? `${open.student_name}: accessibility` : ""} open={!!open} onClose={() => { setOpen(null); q.reload(); }} wide>
        {open && user && <div className="space-y-6"><AccessibilityPanel studentId={open.student_id} role={user.role} /><Assessments studentId={open.student_id} /></div>}
      </Modal>
    </Card>
  );
}

function Assessments({ studentId }: { studentId: number }) {
  const q = useApi<any[]>(`/accessibility/assessments/${studentId}`);
  const act = useAction();
  const [f, setF] = useState({ assessor_name: "", assessor_qualification: "", assessed_on: todayStr(), notes: "", recommended_adaptations: [] as string[] });
  async function save() {
    if (f.assessor_name.trim().length < 3) return act.setError("Enter the professional's name");
    if (await act.run(() => api(`/accessibility/assessments/${studentId}`, { body: { ...f, assessor_qualification: f.assessor_qualification || null, notes: f.notes || null } }), "Assessment recorded")) {
      setF({ ...f, assessor_name: "", assessor_qualification: "", notes: "", recommended_adaptations: [] }); q.reload();
    }
  }
  return (
    <div className="rounded-lg border border-slate-200 p-4">
      <div className="mb-2 text-sm font-semibold text-navy-900">Professional assessments</div>
      <DataState {...q}>{(rows) => rows.length ? <ul className="mb-3 space-y-1 text-sm">{rows.map((a) => <li key={a.id}>{fmtDate(a.assessed_on)} · {a.assessor_name}{a.assessor_qualification ? ` (${a.assessor_qualification})` : ""}: {a.recommended_adaptations.map(label).join(", ") || "no adaptations"}{a.notes ? ` · ${a.notes}` : ""}</li>)}</ul> : <p className="mb-3 text-sm text-slate-400">None recorded.</p>}</DataState>
      {act.error && <div className="mb-2"><ErrorBox error={act.error} /></div>}
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Professional"><input className="input" value={f.assessor_name} onChange={(e) => setF({ ...f, assessor_name: e.target.value })} /></Field>
        <Field label="Qualification"><input className="input" value={f.assessor_qualification} onChange={(e) => setF({ ...f, assessor_qualification: e.target.value })} placeholder="e.g. Occupational therapist" /></Field>
        <Field label="Date"><input type="date" className="input" max={todayStr()} value={f.assessed_on} onChange={(e) => setF({ ...f, assessed_on: e.target.value })} /></Field>
      </div>
      <div className="label mt-3">Recommended adaptations</div>
      <div className="flex flex-wrap gap-1.5">{ADAPT.map((a) => <button key={a} type="button" aria-pressed={f.recommended_adaptations.includes(a)} onClick={() => setF({ ...f, recommended_adaptations: f.recommended_adaptations.includes(a) ? f.recommended_adaptations.filter((x) => x !== a) : [...f.recommended_adaptations, a] })}
        className={`rounded-full border px-2.5 py-1 text-xs ${f.recommended_adaptations.includes(a) ? "border-brand-600 bg-brand-600 text-white" : "border-slate-300 text-slate-600"}`}>{label(a)}</button>)}</div>
      <Field label="Notes" className="mt-3"><input className="input" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
      <button className="btn-secondary mt-3" disabled={act.busy} onClick={save}>Record assessment</button>
    </div>
  );
}

function Inventory() {
  const q = useApi<any[]>("/accessibility/adaptations");
  const act = useAction();
  const [insp, setInsp] = useState<any>(null);
  const [f, setF] = useState({ inspected_on: todayStr(), inspector_name: "", result: "OK", notes: "", next_due_on: "" });
  async function save() {
    if (f.inspector_name.trim().length < 3) return act.setError("Enter who inspected it");
    if (await act.run(() => api(`/accessibility/adaptations/${insp.id}/inspections`, { body: { ...f, notes: f.notes || null, next_due_on: f.next_due_on || null } }),
      f.result === "FAILED" ? "Recorded. The adaptation no longer counts as verified." : "Inspection recorded")) { setInsp(null); q.reload(); }
  }
  return (
    <Card title="Adaptation inventory" subtitle="Fitted equipment, verification and inspection / maintenance history" bodyClass="">
      <DataState {...q}>{(rows) => rows.length ? (
        <Table head={["Vehicle", "Adaptation", "Verified", "Last inspected", "Result", "Next due", ""]}>{rows.map((a) => (
          <tr key={a.id}><td className="td">{a.vehicle_code}</td><td className="td">{label(a.adaptation)}</td><td className="td">{a.is_verified ? <Badge value="VERIFIED" text={`Yes · ${a.verified_by ?? ""}`} /> : <Badge value="PENDING" text="No" />}</td>
            <td className="td text-xs">{a.last_inspected_on ? fmtDate(a.last_inspected_on) : "—"}</td><td className="td">{a.last_result ? <Badge value={a.last_result} /> : "—"}</td>
            <td className="td text-xs">{a.next_due_on ? fmtDate(a.next_due_on) : "—"}</td><td className="td"><button className="btn-ghost btn-sm" onClick={() => setInsp(a)}>Record inspection</button></td></tr>))}</Table>
      ) : <Empty text="No adaptations fitted. Add them from Vehicle & Fleet." />}</DataState>
      <Modal title={insp ? `${insp.vehicle_code}: ${label(insp.adaptation)}` : ""} open={!!insp} onClose={() => setInsp(null)}>
        <div className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <div className="grid grid-cols-2 gap-3">
            <Field label="Date"><input type="date" className="input" max={todayStr()} value={f.inspected_on} onChange={(e) => setF({ ...f, inspected_on: e.target.value })} /></Field>
            <Field label="Result"><select className="input" value={f.result} onChange={(e) => setF({ ...f, result: e.target.value })}><option value="OK">OK</option><option value="NEEDS_SERVICE">Needs service</option><option value="FAILED">Failed</option></select></Field>
            <Field label="Inspected by"><input className="input" value={f.inspector_name} onChange={(e) => setF({ ...f, inspector_name: e.target.value })} /></Field>
            <Field label="Next due"><input type="date" className="input" value={f.next_due_on} onChange={(e) => setF({ ...f, next_due_on: e.target.value })} /></Field>
          </div>
          <Field label="Notes / work done"><input className="input" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
          {f.result === "FAILED" && <Notice tone="warn">A failed inspection withdraws verification: learners who need this adaptation will not be booked in this vehicle.</Notice>}
          <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => setInsp(null)}>Cancel</button><button className="btn-primary" disabled={act.busy} onClick={save}>Save</button></div>
        </div>
      </Modal>
    </Card>
  );
}

export default function AccessibilityManagement() {
  return (
    <div>
      <PageHeader title="Accessibility management" subtitle="Sensitive information: management only. Instructors see need-to-know guidance for verified learners they teach." />
      <Tabs tabs={[{ key: "requests", label: "Requests & verification", content: () => <Requests /> }, { key: "inventory", label: "Adaptation inventory", content: () => <Inventory /> }]} />
    </div>
  );
}
