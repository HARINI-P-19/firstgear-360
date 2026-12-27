"use client";
import { useParams } from "next/navigation";
import { useState } from "react";
import AccessibilityPanel from "@/components/AccessibilityPanel";
import EnrollmentCard from "@/components/EnrollmentCard";
import SkillsPanel from "@/components/SkillsPanel";
import TestPanel from "@/components/TestPanel";
import { useAuth } from "@/components/auth";
import { Badge, Card, DataState, PageHeader, Table } from "@/components/ui";
import { fmtDate, fmtDateTime, fmtTime } from "@/lib/api";
import { useApi } from "@/lib/useApi";

const TABS = ["Overview", "Lessons", "Skills", "Tests", "Accessibility", "Documents"] as const;

export default function StudentDetail() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const q = useApi<any>(`/students/${id}`);
  const lessons = useApi<any[]>(`/lessons?student_id=${id}&limit=200`);
  const docs = useApi<any[]>(user?.role === "INSTRUCTOR" ? null : `/documents?student_id=${id}`);
  const [tab, setTab] = useState<(typeof TABS)[number]>("Overview");
  const office = user?.role === "ADMIN" || user?.role === "STAFF";
  return (
    <DataState {...q}>
      {(s) => (
        <>
          <PageHeader title={s.full_name} subtitle={`${s.phone}${s.email ? " · " + s.email : ""} · born ${fmtDate(s.date_of_birth)}${s.needs_pickup ? " · home pickup" : ""}`}
            actions={s.is_demo ? <Badge value="DEMO" text="Demo record" /> : undefined} />
          <div className="mb-4 flex gap-1 overflow-x-auto border-b border-slate-200">
            {TABS.filter((t) => t !== "Documents" || user?.role !== "INSTRUCTOR").map((t) => (
              <button key={t} onClick={() => setTab(t)} className={`border-b-2 px-3 py-2 text-sm ${tab === t ? "border-brand-600 font-medium text-brand-700" : "border-transparent text-slate-500 hover:text-slate-700"}`}>{t}</button>
            ))}
          </div>
          {tab === "Overview" && <div className="space-y-4">{s.enrollments.length ? s.enrollments.map((e: any) => <EnrollmentCard key={e.id} e={e} office={office} onChange={() => { q.reload(); lessons.reload(); }} />) : <Card><p className="text-sm text-slate-400">Not enrolled in a course yet.</p></Card>}</div>}
          {tab === "Lessons" && <Card><DataState {...lessons} empty={(d) => (d.length ? null : "No lessons yet")}>{(d) => (
            <Table head={["Date", "Time", "Instructor", "Vehicle", "Status"]}>{[...d].reverse().map((l: any) => <tr key={l.id}><td className="td">{fmtDate(l.start_at)}</td><td className="td">{fmtTime(l.start_at)}</td><td className="td">{l.instructor_name}</td><td className="td">{l.vehicle_code}</td><td className="td"><Badge value={l.status} /></td></tr>)}</Table>
          )}</DataState></Card>}
          {tab === "Skills" && <Card title="Driving skill intelligence"><SkillsPanel studentId={s.id} role={user!.role} /></Card>}
          {tab === "Tests" && <Card title="Driving test failure intelligence"><TestPanel studentId={s.id} role={user!.role} /></Card>}
          {tab === "Accessibility" && <Card title="Special care & accessibility"><AccessibilityPanel studentId={s.id} role={user!.role} /></Card>}
          {tab === "Documents" && <Card title="Documents"><DataState {...docs} empty={(d) => (d.length ? null : "No documents. Use AI documents to upload and extract.")}>{(d) => (
            <Table head={["Type", "File", "Status", "Engine", "Uploaded"]}>{d.map((x: any) => <tr key={x.id}><td className="td">{x.doc_type}</td><td className="td">{x.original_filename}</td><td className="td"><Badge value={x.status} /></td><td className="td text-xs">{x.extraction_engine ?? "—"}</td><td className="td text-xs">{fmtDateTime(x.created_at)}</td></tr>)}</Table>
          )}</DataState></Card>}
        </>
      )}
    </DataState>
  );
}
