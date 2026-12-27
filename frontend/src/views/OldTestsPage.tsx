"use client";
import { useState } from "react";
import TestPanel from "@/components/TestPanel";
import { useAuth } from "@/components/auth";
import { Card, DataState, Field, PageHeader, Stat, Table } from "@/components/ui";
import { label } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export default function Tests() {
  const { user } = useAuth();
  const ins = useApi<any>("/tests/insights");
  const students = useApi<any>("/students?limit=200");
  const [sid, setSid] = useState("");
  return (
    <>
      <PageHeader title="Driving test failure intelligence" subtitle="Official RTO results, internal assessments and generated plans are kept separate" />
      <DataState {...ins}>
        {(d) => (
          <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
            <div className="space-y-4">
              <Stat label="First-attempt pass rate" value={d.first_attempt_pass_rate === null ? "—" : `${d.first_attempt_pass_rate}%`} hint={`${d.first_attempts} first attempts`} />
              <Stat label="Driving tests recorded" value={d.driving_tests} />
            </div>
            <Card title="Most common failure reasons (school-wide)">
              <Table head={["Skill", "Times cited", "Avg severity"]}>{d.failure_reasons.map((r: any) => <tr key={r.skill}><td className="td">{label(r.skill)}</td><td className="td tabular-nums">{r.count}</td><td className="td tabular-nums">{r.avg_severity}</td></tr>)}</Table>
            </Card>
          </div>
        )}
      </DataState>
      <Card title="Learner analysis" className="mt-6">
        <Field label="Student"><select className="input max-w-sm" value={sid} onChange={(e) => setSid(e.target.value)}><option value="">Select…</option>{(students.data?.items ?? []).map((s: any) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</select></Field>
        {sid && <div className="mt-4"><TestPanel key={sid} studentId={Number(sid)} role={user!.role} /></div>}
      </Card>
    </>
  );
}
