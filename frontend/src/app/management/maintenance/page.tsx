"use client";
import { Badge, Card, DataState, Empty, PageHeader, Tabs } from "@/components/ui";
import { DataTable } from "@/components/ui/DataTable";
import { useConfirm } from "@/components/ui/ConfirmDialog";
import { api, fileUrl, fmtDateTime, label, money } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import VehicleHealth from "@/views/OldVehiclesPage";

function Register() {
  const q = useApi<any[]>("/maintenance?days=365");
  return (
    <Card bodyClass="" title="Maintenance register" subtitle="Service, repairs, breakdowns, fuel and inspections across the fleet (last 12 months). Add records from the vehicle's health view.">
      <DataTable rows={q.data} loading={q.loading} rowKey={(m) => m.id} search={(m) => `${m.vehicle_code} ${m.description}`}
        filters={[{ key: "k", label: "Kind", options: ["SERVICE", "REPAIR", "BREAKDOWN", "FUEL", "INSPECTION"].map((k) => ({ value: k, label: label(k) })), match: (m, v) => m.kind === v },
          { key: "o", label: "State", options: [{ value: "open", label: "Open breakdowns" }], match: (m) => m.kind === "BREAKDOWN" && !m.resolved }]}
        columns={[{ key: "occurred_at", header: "Date", sort: (m) => m.occurred_at, render: (m) => fmtDateTime(m.occurred_at) }, { key: "vehicle_code", header: "Vehicle", sort: (m) => m.vehicle_code },
          { key: "kind", header: "Kind", render: (m) => label(m.kind) }, { key: "description", header: "Work" },
          { key: "odometer_km", header: "Km", render: (m) => m.odometer_km?.toLocaleString("en-IN") ?? "—" },
          { key: "cost", header: "Cost", align: "right", sort: (m) => Number(m.cost), render: (m) => money(m.cost) },
          { key: "state", header: "", render: (m) => <div className="flex gap-1">{m.kind === "BREAKDOWN" && <Badge value={m.resolved ? "COMPLETED" : "PENDING"} text={m.resolved ? "Resolved" : "Open"} />}{m.is_simulated && <Badge value="SIMULATED" />}</div> }]} />
    </Card>
  );
}

function Inspections() {
  const q = useApi<any[]>("/inspections?limit=200");
  const act = useAction({ toastErrors: true });
  const confirm = useConfirm();
  async function clear(i: any) {
    const note = await confirm({ title: `Clear ${i.vehicle_code} for allocation?`, confirmLabel: "Clear vehicle", message: "Confirm the defects were repaired and checked. This is audited.",
      reason: { label: "What was repaired / checked", placeholder: "e.g. Front brake pads replaced, test drive OK" } });
    if (typeof note !== "string") return;
    if (await act.run(() => api(`/inspections/${i.id}/clear`, { body: { note } }), `${i.vehicle_code} cleared and available again`)) q.reload();
  }
  return (
    <Card bodyClass="" title="Vehicle inspections" subtitle="Instructor checklists. Failed inspections block the vehicle until cleared here.">
      <DataState {...q}>{(rows) => rows.length ? (
        <ul className="divide-y divide-slate-100">{rows.map((i) => (
          <li key={i.id} className="flex flex-wrap items-start justify-between gap-3 px-5 py-3">
            <div className="text-sm">
              <div className="font-medium text-navy-900">{i.vehicle_code} · {i.registration_no} <span className="font-normal text-slate-500">· {fmtDateTime(i.created_at)} by {i.inspector_name ?? "—"}</span></div>
              {Object.entries(i.items).filter(([, v]: any) => v.status !== "OK").map(([k, v]: any) => <div key={k} className="text-xs text-slate-600"><Badge value={v.status} /> {label(k)}: {v.note}</div>)}
              {i.remarks && <div className="text-xs text-slate-500">Remarks: {i.remarks}</div>}
              {i.cleared && i.result === "FAIL" && <div className="text-xs text-emerald-700">Cleared {fmtDateTime(i.cleared_at)}: {i.clearance_note}</div>}
              {i.photos.length > 0 && <div className="mt-1 flex gap-1">{i.photos.map((p: any) => (
                // eslint-disable-next-line @next/next/no-img-element
                <a key={p.id} href={fileUrl(`/inspections/${i.id}/photos/${p.id}`)} target="_blank" rel="noreferrer"><img src={fileUrl(`/inspections/${i.id}/photos/${p.id}`)} alt="Defect" className="h-14 w-14 rounded object-cover" /></a>))}</div>}
            </div>
            <div className="flex items-center gap-2"><Badge value={i.result} />{i.result === "FAIL" && !i.cleared && <button className="btn-primary btn-sm" disabled={act.busy} onClick={() => clear(i)}>Clear vehicle</button>}</div>
          </li>))}</ul>
      ) : <Empty text="No inspections submitted yet." />}</DataState>
    </Card>
  );
}

export default function Maintenance() {
  return (
    <div>
      <PageHeader title="Maintenance management" subtitle="Service, repairs, insurance and PUC expiry, fuel, mileage, breakdowns, fines and the responsible driver." />
      <Tabs tabs={[{ key: "register", label: "Register", content: () => <Register /> }, { key: "inspections", label: "Inspections", content: () => <Inspections /> },
        { key: "vehicles", label: "By vehicle, fines & breakdowns", content: () => <VehicleHealth /> }]} />
    </div>
  );
}
