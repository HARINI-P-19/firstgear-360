"use client";
import Link from "next/link";
import { useState } from "react";
import BookLesson from "@/components/BookLesson";
import { LessonDetailModal, ScheduleCalendar } from "@/components/shared";
import { TrackingCard } from "@/components/TrackingCard";
import { Badge, Card, DataState, Empty, Modal, PageHeader } from "@/components/ui";
import { useConfirm } from "@/components/ui/ConfirmDialog";
import { api, fmtDateTime, fmtTime, todayStr } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

export default function MySchedule() {
  const lessons = useApi<any[]>("/lessons?limit=500");
  const ov = useApi<any>("/client/overview");
  const act = useAction({ toastErrors: true });
  const confirm = useConfirm();
  const [mode, setMode] = useState<"day" | "week">("week");
  const [day, setDay] = useState(todayStr());
  const [detail, setDetail] = useState<number | null>(null);
  const [booking, setBooking] = useState(false);
  const now = Date.now();
  const upcoming = (lessons.data ?? []).filter((l) => l.status === "SCHEDULED" && new Date(l.end_at).getTime() > now).sort((a, b) => a.start_at.localeCompare(b.start_at));
  const past = (lessons.data ?? []).filter((l) => !upcoming.includes(l)).sort((a, b) => b.start_at.localeCompare(a.start_at));
  async function cancel(l: any) {
    const reason = await confirm({ title: "Cancel this lesson?", tone: "danger", confirmLabel: "Cancel lesson",
      message: <>Lessons cancelled less than the school’s notice period before the start are counted as used. If you are unwell, use <Link className="link" href="/client/sick-leave">Sick Leave</Link> instead.</>,
      reason: { label: "Reason", placeholder: "e.g. Exam on that day" } });
    if (typeof reason !== "string") return;
    const r = await act.run(() => api(`/lessons/${l.id}/cancel`, { body: { reason } }));
    if (r) { act.setOk((r as any).status === "LATE_CANCELLED" ? "Cancelled late: the lesson counts as used" : "Lesson cancelled and returned to your balance"); lessons.reload(); }
  }
  const enrollmentId = ov.data?.course?.enrollment_id;
  return (
    <div className="space-y-6">
      <PageHeader title="My schedule" subtitle="Your booked lessons, history and live tracking during a lesson."
        actions={enrollmentId ? <button className="btn-primary" onClick={() => setBooking(true)}>Book a lesson</button> : undefined} />
      <TrackingCard />
      <DataState {...lessons}>{() => (
        <>
          <Card title="Upcoming lessons" bodyClass="">
            {upcoming.length ? <ul className="divide-y divide-slate-100">{upcoming.map((l) => (
              <li key={l.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                <div>
                  <div className="font-medium text-navy-900">{fmtDateTime(l.start_at)}–{fmtTime(l.end_at)}</div>
                  <div className="text-sm text-slate-500">{l.instructor_name} · {l.vehicle_code} {l.vehicle_registration} · {l.pickup_address ? `pickup at ${l.pickup_address}` : "at the school"}</div>
                </div>
                <div className="flex gap-2">
                  <button className="btn-ghost btn-sm" onClick={() => setDetail(l.id)}>Details</button>
                  <Link className="btn-secondary btn-sm" href="/client/sick-leave">Report sick</Link>
                  <button className="btn-secondary btn-sm text-rose-700" disabled={act.busy || new Date(l.start_at).getTime() <= now} onClick={() => cancel(l)}>Cancel</button>
                </div>
              </li>))}</ul> : <Empty text="No upcoming lessons." action={enrollmentId ? <button className="btn-secondary btn-sm" onClick={() => setBooking(true)}>Book a lesson</button> : undefined} />}
          </Card>
          <Card bodyClass=""><ScheduleCalendar lessons={lessons.data ?? []} mode={mode} onMode={setMode} day={day} onDay={setDay} onPick={(l) => setDetail(l.id)} /></Card>
          <Card title="Lesson history" bodyClass="">
            {past.length ? <ul className="divide-y divide-slate-100">{past.slice(0, 40).map((l) => (
              <li key={l.id} className="flex items-center justify-between gap-3 px-5 py-2.5 text-sm">
                <span>{fmtDateTime(l.start_at)} · {l.instructor_name} · {l.vehicle_code}</span>
                <span className="flex items-center gap-2"><Badge value={l.status} /><button className="btn-ghost btn-sm" onClick={() => setDetail(l.id)}>Feedback</button></span>
              </li>))}</ul> : <Empty text="Completed lessons will appear here." />}
          </Card>
        </>
      )}</DataState>
      <LessonDetailModal lessonId={detail} onClose={() => setDetail(null)} />
      <Modal title="Book a lesson" open={booking} onClose={() => setBooking(false)} wide>
        {enrollmentId && <BookLesson enrollmentId={enrollmentId} onBooked={() => { setBooking(false); lessons.reload(); }} />}
      </Modal>
    </div>
  );
}
