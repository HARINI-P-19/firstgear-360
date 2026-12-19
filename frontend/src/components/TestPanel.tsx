"use client";
import { useEffect, useState } from "react";
import { api, fmtDate, label, todayStr, type Role } from "@/lib/api";
import { useAction } from "@/lib/useApi";
import { Badge, DataState, ErrorBox, Field, ScoreBar, Success } from "./ui";

const SKILLS = ["HILL_START", "CLUTCH_CONTROL", "REVERSE_PARKING", "PARALLEL_PARKING", "TRAFFIC_AWARENESS", "JUNCTION_HANDLING", "ROAD_SIGNS", "LANE_DISCIPLINE", "BRAKING", "STEERING", "VEHICLE_CONTROL"];

export default function TestPanel({ studentId, role }: { studentId: number; role: Role }) {
  const [tick, setTick] = useState(0);
  return <Inner studentId={studentId} role={role} onSaved={() => setTick(tick + 1)} key={tick} />;
}

function Inner({ studentId, role, onSaved }: { studentId: number; role: Role; onSaved: () => void }) {
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const act = useAction();
  const [form, setForm] = useState({ test_type: "DRIVING", test_date: todayStr(), outcome: "FAIL", rto_office: "", examiner_remarks: "" });
  const [reasons, setReasons] = useState<Record<string, number>>({});
  const load = () => { setErr(null); api("/tests/analyze", { body: { student_id: studentId } }).then(setData).catch((e) => setErr(e.message)); };
  useEffect(load, [studentId]); // eslint-disable-line react-hooks/exhaustive-deps
  async function save() {
    const failure_reasons = Object.entries(reasons).map(([skill, severity]) => ({ skill, severity }));
    if (form.outcome === "FAIL" && form.test_type === "DRIVING" && !failure_reasons.length) return act.setError("Tick at least one failure reason");
    const r = await act.run(() => api("/tests/results", { body: { student_id: studentId, ...form, rto_office: form.rto_office || null, examiner_remarks: form.examiner_remarks || null, failure_reasons: form.outcome === "FAIL" ? failure_reasons : [] } }), "Official result recorded");
    if (r) onSaved();
  }
  return (
    <div className="space-y-6">
      <DataState data={data} loading={data === null && !err} error={err} reload={load}>
        {(d) => (
          <div className="grid gap-6 lg:grid-cols-2">
            <div>
              <div className="mb-2 text-xs font-semibold uppercase text-slate-500">1 · Official RTO results</div>
              {d.official_results.length === 0 && <p className="text-sm text-slate-400">No tests recorded.</p>}
              {d.official_results.map((r: any) => (
                <div key={r.id} className="mb-2 rounded-lg border border-slate-200 p-3 text-sm">
                  <div className="flex items-center justify-between"><span>{label(r.test_type)} test · attempt {r.attempt_no} · {fmtDate(r.test_date)}</span><Badge value={r.outcome} /></div>
                  {r.failure_reasons.length > 0 && <div className="mt-1 text-xs text-slate-500">Examiner cited: {r.failure_reasons.map((f: any) => `${label(f.skill)} (severity ${f.severity})`).join(", ")}</div>}
                  {r.examiner_remarks && <div className="mt-1 text-xs italic text-slate-500">“{r.examiner_remarks}”</div>}
                </div>
              ))}
              <div className="mb-2 mt-4 text-xs font-semibold uppercase text-slate-500">2 · Internal competencies (instructor assessments)</div>
              <div className="space-y-1">
                {d.internal_competencies.slice(0, 8).map((c: any) => (
                  <div key={c.skill} className="flex items-center justify-between text-sm">
                    <span className={c.weak ? "font-medium text-rose-700" : ""}>{label(c.skill)}{c.cited_in_test && " ⚑"}</span>
                    {c.assessed ? <ScoreBar value={c.score} /> : <span className="text-xs text-slate-400">not assessed</span>}
                  </div>
                ))}
              </div>
            </div>
            <div>
              <div className="mb-2 text-xs font-semibold uppercase text-slate-500">3 · Generated improvement plan</div>
              <div className="rounded-lg border border-brand-100 bg-brand-50/50 p-3 text-sm">
                <div className="flex flex-wrap gap-2"><Badge value="NEW" text={`${d.recommendation.recommended_extra_lessons} extra lesson(s) recommended`} />{d.recommendation.retest_eligible_on && <Badge value="PENDING" text={`Retest eligible ${fmtDate(d.recommendation.retest_eligible_on)}`} />}</div>
                {d.recommendation.plan.length === 0 && <p className="mt-2 text-slate-500">No weak skills detected from current data.</p>}
                {d.recommendation.plan.map((p: any) => (
                  <div key={p.skill} className="mt-3">
                    <div className="font-medium text-navy-900">{label(p.skill)} <span className="text-xs font-normal text-slate-500">priority {p.priority}{p.level_label ? ` · ${p.level_label}` : ""}</span></div>
                    <ul className="mt-1 space-y-1">{p.exercises.map((e: any) => <li key={e.exercise} className="text-xs"><b>{e.exercise}</b>: <span className="text-slate-600">{e.why}</span></li>)}</ul>
                  </div>
                ))}
                <p className="mt-3 text-[11px] text-slate-500">{d.recommendation.generated_by}. {d.recommendation.disclaimer}</p>
              </div>
            </div>
          </div>
        )}
      </DataState>
      {role !== "STUDENT" && (
        <div className="rounded-lg border border-slate-200 p-4">
          <div className="mb-3 text-sm font-medium text-navy-900">Record an official RTO result</div>
          {act.error && <div className="mb-2"><ErrorBox error={act.error} /></div>}{act.ok && <div className="mb-2"><Success text={act.ok} /></div>}
          <div className="grid gap-3 sm:grid-cols-4">
            <Field label="Test"><select className="input" value={form.test_type} onChange={(e) => setForm({ ...form, test_type: e.target.value })}><option value="DRIVING">Driving</option><option value="LEARNER">Learner</option></select></Field>
            <Field label="Date"><input type="date" className="input" max={todayStr()} value={form.test_date} onChange={(e) => setForm({ ...form, test_date: e.target.value })} /></Field>
            <Field label="Outcome"><select className="input" value={form.outcome} onChange={(e) => setForm({ ...form, outcome: e.target.value })}><option>PASS</option><option>FAIL</option><option>ABSENT</option></select></Field>
            <Field label="RTO office"><input className="input" value={form.rto_office} onChange={(e) => setForm({ ...form, rto_office: e.target.value })} maxLength={80} /></Field>
          </div>
          {form.outcome === "FAIL" && (
            <div className="mt-3">
              <div className="label">Failure reasons and severity (1 minor … 3 critical)</div>
              <div className="grid gap-2 sm:grid-cols-3">
                {SKILLS.map((s) => (
                  <label key={s} className="flex items-center justify-between gap-2 rounded-md border border-slate-200 px-2 py-1 text-xs">
                    <span><input type="checkbox" className="mr-1 accent-brand-600" checked={s in reasons} onChange={(e) => { const r = { ...reasons }; e.target.checked ? (r[s] = 2) : delete r[s]; setReasons(r); }} />{label(s)}</span>
                    {s in reasons && <select className="rounded border border-slate-300 text-xs" value={reasons[s]} onChange={(e) => setReasons({ ...reasons, [s]: Number(e.target.value) })}><option value={1}>1</option><option value={2}>2</option><option value={3}>3</option></select>}
                  </label>
                ))}
              </div>
            </div>
          )}
          <Field label="Examiner remarks"><input className="input mt-1" value={form.examiner_remarks} onChange={(e) => setForm({ ...form, examiner_remarks: e.target.value })} maxLength={1000} /></Field>
          <div className="mt-3 flex justify-end"><button className="btn-primary" disabled={act.busy} onClick={save}>Save result</button></div>
        </div>
      )}
    </div>
  );
}
