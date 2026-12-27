"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import AccessibilityPanel from "@/components/AccessibilityPanel";
import { LessonDetailModal } from "@/components/shared";
import SkillsPanel from "@/components/SkillsPanel";
import { Badge, Card, DataState, Empty, KeyValue, PageHeader, ProgressBar } from "@/components/ui";
import { fmtDateTime } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export default function StudentProfile() {
  const { id } = useParams<{ id: string }>();
  const q = useApi<any>(`/instructor/students/${id}`, [id]);
  const [detail, setDetail] = useState<number | null>(null);
  return (
    <DataState {...q}>{(d) => (
      <div className="space-y-6">
        <PageHeader title={d.student.full_name} subtitle={d.student.student_code} actions={<Link href="/instructor/students" className="btn-secondary">Back</Link>}
          badge={d.student.assigned_to_me ? <Badge value="ASSIGNED" text="Assigned to you" /> : undefined} />
        <div className="grid gap-6 lg:grid-cols-3">
          <Card title="Contact & pickup"><KeyValue cols={1} items={[["Mobile", <a key="p" className="link" href={`tel:${d.student.phone}`}>{d.student.phone}</a>],
            ["Pickup", d.student.needs_pickup ? d.student.pickup_address ?? "Set" : "Meets at the school"]]} /></Card>
          <Card title="Course" className="lg:col-span-2">
            {d.enrollments.length ? d.enrollments.map((e: any) => (
              <div key={e.id} className="space-y-2"><div className="text-sm font-medium">{e.course_name}</div>
                <ProgressBar value={(100 * e.lessons_used) / Math.max(1, e.lessons_included + e.extra_lessons_purchased)} label={`${e.lessons_used} of ${e.lessons_included + e.extra_lessons_purchased} lessons used`} /></div>))
              : <Empty text="No active enrolment." />}
          </Card>
        </div>
        <Card title="Accessibility arrangements" subtitle="Need-to-know information, shown only for verified arrangements"><AccessibilityPanel studentId={d.student.id} role="INSTRUCTOR" /></Card>
        <Card title="Skills"><SkillsPanel studentId={d.student.id} role="INSTRUCTOR" /></Card>
        <Card title="Lessons with you" bodyClass="">
          {d.lessons.length ? <ul className="divide-y divide-slate-100">{d.lessons.map((l: any) => (
            <li key={l.id} className="flex items-center justify-between px-5 py-2.5 text-sm"><span>{fmtDateTime(l.start_at)} · {l.vehicle_code}</span>
              <span className="flex items-center gap-2"><Badge value={l.status} /><button className="btn-ghost btn-sm" onClick={() => setDetail(l.id)}>Details</button></span></li>))}</ul>
            : <Empty text="No lessons yet." />}
        </Card>
        <LessonDetailModal lessonId={detail} onClose={() => setDetail(null)} />
      </div>
    )}</DataState>
  );
}
