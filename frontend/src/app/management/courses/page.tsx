"use client";
import { useState } from "react";
import { RoleOnly } from "@/components/auth";
import { Badge, Card, DataState, ErrorBox, Field, Modal, PageHeader, Table } from "@/components/ui";
import { api, label, money } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

const blank = { code: "", name: "", vehicle_type: "CAR", lesson_count: "20", lesson_minutes: "45", price: "", per_lesson_price: "", includes_licence: false,
  description: "", duration_weeks: "", simulator_sessions: "0", pickup_option: "OPTIONAL", discount_percent: "0", is_active: true };

export default function CourseManagement() {
  const q = useApi<any[]>("/courses");
  const act = useAction();
  const [f, setF] = useState<any>(null);
  const creating = f && !f.id;
  function open(c?: any) {
    act.setError(null);
    setF(c ? { ...c, lesson_count: String(c.lesson_count), lesson_minutes: String(c.lesson_minutes), price: String(c.price), per_lesson_price: c.per_lesson_price ?? "",
      duration_weeks: c.duration_weeks ?? "", simulator_sessions: String(c.simulator_sessions), discount_percent: String(c.discount_percent), description: c.description ?? "" } : { ...blank });
  }
  async function save() {
    const n = (v: string) => (v === "" ? null : Number(v));
    if (!f.name.trim() || (creating && !/^[A-Z0-9_]{2,32}$/.test(f.code))) return act.setError("Give the course a name and a code like CAR_PLUS");
    if (n(f.price) == null || n(f.price)! < 0) return act.setError("Enter the course price");
    const body: any = { name: f.name.trim(), price: f.price, per_lesson_price: f.per_lesson_price === "" ? null : f.per_lesson_price, lesson_count: n(f.lesson_count),
      lesson_minutes: n(f.lesson_minutes), description: f.description.trim() || null, duration_weeks: n(f.duration_weeks), simulator_sessions: n(f.simulator_sessions) ?? 0,
      pickup_option: f.pickup_option, discount_percent: f.discount_percent || "0" };
    const r = creating
      ? await act.run(() => api("/courses", { body: { ...body, code: f.code, vehicle_type: f.vehicle_type, includes_licence: f.includes_licence } }), "Course created")
      : await act.run(() => api(`/courses/${f.id}`, { method: "PATCH", body: { ...body, is_active: f.is_active } }), "Course updated. New enrolments use the new terms.");
    if (r) { setF(null); q.reload(); }
  }
  return (
    <div>
      <PageHeader title="Course management" subtitle="Prices, lesson counts and durations drive booking and billing. Changes apply to new enrolments only."
        actions={<RoleOnly roles={["ADMIN"]}><button className="btn-primary" onClick={() => open()}>New course</button></RoleOnly>} />
      <Card bodyClass="">
        <DataState {...q}>{(rows) => (
          <Table head={["Course", "Vehicle", "Lessons", "Duration", "Simulator", "Pickup", "Price", "Discount", "Status", ""]}>
            {rows.map((c) => (
              <tr key={c.id}>
                <td className="td"><div className="font-medium text-navy-900">{c.name}</div><div className="text-xs text-slate-500">{c.code}{c.includes_licence ? " · licence assistance" : ""}</div></td>
                <td className="td">{label(c.vehicle_type)}</td>
                <td className="td">{c.lesson_count ? `${c.lesson_count} × ${c.lesson_minutes} min` : `Pay per lesson (${c.lesson_minutes} min)`}</td>
                <td className="td">{c.duration_weeks ? `${c.duration_weeks} weeks` : "—"}</td><td className="td">{c.simulator_sessions || "—"}</td>
                <td className="td">{label(c.pickup_option)}</td><td className="td font-medium">{money(c.price)}{c.lesson_count ? "" : " / lesson"}</td>
                <td className="td">{Number(c.discount_percent) ? `${Number(c.discount_percent)}%` : "—"}</td>
                <td className="td"><Badge value={c.is_active ? "ACTIVE" : "OFFLINE"} text={c.is_active ? "Active" : "Inactive"} /></td>
                <td className="td"><RoleOnly roles={["ADMIN"]}><button className="btn-ghost btn-sm" onClick={() => open(c)}>Edit</button></RoleOnly></td>
              </tr>))}
          </Table>
        )}</DataState>
      </Card>
      <Modal title={creating ? "New course" : `Edit ${f?.name ?? ""}`} open={!!f} onClose={() => setF(null)} wide>
        {f && <div className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <div className="grid gap-3 sm:grid-cols-3">
            {creating && <Field label="Code"><input className="input" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value.toUpperCase() })} /></Field>}
            <Field label="Name" className={creating ? "" : "sm:col-span-2"}><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
            {creating && <Field label="Vehicle"><select className="input" value={f.vehicle_type} onChange={(e) => setF({ ...f, vehicle_type: e.target.value })}><option value="CAR">Car</option><option value="SCOOTER">Two-wheeler</option></select></Field>}
            <Field label="Lessons (0 = pay per lesson)"><input className="input" type="number" min={0} value={f.lesson_count} onChange={(e) => setF({ ...f, lesson_count: e.target.value })} /></Field>
            <Field label="Lesson length (min)"><input className="input" type="number" min={15} max={180} value={f.lesson_minutes} onChange={(e) => setF({ ...f, lesson_minutes: e.target.value })} /></Field>
            <Field label="Course duration (weeks)"><input className="input" type="number" min={1} value={f.duration_weeks} onChange={(e) => setF({ ...f, duration_weeks: e.target.value })} /></Field>
            <Field label="Price (₹)"><input className="input" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} /></Field>
            <Field label="Extra lesson price (₹)" hint="Blank = school default"><input className="input" value={f.per_lesson_price} onChange={(e) => setF({ ...f, per_lesson_price: e.target.value })} /></Field>
            <Field label="Discount (%)" hint="Applied at enrolment"><input className="input" type="number" min={0} max={50} value={f.discount_percent} onChange={(e) => setF({ ...f, discount_percent: e.target.value })} /></Field>
            <Field label="Simulator sessions"><input className="input" type="number" min={0} max={50} value={f.simulator_sessions} onChange={(e) => setF({ ...f, simulator_sessions: e.target.value })} /></Field>
            <Field label="Home pickup"><select className="input" value={f.pickup_option} onChange={(e) => setF({ ...f, pickup_option: e.target.value })}><option value="NONE">Not offered</option><option value="OPTIONAL">Optional</option><option value="INCLUDED">Included</option></select></Field>
          </div>
          <Field label="Description"><input className="input" maxLength={500} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
          <div className="flex flex-wrap gap-4">
            {creating && <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={f.includes_licence} onChange={(e) => setF({ ...f, includes_licence: e.target.checked })} />Includes licence assistance</label>}
            {!creating && <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} />Open for enrolment</label>}
          </div>
          <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => setF(null)}>Cancel</button><button className="btn-primary" disabled={act.busy} onClick={save}>Save</button></div>
        </div>}
      </Modal>
    </div>
  );
}
