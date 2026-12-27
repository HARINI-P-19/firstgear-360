"use client";
import { Award, Target, TrendingUp } from "lucide-react";
import { SkillProgressChart } from "@/components/charts";
import { Badge, Card, DataState, Empty, Notice, PageHeader, Stat, Table } from "@/components/ui";
import { fmtDate, label } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export default function Progress() {
  const q = useApi<any>("/client/progress");
  return (
    <div className="space-y-6">
      <PageHeader title="Student progress" subtitle="Scores from your instructor's assessments (out of 100). Official RTO test results are under Documents & Licence." />
      <DataState {...q}>{(d) => (
        <>
          {d.includes_demo_data && <Notice tone="warn">Some scores shown here are synthetic demonstration data, not real assessments.</Notice>}
          <div className="grid gap-4 sm:grid-cols-3">
            <Stat label="Overall competency" value={d.overall_competency ?? "—"} hint={d.method} icon={Award} tone="brand" />
            <Stat label="Skills assessed" value={`${d.assessed_skills}`} hint="of 10 core skills" icon={Target} />
            <Stat label="Needs most work" value={d.needs_improvement[0] ? label(d.needs_improvement[0].skill) : "—"} hint={d.needs_improvement[0] ? `score ${Math.round(d.needs_improvement[0].score)}` : "Nothing below 60"} icon={TrendingUp} tone={d.needs_improvement.length ? "warn" : "good"} />
          </div>
          {d.needs_improvement.length > 0 && (
            <Card title="Areas requiring improvement"><div className="flex flex-wrap gap-2">{d.needs_improvement.map((s: any) => <Badge key={s.skill} value="ATTENTION" text={`${label(s.skill)} · ${Math.round(s.score)}`} />)}</div></Card>
          )}
          <Card title="Previous vs current score" subtitle="Latest two assessments per skill">
            {d.skills.some((s: any) => s.latest_score !== null) ? <SkillProgressChart skills={d.skills} /> : <Empty text="No assessments yet. Scores appear after your instructor records them." />}
          </Card>
          <Card title="Skill details" bodyClass="">
            <Table head={["Skill", "Previous", "Current", "Change", "Instructor feedback", "Assessed"]}>
              {d.skills.map((s: any) => (
                <tr key={s.skill}>
                  <td className="td font-medium">{label(s.skill)}</td>
                  <td className="td tabular-nums">{s.previous_score ?? "—"}</td>
                  <td className="td tabular-nums font-semibold">{s.latest_score ?? <span className="font-normal text-slate-400">Not yet</span>}</td>
                  <td className="td tabular-nums">{s.improvement == null ? "—" : <span className={s.improvement >= 0 ? "text-emerald-700" : "text-rose-700"}>{s.improvement > 0 ? "+" : ""}{s.improvement}</span>}</td>
                  <td className="td max-w-xs text-xs text-slate-600">{s.feedback ?? "—"}</td>
                  <td className="td text-xs">{s.assessed_at ? fmtDate(s.assessed_at) : "—"}</td>
                </tr>
              ))}
            </Table>
          </Card>
          <Card title="Lesson feedback">
            {d.lesson_feedback.length ? <div className="space-y-3">{d.lesson_feedback.map((f: any) => (
              <div key={f.lesson_id} className="rounded-lg border border-slate-100 p-3 text-sm">
                <div className="text-xs text-slate-500">{fmtDate(f.date)} · {f.instructor_name}</div>
                <div className="mt-1 text-slate-800">{f.summary}</div>
                {f.weaknesses && <div className="mt-1 text-slate-600"><span className="text-slate-500">Work on:</span> {f.weaknesses}</div>}
                {f.recommended_practice && <div className="text-slate-600"><span className="text-slate-500">Practise:</span> {f.recommended_practice}</div>}
              </div>))}</div> : <Empty text="Your instructor's lesson notes will appear here." />}
          </Card>
        </>
      )}</DataState>
    </div>
  );
}
