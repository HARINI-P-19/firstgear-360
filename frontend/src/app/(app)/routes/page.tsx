"use client";
import dynamic from "next/dynamic";
import { useState } from "react";
import { Badge, Card, DataState, ErrorBox, Field, PageHeader, ScoreBar, Success, Table } from "@/components/ui";
import { api, label } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

const LeafletMap = dynamic(() => import("@/components/LeafletMap"), { ssr: false, loading: () => <div className="h-[420px] animate-pulse rounded-xl bg-slate-100" /> });
const SEQ = ["#0E7482", "#0891A2", "#22B8CC", "#67D4E2", "#A5E6EE", "#CFF4F8"]; // one hue, dark = higher priority

export default function Routes() {
  const students = useApi<any>("/students?limit=200");
  const segs = useApi<any[]>("/routes/segments");
  const act = useAction();
  const [sid, setSid] = useState("");
  const [rec, setRec] = useState<any>(null);
  const skills = useApi<any>(sid ? `/skills/${sid}` : null, [sid]);
  async function recommend() {
    if (!sid) return act.setError("Choose a learner");
    setRec(null);
    const r = await act.run(() => api("/routes/recommend", { body: { student_id: Number(sid) } }));
    if (r) setRec(r);
  }
  async function decide(approve: boolean) { const r = await act.run(() => api(`/routes/recommendations/${rec.id}/decide`, { body: { approve } }), approve ? "Route approved for supervised practice" : "Route rejected"); if (r) setRec(r); }
  async function verifySeg(id: number, approve: boolean) { const r = await act.run(() => api(`/routes/segments/${id}/verify`, { body: { approve } }), "Segment verification saved"); if (r) segs.reload(); }
  const center: [number, number] = rec?.segments?.[0]?.path?.[0] ?? segs.data?.[0]?.path?.[0] ?? [13.085, 80.2101];
  return (
    <>
      <PageHeader title="Adaptive route intelligence" subtitle="Practice routes built from each learner's weakest skills, on instructor-verified road segments only" />
      {act.error && <div className="mb-4"><ErrorBox error={act.error} /></div>}{act.ok && <div className="mb-4"><Success text={act.ok} /></div>}
      <div className="grid gap-6 xl:grid-cols-[340px_1fr]">
        <div className="space-y-6">
          <Card title="Learner">
            <Field label="Student"><select className="input" value={sid} onChange={(e) => { setSid(e.target.value); setRec(null); }}><option value="">Select…</option>{(students.data?.items ?? []).map((s: any) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</select></Field>
            <button className="btn-primary mt-3 w-full" onClick={recommend} disabled={act.busy}>{act.busy ? "Scoring segments…" : "Recommend practice route"}</button>
            {skills.data && (
              <div className="mt-4 space-y-1">
                <div className="label">Current skills (gap = 100 − score)</div>
                {skills.data.skills.filter((s: any) => s.assessed).sort((a: any, b: any) => a.score - b.score).map((s: any) => <div key={s.skill} className="flex items-center justify-between text-xs"><span>{label(s.skill)} <span className="text-slate-400">L{s.level}</span></span><ScoreBar value={s.score} /></div>)}
                {!skills.data.skills.some((s: any) => s.assessed) && <p className="text-xs text-slate-400">No assessments yet: recommendations use low-confidence defaults.</p>}
              </div>
            )}
          </Card>
        </div>
        <Card title={rec ? `Recommendation #${rec.id}` : "Map"} actions={rec && <Badge value={rec.status} />}>
          <LeafletMap center={center} height={420} lines={rec ? rec.segments.map((s: any, k: number) => ({ id: s.segment_id, path: s.path, color: SEQ[Math.min(k, 5)], label: `${k + 1}. ${s.name} · score ${s.score}`, weight: 7 }))
            : (segs.data ?? []).map((s) => ({ id: s.id, path: s.path, color: s.verification_status === "VERIFIED" ? "#0891A2" : "#94A3B8", label: `${s.name} (${label(s.verification_status)})`, dashed: s.verification_status !== "VERIFIED", weight: 5 }))} />
          {rec && (
            <div className="mt-4 space-y-4">
              <div className="flex flex-wrap gap-2 text-xs"><Badge value="NEW" text={`Total score ${rec.total_score}`} /><Badge value="NEW" text={`${(rec.total_length_m / 1000).toFixed(1)} km · ~${rec.est_minutes} min`} /><Badge value="DEMO" text="Demo segment geometry" /></div>
              <ol className="space-y-2">
                {rec.segments.map((s: any, k: number) => (
                  <li key={s.segment_id} className={`rounded-lg border p-3 ${s.code === rec.primary_segment ? "border-brand-500 bg-brand-50/40" : "border-slate-200"}`}>
                    <div className="flex items-center justify-between"><span className="text-sm font-medium text-navy-900">{k + 1}. {s.name}{s.code === rec.primary_segment && <span className="ml-2 text-xs text-brand-700">primary focus</span>}</span><span className="text-xs text-slate-500">{label(s.slope)} · traffic {s.traffic_complexity}/5 · score {s.score}</span></div>
                    <div className="mt-1 text-xs text-slate-600">{s.why}</div>
                    {s.safety_penalty > 0 && <div className="text-[11px] text-slate-400">safety penalty −{s.safety_penalty}</div>}
                  </li>
                ))}
              </ol>
              {rec.excluded.length > 0 && <details className="text-xs text-slate-500"><summary className="cursor-pointer">{rec.excluded.length} segment(s) excluded for safety / progression</summary><ul className="mt-1 list-disc pl-5">{rec.excluded.map((e: any) => <li key={e.segment_id}>{e.name}: {e.reasons.join("; ")}</li>)}</ul></details>}
              <p className="font-mono text-[11px] text-slate-400">{rec.formula}. Routing: {rec.routing}</p>
              {rec.status === "PROPOSED" && <div className="flex gap-2"><button className="btn-primary" onClick={() => decide(true)} disabled={act.busy}>Instructor approve</button><button className="btn-secondary" onClick={() => decide(false)} disabled={act.busy}>Reject</button></div>}
            </div>
          )}
        </Card>
      </div>
      <Card title="Verified road-segment dataset" className="mt-6">
        <DataState {...segs}>
          {(d) => (
            <Table head={["Segment", "Slope", "Traffic", "Junctions", "Parking", "Exposure", "Risk", "Status", ""]}>
              {d.map((s) => (
                <tr key={s.id}>
                  <td className="td font-medium">{s.name}{s.is_demo && <span className="ml-1 text-[10px] text-fuchsia-600">demo</span>}</td><td className="td text-xs">{label(s.slope)}</td><td className="td">{s.traffic_complexity}/5</td><td className="td">{s.junction_count}</td><td className="td">{s.parking_available ? "Yes" : "—"}</td>
                  <td className="td text-xs">{Object.entries(s.exposure).map(([k, v]) => `${label(k)} ${v}`).join(", ")}</td><td className="td">{s.safety_risk}</td>
                  <td className="td"><Badge value={s.verification_status} /></td>
                  <td className="td">{s.verification_status !== "VERIFIED" && <button className="btn-secondary !py-1 text-xs" onClick={() => verifySeg(s.id, true)}>Verify on ground</button>}</td>
                </tr>
              ))}
            </Table>
          )}
        </DataState>
      </Card>
    </>
  );
}
