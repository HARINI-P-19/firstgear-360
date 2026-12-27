"use client";
import { Bell, CalendarCheck, CalendarClock, ClipboardList, Users } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { CloseLessonModal } from "@/components/shared";
import { Badge, Card, DataState, DemoBadge, Empty, PageHeader, ScoreBar, Stat } from "@/components/ui";
import { fmtDate, fmtTime } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export default function InstructorOverview() {
  const q = useApi<any>("/instructor/overview", [], 60000);
  const [closing, setClosing] = useState<any>(null);
  return (
    <DataState {...q}>{(d) => (
      <div className="space-y-6">
        <PageHeader title={`Good day, ${d.instructor.full_name.split(" ")[0]}`} badge={<DemoBadge show={d.instructor.is_demo} />}
          subtitle={`Shift ${String(d.instructor.shift_start).slice(0, 5)}–${String(d.instructor.shift_end).slice(0, 5)}${d.instructor.is_available ? "" : " · marked unavailable"}`} />
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
          <Stat label="My students" value={d.assigned_students} icon={Users} href="/instructor/students" />
          <Stat label="Today's lessons" value={d.lessons_today.length} icon={CalendarClock} tone="brand" href="/instructor/schedule" />
          <Stat label="Upcoming" value={d.upcoming_lessons} icon={CalendarCheck} />
          <Stat label="Pending assessments" value={d.pending_assessments} hint={d.due_for_closing ? `${d.due_for_closing} lesson(s) to close` : undefined} icon={ClipboardList} tone={d.pending_assessments || d.due_for_closing ? "warn" : "good"} href="/instructor/assessment" />
          <Stat label="Unread notifications" value={d.unread_notifications} icon={Bell} href="/instructor/notifications" />
        </div>
        <div className="grid gap-6 lg:grid-cols-3">
          <Card title="Today" className="lg:col-span-2" bodyClass="">
            {d.lessons_today.length ? <ul className="divide-y divide-slate-100">{d.lessons_today.map((l: any) => (
              <li key={l.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3">
                <div><div className="font-medium text-navy-900">{fmtTime(l.start_at)}–{fmtTime(l.end_at)} · {l.student_name}</div>
                  <div className="text-sm text-slate-500">{l.vehicle_code} · {l.pickup_address ? `Pickup: ${l.pickup_address}` : "At the school"}{l.allocation_source === "REALLOCATION" ? " · substitution" : ""}</div></div>
                <div className="flex items-center gap-2"><Badge value={l.status} />
                  {l.status === "SCHEDULED" && new Date(l.start_at).getTime() <= Date.now() + 15 * 60000 && <button className="btn-primary btn-sm" onClick={() => setClosing(l)}>Close lesson</button>}</div>
              </li>))}</ul> : <Empty text="No lessons today." />}
          </Card>
          <div className="space-y-6">
            <Card title="Assigned vehicle">
              {d.vehicles.length ? d.vehicles.map((v: any) => (
                <div key={v.id} className="mb-3 last:mb-0">
                  <div className="flex items-center justify-between"><span className="font-medium text-navy-900">{v.registration_no}</span><Badge value={v.display_status ?? v.health_status} /></div>
                  <div className="text-xs text-slate-500">{v.make_model} · fuel {v.fuel_level_pct ?? "—"}%</div>
                  <div className="mt-1"><ScoreBar value={v.health} /></div>
                </div>)) : <Empty text="No vehicle permanently assigned. Lesson vehicles are listed under Vehicle Allocation." />}
              <Link href="/instructor/vehicle-condition" className="link text-sm">Inspect a vehicle</Link>
            </Card>
            <Card title="Leave & substitution">
              {d.leave.length === 0 && !d.substitution_lessons ? <Empty text="Nothing planned." /> : (
                <div className="space-y-2 text-sm">
                  {d.leave.map((r: any) => <div key={r.id} className="flex justify-between"><span>{fmtDate(r.start_date)}–{fmtDate(r.end_date)} · {r.reason}</span><Badge value={r.status} /></div>)}
                  {d.substitution_lessons > 0 && <div>Covering {d.substitution_lessons} lesson(s) for colleagues. <Link className="link" href="/instructor/leave">See them</Link></div>}
                </div>
              )}
            </Card>
          </div>
        </div>
        <CloseLessonModal lesson={closing} onClose={() => setClosing(null)} onDone={q.reload} />
      </div>
    )}</DataState>
  );
}
