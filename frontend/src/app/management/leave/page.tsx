"use client";
import { LeaveRequestForm, OffersList, SubstitutionPanel } from "@/components/shared";
import { Badge, Card, DataState, Empty, PageHeader, Stat, Table, Tabs } from "@/components/ui";
import { DataTable } from "@/components/ui/DataTable";
import { useConfirm } from "@/components/ui/ConfirmDialog";
import { api, fmtDate, fmtDateTime, label } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

function Decide({ path, onDone, what }: { path: string; onDone: () => void; what: string }) {
  const act = useAction({ toastErrors: true });
  const confirm = useConfirm();
  async function go(approve: boolean) {
    const note = await confirm({ title: `${approve ? "Approve" : "Reject"} this ${what}?`, confirmLabel: approve ? "Approve" : "Reject", tone: approve ? "primary" : "danger",
      message: approve && what === "sick leave" ? "The lesson is cancelled under the configured policy, the learner joins the recovery queue at priority 1 and the slot is offered to waiting learners."
        : approve ? "Your approval makes the leave a hard constraint and prepares a substitution proposal for the affected lessons." : undefined,
      reason: { label: approve ? "Note (optional, at least 3 characters if given)" : "Reason (sent to the requester)", minLength: approve ? 0 : 3 } });
    if (typeof note !== "string") return;
    if (await act.run(() => api(`${path}/decide`, { body: { approve, note: note || null } }), approve ? "Approved" : "Rejected")) onDone();
  }
  return <div className="flex gap-1"><button className="btn-success btn-sm" disabled={act.busy} onClick={() => go(true)}>Approve</button><button className="btn-secondary btn-sm" disabled={act.busy} onClick={() => go(false)}>Reject</button></div>;
}

function SickLeaveTab() {
  const q = useApi<any[]>("/leave/sick?limit=300");
  return (
    <Card bodyClass="" title="Learner sick leave" subtitle="Portal requests (method A), instructor reports (method B) and office entries">
      <DataTable rows={q.data} loading={q.loading} rowKey={(r) => r.id} search={(r) => `${r.student_name} ${r.reason} ${r.instructor_name}`}
        filters={[{ key: "s", label: "Status", options: ["PENDING", "APPROVED", "REJECTED", "CANCELLED"].map((s) => ({ value: s, label: label(s) })), match: (r, v) => r.status === v },
          { key: "m", label: "Reported via", options: ["PORTAL", "VIA_INSTRUCTOR", "OFFICE"].map((s) => ({ value: s, label: label(s) })), match: (r, v) => r.method === v }]}
        empty="No sick leave requests."
        columns={[
          { key: "student", header: "Learner", sort: (r) => r.student_name, render: (r) => <span className="font-medium">{r.student_name}</span> },
          { key: "lesson", header: "Lesson", sort: (r) => r.lesson_start, render: (r) => <span className="text-xs">{fmtDateTime(r.lesson_start)} · {r.instructor_name} · {r.vehicle_code}</span> },
          { key: "reason", header: "Reason", render: (r) => <span title={r.details ?? ""}>{r.reason}</span> },
          { key: "method", header: "Via", render: (r) => <span className="text-xs">{label(r.method)}{r.reported_by_name ? ` (${r.reported_by_name})` : ""}</span> },
          { key: "status", header: "Status", sort: (r) => r.status, render: (r) => <div><Badge value={r.status} />{r.status === "APPROVED" && <div className="text-[11px] text-slate-500">{r.charged ? "counted as used" : "returned to balance"}</div>}</div> },
          { key: "act", header: "", render: (r) => r.status === "PENDING" ? <Decide path={`/leave/sick/${r.id}`} what="sick leave" onDone={q.reload} /> : null },
        ]} />
    </Card>
  );
}

function QueueTab() {
  const q = useApi<any[]>("/leave/queue");
  const offers = useApi<any[]>("/leave/offers", [], 30000);
  const refresh = () => { q.reload(); offers.reload(); };
  return (
    <div className="space-y-6">
      <Card title="Recovery queue" subtitle="Order: priority (1 sick leave · 2 school-side miss · 3 waiting list), then waiting time. Freed slots are offered automatically." bodyClass="">
        <DataState {...q}>{(rows) => rows.length ? (
          <Table head={["#", "Learner", "Course", "Reason", "Waiting", "Preferred hours", "Status"]}>{rows.map((e) => (
            <tr key={e.id}><td className="td font-semibold tabular-nums">{e.position}</td><td className="td">{e.student_name}</td><td className="td text-xs">{e.course}</td>
              <td className="td"><Badge value={e.priority === 1 ? "PENDING" : e.priority === 2 ? "ACTIVE" : "NEW"} text={`P${e.priority} · ${label(e.source)}`} /></td>
              <td className="td text-xs">{e.waiting_days} day(s)</td><td className="td text-xs">{e.preferred_hours?.map((h: number) => `${h}:00`).join(", ") ?? "Any"}</td><td className="td"><Badge value={e.status} /></td></tr>))}</Table>
        ) : <Empty text="Nobody is waiting for a slot." />}</DataState>
      </Card>
      <Card title="Open slot offers" subtitle="The office can accept on a learner's behalf (e.g. by phone)"><DataState {...offers}>{(o) => <OffersList offers={o} office onChange={refresh} />}</DataState></Card>
    </div>
  );
}

function InstructorLeaveTab() {
  const q = useApi<any[]>("/leave/instructor");
  const list = useApi<any[]>("/instructors");
  return (
    <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
      <Card title="Instructor leave requests" bodyClass="">
        <DataState {...q}>{(rows) => rows.length ? (
          <Table head={["Instructor", "Dates", "Reason", "Lessons affected", "Status", ""]}>{rows.map((r) => (
            <tr key={r.id}><td className="td font-medium">{r.instructor_name}</td><td className="td text-xs">{fmtDate(r.start_date)}{r.end_date !== r.start_date ? ` – ${fmtDate(r.end_date)}` : ""}</td>
              <td className="td">{r.reason}</td><td className="td tabular-nums">{r.status === "PENDING" || r.status === "APPROVED" ? r.lessons_still_assigned : "—"}</td>
              <td className="td"><Badge value={r.status} />{r.proposal_id && <div className="text-[11px] text-slate-500">proposal #{r.proposal_id}</div>}</td>
              <td className="td">{r.status === "PENDING" && <Decide path={`/leave/instructor/${r.id}`} what="leave" onDone={q.reload} />}</td></tr>))}</Table>
        ) : <Empty text="No instructor leave requests." />}</DataState>
      </Card>
      <Card title="Record leave for an instructor">{list.data && <LeaveRequestForm instructors={list.data} onDone={q.reload} />}</Card>
    </div>
  );
}

export default function LeaveSubstitution() {
  const s = useApi<any>("/leave/summary", [], 60000);
  return (
    <div>
      <PageHeader title="Leave & substitution" subtitle="Two workflows: the learner recovery queue and the instructor substitution queue. Nothing is overwritten without your approval." />
      {s.data && <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Sick leave to review" value={s.data.sick_pending} tone={s.data.sick_pending ? "warn" : "good"} />
        <Stat label="Instructor leave to review" value={s.data.instructor_pending} tone={s.data.instructor_pending ? "warn" : "good"} />
        <Stat label="Learners waiting" value={s.data.queue_waiting + s.data.queue_offered} hint={`${s.data.offers_open} open offer(s)`} />
        <Stat label="Slots recovered" value={s.data.recovered_total} tone="good" />
      </div>}
      <Tabs tabs={[
        { key: "sick", label: "Sick leave", count: s.data?.sick_pending, content: () => <SickLeaveTab /> },
        { key: "queue", label: "Recovery queue", count: s.data ? s.data.queue_waiting + s.data.queue_offered : 0, content: () => <QueueTab /> },
        { key: "instructor", label: "Instructor leave", count: s.data?.instructor_pending, content: () => <InstructorLeaveTab /> },
        { key: "substitution", label: "Substitution proposals", content: () => <SubstitutionPanel /> },
      ]} />
    </div>
  );
}
