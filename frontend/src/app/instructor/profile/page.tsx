"use client";
import { useAuth } from "@/components/auth";
import { PasswordCard } from "@/components/shared";
import { Card, DataState, KeyValue, PageHeader } from "@/components/ui";
import { useApi } from "@/lib/useApi";

export default function InstructorProfile() {
  const { user } = useAuth();
  const perf = useApi<any>("/instructor/performance");
  return (
    <div className="space-y-6">
      <PageHeader title="My profile" subtitle={user?.email} />
      <Card title="My teaching record" subtitle="From lessons, assessments and official RTO results">
        <DataState {...perf}>{(p) => (
          <div className="space-y-3">
            <KeyValue cols={3} items={[["Lessons today", p.lessons_today], ["Completed (30 days)", p.completed_30d], ["Completed (90 days)", p.completed_90d],
              ["Upcoming (7 days)", p.upcoming_7d], ["Learners (90 days)", p.students_90d], ["No-show rate (90 days)", p.no_show_rate_90d_pct != null ? `${p.no_show_rate_90d_pct}%` : "—"],
              ["Average skill gain", p.avg_skill_gain != null ? `${p.avg_skill_gain > 0 ? "+" : ""}${p.avg_skill_gain} (${p.skill_gain_samples} samples)` : "—"],
              ["First-attempt pass rate", p.first_attempt_pass_rate_pct != null ? `${p.first_attempt_pass_rate_pct}% of ${p.first_attempts}` : "—"]]} />
            <p className="text-xs text-slate-400">{p.notes}</p>
          </div>
        )}</DataState>
      </Card>
      <PasswordCard />
    </div>
  );
}
