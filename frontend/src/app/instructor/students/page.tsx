"use client";
import { useRouter } from "next/navigation";
import { DataTable } from "@/components/ui/DataTable";
import { Badge, Card, PageHeader, ScoreBar } from "@/components/ui";
import { fmtDateTime } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export default function MyStudents() {
  const q = useApi<any[]>("/instructor/students");
  const router = useRouter();
  return (
    <div>
      <PageHeader title="My students" subtitle="Learners assigned to you or booked with you. Other learners are not visible to instructors." />
      <Card bodyClass="">
        {q.error && <div className="p-4 text-sm text-rose-700">{q.error}</div>}
        <DataTable rows={q.data} loading={q.loading} rowKey={(r) => r.id} onRowClick={(r) => router.push(`/instructor/students/${r.id}`)}
          search={(r) => `${r.full_name} ${r.student_code} ${r.phone}`} empty="No learners yet. They appear once the office assigns them or books a lesson with you."
          filters={[{ key: "a", label: "Relationship", options: [{ value: "1", label: "Assigned to me" }, { value: "0", label: "Lessons only" }], match: (r, v) => String(Number(r.assigned_to_me)) === v }]}
          columns={[
            { key: "full_name", header: "Learner", sort: (r) => r.full_name, render: (r) => <div><div className="font-medium text-navy-900">{r.full_name}</div><div className="text-xs text-slate-500">{r.student_code}</div></div> },
            { key: "phone", header: "Contact", render: (r) => <a className="link" href={`tel:${r.phone}`} onClick={(e) => e.stopPropagation()}>{r.phone}</a> },
            { key: "course", header: "Course", sort: (r) => r.course },
            { key: "done", header: "Done / left", sort: (r) => r.lessons_remaining, render: (r) => `${r.lessons_completed} / ${r.lessons_remaining}` },
            { key: "next", header: "Next lesson", sort: (r) => r.next_lesson, render: (r) => r.next_lesson ? fmtDateTime(r.next_lesson) : "—" },
            { key: "skill", header: "Avg skill", sort: (r) => r.avg_skill_score, render: (r) => r.avg_skill_score != null ? <ScoreBar value={r.avg_skill_score} /> : "—" },
            { key: "att", header: "Attendance", render: (r) => `${r.attended} attended${r.missed ? `, ${r.missed} missed` : ""}` },
            { key: "flags", header: "", render: (r) => <div className="flex gap-1">{r.assigned_to_me && <Badge value="ASSIGNED" text="Assigned" />}{r.has_accessibility_support && <Badge value="VERIFIED" text="Support plan" />}</div> },
          ]} />
      </Card>
    </div>
  );
}
