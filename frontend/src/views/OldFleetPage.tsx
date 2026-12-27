"use client";
import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { Badge, Card, DataState, ErrorBox, Field, Modal, PageHeader, Success } from "@/components/ui";
import { api, fmtTime, label } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

const LeafletMap = dynamic(() => import("@/components/LeafletMap"), { ssr: false, loading: () => <div className="h-[480px] animate-pulse rounded-xl bg-slate-100" /> });

const COLOR: Record<string, string> = { AVAILABLE: "#10B981", ASSIGNED: "#6366F1", ON_LESSON: "#0EA5E9", RETURNING: "#8B5CF6", MAINTENANCE: "#F59E0B", OFFLINE: "#94A3B8" };
const STATUSES = ["AVAILABLE", "ASSIGNED", "ON_LESSON", "RETURNING", "MAINTENANCE", "OFFLINE"];

export default function Fleet() {
  const q = useApi<any>("/fleet/status");
  const act = useAction();
  const [live, setLive] = useState(false);
  const [incident, setIncident] = useState<any>(null);
  const [desc, setDesc] = useState("");
  const [statusFor, setStatusFor] = useState<any>(null);
  const [newStatus, setNewStatus] = useState("AVAILABLE");
  const [reason, setReason] = useState("");

  const reload = q.reload;
  useEffect(() => {
    if (!live) return;
    const t = setInterval(async () => { await api("/fleet/simulate/tick", { method: "POST" }).catch(() => {}); reload(); }, 5000);
    return () => clearInterval(t);
  }, [live, reload]);

  async function report() {
    if (desc.trim().length < 3) return act.setError("Describe the incident (at least 3 characters)");
    const r = await act.run(() => api(`/vehicles/${incident.vehicle_id}/incident`, { body: { description: desc.trim(), simulated: true } }));
    if (r) { setIncident(null); setDesc(""); act.setOk(`Incident recorded. Proposal #${(r as any).proposal.id} created with ${(r as any).proposal.changes.length} change(s): review it in Smart scheduling.`); q.reload(); }
  }
  async function changeStatus() {
    if (reason.trim().length < 3) return act.setError("Give a reason");
    const r = await act.run(() => api(`/vehicles/${statusFor.vehicle_id}/status`, { body: { fleet_status: newStatus, reason: reason.trim() } }), "Status updated");
    if (r) { setStatusFor(null); setReason(""); q.reload(); }
  }

  return (
    <>
      <PageHeader title="Live fleet intelligence" subtitle="One location interface for GPS devices and CARLA / demo simulation"
        actions={<>
          <button className={live ? "btn-danger" : "btn-primary"} onClick={() => setLive(!live)}>{live ? "Stop simulation" : "Start simulation mode"}</button>
          <button className="btn-secondary" onClick={q.reload}>Refresh</button>
        </>} />
      {live && <div className="mb-4 rounded-lg border border-fuchsia-200 bg-fuchsia-50 px-3 py-2 text-sm text-fuchsia-700">SIMULATION MODE: positions are generated (source DEMO_SIM) and are not real GPS.</div>}
      {act.error && <div className="mb-4"><ErrorBox error={act.error} /></div>}
      {act.ok && <div className="mb-4"><Success text={act.ok} /></div>}
      <DataState {...q}>
        {(d) => (
          <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
            <Card title={`Map · updated ${fmtTime(d.generated_at)}`}>
              <LeafletMap center={[d.depot.lat, d.depot.lng]} points={[
                { id: "depot", lat: d.depot.lat, lng: d.depot.lng, color: "#0B1B33", label: "FirstGear depot", radius: 7 },
                ...d.vehicles.filter((v: any) => v.location).map((v: any) => ({
                  id: v.vehicle_id, lat: v.location.lat, lng: v.location.lng, color: COLOR[v.effective_status],
                  label: `${v.code} · ${label(v.effective_status)}`,
                  detail: `${v.location.source === "GPS" ? "GPS" : "SIMULATED (" + v.location.source + ")"} · ${v.location.age_seconds}s ago${v.location.stale ? " · STALE" : ""}${v.lesson ? ` · ${v.lesson.student_name} with ${v.lesson.instructor_name}` : ""}`,
                }))]} />
              <div className="mt-3 flex flex-wrap gap-3 text-xs text-slate-500">
                {STATUSES.map((s) => <span key={s} className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full" style={{ background: COLOR[s] }} />{label(s)}</span>)}
              </div>
            </Card>
            <Card title={`Vehicles (${d.vehicles.length})`}>
              <div className="max-h-[560px] space-y-2 overflow-y-auto pr-1">
                {d.vehicles.map((v: any) => (
                  <div key={v.vehicle_id} className="rounded-lg border border-slate-200 p-3">
                    <div className="flex items-center justify-between">
                      <div className="font-medium text-navy-900">{v.code} <span className="text-xs font-normal text-slate-400">{v.registration_no}</span></div>
                      <Badge value={v.effective_status} />
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                      <Badge value={v.health_status} text={`Health ${v.health_score}`} />
                      {v.location ? <span>{v.location.source !== "GPS" && <Badge value="SIMULATED" text="Simulated" />} {v.location.stale ? <span className="text-amber-600">stale {v.location.age_seconds}s</span> : `${v.location.age_seconds}s ago`}</span> : <span className="text-amber-600">No location received</span>}
                    </div>
                    {v.lesson && <div className="mt-1 text-xs text-slate-600">{v.lesson.student_name} · {v.lesson.instructor_name} · {fmtTime(v.lesson.start_at)}</div>}
                    <div className="mt-2 flex gap-2">
                      <button className="btn-secondary !px-2 !py-1 text-xs" onClick={() => { setStatusFor(v); setNewStatus(v.fleet_status); }}>Change status</button>
                      <button className="btn-secondary !px-2 !py-1 text-xs text-rose-700" onClick={() => setIncident(v)} disabled={v.fleet_status === "MAINTENANCE"}>Report incident</button>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        )}
      </DataState>
      <Modal title={`Report incident: ${incident?.code}`} open={!!incident} onClose={() => setIncident(null)}>
        <div className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <p className="text-sm text-slate-500">The vehicle goes to MAINTENANCE, an open breakdown blocks new bookings, and the optimiser proposes new allocations for affected lessons. Nothing changes until you confirm the proposal. Labelled as a simulated incident.</p>
          <Field label="What happened"><textarea className="input" rows={3} value={desc} onChange={(e) => setDesc(e.target.value)} maxLength={500} placeholder="e.g. Clutch failure near Anna Nagar" /></Field>
          <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => setIncident(null)}>Cancel</button><button className="btn-danger" disabled={act.busy} onClick={report}>{act.busy ? "Recording…" : "Record incident"}</button></div>
        </div>
      </Modal>
      <Modal title={`Change status: ${statusFor?.code}`} open={!!statusFor} onClose={() => setStatusFor(null)}>
        <div className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <Field label="Operational status"><select className="input" value={newStatus} onChange={(e) => setNewStatus(e.target.value)}>{STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</select></Field>
          <Field label="Reason (audited)"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} /></Field>
          <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => setStatusFor(null)}>Cancel</button><button className="btn-primary" disabled={act.busy} onClick={changeStatus}>Save</button></div>
        </div>
      </Modal>
    </>
  );
}
