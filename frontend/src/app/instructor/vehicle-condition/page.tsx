"use client";
import { useState } from "react";
import { Badge, Card, DataState, Empty, ErrorBox, Field, Notice, PageHeader } from "@/components/ui";
import { useConfirm } from "@/components/ui/ConfirmDialog";
import { api, fileUrl, fmtDateTime, label } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

const ITEMS = ["TYRES", "BRAKES", "LIGHTS", "ENGINE_INDICATORS", "MIRRORS", "FUEL", "CLUTCH", "DOCUMENTS"];
type Item = { status: "OK" | "ATTENTION" | "FAIL"; note: string };
const blank = () => Object.fromEntries(ITEMS.map((k) => [k, { status: "OK", note: "" }])) as Record<string, Item>;

export default function VehicleCondition() {
  const vehicles = useApi<any[]>("/vehicles");
  const mine = useApi<any[]>("/instructor/vehicles");
  const [vid, setVid] = useState("");
  const history = useApi<any[]>(vid ? `/vehicles/${vid}/inspections` : null, [vid]);
  const health = useApi<any>(vid ? `/vehicles/${vid}/health` : null, [vid]);
  const act = useAction();
  const confirm = useConfirm();
  const [items, setItems] = useState(blank());
  const [fuel, setFuel] = useState("");
  const [odo, setOdo] = useState("");
  const [remarks, setRemarks] = useState("");
  const [photos, setPhotos] = useState<FileList | null>(null);
  const myIds = new Set((mine.data ?? []).map((r) => r.vehicle.id));
  const sorted = [...(vehicles.data ?? [])].sort((a, b) => Number(myIds.has(b.id)) - Number(myIds.has(a.id)) || a.code.localeCompare(b.code));
  const anyFail = Object.values(items).some((i) => i.status === "FAIL");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!vid) return act.setError("Choose the vehicle");
    const missing = Object.entries(items).find(([, v]) => v.status !== "OK" && v.note.trim().length < 3);
    if (missing) return act.setError(`Describe the defect for ${label(missing[0]).toLowerCase()}`);
    if (anyFail && !(await confirm({ title: "Report the vehicle as unsafe?", tone: "danger", confirmLabel: "Submit and block vehicle",
      message: "A failed item blocks this vehicle from all allocations until management clears it. Its upcoming lessons get a substitution proposal." }))) return;
    const body = { items: Object.fromEntries(Object.entries(items).map(([k, v]) => [k, { status: v.status, note: v.note.trim() || null }])),
      fuel_level_pct: fuel ? Number(fuel) : null, odometer_km: odo ? Number(odo) : null, remarks: remarks.trim() || null };
    const r: any = await act.run(() => api(`/vehicles/${vid}/inspections`, { body }));
    if (!r) return;
    if (photos?.length) {
      const form = new FormData();
      Array.from(photos).slice(0, 6).forEach((f) => form.append("files", f));
      await act.run(() => api(`/inspections/${r.id}/photos`, { form }));
    }
    act.setOk(r.result === "FAIL" ? "Submitted. The vehicle is blocked and management has been alerted." : r.result === "ATTENTION" ? "Submitted. Management has been told what needs attention." : "Inspection passed");
    setItems(blank()); setFuel(""); setOdo(""); setRemarks(""); setPhotos(null); (e.target as HTMLFormElement).reset();
    history.reload(); health.reload();
  }
  async function breakdown() {
    const reason = await confirm({ title: "Report a breakdown?", tone: "danger", confirmLabel: "Report breakdown",
      message: "The vehicle goes under repair and its upcoming lessons get a substitution proposal.", reason: { label: "What happened?", placeholder: "e.g. Engine overheated near Anna Nagar" } });
    if (typeof reason !== "string") return;
    if (await act.run(() => api(`/vehicles/${vid}/incident`, { body: { description: reason } }), "Breakdown reported to management")) { health.reload(); }
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Vehicle condition" subtitle="Pre-use inspection checklist. Unsafe vehicles are blocked from future allocations until management clears them." />
      <div className="grid gap-6 xl:grid-cols-[3fr_2fr]">
        <Card title="Inspection checklist">
          <form onSubmit={submit} className="space-y-4">
            {act.error && <ErrorBox error={act.error} />}
            <Field label="Vehicle"><select className="input" value={vid} onChange={(e) => setVid(e.target.value)}>
              <option value="">Choose…</option>{sorted.map((v) => <option key={v.id} value={v.id}>{v.code} · {v.registration_no}{myIds.has(v.id) ? " (yours)" : ""}</option>)}</select></Field>
            <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
              {ITEMS.map((k) => (
                <div key={k} className="grid items-center gap-2 p-3 sm:grid-cols-[150px_auto_1fr]">
                  <span className="text-sm font-medium text-slate-700">{label(k)}</span>
                  <div className="inline-flex rounded-lg border border-slate-200 p-0.5" role="radiogroup" aria-label={label(k)}>
                    {(["OK", "ATTENTION", "FAIL"] as const).map((s) => (
                      <button type="button" key={s} role="radio" aria-checked={items[k].status === s} onClick={() => setItems({ ...items, [k]: { ...items[k], status: s } })}
                        className={`rounded-md px-2.5 py-1 text-xs font-medium ${items[k].status === s ? (s === "OK" ? "bg-emerald-600 text-white" : s === "ATTENTION" ? "bg-amber-500 text-white" : "bg-rose-600 text-white") : "text-slate-600"}`}>
                        {s === "ATTENTION" ? "Attention" : s === "OK" ? "OK" : "Fail"}</button>))}
                  </div>
                  {items[k].status !== "OK" ? <input className="input py-1.5" placeholder="Describe the defect" value={items[k].note} maxLength={300} onChange={(e) => setItems({ ...items, [k]: { ...items[k], note: e.target.value } })} /> : <span />}
                </div>
              ))}
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Fuel level (%)"><input className="input" type="number" min={0} max={100} value={fuel} onChange={(e) => setFuel(e.target.value)} /></Field>
              <Field label="Odometer (km)"><input className="input" type="number" min={0} value={odo} onChange={(e) => setOdo(e.target.value)} /></Field>
            </div>
            <Field label="Remarks"><textarea className="input" rows={2} maxLength={2000} value={remarks} onChange={(e) => setRemarks(e.target.value)} /></Field>
            <Field label="Photos of defects (optional)" hint="Up to 6 JPG or PNG images"><input type="file" accept="image/jpeg,image/png" multiple className="input" onChange={(e) => setPhotos(e.target.files)} /></Field>
            {anyFail && <Notice tone="warn">A failed item will block this vehicle.</Notice>}
            <div className="flex flex-wrap gap-2"><button className={anyFail ? "btn-danger" : "btn-primary"} disabled={act.busy}>Submit inspection</button>
              {vid && <button type="button" className="btn-secondary" onClick={breakdown}>Report breakdown</button>}</div>
          </form>
        </Card>
        <div className="space-y-6">
          <Card title="Previous inspections">
            {!vid ? <Empty text="Choose a vehicle to see its history." /> : <DataState {...history}>{(rows) => rows.length ? (
              <ul className="space-y-3">{rows.slice(0, 12).map((i) => (
                <li key={i.id} className="text-sm">
                  <div className="flex items-center justify-between"><span>{fmtDateTime(i.created_at)} · {i.inspector_name ?? "—"}</span><Badge value={i.result} /></div>
                  {Object.entries(i.items).filter(([, v]: any) => v.status !== "OK").map(([k, v]: any) => <div key={k} className="text-xs text-slate-600">{label(k)}: {v.note}</div>)}
                  {i.result === "FAIL" && <div className="text-xs">{i.cleared ? `Cleared: ${i.clearance_note}` : <span className="text-rose-700">Awaiting management clearance</span>}</div>}
                  {i.photos.length > 0 && <div className="mt-1 flex gap-1">{i.photos.map((p: any) => (
                    // eslint-disable-next-line @next/next/no-img-element
                    <a key={p.id} href={fileUrl(`/inspections/${i.id}/photos/${p.id}`)} target="_blank" rel="noreferrer"><img src={fileUrl(`/inspections/${i.id}/photos/${p.id}`)} alt="Defect photo" className="h-12 w-12 rounded object-cover" /></a>))}</div>}
                </li>))}</ul>) : <Empty text="No inspections recorded yet." />}</DataState>}
          </Card>
          <Card title="Maintenance reports">
            {!vid ? <Empty text="Choose a vehicle." /> : <DataState {...health}>{(h) => (h.maintenance ?? []).length ? (
              <ul className="space-y-1.5 text-xs">{h.maintenance.slice(0, 10).map((m: any) => <li key={m.id} className="flex justify-between gap-2"><span>{fmtDateTime(m.occurred_at)} · {label(m.kind)}: {m.description}</span>{m.kind === "BREAKDOWN" && <Badge value={m.resolved ? "COMPLETED" : "PENDING"} text={m.resolved ? "Resolved" : "Open"} />}</li>)}</ul>
            ) : <Empty text="No maintenance records." />}</DataState>}
          </Card>
        </div>
      </div>
    </div>
  );
}
