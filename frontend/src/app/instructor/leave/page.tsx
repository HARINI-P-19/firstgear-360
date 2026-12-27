"use client";
import { LeaveRequestForm, SickLeaveForm } from "@/components/shared";
import { Badge, Card, DataState, Empty, PageHeader, Table } from "@/components/ui";
import { useConfirm } from "@/components/ui/ConfirmDialog";
import { api, fmtDate, fmtDateTime } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

export default function LeaveManagement() {
  const mine = useApi<any[]>("/leave/instructor");
  const reports = useApi<any[]>("/leave/sick");
  const subs = useApi<any[]>("/leave/substitutions/mine");
  const lessons = useApi<any[]>("/lessons?limit=300");
  const act = useAction({ toastErrors: true });
  const confirm = useConfirm();
  const upcoming = (lessons.data ?? []).filter((l) => l.status === "SCHEDULED" && new Date(l.start_at).getTime() > Date.now());
  return (
    <div className="space-y-6">
      <PageHeader title="Leave management" subtitle="Apply for your own leave, report a learner's absence for them, and see lessons you are covering." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Apply for leave" subtitle="Management approves, then proposes substitutes for your affected lessons"><LeaveRequestForm onDone={mine.reload} /></Card>
        <Card title="Report a learner's absence" subtitle="When a learner tells you they are sick (method B)"><DataState {...lessons}>{() => <SickLeaveForm lessons={upcoming} who="learner" onDone={() => { reports.reload(); lessons.reload(); }} />}</DataState></Card>
      </div>
      <Card title="My leave requests" bodyClass="">
        <DataState {...mine}>{(rows) => rows.length ? (
          <Table head={["Dates", "Reason", "Status", "Lessons still on you", "Note", ""]}>{rows.map((r) => (
            <tr key={r.id}><td className="td">{fmtDate(r.start_date)}{r.end_date !== r.start_date ? ` – ${fmtDate(r.end_date)}` : ""}</td><td className="td">{r.reason}</td>
              <td className="td"><Badge value={r.status} /></td><td className="td">{r.status === "APPROVED" || r.status === "PENDING" ? r.lessons_still_assigned : "—"}</td>
              <td className="td text-xs">{r.decision_note ?? "—"}</td>
              <td className="td">{r.status === "PENDING" && <button className="btn-ghost btn-sm" onClick={async () => { if (await confirm({ title: "Withdraw this leave request?", confirmLabel: "Withdraw" }) && await act.run(() => api(`/leave/instructor/${r.id}/withdraw`, { method: "POST" }), "Request withdrawn")) mine.reload(); }}>Withdraw</button>}</td></tr>))}</Table>
        ) : <Empty text="No leave requests." />}</DataState>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Absences reported for my lessons" bodyClass="">
          <DataState {...reports}>{(rows) => rows.length ? (
            <Table head={["Learner", "Lesson", "Reported by", "Status"]}>{rows.slice(0, 20).map((r) => (
              <tr key={r.id}><td className="td">{r.student_name}</td><td className="td text-xs">{fmtDateTime(r.lesson_start)}</td><td className="td text-xs">{r.method === "VIA_INSTRUCTOR" ? "You" : r.method === "PORTAL" ? "Learner" : "Office"}</td><td className="td"><Badge value={r.status} /></td></tr>))}</Table>
          ) : <Empty text="No absences reported." />}</DataState>
        </Card>
        <Card title="Substitution assignments" subtitle="Lessons you are covering for a colleague" bodyClass="">
          <DataState {...subs}>{(rows) => rows.length ? (
            <ul className="divide-y divide-slate-100">{rows.map((l) => <li key={l.id} className="px-5 py-2.5 text-sm"><span className="font-medium">{fmtDateTime(l.start_at)}</span> · {l.student_name} · {l.vehicle_code}</li>)}</ul>
          ) : <Empty text="No substitution assignments." />}</DataState>
        </Card>
      </div>
    </div>
  );
}
