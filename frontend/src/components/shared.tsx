"use client";
import { Car, Fuel, IdCard, Phone, Timer, UserRound } from "lucide-react";
import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";
import { addDays, api, fmtDate, fmtDateTime, fmtDay, fmtTime, label, localDay, localHour, money, todayStr } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, Card, DataState, Empty, ErrorBox, Field, KeyValue, Modal, ScoreBar } from "./ui";
import { useConfirm } from "./ui/ConfirmDialog";

// ------------------------------------------------------------------ cards
export function InstructorCard({ i, title = "Instructor", footer }: { i: any; title?: string; footer?: ReactNode }) {
  if (!i) return <Card title={title}><Empty text="No instructor assigned yet. The office will assign one." icon={UserRound} /></Card>;
  return (
    <Card title={title} actions={i.assigned ? <Badge value="ASSIGNED" text="Your instructor" /> : null}>
      <div className="flex items-start gap-3">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-navy-50 text-navy-700"><UserRound className="h-5 w-5" /></div>
        <div className="min-w-0 flex-1">
          <div className="font-semibold text-navy-900">{i.full_name}</div>
          <div className="mt-2 space-y-1 text-sm text-slate-600">
            {i.phone && <div className="flex items-center gap-2"><Phone className="h-3.5 w-3.5 text-slate-400" /><a className="link" href={`tel:${i.phone}`}>{i.phone}</a></div>}
            <div className="flex items-center gap-2"><IdCard className="h-3.5 w-3.5 text-slate-400" />Licence {i.licence_no_masked ?? "not on file"}</div>
            {i.experience_years != null && <div className="flex items-center gap-2"><Timer className="h-3.5 w-3.5 text-slate-400" />{i.experience_years} years’ experience</div>}
            <div className="text-xs text-slate-500">Works {String(i.shift_start).slice(0, 5)}–{String(i.shift_end).slice(0, 5)} · {i.is_available ? "Available" : "Currently unavailable"}</div>
          </div>
        </div>
      </div>
      {footer}
    </Card>
  );
}

export function VehicleCard({ v, title = "Vehicle", extra }: { v: any; title?: string; extra?: ReactNode }) {
  if (!v) return <Card title={title}><Empty text="A vehicle is allocated when your next lesson is booked." icon={Car} /></Card>;
  return (
    <Card title={title} actions={<Badge value={v.status ?? v.display_status ?? "AVAILABLE"} />}>
      <div className="flex items-start gap-3">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700"><Car className="h-5 w-5" /></div>
        <div className="flex-1">
          <div className="font-semibold text-navy-900">{v.registration_no}</div>
          <div className="text-sm text-slate-500">{v.make_model} · {v.code}</div>
          <div className="mt-3"><KeyValue items={[["Type", label(v.vehicle_type)], ["Transmission", label(v.transmission)],
            ...(v.fuel_level_pct != null ? [["Fuel", <span key="f" className="inline-flex items-center gap-1"><Fuel className="h-3.5 w-3.5" />{v.fuel_level_pct}%</span>] as [string, ReactNode]] : []),
            ...(v.next_lesson_at ? [["Next lesson", fmtDateTime(v.next_lesson_at)] as [string, ReactNode]] : [])]} /></div>
        </div>
      </div>
      {extra}
    </Card>
  );
}

export function StudentCard({ s, href }: { s: any; href?: string }) {
  const body = (
    <div className="card p-4 transition hover:border-slate-300">
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0"><div className="truncate font-medium text-navy-900">{s.full_name}</div><div className="text-xs text-slate-500">{s.student_code} · {s.course ?? "No active course"}</div></div>
        {s.has_accessibility_support && <Badge value="VERIFIED" text="Support plan" />}
      </div>
      <div className="mt-3 grid grid-cols-3 gap-2 text-center text-xs">
        <div><div className="text-lg font-semibold text-navy-900">{s.lessons_completed}</div><div className="text-slate-500">Done</div></div>
        <div><div className="text-lg font-semibold text-navy-900">{s.lessons_remaining}</div><div className="text-slate-500">Left</div></div>
        <div><div className="text-lg font-semibold text-navy-900">{s.avg_skill_score ?? "—"}</div><div className="text-slate-500">Avg skill</div></div>
      </div>
    </div>
  );
  return href ? <Link href={href}>{body}</Link> : body;
}

export function PaymentSummary({ billed, paid, balance }: { billed: any; paid: any; balance: any }) {
  return (
    <KeyValue cols={3} items={[["Course fee & extras", money(billed)], ["Paid", money(paid)],
      ["Balance due", <span key="b" className={Number(balance) > 0 ? "text-amber-700" : "text-emerald-700"}>{money(balance)}</span>]]} />
  );
}

// ------------------------------------------------------------------ calendar
export function ScheduleCalendar({ lessons, mode, day, onDay, onPick, onMode }: {
  lessons: any[]; mode: "day" | "week"; day: string; onDay: (d: string) => void; onPick?: (l: any) => void; onMode: (m: "day" | "week") => void;
}) {
  const days = mode === "day" ? [day] : Array.from({ length: 7 }, (_, k) => addDays(day, k));
  const hours = Array.from({ length: 14 }, (_, k) => 6 + k);
  const byDay = useMemo(() => {
    const m: Record<string, any[]> = {};
    for (const l of lessons) (m[localDay(l.start_at)] ??= []).push(l);
    return m;
  }, [lessons]);
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
        <div className="flex items-center gap-1">
          <button className="btn-secondary btn-sm" onClick={() => onDay(addDays(day, mode === "day" ? -1 : -7))} aria-label="Previous">‹</button>
          <button className="btn-secondary btn-sm" onClick={() => onDay(todayStr())}>Today</button>
          <button className="btn-secondary btn-sm" onClick={() => onDay(addDays(day, mode === "day" ? 1 : 7))} aria-label="Next">›</button>
          <input type="date" className="input ml-2 w-auto py-1 text-sm" value={day} onChange={(e) => e.target.value && onDay(e.target.value)} aria-label="Date" />
        </div>
        <div className="inline-flex rounded-lg border border-slate-200 p-0.5">
          {(["day", "week"] as const).map((m) => <button key={m} onClick={() => onMode(m)} className={`rounded-md px-3 py-1 text-xs font-medium ${mode === m ? "bg-navy-900 text-white" : "text-slate-600"}`}>{m === "day" ? "Day" : "Week"}</button>)}
        </div>
      </div>
      <div className="overflow-x-auto">
        <div className="grid min-w-[640px]" style={{ gridTemplateColumns: `56px repeat(${days.length}, minmax(0, 1fr))` }}>
          <div />
          {days.map((d) => <div key={d} className={`border-b border-l border-slate-100 px-2 py-2 text-xs font-semibold ${d === todayStr() ? "text-brand-700" : "text-slate-600"}`}>{fmtDay(d)}</div>)}
          {hours.map((h) => (
            <div key={h} className="contents">
              <div className="border-b border-slate-50 px-2 py-1 text-right text-[11px] text-slate-400">{String(h).padStart(2, "0")}:00</div>
              {days.map((d) => (
                <div key={d + h} className="min-h-[52px] space-y-1 border-b border-l border-slate-100 p-1">
                  {(byDay[d] ?? []).filter((l) => localHour(l.start_at) === h).map((l) => (
                    <button key={l.id} onClick={() => onPick?.(l)} className={`block w-full rounded-md border px-1.5 py-1 text-left text-[11px] leading-tight transition hover:shadow-card
                      ${l.status === "COMPLETED" ? "border-emerald-200 bg-emerald-50" : l.status === "SCHEDULED" ? "border-brand-200 bg-brand-50" : "border-slate-200 bg-slate-50 text-slate-500 line-through"}`}>
                      <div className="font-semibold text-navy-900">{fmtTime(l.start_at)} {l.student_name}</div>
                      <div className="text-slate-500">{l.vehicle_code}{l.pickup_address ? " · pickup" : ""}</div>
                    </button>
                  ))}
                </div>
              ))}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ lessons
export function LessonDetailModal({ lessonId, onClose }: { lessonId: number | null; onClose: () => void }) {
  const q = useApi<any>(lessonId ? `/lessons/${lessonId}` : null, [lessonId]);
  return (
    <Modal title="Lesson details" open={!!lessonId} onClose={onClose} wide>
      <DataState {...q}>{(d) => (
        <div className="space-y-4 text-sm">
          <KeyValue items={[["When", `${fmtDateTime(d.lesson.start_at)}–${fmtTime(d.lesson.end_at)}`], ["Status", <Badge key="s" value={d.lesson.status} />],
            ["Learner", d.lesson.student_name], ["Instructor", d.lesson.instructor_name], ["Vehicle", `${d.lesson.vehicle_code} · ${d.lesson.vehicle_registration}`],
            ["Pickup", d.lesson.pickup_address ?? "At the school"], ...(d.lesson.cancel_reason ? [["Cancellation", d.lesson.cancel_reason] as [string, ReactNode]] : []),
            ...(d.attendance?.km_driven ? [["Distance", `${d.attendance.km_driven} km`] as [string, ReactNode]] : [])]} />
          {d.feedback && (
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="font-medium text-navy-900">Instructor feedback</div>
              <p className="mt-1">{d.feedback.summary}</p>
              {d.feedback.observations && <p className="mt-1"><span className="text-slate-500">Observations:</span> {d.feedback.observations}</p>}
              {d.feedback.weaknesses && <p className="mt-1"><span className="text-slate-500">To improve:</span> {d.feedback.weaknesses}</p>}
              {d.feedback.recommended_practice && <p className="mt-1"><span className="text-slate-500">Recommended practice:</span> {d.feedback.recommended_practice}</p>}
            </div>
          )}
          {d.skills.length > 0 && <div className="space-y-1">{d.skills.map((s: any) => <div key={s.skill} className="flex items-center justify-between"><span>{label(s.skill)}</span><ScoreBar value={s.score} /></div>)}</div>}
          {!d.feedback && !d.skills.length && d.lesson.status === "COMPLETED" && <p className="text-slate-400">No feedback recorded for this lesson.</p>}
        </div>
      )}</DataState>
    </Modal>
  );
}

const SKILLS = ["STEERING", "CLUTCH_CONTROL", "BRAKING", "HILL_START", "REVERSE_PARKING", "PARALLEL_PARKING", "LANE_DISCIPLINE", "TRAFFIC_AWARENESS", "ROAD_SIGNS", "JUNCTION_HANDLING"];

/** Closes a lesson: attendance, distance, structured feedback and skill scores in one transaction. */
export function CloseLessonModal({ lesson, onClose, onDone }: { lesson: any | null; onClose: () => void; onDone: () => void }) {
  const act = useAction();
  const [attended, setAttended] = useState(true);
  const [km, setKm] = useState("");
  const [fb, setFb] = useState({ summary: "", observations: "", weaknesses: "", recommended_practice: "" });
  const [scores, setScores] = useState<Record<string, string>>({});
  async function save() {
    const skills = Object.entries(scores).filter(([, v]) => v !== "").map(([skill, v]) => ({ skill, score: Number(v) }));
    if (skills.some((s) => isNaN(s.score) || s.score < 0 || s.score > 100)) return act.setError("Scores must be between 0 and 100");
    const body: any = { attended, km_driven: km ? Number(km) : null, skills: attended ? skills : [] };
    for (const [k, v] of Object.entries(fb)) body[k] = v.trim() || null;
    const r = await act.run(() => api(`/lessons/${lesson.id}/attendance`, { body }), attended ? "Lesson completed and feedback saved" : "Marked as no-show");
    if (r) { onDone(); onClose(); setScores({}); setFb({ summary: "", observations: "", weaknesses: "", recommended_practice: "" }); setKm(""); }
  }
  return (
    <Modal title={lesson ? `Close lesson: ${lesson.student_name}, ${fmtDateTime(lesson.start_at)}` : ""} open={!!lesson} onClose={onClose} wide>
      <div className="space-y-4">
        {act.error && <ErrorBox error={act.error} />}
        <div className="flex gap-4">
          <label className="flex items-center gap-2 text-sm"><input type="radio" checked={attended} onChange={() => setAttended(true)} className="accent-brand-600" />Attended</label>
          <label className="flex items-center gap-2 text-sm"><input type="radio" checked={!attended} onChange={() => setAttended(false)} className="accent-brand-600" />No-show</label>
        </div>
        {attended && <>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Distance driven (km)"><input className="input" type="number" min={0} max={300} value={km} onChange={(e) => setKm(e.target.value)} /></Field>
            <Field label="Lesson feedback (learner sees this)"><input className="input" value={fb.summary} maxLength={2000} onChange={(e) => setFb({ ...fb, summary: e.target.value })} /></Field>
            <Field label="Driving observations"><textarea className="input" rows={2} value={fb.observations} onChange={(e) => setFb({ ...fb, observations: e.target.value })} /></Field>
            <Field label="Weaknesses / improvement notes"><textarea className="input" rows={2} value={fb.weaknesses} onChange={(e) => setFb({ ...fb, weaknesses: e.target.value })} /></Field>
            <Field label="Recommended practice" className="sm:col-span-2"><input className="input" value={fb.recommended_practice} onChange={(e) => setFb({ ...fb, recommended_practice: e.target.value })} /></Field>
          </div>
          <div>
            <div className="label">Skill scores (0–100, leave blank if not observed)</div>
            <div className="grid gap-2 sm:grid-cols-2">
              {SKILLS.map((s) => <label key={s} className="flex items-center justify-between gap-2 text-sm"><span>{label(s)}</span>
                <input className="input !w-20 py-1" type="number" min={0} max={100} value={scores[s] ?? ""} onChange={(e) => setScores({ ...scores, [s]: e.target.value })} /></label>)}
            </div>
          </div>
        </>}
        <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={act.busy} onClick={save}>Save and close lesson</button></div>
      </div>
    </Modal>
  );
}

// ------------------------------------------------------------------ leave
export function SickLeaveForm({ lessons, onDone, who = "me" }: { lessons: any[]; onDone: () => void; who?: "me" | "learner" }) {
  const act = useAction();
  const [lessonId, setLessonId] = useState("");
  const [reason, setReason] = useState("");
  const [details, setDetails] = useState("");
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!lessonId) return act.setError("Choose the lesson");
    if (reason.trim().length < 3) return act.setError("Give a short reason");
    const r = await act.run(() => api("/leave/sick", { body: { lesson_id: Number(lessonId), reason: reason.trim(), details: details.trim() || null } }),
      who === "me" ? "Sick leave submitted. The office will confirm it." : "Absence reported. The learner and office are notified.");
    if (r) { setLessonId(""); setReason(""); setDetails(""); onDone(); }
  }
  if (!lessons.length) return <Empty text="There are no upcoming lessons to report sick leave for." />;
  return (
    <form onSubmit={submit} className="space-y-3">
      {act.error && <ErrorBox error={act.error} />}
      <Field label="Lesson"><select className="input" value={lessonId} onChange={(e) => setLessonId(e.target.value)}>
        <option value="">Choose a lesson…</option>
        {lessons.map((l) => <option key={l.id} value={l.id}>{fmtDateTime(l.start_at)} · {who === "me" ? l.instructor_name : l.student_name} · {l.vehicle_code}</option>)}
      </select></Field>
      <Field label="Reason"><input className="input" value={reason} maxLength={200} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Fever" /></Field>
      <Field label="More information (optional)" hint="Do not include medical records; the office may ask for a note if needed."><textarea className="input" rows={2} value={details} maxLength={1000} onChange={(e) => setDetails(e.target.value)} /></Field>
      <button className="btn-primary" disabled={act.busy}>{who === "me" ? "Submit sick leave" : "Report absence"}</button>
    </form>
  );
}

export function OffersList({ offers, onChange, office = false }: { offers: any[]; onChange: () => void; office?: boolean }) {
  const act = useAction({ toastErrors: true });
  const open = offers.filter((o) => o.status === "OPEN");
  if (!open.length) return <Empty text={office ? "No open offers." : "No replacement slots on offer right now. We will notify you when one frees up."} />;
  return (
    <div className="space-y-2">
      {open.map((o) => (
        <div key={o.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-brand-200 bg-brand-50/50 p-3">
          <div>
            <div className="font-medium text-navy-900">{fmtDateTime(o.start_at)}–{fmtTime(o.end_at)}</div>
            <div className="text-xs text-slate-600">{office ? `${o.student_name} (priority ${o.priority}) · ` : ""}{o.instructor_name} · {o.vehicle_code} · answer by {fmtDateTime(o.expires_at)}</div>
          </div>
          <div className="flex gap-2">
            <button className="btn-success btn-sm" disabled={act.busy} onClick={async () => { if (await act.run(() => api(`/leave/offers/${o.id}/accept`, { method: "POST" }), "Slot booked")) onChange(); }}>Accept</button>
            <button className="btn-secondary btn-sm" disabled={act.busy} onClick={async () => { if (await act.run(() => api(`/leave/offers/${o.id}/decline`, { method: "POST" }), "Offer declined")) onChange(); }}>Decline</button>
          </div>
        </div>
      ))}
    </div>
  );
}

export function LeaveRequestForm({ instructors, onDone }: { instructors?: any[]; onDone: () => void }) {
  const act = useAction();
  const [f, setF] = useState({ instructor_id: "", start_date: todayStr(1), end_date: todayStr(1), reason: "", details: "" });
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (instructors && !f.instructor_id) return act.setError("Choose the instructor");
    if (f.end_date < f.start_date) return act.setError("End date must be on or after the start date");
    if (f.reason.trim().length < 3) return act.setError("Give a short reason");
    const body = { start_date: f.start_date, end_date: f.end_date, reason: f.reason.trim(), details: f.details.trim() || null,
      instructor_id: instructors ? Number(f.instructor_id) : null };
    const r = await act.run(() => api("/leave/instructor", { body }), "Leave request sent to management");
    if (r) { setF({ ...f, reason: "", details: "" }); onDone(); }
  }
  return (
    <form onSubmit={submit} className="space-y-3">
      {act.error && <ErrorBox error={act.error} />}
      {instructors && <Field label="Instructor"><select className="input" value={f.instructor_id} onChange={(e) => setF({ ...f, instructor_id: e.target.value })}>
        <option value="">Choose…</option>{instructors.map((i) => <option key={i.id} value={i.id}>{i.full_name}</option>)}</select></Field>}
      <div className="grid grid-cols-2 gap-3">
        <Field label="From"><input type="date" className="input" min={todayStr()} value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></Field>
        <Field label="To"><input type="date" className="input" min={f.start_date} value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} /></Field>
      </div>
      <Field label="Reason"><input className="input" maxLength={200} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} placeholder="e.g. Sick leave" /></Field>
      <Field label="More information (optional)"><textarea className="input" rows={2} maxLength={1000} value={f.details} onChange={(e) => setF({ ...f, details: e.target.value })} /></Field>
      <button className="btn-primary" disabled={act.busy}>Request leave</button>
    </form>
  );
}

/** Substitution proposals from CP-SAT. Nothing changes until management applies one. */
export function SubstitutionPanel() {
  const q = useApi<any[]>("/substitution/proposals");
  const act = useAction({ toastErrors: true });
  const confirm = useConfirm();
  async function decide(p: any, action: "apply" | "discard") {
    const ok = await confirm(action === "apply"
      ? { title: "Apply this substitution?", message: `${p.changes.length} lesson(s) will move. Learners and both instructors are notified.${p.unresolved.length ? ` ${p.unresolved.length} lesson(s) still need manual handling.` : ""}`, confirmLabel: "Apply" }
      : { title: "Discard this proposal?", message: "The affected lessons stay as they are.", confirmLabel: "Discard", tone: "danger" });
    if (!ok) return;
    if (await act.run(() => api(`/substitution/proposals/${p.id}/${action}`, { method: "POST" }), action === "apply" ? "Substitution applied" : "Proposal discarded")) q.reload();
  }
  return (
    <DataState {...q} empty={(d) => (d.length ? null : "No substitution proposals. They appear when instructor leave is approved, an instructor is unavailable, or a vehicle is blocked.")}>
      {(rows) => (
        <div className="space-y-4">
          {rows.map((p) => (
            <Card key={p.id} title={`#${p.id} · ${p.trigger}`} subtitle={fmtDateTime(p.created_at)} actions={<div className="flex items-center gap-2"><Badge value={p.status} />
              {p.status === "PROPOSED" && <><button className="btn-primary btn-sm" disabled={act.busy} onClick={() => decide(p, "apply")}>Apply</button>
                <button className="btn-secondary btn-sm" disabled={act.busy} onClick={() => decide(p, "discard")}>Discard</button></>}</div>}>
              {p.changes.length > 0 && (
                <div className="overflow-x-auto"><table className="min-w-full text-sm"><thead><tr><th className="th">Learner</th><th className="th">From</th><th className="th">To</th><th className="th">Shift</th></tr></thead>
                  <tbody>{p.changes.map((c: any) => (
                    <tr key={c.lesson_id} className="border-t border-slate-100"><td className="td">{c.student_name}</td>
                      <td className="td text-xs">{fmtDateTime(c.from.start_at)} · {c.from.instructor_name} · {c.from.vehicle_code}</td>
                      <td className="td text-xs font-medium">{fmtDateTime(c.to.start_at)} · {c.to.instructor_name} · {c.to.vehicle_code}</td>
                      <td className="td text-xs">{c.time_shift_minutes ? `${c.time_shift_minutes > 0 ? "+" : ""}${c.time_shift_minutes} min` : "same time"}</td></tr>))}</tbody></table></div>
              )}
              {p.unresolved.length > 0 && <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
                <div className="font-medium">No substitute found for {p.unresolved.length} lesson(s)</div>
                {p.unresolved.map((u: any) => <div key={u.lesson_id} className="text-xs">{u.student_name} {fmtDateTime(u.start_at)}: {u.reasons.slice(0, 2).join("; ")}</div>)}
              </div>}
              {!p.changes.length && !p.unresolved.length && <p className="text-sm text-slate-400">No lessons were affected.</p>}
            </Card>
          ))}
        </div>
      )}
    </DataState>
  );
}

// ------------------------------------------------------------------ notifications & profile
export function NotificationsView() {
  const q = useApi<any[]>("/notifications?limit=200");
  const act = useAction({ toastErrors: true });
  const [unreadOnly, setUnreadOnly] = useState(false);
  const rows = (q.data ?? []).filter((n) => !unreadOnly || !n.read);
  return (
    <Card title="Notifications" actions={<div className="flex items-center gap-3">
      <label className="flex items-center gap-1.5 text-xs text-slate-600"><input type="checkbox" className="accent-brand-600" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} />Unread only</label>
      <button className="btn-secondary btn-sm" onClick={async () => { if (await act.run(() => api("/notifications/read-all", { method: "POST" }), "All marked as read")) q.reload(); }}>Mark all read</button></div>} bodyClass="">
      <DataState {...q}>{() => rows.length === 0 ? <Empty text="No notifications." /> : (
        <ul className="divide-y divide-slate-100">
          {rows.map((n) => (
            <li key={n.id} className={`flex items-start justify-between gap-3 px-5 py-3 ${n.read ? "" : "bg-brand-50/40"}`}>
              <div className="min-w-0"><div className="text-sm font-medium text-slate-800">{n.title}</div><div className="text-sm text-slate-600">{n.body}</div><div className="mt-0.5 text-xs text-slate-400">{fmtDateTime(n.created_at)}</div></div>
              {!n.read && <button className="btn-ghost btn-sm shrink-0" onClick={async () => { await api(`/notifications/${n.id}/read`, { method: "POST" }); q.reload(); }}>Mark read</button>}
            </li>
          ))}
        </ul>
      )}</DataState>
    </Card>
  );
}

export function PasswordCard() {
  const act = useAction();
  const [f, setF] = useState({ current_password: "", new_password: "", confirm: "" });
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (f.new_password.length < 8) return act.setError("New password must be at least 8 characters");
    if (f.new_password !== f.confirm) return act.setError("The new passwords do not match");
    const r = await act.run(() => api("/auth/change-password", { body: { current_password: f.current_password, new_password: f.new_password } }).then(() => true),
      "Password changed. Other devices have been signed out.");
    if (r) setF({ current_password: "", new_password: "", confirm: "" });
  }
  return (
    <Card title="Password & security">
      <form onSubmit={submit} className="space-y-3">
        {act.error && <ErrorBox error={act.error} />}
        <Field label="Current password"><input className="input" type="password" autoComplete="current-password" value={f.current_password} onChange={(e) => setF({ ...f, current_password: e.target.value })} /></Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="New password" hint="At least 8 characters"><input className="input" type="password" autoComplete="new-password" value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.target.value })} /></Field>
          <Field label="Repeat new password"><input className="input" type="password" autoComplete="new-password" value={f.confirm} onChange={(e) => setF({ ...f, confirm: e.target.value })} /></Field>
        </div>
        <button className="btn-primary" disabled={act.busy}>Change password</button>
      </form>
    </Card>
  );
}

export { fmtDate };
