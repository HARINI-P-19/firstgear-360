"use client";
import { useEffect, useState } from "react";
import { RoleOnly } from "@/components/auth";
import { Badge, Card, DataState, Empty, ErrorBox, Field, Table } from "@/components/ui";
import { api, fmtDate, fmtDateTime, label } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

/** Management-only controls for one learner: assigned instructor, portal login, sick leave and licence records. */
export default function StudentAdminPanel({ id }: { id: number }) {
  const s = useApi<any>(`/students/${id}`, [id]);
  const instructors = useApi<any[]>("/instructors");
  const sick = useApi<any[]>("/leave/sick?limit=500");
  const lic = useApi<any[]>(`/licences/records?student_id=${id}`, [id]);
  const users = useApi<any[]>("/users");
  const act = useAction();
  const [instr, setInstr] = useState("");
  const [login, setLogin] = useState({ email: "", password: "" });
  useEffect(() => { if (s.data) setInstr(s.data.preferred_instructor_id ? String(s.data.preferred_instructor_id) : ""); }, [s.data]);
  const hasLogin = s.data?.user_id || (users.data ?? []).some((u) => u.student_id === id);
  async function assign() {
    const r = await act.run(() => api(`/students/${id}`, { method: "PATCH", body: { preferred_instructor_id: instr ? Number(instr) : null } }), "Instructor assignment saved");
    if (r) s.reload();
  }
  async function createLogin(e: React.FormEvent) {
    e.preventDefault();
    if (!/^\S+@\S+\.\S+$/.test(login.email)) return act.setError("Enter a valid email");
    if (login.password.length < 8) return act.setError("Temporary password must be at least 8 characters");
    const r = await act.run(() => api(`/users/for-student/${id}`, { body: login }), "Portal login created. Share the temporary password in person.");
    if (r) { setLogin({ email: "", password: "" }); users.reload(); s.reload(); }
  }
  const mySick = (sick.data ?? []).filter((r) => r.student_id === id);
  return (
    <div className="mt-6 grid gap-6 lg:grid-cols-2">
      <Card title="Assignment & portal access">
        {act.error && <div className="mb-3"><ErrorBox error={act.error} /></div>}
        <div className="flex items-end gap-2">
          <Field label="Assigned instructor" className="flex-1" hint="Shown on the learner's dashboard; the scheduler prefers this instructor for continuity">
            <select className="input" value={instr} onChange={(e) => setInstr(e.target.value)}><option value="">Not assigned</option>
              {(instructors.data ?? []).map((i) => <option key={i.id} value={i.id}>{i.full_name}{i.accessibility_certified ? " (accessibility certified)" : ""}</option>)}</select>
          </Field>
          <button className="btn-primary" disabled={act.busy} onClick={assign}>Save</button>
        </div>
        <div className="mt-5 border-t border-slate-100 pt-4">
          {hasLogin ? <p className="text-sm text-slate-600">This learner has a portal login.</p> : (
            <form onSubmit={createLogin} className="space-y-3">
              <div className="text-sm font-medium text-navy-900">Create a portal login</div>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Email"><input className="input" type="email" value={login.email} onChange={(e) => setLogin({ ...login, email: e.target.value })} /></Field>
                <Field label="Temporary password"><input className="input" type="password" autoComplete="new-password" value={login.password} onChange={(e) => setLogin({ ...login, password: e.target.value })} /></Field>
              </div>
              <button className="btn-secondary" disabled={act.busy}>Create login</button>
            </form>)}
        </div>
      </Card>
      <Card title="Sick leave records" bodyClass="">
        <DataState {...sick}>{() => mySick.length ? (
          <Table head={["Lesson", "Reason", "Method", "Status"]}>{mySick.map((r) => <tr key={r.id}><td className="td text-xs">{fmtDateTime(r.lesson_start)}</td><td className="td">{r.reason}</td><td className="td text-xs">{label(r.method)}</td><td className="td"><Badge value={r.status} /></td></tr>)}</Table>
        ) : <Empty text="No sick leave recorded." />}</DataState>
      </Card>
      <RoleOnly roles={["ADMIN", "STAFF"]}>
        <Card title="Licence records" className="lg:col-span-2" bodyClass="">
          <DataState {...lic}>{(rows) => rows.length ? (
            <Table head={["Type", "Number", "Issued", "Expires"]}>{rows.map((r) => <tr key={r.id}><td className="td">{label(r.licence_type)}</td><td className="td font-mono text-xs">{r.licence_no}</td><td className="td">{r.issued_on ? fmtDate(r.issued_on) : "—"}</td><td className="td">{r.expires_on ? fmtDate(r.expires_on) : "—"}</td></tr>)}</Table>
          ) : <Empty text="No licence numbers recorded yet. Enter them on the enrolment card." />}</DataState>
        </Card>
      </RoleOnly>
    </div>
  );
}
