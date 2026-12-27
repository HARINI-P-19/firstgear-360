"use client";
import { useState } from "react";
import { RoleOnly } from "@/components/auth";
import { Badge, Card, ErrorBox, Field, Modal } from "@/components/ui";
import { DataTable } from "@/components/ui/DataTable";
import { api, fmtDate, label, todayStr } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

const STATUSES = ["AVAILABLE", "ASSIGNED", "ON_LESSON", "RETURNING", "MAINTENANCE_DUE", "INSPECTION_REQUIRED", "UNSAFE", "UNDER_REPAIR", "OFFLINE"];
const empty = { code: "FG-C", registration_no: "", vehicle_type: "CAR", make_model: "", transmission: "MANUAL", dual_control: true, fuel_type: "PETROL", odometer_km: "0",
  insurance_expires_on: "", puc_expires_on: "", fitness_expires_on: "" };
const soon = (d: string | null) => d && d <= todayStr(30);

/** Vehicle register: one combined status, assignment and compliance dates. */
export default function FleetRegister() {
  const q = useApi<any[]>("/vehicles");
  const instructors = useApi<any[]>("/instructors");
  const act = useAction();
  const [edit, setEdit] = useState<any>(null);
  const [add, setAdd] = useState(false);
  const [f, setF] = useState<any>(empty);
  async function save() {
    const body: any = { assigned_instructor_id: edit.assigned_instructor_id ? Number(edit.assigned_instructor_id) : null };
    for (const k of ["insurance_expires_on", "puc_expires_on", "fitness_expires_on"]) if (edit[k]) body[k] = edit[k];
    if (edit.fuel_level_pct !== "" && edit.fuel_level_pct != null) body.fuel_level_pct = Number(edit.fuel_level_pct);
    if (await act.run(() => api(`/vehicles/${edit.id}`, { method: "PATCH", body }), "Vehicle updated")) { setEdit(null); q.reload(); }
  }
  async function create() {
    if (!/^FG-[CS]\d{2,3}$/.test(f.code)) return act.setError("Code must look like FG-C07 (car) or FG-S03 (scooter)");
    const body: any = { ...f, registration_no: f.registration_no.toUpperCase().replace(/\s/g, ""), odometer_km: Number(f.odometer_km || 0) };
    for (const k of ["insurance_expires_on", "puc_expires_on", "fitness_expires_on"]) if (!body[k]) delete body[k];
    if (await act.run(() => api("/vehicles", { body }), "Vehicle registered")) { setAdd(false); setF(empty); q.reload(); }
  }
  return (
    <Card bodyClass="" title="Vehicle register" actions={<RoleOnly roles={["ADMIN"]}><button className="btn-primary btn-sm" onClick={() => setAdd(true)}>Register vehicle</button></RoleOnly>}>
      <DataTable rows={q.data} loading={q.loading} rowKey={(v) => v.id} search={(v) => `${v.code} ${v.registration_no} ${v.make_model}`}
        filters={[{ key: "s", label: "Status", options: STATUSES.map((s) => ({ value: s, label: label(s) })), match: (v, x) => v.display_status === x },
          { key: "t", label: "Type", options: [{ value: "CAR", label: "Car" }, { value: "SCOOTER", label: "Scooter" }], match: (v, x) => v.vehicle_type === x }]}
        columns={[
          { key: "code", header: "Vehicle", sort: (v) => v.code, render: (v) => <div><div className="font-medium text-navy-900">{v.registration_no}</div><div className="text-xs text-slate-500">{v.code} · {v.make_model}</div></div> },
          { key: "type", header: "Type", render: (v) => `${label(v.vehicle_type)} · ${label(v.transmission)}` },
          { key: "status", header: "Status", sort: (v) => v.display_status, render: (v) => <Badge value={v.display_status ?? v.fleet_status} /> },
          { key: "assigned", header: "Assigned to", render: (v) => (instructors.data ?? []).find((i) => i.id === v.assigned_instructor_id)?.full_name ?? "—" },
          { key: "fuel", header: "Fuel", sort: (v) => v.fuel_level_pct, render: (v) => v.fuel_level_pct != null ? <span className={v.fuel_level_pct < 25 ? "text-amber-700" : ""}>{v.fuel_level_pct}%</span> : "—" },
          { key: "ins", header: "Insurance", sort: (v) => v.insurance_expires_on, render: (v) => v.insurance_expires_on ? <span className={soon(v.insurance_expires_on) ? "font-medium text-rose-700" : ""}>{fmtDate(v.insurance_expires_on)}</span> : "—" },
          { key: "puc", header: "PUC", sort: (v) => v.puc_expires_on, render: (v) => v.puc_expires_on ? <span className={soon(v.puc_expires_on) ? "font-medium text-rose-700" : ""}>{fmtDate(v.puc_expires_on)}</span> : "—" },
          { key: "adapt", header: "Adaptations", render: (v) => v.adaptations.length ? v.adaptations.map((a: any) => label(a.adaptation)).join(", ") : "—" },
          { key: "act", header: "", render: (v) => <button className="btn-ghost btn-sm" onClick={() => setEdit({ ...v, assigned_instructor_id: v.assigned_instructor_id ?? "", fuel_level_pct: v.fuel_level_pct ?? "" })}>Edit</button> },
        ]} />
      <Modal title={edit ? `Edit ${edit.code}` : ""} open={!!edit} onClose={() => setEdit(null)}>
        {edit && <div className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <Field label="Assigned instructor"><select className="input" value={edit.assigned_instructor_id} onChange={(e) => setEdit({ ...edit, assigned_instructor_id: e.target.value })}>
            <option value="">Not assigned</option>{(instructors.data ?? []).map((i) => <option key={i.id} value={i.id}>{i.full_name}</option>)}</select></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Insurance expires"><input type="date" className="input" value={edit.insurance_expires_on ?? ""} onChange={(e) => setEdit({ ...edit, insurance_expires_on: e.target.value })} /></Field>
            <Field label="PUC expires"><input type="date" className="input" value={edit.puc_expires_on ?? ""} onChange={(e) => setEdit({ ...edit, puc_expires_on: e.target.value })} /></Field>
            <Field label="Fitness certificate expires"><input type="date" className="input" value={edit.fitness_expires_on ?? ""} onChange={(e) => setEdit({ ...edit, fitness_expires_on: e.target.value })} /></Field>
            <Field label="Fuel level (%)"><input type="number" min={0} max={100} className="input" value={edit.fuel_level_pct} onChange={(e) => setEdit({ ...edit, fuel_level_pct: e.target.value })} /></Field>
          </div>
          <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => setEdit(null)}>Cancel</button><button className="btn-primary" disabled={act.busy} onClick={save}>Save</button></div>
        </div>}
      </Modal>
      <Modal title="Register a vehicle" open={add} onClose={() => setAdd(false)} wide>
        <div className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Fleet code"><input className="input" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value.toUpperCase() })} /></Field>
            <Field label="Registration no."><input className="input" value={f.registration_no} placeholder="TN09AB1234" onChange={(e) => setF({ ...f, registration_no: e.target.value })} /></Field>
            <Field label="Make & model"><input className="input" value={f.make_model} onChange={(e) => setF({ ...f, make_model: e.target.value })} /></Field>
            <Field label="Type"><select className="input" value={f.vehicle_type} onChange={(e) => setF({ ...f, vehicle_type: e.target.value })}><option value="CAR">Car</option><option value="SCOOTER">Scooter</option></select></Field>
            <Field label="Transmission"><select className="input" value={f.transmission} onChange={(e) => setF({ ...f, transmission: e.target.value })}><option>MANUAL</option><option>AUTOMATIC</option></select></Field>
            <Field label="Fuel"><select className="input" value={f.fuel_type} onChange={(e) => setF({ ...f, fuel_type: e.target.value })}><option>PETROL</option><option>DIESEL</option><option>CNG</option><option>EV</option></select></Field>
            <Field label="Odometer (km)"><input className="input" type="number" min={0} value={f.odometer_km} onChange={(e) => setF({ ...f, odometer_km: e.target.value })} /></Field>
            <Field label="Insurance expires"><input type="date" className="input" value={f.insurance_expires_on} onChange={(e) => setF({ ...f, insurance_expires_on: e.target.value })} /></Field>
            <Field label="PUC expires"><input type="date" className="input" value={f.puc_expires_on} onChange={(e) => setF({ ...f, puc_expires_on: e.target.value })} /></Field>
          </div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={f.dual_control} onChange={(e) => setF({ ...f, dual_control: e.target.checked })} />Dual controls fitted</label>
          <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => setAdd(false)}>Cancel</button><button className="btn-primary" disabled={act.busy} onClick={create}>Register</button></div>
        </div>
      </Modal>
    </Card>
  );
}
