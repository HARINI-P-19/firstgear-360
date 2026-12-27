"use client";
import { BookOpen, CalendarCheck, CalendarClock, Wallet } from "lucide-react";
import Link from "next/link";
import { useAuth } from "@/components/auth";
import { TrackingCard } from "@/components/TrackingCard";
import { InstructorCard, VehicleCard } from "@/components/shared";
import { Avatar, Card, DataState, DemoBadge, Empty, PageHeader, ProgressBar, Stat } from "@/components/ui";
import { ago, fileUrl, fmtDateTime, fmtTime, money } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export default function ClientOverview() {
  const { user } = useAuth();
  const q = useApi<any>("/client/overview");
  return (
    <DataState {...q}>{(d) => {
      const c = d.course;
      return (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-4">
            <Avatar name={d.student.full_name} src={d.student.photo_document_id ? fileUrl(`/documents/${d.student.photo_document_id}/file`) : null} size={56} />
            <div className="flex-1"><PageHeader title={`Welcome, ${d.student.full_name.split(" ")[0]}`} subtitle={`Student ID ${d.student.student_code}${c ? ` · ${c.course_name}` : ""}`} badge={<DemoBadge show={d.student.is_demo} />} /></div>
          </div>
          {d.reminders.length > 0 && (
            <div className="space-y-2">{d.reminders.map((r: any) => (
              <div key={r.text} className="flex items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-900">
                <span>{r.text}</span>
                {r.kind === "SLOT_OFFER" && <Link href="/client/sick-leave" className="link">View offers</Link>}
                {r.kind === "DOCUMENTS" && <Link href="/client/documents" className="link">Upload</Link>}
              </div>))}
            </div>
          )}
          {c ? (
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              <Stat label="Lessons completed" value={c.lessons_completed} hint={`of ${c.lessons_total}`} icon={CalendarCheck} tone="good" />
              <Stat label="Lessons remaining" value={c.lessons_remaining} hint={`${c.lessons_scheduled} booked`} icon={BookOpen} />
              <Stat label="Next lesson" value={d.next_lesson ? fmtTime(d.next_lesson.start_at) : "—"} hint={d.next_lesson ? fmtDateTime(d.next_lesson.start_at) : "Book one in My Schedule"} icon={CalendarClock} tone="brand" href="/client/schedule" />
              <Stat label="Balance due" value={money(c.balance_due)} tone={Number(c.balance_due) > 0 ? "warn" : "good"} icon={Wallet} />
            </div>
          ) : <Card><Empty text="You are not enrolled in a course yet." action={<Link href="/client/course" className="btn-primary btn-sm">Choose a course</Link>} /></Card>}
          {c && <Card><ProgressBar value={c.progress_pct} label={`Course progress: ${c.course_name}`} /></Card>}
          <TrackingCard />
          <div className="grid gap-6 lg:grid-cols-3">
            <Card title="Next lesson">
              {d.next_lesson ? (
                <div className="space-y-1 text-sm">
                  <div className="text-lg font-semibold text-navy-900">{fmtDateTime(d.next_lesson.start_at)}</div>
                  <div className="text-slate-600">{d.next_lesson.instructor_name} · {d.next_lesson.vehicle_code}</div>
                  <div className="text-slate-500">{d.next_lesson.pickup_address ? `Pickup: ${d.next_lesson.pickup_address}` : "Meet at the school"}</div>
                  <Link href="/client/schedule" className="link mt-2 inline-block text-sm">Open schedule</Link>
                </div>
              ) : <Empty text="No lesson booked." action={<Link className="btn-secondary btn-sm" href="/client/schedule">Book a lesson</Link>} />}
            </Card>
            <InstructorCard i={d.instructor} title="Your instructor" />
            <VehicleCard v={d.vehicle} title="Allocated vehicle" />
          </div>
          <Card title="Latest notifications" actions={<Link className="text-xs font-medium text-brand-700 hover:underline" href="/client/notifications">All ({d.unread_notifications} unread)</Link>}>
            {d.latest_notifications.length ? <ul className="divide-y divide-slate-100">{d.latest_notifications.map((n: any) => (
              <li key={n.id} className="py-2 text-sm"><div className="font-medium text-slate-800">{n.title}</div><div className="text-slate-500">{n.body} · {ago(n.created_at)}</div></li>))}</ul>
              : <Empty text="No notifications yet." />}
          </Card>
          <p className="text-xs text-slate-400">Signed in as {user?.email}</p>
        </div>
      );
    }}</DataState>
  );
}
