"use client";
import { useState } from "react";
import { RoleOnly } from "@/components/auth";
import { LeaveRequestForm } from "@/components/shared";
import { Badge, Card, DataState, ErrorBox, Field, KeyValue, Modal, PageHeader, Table, Tabs } from "@/components/ui";
import { api, fmtDate } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import Instructors from "@/views/OldInstructorsPage";

function Performance() {
  const q = useApi<any>("/analytics/intelligence");
  const [open, setOpen] = useState<number | null>(null);
  const detail = useApi<any>(open ? `/instructors/${open}/overview` : null, [open]);
  return (
    <Card title="Performance & workload" subtitle="Click an instructor for leave history, assigned learners and vehicles" bodyClass="">
      <DataState {...q}>{(d) => (
        <Table head={["Instructor", "Today", "Done (30 d)", "Next 7 d", "Learners (90 d)", "No-show %", "Avg skill gain", "1st-attempt pass"]}>
          {d.instructor_performance.map((p: any) => (
            <tr key={p.instructor_id} className="cursor-pointer hover:bg-slate-50" onClick={() => setOpen(p.instructor_id)}>
              <td className="td font-medium text-brand-700">{p.name}</td><td className="td">{p.lessons_today}</td><td className="td">{p.completed_30d}</td><td className="td">{p.upcoming_7d}</td>
              <td className="td">{p.students_90d}</td><td className="td">{p.no_show_rate_90d_pct ?? "—"}</td><td className="td">{p.avg_skill_gain ?? "—"}</td>
              <td className="td">{p.first_attempt_pass_rate_pct != null ? `${p.first_attempt_pass_rate_pct}% (${p.first_attempts})` : "—"}</td></tr>))}
        </Table>
      )}</DataState>
      <Modal title={detail.data?.instructor.full_name ?? "Instructor"} open={!!open} onClose={() => setOpen(null)} wide>
        <DataState {...detail}>{(d) => (
          <div className="space-y-4 text-sm">
            <KeyValue cols={3} items={[["Licence", d.instructor.licence_no ?? "—"], ["Experience", d.instructor.experience_years != null ? `${d.instructor.experience_years} years` : "—"],
              ["Shift", `${d.instructor.shift_start.slice(0, 5)}–${d.instructor.shift_end.slice(0, 5)}`], ["Assigned learners", d.assigned_students.map((s: any) => s.full_name).join(", ") || "None"],
              ["Assigned vehicles", d.assigned_vehicles.map((v: any) => v.code).join(", ") || "None"], ["Per-lesson pay", `₹${d.instructor.per_lesson_pay}`]]} />
            <div><div className="label">Leave history</div>{d.leave.length ? d.leave.map((l: any) => <div key={l.id} className="flex justify-between py-0.5"><span>{fmtDate(l.start_date)}–{fmtDate(l.end_date)} · {l.reason}</span><Badge value={l.status} /></div>) : <p className="text-slate-400">No leave recorded.</p>}</div>
            <p className="text-xs text-slate-400">{d.performance.notes}</p>
          </div>
        )}</DataState>
      </Modal>
    </Card>
  );
}

function Logins() {
  const list = useApi<any[]>("/instructors");
  const users = useApi<any[]>("/users");
  const act = useAction();
  const [f, setF] = useState({ instructor_id: "", email: "", password: "" });
  const linked = new Set((users.data ?? []).map((u) => u.instructor_id).filter(Boolean));
  const without = (list.data ?? []).filter((i) => !linked.has(i.id) && !i.user_id);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!f.instructor_id) return act.setError("Choose the instructor");
    if (!/^\S+@\S+\.\S+$/.test(f.email)) return act.setError("Enter a valid email");
    if (f.password.length < 8) return act.setError("Temporary password must be at least 8 characters");
    if (await act.run(() => api(`/users/for-instructor/${f.instructor_id}`, { body: { email: f.email, password: f.password } }), "Login created")) { setF({ instructor_id: "", email: "", password: "" }); users.reload(); list.reload(); }
  }
  return (
    <Card title="Instructor logins" subtitle="Each instructor signs in to their own workspace">
      {without.length === 0 ? <p className="text-sm text-slate-500">Every instructor has a login.</p> : (
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-4 sm:items-end">
          {act.error && <div className="sm:col-span-4"><ErrorBox error={act.error} /></div>}
          <Field label="Instructor"><select className="input" value={f.instructor_id} onChange={(e) => setF({ ...f, instructor_id: e.target.value })}><option value="">Choose…</option>{without.map((i) => <option key={i.id} value={i.id}>{i.full_name}</option>)}</select></Field>
          <Field label="Email"><input className="input" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="Temporary password"><input className="input" type="password" autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
          <button className="btn-primary" disabled={act.busy}>Create login</button>
        </form>)}
    </Card>
  );
}

export default function InstructorManagement() {
  const list = useApi<any[]>("/instructors");
  return (
    <div>
      <PageHeader title="Instructor management" subtitle="Profiles, licences, qualifications, working hours, availability, leave and performance." />
      <Tabs tabs={[
        { key: "list", label: "Instructors", content: () => <Instructors /> },
        { key: "performance", label: "Performance", content: () => <Performance /> },
        { key: "leave", label: "Record leave", content: () => <Card title="Apply leave on an instructor's behalf" subtitle="Approve it under Leave & Substitution">{list.data && <LeaveRequestForm instructors={list.data} onDone={() => {}} />}</Card> },
        { key: "logins", label: "Logins", content: () => <RoleOnly roles={["ADMIN"]}><Logins /></RoleOnly> },
      ]} />
    </div>
  );
}
