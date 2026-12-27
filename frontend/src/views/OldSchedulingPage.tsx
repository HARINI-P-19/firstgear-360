"use client";
import { useEffect, useMemo, useState } from "react";
import { Badge, Card, DataState, ErrorBox, Field, PageHeader, Success, Table } from "@/components/ui";
import { api, fmtDateTime, fmtTime, isoLocal, todayStr } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

export default function Scheduling() {
  const enr = useApi<any[]>("/enrollments?active_only=true");
  const props = useApi<any[]>("/scheduling/reallocations");
  const inst = useApi<any[]>("/instructors");
  const act = useAction();
  const [day, setDay] = useState(todayStr(1));
  const [time, setTime] = useState("07:00");
  const [win, setWin] = useState(120);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [result, setResult] = useState<any>(null);
  const [reasonFor, setReasonFor] = useState<Record<number, string>>({});

  const eligible = useMemo(() => (enr.data ?? []).filter((e) => e.lessons_remaining > 0), [enr.data]);
  useEffect(() => { if (eligible.length && selected.size === 0) setSelected(new Set(eligible.slice(0, 15).map((e) => e.id))); }, [eligible]); // eslint-disable-line

  async function optimize() {
    if (!selected.size) return act.setError("Select at least one learner");
    if (day < todayStr()) return act.setError("Choose today or a future date");
    setResult(null);
    const r = await act.run(() => api("/scheduling/optimize", { body: { requests: [...selected].map((id) => ({ enrollment_id: id, preferred_start: isoLocal(day, time), window_minutes: win })) } }));
    if (r) setResult(r);
  }
  async function apply() {
    const r = await act.run(() => api("/scheduling/apply", { body: { assignments: result.assignments.map((a: any) => ({ enrollment_id: a.enrollment_id, instructor_id: a.instructor_id, vehicle_id: a.vehicle_id, start_at: a.start_at })) } }), `Booked ${result.assignments.length} lessons`);
    if (r) { setResult(null); enr.reload(); }
  }
  async function decide(id: number, action: "apply" | "discard") {
    const r = await act.run(() => api(`/scheduling/reallocations/${id}/${action}`, { method: "POST" }), action === "apply" ? "Proposal applied, learners notified" : "Proposal discarded");
    if (r) props.reload();
  }
  async function availability(i: any) {
    const reason = reasonFor[i.id]?.trim();
    if (i.is_available && !reason) return act.setError(`Enter a reason before marking ${i.full_name} unavailable`);
    const r: any = await act.run(() => api(`/scheduling/instructors/${i.id}/availability`, { body: { available: !i.is_available, reason: i.is_available ? reason : null } }));
    if (r) { act.setOk(r.proposal ? `${i.full_name} marked unavailable. Proposal #${r.proposal.id}: ${r.proposal.changes.length} lesson(s) can move, ${r.proposal.unresolved.length} need attention.` : `${i.full_name} is available again`); inst.reload(); props.reload(); }
  }

  return (
    <>
      <PageHeader title="Intelligent slot allocation" subtitle="Google OR-Tools CP-SAT: hard constraints are never relaxed; soft goals are minimised" />
      {act.error && <div className="mb-4"><ErrorBox error={act.error} /></div>}
      {act.ok && <div className="mb-4"><Success text={act.ok} /></div>}
      <div className="grid gap-6 xl:grid-cols-[360px_1fr]">
        <Card title="1 · Requests">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Date"><input type="date" className="input" value={day} min={todayStr()} onChange={(e) => setDay(e.target.value)} /></Field>
            <Field label="Preferred time"><input type="time" className="input" value={time} min="06:00" max="19:30" step={900} onChange={(e) => setTime(e.target.value)} /></Field>
          </div>
          <div className="mt-3"><Field label={`Flexibility ±${win} min`}><input type="range" min={0} max={240} step={15} value={win} onChange={(e) => setWin(Number(e.target.value))} className="w-full accent-brand-600" /></Field></div>
          <div className="mt-4 flex items-center justify-between text-xs text-slate-500">
            <span>{selected.size} selected</span>
            <span className="space-x-2"><button className="text-brand-700 hover:underline" onClick={() => setSelected(new Set(eligible.map((e) => e.id)))}>All</button><button className="text-brand-700 hover:underline" onClick={() => setSelected(new Set())}>None</button></span>
          </div>
          <DataState {...enr} empty={(d) => (d.length ? null : "No active enrollments")}>
            {() => (
              <div className="mt-2 max-h-80 space-y-1 overflow-y-auto">
                {eligible.map((e) => (
                  <label key={e.id} className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-slate-50">
                    <input type="checkbox" className="accent-brand-600" checked={selected.has(e.id)} onChange={() => { const s = new Set(selected); if (s.has(e.id)) s.delete(e.id); else s.add(e.id); setSelected(s); }} />
                    <span className="flex-1 truncate">{e.student_name}</span>
                    <span className="text-xs text-slate-400">{e.course} · {e.lessons_remaining} left{e.needs_pickup ? " · pickup" : ""}</span>
                  </label>
                ))}
              </div>
            )}
          </DataState>
          <button className="btn-primary mt-4 w-full" onClick={optimize} disabled={act.busy}>{act.busy ? "Optimising…" : "Run optimiser"}</button>
        </Card>
        <Card title="2 · Proposed allocation" actions={result?.assignments?.length ? <button className="btn-primary" onClick={apply} disabled={act.busy}>Book {result.assignments.length} lessons</button> : null}>
          {!result ? <p className="text-sm text-slate-400">Run the optimiser to see a proposal. Nothing is booked until you confirm.</p> : (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2 text-xs">
                <Badge value={result.status === "OPTIMAL" ? "VERIFIED" : "PROPOSED"} text={`Solver: ${result.status}`} />
                <Badge value="NEW" text={`Objective C = ${result.objective}`} />
                <Badge value="NEW" text={`${result.stats.decision_variables} decision variables · ${result.stats.wall_time_s}s`} />
                <Badge value="NEW" text={`Max instructor load ${result.stats.max_instructor_load}`} />
              </div>
              <p className="font-mono text-xs text-slate-500">{result.formula} · weights {JSON.stringify(result.weights)}</p>
              <Table head={["Learner", "Start", "Instructor", "Vehicle", "Shift", "Travel", "Pref. instructor"]}>
                {result.assignments.map((a: any) => (
                  <tr key={a.enrollment_id}>
                    <td className="td font-medium">{a.student_name}</td><td className="td">{fmtTime(a.start_at)}–{fmtTime(a.end_at)}</td>
                    <td className="td">{a.instructor_name}</td><td className="td">{a.vehicle_code}</td>
                    <td className="td tabular-nums">{a.delay_minutes ? `${a.delay_minutes} min` : "on time"}</td><td className="td tabular-nums">{a.travel_km ? `${a.travel_km} km` : "—"}</td>
                    <td className="td">{a.preferred_instructor_met === null ? "—" : a.preferred_instructor_met ? "met" : "not met"}</td>
                  </tr>
                ))}
              </Table>
              {result.unassigned.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
                  <div className="font-medium">{result.unassigned.length} request(s) could not be placed without breaking a hard constraint</div>
                  <ul className="mt-1 list-disc pl-5 text-xs">{result.unassigned.map((u: any) => <li key={u.request_index}>Enrollment #{u.enrollment_id}: {u.reasons.join("; ")}</li>)}</ul>
                </div>
              )}
            </div>
          )}
        </Card>
      </div>
      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card title="Disruption proposals (breakdowns / unavailable instructors)" actions={<button className="btn-ghost text-xs" onClick={props.reload}>Refresh</button>}>
          <DataState {...props} empty={(d) => (d.length ? null : "No proposals yet. Report a vehicle incident or mark an instructor unavailable.")}>
            {(d) => (
              <div className="space-y-3">
                {d.map((p: any) => (
                  <div key={p.id} className="rounded-lg border border-slate-200 p-3">
                    <div className="flex items-start justify-between gap-2">
                      <div><div className="text-sm font-medium text-navy-900">#{p.id} · {p.trigger}</div><div className="text-xs text-slate-400">{fmtDateTime(p.created_at)}</div></div>
                      <Badge value={p.status} />
                    </div>
                    {p.changes.length > 0 && <ul className="mt-2 space-y-1 text-xs text-slate-600">{p.changes.map((c: any) => (
                      <li key={c.lesson_id}>{c.student_name}: {fmtTime(c.from.start_at)} {c.from.instructor_name}/{c.from.vehicle_code} → <b>{fmtTime(c.to.start_at)} {c.to.instructor_name}/{c.to.vehicle_code}</b></li>))}</ul>}
                    {p.unresolved.length > 0 && <ul className="mt-2 space-y-1 text-xs text-amber-700">{p.unresolved.map((u: any) => <li key={u.lesson_id}>{u.student_name} {fmtTime(u.start_at)}: no alternative ({u.reasons[0]})</li>)}</ul>}
                    {p.changes.length === 0 && p.unresolved.length === 0 && <p className="mt-2 text-xs text-slate-400">No upcoming lessons were affected.</p>}
                    {p.status === "PROPOSED" && (p.changes.length > 0 || p.unresolved.length > 0) && (
                      <div className="mt-3 flex gap-2"><button className="btn-primary !py-1 text-xs" disabled={act.busy} onClick={() => decide(p.id, "apply")}>Confirm & notify</button><button className="btn-secondary !py-1 text-xs" disabled={act.busy} onClick={() => decide(p.id, "discard")}>Discard</button></div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </DataState>
        </Card>
        <Card title="Instructor availability">
          <DataState {...inst}>
            {(d) => (
              <Table head={["Instructor", "Teaches", "Shift", "Status", ""]}>
                {d.map((i: any) => (
                  <tr key={i.id}>
                    <td className="td font-medium">{i.full_name}{i.accessibility_certified && <span className="ml-1 text-xs text-brand-700">♿ certified</span>}</td>
                    <td className="td text-xs">{[i.can_teach_car && "Car", i.can_teach_scooter && "Scooter"].filter(Boolean).join(", ")}</td>
                    <td className="td text-xs">{i.shift_start.slice(0, 5)}–{i.shift_end.slice(0, 5)}</td>
                    <td className="td">{i.is_available ? <Badge value="AVAILABLE" /> : <Badge value="OFFLINE" text={`Unavailable: ${i.unavailable_reason ?? ""}`} />}</td>
                    <td className="td">
                      <div className="flex gap-1">
                        {i.is_available && <input className="input !w-32 !py-1 text-xs" placeholder="Reason" value={reasonFor[i.id] ?? ""} onChange={(e) => setReasonFor({ ...reasonFor, [i.id]: e.target.value })} />}
                        <button className="btn-secondary !py-1 text-xs" disabled={act.busy} onClick={() => availability(i)}>{i.is_available ? "Mark unavailable" : "Mark available"}</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </Table>
            )}
          </DataState>
        </Card>
      </div>
    </>
  );
}
