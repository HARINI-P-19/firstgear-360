"use client";
import { useState } from "react";
import { useAuth } from "@/components/auth";
import { useConfirm } from "@/components/ui/ConfirmDialog";
import { Badge, Card, DataState, ErrorBox, Modal, PageHeader, Success, Table } from "@/components/ui";
import { api, fmtDate, label, money } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

export default function Vehicles() {
  const { user } = useAuth();
  const q = useApi<any[]>("/vehicles/health");
  const fines = useApi<any[]>(user?.role === "INSTRUCTOR" ? null : "/vehicles/fines/list");
  const vehicles = useApi<any[]>("/vehicles");
  const act = useAction();
  const ask = useConfirm();
  const [sel, setSel] = useState<number | null>(null);
  const detail = useApi<any>(sel ? `/vehicles/${sel}/health` : null, [sel]);
  const [m, setM] = useState({ kind: "SERVICE", description: "", cost: "", odometer_km: "" });
  const [fine, setFine] = useState({ vehicle_id: "", challan_no: "", offence: "", amount: "", occurred_at: "" });
  const office = user?.role !== "INSTRUCTOR";

  async function addMaint() {
    if (m.description.trim().length < 3) return act.setError("Describe the work");
    if (m.cost && (Number.isNaN(Number(m.cost)) || Number(m.cost) < 0)) return act.setError("Cost must be a positive number");
    const r = await act.run(() => api(`/vehicles/${sel}/maintenance`, { body: { kind: m.kind, description: m.description.trim(), cost: m.cost || "0", odometer_km: m.odometer_km ? Number(m.odometer_km) : null } }), "Record added, health recalculated");
    if (r) { setM({ kind: "SERVICE", description: "", cost: "", odometer_km: "" }); detail.reload(); q.reload(); }
  }
  async function resolve(id: number) {
    const note = await ask({ title: "Resolve this breakdown?", message: "The vehicle's restriction is lifted once resolved.", confirmLabel: "Resolve",
      reason: { label: "Resolution note (audited)", placeholder: "e.g. Radiator hose replaced at Sri Murugan Motors" } });
    if (typeof note !== "string") return;
    const r = await act.run(() => api(`/vehicles/maintenance/${id}/resolve`, { body: { note: note.trim(), cost: "0" } }), "Breakdown resolved; restriction cleared");
    if (r) { detail.reload(); q.reload(); }
  }
  async function verifyAdapt(id: number) {
    const by = await ask({ title: "Verify this adaptation?", confirmLabel: "Verify",
      reason: { label: "Certifying professional / workshop", placeholder: "e.g. Ability Mobility Fitments, Chennai" } });
    if (typeof by !== "string") return;
    const r = await act.run(() => api(`/vehicles/adaptations/${id}/verify`, { body: { verified_by: by.trim() } }), "Adaptation verified");
    if (r) detail.reload();
  }
  async function addFine() {
    if (!fine.vehicle_id || !fine.challan_no || !fine.offence || !fine.amount || !fine.occurred_at) return act.setError("Fill every fine field");
    const r: any = await act.run(() => api("/vehicles/fines", { body: { ...fine, vehicle_id: Number(fine.vehicle_id), challan_no: fine.challan_no.toUpperCase(), occurred_at: `${fine.occurred_at}:00+05:30` } }));
    if (r) { act.setOk(r.traced ? `Fine traced to lesson #${r.lesson_id}: ${r.instructor_name} with ${r.student_name}` : "Fine recorded; no lesson matched that time"); fines.reload(); }
  }
  return (
    <>
      <PageHeader title="Vehicle condition intelligence" subtitle="Transparent rule-based health score: 100 − service − maintenance − breakdown − compliance penalties" />
      {act.error && !sel && <div className="mb-4"><ErrorBox error={act.error} /></div>}{act.ok && !sel && <div className="mb-4"><Success text={act.ok} /></div>}
      <Card>
        <DataState {...q}>
          {(d) => (
            <Table head={["Vehicle", "Type", "Score", "Status", "Penalties (svc / maint / bd / comp)", "Reasons", ""]}>
              {d.map((v) => (
                <tr key={v.vehicle_id}>
                  <td className="td font-medium">{v.code}<div className="text-xs font-normal text-slate-400">{v.registration_no}</div></td><td className="td text-xs">{v.vehicle_type}</td>
                  <td className="td text-lg font-semibold tabular-nums">{v.score}</td><td className="td"><Badge value={v.status} /></td>
                  <td className="td text-xs tabular-nums">{v.penalties.service} / {v.penalties.maintenance} / {v.penalties.breakdown} / {v.penalties.compliance}</td>
                  <td className="td max-w-xs text-xs text-slate-500">{Object.values(v.reasons).flat().join("; ") || "—"}</td>
                  <td className="td"><button className="btn-secondary !py-1 text-xs" onClick={() => { act.setError(null); act.setOk(null); setSel(v.vehicle_id); }}>Details</button></td>
                </tr>
              ))}
            </Table>
          )}
        </DataState>
      </Card>
      {office && (
        <Card title="Traffic fines (auto-traced to lesson, instructor and learner)" className="mt-6">
          <div className="mb-4 grid gap-2 md:grid-cols-6">
            <select className="input" value={fine.vehicle_id} onChange={(e) => setFine({ ...fine, vehicle_id: e.target.value })}><option value="">Vehicle</option>{(vehicles.data ?? []).map((v) => <option key={v.id} value={v.id}>{v.code}</option>)}</select>
            <input className="input" placeholder="Challan no." value={fine.challan_no} onChange={(e) => setFine({ ...fine, challan_no: e.target.value })} />
            <input className="input" placeholder="Offence" value={fine.offence} onChange={(e) => setFine({ ...fine, offence: e.target.value })} />
            <input className="input" placeholder="Amount" value={fine.amount} onChange={(e) => setFine({ ...fine, amount: e.target.value })} />
            <input className="input" type="datetime-local" value={fine.occurred_at} onChange={(e) => setFine({ ...fine, occurred_at: e.target.value })} />
            <button className="btn-primary" onClick={addFine} disabled={act.busy}>Record & trace</button>
          </div>
          <DataState {...fines} empty={(d) => (d.length ? null : "No fines")}>{(d) => (
            <Table head={["Challan", "Offence", "Amount", "When", "Traced to"]}>{d.map((f) => <tr key={f.id}><td className="td">{f.challan_no}</td><td className="td">{f.offence}</td><td className="td">{money(f.amount)}</td><td className="td text-xs">{fmtDate(f.occurred_at)}</td><td className="td text-xs">{f.traced ? `Lesson #${f.lesson_id}: ${f.instructor_name} / ${f.student_name}` : "Not matched"}</td></tr>)}</Table>
          )}</DataState>
        </Card>
      )}
      <Modal title={detail.data ? `${detail.data.vehicle.code} · ${detail.data.vehicle.make_model}` : "Vehicle"} open={!!sel} onClose={() => setSel(null)} wide>
        <DataState {...detail}>
          {(d) => (
            <div className="space-y-4">
              {act.error && <ErrorBox error={act.error} />}{act.ok && <Success text={act.ok} />}
              <div className="grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
                <div><div className="label">Odometer</div>{d.vehicle.odometer_km.toLocaleString("en-IN")} km</div>
                <div><div className="label">Last service</div>{d.vehicle.last_service_on ? fmtDate(d.vehicle.last_service_on) : "—"}</div>
                <div><div className="label">Insurance</div>{d.vehicle.insurance_expires_on ? fmtDate(d.vehicle.insurance_expires_on) : "—"}</div>
                <div><div className="label">PUC</div>{d.vehicle.puc_expires_on ? fmtDate(d.vehicle.puc_expires_on) : "—"}</div>
              </div>
              {d.vehicle.adaptations.length > 0 && <div><div className="label">Adaptations</div><div className="flex flex-wrap gap-2">{d.vehicle.adaptations.map((a: any) => a.is_verified ? <Badge key={a.id} value="VERIFIED" text={label(a.adaptation)} /> : <button key={a.id} onClick={() => verifyAdapt(a.id)} disabled={user?.role !== "ADMIN"} className="rounded-md bg-amber-50 px-2 py-0.5 text-xs text-amber-800 ring-1 ring-amber-600/20">{label(a.adaptation)} · unverified{user?.role === "ADMIN" ? " (verify)" : ""}</button>)}</div></div>}
              <div>
                <div className="label">Maintenance, breakdowns & expenses</div>
                <div className="max-h-52 overflow-y-auto"><Table head={["Date", "Kind", "Description", "Cost", ""]}>{d.maintenance.map((r: any) => <tr key={r.id}><td className="td text-xs">{fmtDate(r.occurred_at)}</td><td className="td"><Badge value={r.kind === "BREAKDOWN" && !r.resolved ? "UNDER_REPAIR" : "NEW"} text={label(r.kind)} />{r.is_simulated && <Badge value="SIMULATED" text="sim" />}</td><td className="td text-xs">{r.description}</td><td className="td text-xs">{money(r.cost)}</td><td className="td">{!r.resolved && office && <button className="btn-secondary !py-1 text-xs" onClick={() => resolve(r.id)}>Resolve</button>}</td></tr>)}</Table></div>
              </div>
              {office && (
                <div className="grid gap-2 rounded-lg border border-slate-200 p-3 md:grid-cols-5">
                  <select className="input" value={m.kind} onChange={(e) => setM({ ...m, kind: e.target.value })}>{["SERVICE", "REPAIR", "INSPECTION", "FUEL"].map((k) => <option key={k} value={k}>{label(k)}</option>)}</select>
                  <input className="input md:col-span-2" placeholder="Description" value={m.description} onChange={(e) => setM({ ...m, description: e.target.value })} />
                  <input className="input" placeholder="Cost ₹" value={m.cost} onChange={(e) => setM({ ...m, cost: e.target.value })} />
                  <input className="input" placeholder="Odometer km" value={m.odometer_km} onChange={(e) => setM({ ...m, odometer_km: e.target.value })} />
                  <button className="btn-primary md:col-span-5" onClick={addMaint} disabled={act.busy}>Add record</button>
                </div>
              )}
            </div>
          )}
        </DataState>
      </Modal>
    </>
  );
}
