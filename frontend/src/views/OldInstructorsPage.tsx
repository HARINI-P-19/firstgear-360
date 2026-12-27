"use client";
import { useState } from "react";
import { useAuth } from "@/components/auth";
import { Badge, Card, DataState, ErrorBox, Field, Modal, PageHeader, Success, Table } from "@/components/ui";
import { api, money } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import { validateName, validatePhone } from "@/lib/validate";

export default function Instructors() {
  const { user } = useAuth();
  const q = useApi<any[]>("/instructors");
  const act = useAction();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ full_name: "", phone: "", can_teach_car: true, can_teach_scooter: false, accessibility_certified: false, sign_language_basic: false, shift_start: "06:00", shift_end: "14:00", per_lesson_pay: "150", licence_no: "", experience_years: "" });
  async function save() {
    const e = validateName(f.full_name) || validatePhone(f.phone);
    if (e) return act.setError(e);
    if (f.shift_end <= f.shift_start) return act.setError("Shift end must be after start");
    if (!f.can_teach_car && !f.can_teach_scooter) return act.setError("Select at least one vehicle type");
    const r = await act.run(() => api("/instructors", { body: { ...f, per_lesson_pay: f.per_lesson_pay, licence_no: f.licence_no.trim().toUpperCase() || null, experience_years: f.experience_years ? Number(f.experience_years) : null } }), "Instructor added");
    if (r) { setOpen(false); q.reload(); }
  }
  return (
    <>
      <PageHeader title="Instructors" subtitle="Qualifications, shifts and availability used by the scheduler" actions={user?.role === "ADMIN" && <button className="btn-primary" onClick={() => { act.setError(null); setOpen(true); }}>Add instructor</button>} />
      {act.ok && <div className="mb-4"><Success text={act.ok} /></div>}
      <Card>
        <DataState {...q}>
          {(d) => (
            <Table head={["Name", "Phone", "Teaches", "Special", "Shift", "Pay / lesson", "Status"]}>
              {d.map((i) => (
                <tr key={i.id}>
                  <td className="td font-medium">{i.full_name}</td><td className="td">{i.phone}</td>
                  <td className="td text-xs">{[i.can_teach_car && "Car", i.can_teach_scooter && "Scooter"].filter(Boolean).join(", ")}</td>
                  <td className="td text-xs">{[i.accessibility_certified && "Accessibility certified", i.sign_language_basic && "Basic sign language"].filter(Boolean).join(", ") || "—"}</td>
                  <td className="td text-xs">{i.shift_start.slice(0, 5)}–{i.shift_end.slice(0, 5)}</td><td className="td">{money(i.per_lesson_pay)}</td>
                  <td className="td">{i.is_available ? <Badge value="AVAILABLE" /> : <Badge value="OFFLINE" text="Unavailable" />}</td>
                </tr>
              ))}
            </Table>
          )}
        </DataState>
      </Card>
      <Modal title="Add instructor" open={open} onClose={() => setOpen(false)}>
        <div className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <Field label="Full name"><input className="input" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
          <Field label="Mobile"><input className="input" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-2 text-sm">
            {(["can_teach_car", "can_teach_scooter", "accessibility_certified", "sign_language_basic"] as const).map((k) => <label key={k} className="flex items-center gap-2"><input type="checkbox" className="accent-brand-600" checked={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.checked })} />{k.replace(/_/g, " ")}</label>)}
          </div>
          <div className="grid grid-cols-3 gap-2">
            <Field label="Shift start"><input type="time" className="input" value={f.shift_start} onChange={(e) => setF({ ...f, shift_start: e.target.value })} /></Field>
            <Field label="Shift end"><input type="time" className="input" value={f.shift_end} onChange={(e) => setF({ ...f, shift_end: e.target.value })} /></Field>
            <Field label="Pay / lesson"><input className="input" value={f.per_lesson_pay} onChange={(e) => setF({ ...f, per_lesson_pay: e.target.value })} /></Field>
            <Field label="Driving licence no."><input className="input" value={f.licence_no} maxLength={32} onChange={(e) => setF({ ...f, licence_no: e.target.value })} /></Field>
            <Field label="Experience (years)"><input className="input" type="number" min={0} max={60} value={f.experience_years} onChange={(e) => setF({ ...f, experience_years: e.target.value })} /></Field>
          </div>
          <div className="flex justify-end"><button className="btn-primary" onClick={save} disabled={act.busy}>Save</button></div>
        </div>
      </Modal>
    </>
  );
}
