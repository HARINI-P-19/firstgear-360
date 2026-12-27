"use client";
import { AnalyticsChart } from "@/components/charts";
import { Card, DataState, Empty, Notice, PageHeader, Table, Tabs } from "@/components/ui";
import { label } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import Routes from "@/views/OldRoutesPage";
import Tests from "@/views/OldTestsPage";

function Overview() {
  const q = useApi<any>("/analytics/intelligence");
  return (
    <DataState {...q}>{(d) => (
      <div className="space-y-6">
        <Notice>Sources are kept apart: <b>official</b> = RTO examiner results; <b>internal</b> = instructor assessments; <b>generated</b> = failure-analysis plans, which are recommendations, not predictions.</Notice>
        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="Weakest skills school-wide" subtitle="Average current internal score per skill (lowest first)">
            {d.weak_skills.length ? <AnalyticsChart data={d.weak_skills.slice(0, 8).map((s: any) => ({ ...s, skill: label(s.skill) }))} x="skill" y="avg_score" /> : <Empty text="No assessments yet." />}
          </Card>
          <Card title="Training improvement" subtitle="Average gain from first to latest internal score" bodyClass="">
            {d.training_improvement.length ? <Table head={["Skill", "Average gain", "Learners"]}>{d.training_improvement.map((r: any) => (
              <tr key={r.skill}><td className="td">{label(r.skill)}</td><td className="td tabular-nums">{r.avg_gain > 0 ? "+" : ""}{r.avg_gain}</td><td className="td tabular-nums">{r.learners}</td></tr>))}</Table>
              : <Empty text="Improvement appears once learners have two or more assessments of a skill." />}
          </Card>
        </div>
        <div className="grid gap-6 lg:grid-cols-3">
          <Card title="Skills needing attention" bodyClass="" className="lg:col-span-2">
            <Table head={["Skill", "Learners assessed", "Average", "Below 60"]}>{d.weak_skills.map((s: any) => (
              <tr key={s.skill}><td className="td">{label(s.skill)}</td><td className="td tabular-nums">{s.learners}</td><td className="td tabular-nums">{s.avg_score}</td><td className="td tabular-nums">{s.below_60}</td></tr>))}</Table>
          </Card>
          <Card title="Additional lessons purchased" bodyClass="">
            <Table head={["Course", "Extra lessons", "Enrolments"]}>{d.extra_lessons.map((r: any) => <tr key={r.course}><td className="td">{r.course}</td><td className="td tabular-nums">{r.extra_lessons}</td><td className="td tabular-nums">{r.enrollments}</td></tr>)}</Table>
          </Card>
        </div>
        <Card title="Instructor performance" bodyClass="">
          <Table head={["Instructor", "Completed (30 d)", "Learners (90 d)", "No-show %", "Avg skill gain", "1st-attempt pass (official)"]}>
            {d.instructor_performance.map((p: any) => (
              <tr key={p.instructor_id}><td className="td font-medium">{p.name}</td><td className="td">{p.completed_30d}</td><td className="td">{p.students_90d}</td>
                <td className="td">{p.no_show_rate_90d_pct ?? "—"}</td><td className="td">{p.avg_skill_gain ?? "—"}</td><td className="td">{p.first_attempt_pass_rate_pct != null ? `${p.first_attempt_pass_rate_pct}% of ${p.first_attempts}` : "—"}</td></tr>))}
          </Table>
        </Card>
      </div>
    )}</DataState>
  );
}

export default function DrivingIntelligence() {
  return (
    <div>
      <PageHeader title="Driving intelligence" subtitle="Skill analytics, instructor performance, RTO results and failure reasons, adaptive practice routes." />
      <Tabs tabs={[{ key: "overview", label: "Overview", content: () => <Overview /> }, { key: "tests", label: "RTO results & failure reasons", content: () => <Tests /> },
        { key: "routes", label: "Adaptive routes", content: () => <Routes /> }]} />
    </div>
  );
}
