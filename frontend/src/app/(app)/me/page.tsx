"use client";
import { useState } from "react";
import AccessibilityPanel from "@/components/AccessibilityPanel";
import BookLesson from "@/components/BookLesson";
import SkillsPanel from "@/components/SkillsPanel";
import TestPanel from "@/components/TestPanel";
import { useAuth } from "@/components/auth";
import { Badge, Card, DataState, ErrorBox, PageHeader, Stat, Success, Table } from "@/components/ui";
import { api, fmtDate, fmtTime, money } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

const TABS = ["My course", "Book a lesson", "Progress", "Test status", "Accessibility"] as const;

export default function Me() {
  const { user } = useAuth();
  const q = useApi<any>("/students/me");
  const lessons = useApi<any[]>("/lessons?limit=200");
  const act = useAction();
  const [tab, setTab] = useState<(typeof TABS)[number]>("My course");
  async function cancel(id: number) {
    const reason = window.prompt("Reason for cancelling? Cancelling less than 3 hours before the lesson counts it as used.");
    if (!reason || reason.trim().length < 3) return;
    const r: any = await act.run(() => api(`/lessons/${id}/cancel`, { body: { reason: reason.trim() } }));
    if (r) { act.setOk(r.status === "LATE_CANCELLED" ? "Cancelled late: this lesson counts as used" : "Cancelled: lesson returned to your balance"); lessons.reload(); q.reload(); }
  }
  return (
    <DataState {...q}>
      {(s) => {
        const e = s.enrollments.find((x: any) => x.status === "ACTIVE") ?? s.enrollments[0];
        const upcoming = (lessons.data ?? []).filter((l) => l.status === "SCHEDULED");
        return (
          <>
            <PageHeader title={`Hello, ${s.full_name.split(" ")[0]}`} subtitle={e ? `${e.course_name} · enrolled ${fmtDate(e.enrolled_on)}` : "Not enrolled yet"} />
            {act.error && <div className="mb-4"><ErrorBox error={act.error} /></div>}{act.ok && <div className="mb-4"><Success text={act.ok} /></div>}
            {e && <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
              <Stat label="Lessons remaining" value={e.lessons_remaining} hint={`of ${e.lessons_included + e.extra_lessons_purchased}`} />
              <Stat label="Completed" value={e.lessons_completed} />
              <Stat label="Upcoming" value={upcoming.length} />
              <Stat label="Balance due" value={money(e.balance_due)} tone={Number(e.balance_due) > 0 ? "warn" : "good"} />
            </div>}
            <div className="mb-4 flex gap-1 overflow-x-auto border-b border-slate-200">
              {TABS.map((t) => <button key={t} onClick={() => setTab(t)} className={`border-b-2 px-3 py-2 text-sm ${tab === t ? "border-brand-600 font-medium text-brand-700" : "border-transparent text-slate-500"}`}>{t}</button>)}
            </div>
            {tab === "My course" && (
              <div className="grid gap-6 lg:grid-cols-2">
                <Card title="Upcoming lessons">
                  {upcoming.length ? <Table head={["When", "Instructor", "Vehicle", ""]}>{upcoming.map((l) => <tr key={l.id}><td className="td">{fmtDate(l.start_at)} {fmtTime(l.start_at)}</td><td className="td">{l.instructor_name}</td><td className="td">{l.vehicle_code}</td><td className="td"><button className="btn-secondary !py-1 text-xs" onClick={() => cancel(l.id)}>Cancel</button></td></tr>)}</Table> : <p className="text-sm text-slate-400">No upcoming lessons. Book one in the next tab.</p>}
                </Card>
                <Card title="Payments">
                  {e ? <div className="space-y-1 text-sm"><div>Course fee and extras: {money(e.amount_billed)}</div><div>Paid: {money(e.amount_paid)}</div><div className="font-semibold">Balance: {money(e.balance_due)}</div><p className="mt-2 text-xs text-slate-400">Pay at the office by cash, UPI or card. Receipts appear here.</p></div> : null}
                </Card>
                <Card title="Lesson history" className="lg:col-span-2">
                  <Table head={["Date", "Instructor", "Status"]}>{(lessons.data ?? []).filter((l) => l.status !== "SCHEDULED").reverse().map((l) => <tr key={l.id}><td className="td">{fmtDate(l.start_at)} {fmtTime(l.start_at)}</td><td className="td">{l.instructor_name}</td><td className="td"><Badge value={l.status} /></td></tr>)}</Table>
                </Card>
              </div>
            )}
            {tab === "Book a lesson" && <Card title="Find a free slot">{e && e.lessons_remaining > 0 ? <BookLesson enrollmentId={e.id} onBooked={() => { lessons.reload(); q.reload(); }} /> : <p className="text-sm text-slate-500">No lessons left on your course. Ask the office to add extra lessons.</p>}</Card>}
            {tab === "Progress" && <Card title="My skills"><SkillsPanel studentId={s.id} role={user!.role} /></Card>}
            {tab === "Test status" && <Card title="Driving test"><TestPanel studentId={s.id} role={user!.role} /></Card>}
            {tab === "Accessibility" && <Card title="Accessibility preferences"><AccessibilityPanel studentId={s.id} role={user!.role} /></Card>}
          </>
        );
      }}
    </DataState>
  );
}
