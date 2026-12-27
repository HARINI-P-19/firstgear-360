"use client";
import { useState } from "react";
import { Badge, Card, DataState, ErrorBox, Field, Modal, PageHeader, Success, Table } from "@/components/ui";
import BookLesson from "@/components/BookLesson";
import { useAuth } from "@/components/auth";
import { useConfirm } from "@/components/ui/ConfirmDialog";
import { api, fmtTime, label, todayStr } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

const SKILLS = ["CLUTCH_CONTROL", "STEERING", "BRAKING", "HILL_START", "REVERSE_PARKING", "PARALLEL_PARKING", "LANE_DISCIPLINE", "TRAFFIC_AWARENESS", "ROAD_SIGNS", "JUNCTION_HANDLING", "VEHICLE_CONTROL", "NORMAL_ROAD_DRIVING"];

export default function Lessons() {
  const { user } = useAuth();
  const [day, setDay] = useState(todayStr());
  const [mine, setMine] = useState(user?.role === "INSTRUCTOR");
  const q = useApi<any[]>(`/lessons?day=${day}${mine ? "&mine=true" : ""}`, [day, mine]);
  const enr = useApi<any[]>(user?.role === "INSTRUCTOR" ? null : "/enrollments?active_only=true");
  const act = useAction();
  const ask = useConfirm();
  const [closing, setClosing] = useState<any>(null);
  const [attended, setAttended] = useState(true);
  const [summary, setSummary] = useState("");
  const [km, setKm] = useState("");
  const [scores, setScores] = useState<Record<string, string>>({});
  const [booking, setBooking] = useState(false);
  const [enrId, setEnrId] = useState<number | null>(null);

  async function cancel(l: any) {
    const reason = await ask({ title: `Cancel ${l.student_name}'s lesson at ${fmtTime(l.start_at)}?`, tone: "danger", confirmLabel: "Cancel lesson",
      message: "Short-notice cancellations count as a used lesson. Tick 'school-side' below only if the school cancelled.", reason: { label: "Reason" } });
    if (typeof reason !== "string") return;
    const school = await ask({ title: "Was this a school-side cancellation?", message: "Yes: never counted as used, and the learner joins the recovery queue at priority 2. No: the learner's own cancellation.", confirmLabel: "Yes, school-side" });
    const r = await act.run(() => api(`/lessons/${l.id}/cancel`, { body: { reason, school_fault: school === true } }));
    if (r) { act.setOk(`Lesson ${(r as any).status === "LATE_CANCELLED" ? "late-cancelled (counted as used)" : "cancelled (not counted)"}`); q.reload(); }
  }
  async function close() {
    const skills = Object.entries(scores).filter(([, v]) => v !== "").map(([skill, v]) => ({ skill, score: Number(v) }));
    if (skills.some((s) => Number.isNaN(s.score) || s.score < 0 || s.score > 100)) return act.setError("Scores must be 0-100");
    if (km && (Number(km) < 0 || Number(km) > 300)) return act.setError("km driven must be 0-300");
    const r = await act.run(() => api(`/lessons/${closing.id}/attendance`, { body: { attended, summary: summary || null, km_driven: km ? Number(km) : null, skills: attended ? skills : [] } }), "Lesson closed, skills updated");
    if (r) { setClosing(null); setScores({}); setSummary(""); setKm(""); q.reload(); }
  }
  const canBook = user?.role === "ADMIN" || user?.role === "STAFF";
  return (
    <>
      <PageHeader title={user?.role === "INSTRUCTOR" ? "My daily schedule" : "Lessons"} subtitle="Attendance, feedback and skill assessments close each lesson"
        actions={<>
          <input type="date" className="input !w-auto" value={day} onChange={(e) => setDay(e.target.value)} />
          {user?.role === "INSTRUCTOR" && <button className="btn-secondary" onClick={() => setMine(!mine)}>{mine ? "Show all" : "Only mine"}</button>}
          {canBook && <button className="btn-primary" onClick={() => setBooking(true)}>Book a lesson</button>}
        </>} />
      {act.error && !closing && <div className="mb-4"><ErrorBox error={act.error} /></div>}
      {act.ok && <div className="mb-4"><Success text={act.ok} /></div>}
      <Card>
        <DataState {...q} empty={(d) => (d.length ? null : "No lessons on this day")}>
          {(d) => (
            <Table head={["Time", "Learner", "Instructor", "Vehicle", "Status", "Source", ""]}>
              {d.map((l: any) => (
                <tr key={l.id}>
                  <td className="td tabular-nums">{fmtTime(l.start_at)}–{fmtTime(l.end_at)}</td>
                  <td className="td font-medium">{l.student_name}{l.is_extra && <span className="ml-1 text-xs text-amber-600">extra</span>}</td>
                  <td className="td">{l.instructor_name}</td><td className="td">{l.vehicle_code}</td>
                  <td className="td"><Badge value={l.status} /></td><td className="td text-xs text-slate-500">{label(l.allocation_source)}</td>
                  <td className="td">
                    {l.status === "SCHEDULED" && (
                      <div className="flex justify-end gap-1">
                        {new Date(l.start_at).getTime() <= Date.now() + 15 * 60000 && <button className="btn-primary !px-2 !py-1 text-xs" onClick={() => { setClosing(l); setAttended(true); act.setError(null); }}>Close lesson</button>}
                        {canBook && new Date(l.start_at).getTime() > Date.now() && <button className="btn-secondary !px-2 !py-1 text-xs" onClick={() => cancel(l)}>Cancel</button>}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </DataState>
      </Card>
      <Modal title={`Close lesson: ${closing?.student_name}`} open={!!closing} onClose={() => setClosing(null)} wide>
        <div className="space-y-4">
          {act.error && <ErrorBox error={act.error} />}
          <div className="flex gap-4 text-sm">
            <label className="flex items-center gap-2"><input type="radio" checked={attended} onChange={() => setAttended(true)} className="accent-brand-600" />Attended</label>
            <label className="flex items-center gap-2"><input type="radio" checked={!attended} onChange={() => setAttended(false)} className="accent-brand-600" />No-show (counts as used)</label>
          </div>
          {attended && <>
            <div className="grid gap-3 sm:grid-cols-[1fr_140px]">
              <Field label="Feedback summary"><textarea className="input" rows={2} value={summary} onChange={(e) => setSummary(e.target.value)} maxLength={2000} /></Field>
              <Field label="km driven"><input className="input" type="number" min={0} max={300} value={km} onChange={(e) => setKm(e.target.value)} /></Field>
            </div>
            <div>
              <div className="label">Skill assessment (0-100, leave blank if not observed)</div>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                {SKILLS.map((s) => (
                  <label key={s} className="flex items-center justify-between gap-2 rounded-md border border-slate-200 px-2 py-1 text-xs">
                    {label(s)}<input className="input !w-16 !px-1.5 !py-1 text-right" type="number" min={0} max={100} value={scores[s] ?? ""} onChange={(e) => setScores({ ...scores, [s]: e.target.value })} />
                  </label>
                ))}
              </div>
            </div>
          </>}
          <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => setClosing(null)}>Cancel</button><button className="btn-primary" disabled={act.busy} onClick={close}>Save</button></div>
        </div>
      </Modal>
      <Modal title="Book a lesson" open={booking} onClose={() => setBooking(false)} wide>
        <div className="space-y-3">
          <select className="input" value={enrId ?? ""} onChange={(e) => setEnrId(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Select learner / enrollment…</option>
            {(enr.data ?? []).map((e) => <option key={e.id} value={e.id}>{e.student_name} · {e.course} · {e.lessons_remaining} left</option>)}
          </select>
          {enrId && <BookLesson key={enrId} enrollmentId={enrId} allowExtra onBooked={q.reload} />}
        </div>
      </Modal>
    </>
  );
}
