"use client";
import { useState } from "react";
import EnrollmentCard from "@/components/EnrollmentCard";
import { Badge, Card, DataState, Empty, ErrorBox, Field, Modal, PageHeader } from "@/components/ui";
import { api, fmtDate, label, money } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

export default function CourseRegistration() {
  const q = useApi<any>("/client/courses");
  const act = useAction();
  const [pick, setPick] = useState<any>(null);
  const [note, setNote] = useState("");
  async function request() {
    const r = await act.run(() => api("/client/course-requests", { body: { course_id: pick.id, note: note.trim() || null } }),
      `Request sent for ${pick.name}. The office will contact you to confirm and take payment.`);
    if (r) { setPick(null); setNote(""); q.reload(); }
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Course registration" subtitle="Your enrolments, payments and the courses on offer." />
      <DataState {...q}>{(d) => (
        <>
          <div className="space-y-4">
            {d.enrollments.length ? d.enrollments.map((e: any) => <EnrollmentCard key={e.id} e={e} office={false} onChange={q.reload} />)
              : <Card><Empty text="You have no enrolments yet. Choose a course below." /></Card>}
          </div>
          {d.pending_requests.length > 0 && (
            <Card title="Requests with the office">{d.pending_requests.map((r: any) => (
              <div key={r.id} className="flex items-center justify-between py-1 text-sm"><span>{d.catalog.find((c: any) => c.id === r.course_id)?.name ?? "Course"} · sent {fmtDate(r.created_at)}</span><Badge value={r.status} /></div>))}</Card>
          )}
          <div>
            <h2 className="mb-3 text-sm font-semibold text-navy-900">Courses</h2>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              {d.catalog.map((c: any) => {
                const mine = d.enrollments.some((e: any) => e.course_id === c.id && e.status === "ACTIVE");
                return (
                  <div key={c.id} className="card flex flex-col p-5">
                    <div className="text-xs font-semibold uppercase tracking-wide text-brand-700">{label(c.vehicle_type)}</div>
                    <div className="mt-1 font-semibold text-navy-900">{c.name}</div>
                    <div className="mt-2 text-2xl font-semibold text-navy-900">{money(c.price)}{c.per_lesson_price && <span className="text-sm font-normal text-slate-500"> / lesson</span>}</div>
                    <ul className="mt-3 flex-1 space-y-1 text-sm text-slate-600">
                      <li>{c.lesson_count} lessons of {c.lesson_minutes} min</li>
                      {c.includes_licence && <li>Learner’s and driving licence assistance</li>}
                      {c.description && <li className="text-slate-500">{c.description}</li>}
                    </ul>
                    <button className="btn-secondary mt-4" disabled={mine} onClick={() => setPick(c)}>{mine ? "Enrolled" : "Request enrolment"}</button>
                  </div>
                );
              })}
            </div>
          </div>
        </>
      )}</DataState>
      <Modal title={`Request ${pick?.name ?? ""}`} open={!!pick} onClose={() => setPick(null)}>
        <div className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <p className="text-sm text-slate-600">The office confirms your enrolment and takes payment. Nothing is charged now.</p>
          <Field label="Message for the office (optional)"><input className="input" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Weekday mornings suit me" /></Field>
          <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => setPick(null)}>Cancel</button><button className="btn-primary" disabled={act.busy} onClick={request}>Send request</button></div>
        </div>
      </Modal>
    </div>
  );
}
