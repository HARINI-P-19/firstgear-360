"use client";
import { useState } from "react";
import BookLesson from "@/components/BookLesson";
import { OffersList, SickLeaveForm } from "@/components/shared";
import { Badge, Card, DataState, Empty, ErrorBox, Field, Modal, Notice, PageHeader, Table } from "@/components/ui";
import { useConfirm } from "@/components/ui/ConfirmDialog";
import { api, fmtDate, fmtDateTime, label } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

const PRIORITY = { 1: "Priority 1 · sick leave", 2: "Priority 2 · school-side miss", 3: "Priority 3 · waiting list" } as Record<number, string>;

export default function SickLeave() {
  const lessons = useApi<any[]>("/lessons?limit=200");
  const reqs = useApi<any[]>("/leave/sick");
  const queue = useApi<any[]>("/leave/queue");
  const offers = useApi<any[]>("/leave/offers", [], 30000);
  const ov = useApi<any>("/client/overview");
  const act = useAction({ toastErrors: true });
  const confirm = useConfirm();
  const [bookFor, setBookFor] = useState<any>(null);
  const [hours, setHours] = useState<number[]>([]);
  const upcoming = (lessons.data ?? []).filter((l) => l.status === "SCHEDULED" && new Date(l.start_at).getTime() > Date.now());
  const openEntry = (queue.data ?? []).find((e) => e.status === "WAITING" || e.status === "OFFERED");
  const refresh = () => { lessons.reload(); reqs.reload(); queue.reload(); offers.reload(); };
  async function withdraw(r: any) {
    if (!(await confirm({ title: "Withdraw this sick leave request?", message: "The lesson stays booked.", confirmLabel: "Withdraw" }))) return;
    if (await act.run(() => api(`/leave/sick/${r.id}/withdraw`, { method: "POST" }), "Request withdrawn")) refresh();
  }
  async function joinWaitlist() {
    const e = ov.data?.course?.enrollment_id;
    if (!e) return;
    if (await act.run(() => api("/leave/queue", { body: { enrollment_id: e, preferred_hours: hours.length ? hours : null } }), "You are on the waiting list for an earlier slot")) refresh();
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Sick leave" subtitle="Tell us if you can't make a lesson because you are unwell. You can also ask your instructor to report it for you." />
      <Notice>Approved sick leave is not counted as a used lesson (school policy, unless the office has changed it). You are then first in line for replacement slots: when another learner cancels, the slot is offered to you before the normal waiting list.</Notice>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Apply for sick leave"><DataState {...lessons}>{() => <SickLeaveForm lessons={upcoming} onDone={refresh} />}</DataState></Card>
        <Card title="Replacement slot offers" subtitle="First to accept gets the slot">
          <DataState {...offers}>{(o) => <OffersList offers={o} onChange={refresh} />}</DataState>
        </Card>
      </div>
      <Card title="Recovery queue">
        <DataState {...queue}>{(rows) => openEntry ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="font-medium text-navy-900">Position {openEntry.position ?? "—"} in the queue</div>
              <div className="text-sm text-slate-500">{PRIORITY[openEntry.priority]} · waiting since {fmtDate(openEntry.created_at)} · <Badge value={openEntry.status} /></div>
            </div>
            <div className="flex gap-2">
              <button className="btn-primary btn-sm" onClick={() => setBookFor(openEntry)}>Pick a free slot now</button>
              <button className="btn-secondary btn-sm" disabled={act.busy} onClick={async () => { if (await confirm({ title: "Leave the queue?", confirmLabel: "Leave queue" }) && await act.run(() => api(`/leave/queue/${openEntry.id}/cancel`, { method: "POST" }), "You left the queue")) refresh(); }}>Leave queue</button>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <p className="text-sm text-slate-600">You are not waiting for a slot. Want an earlier lesson? Join the waiting list and we will offer you freed slots (sick-leave learners are offered first).</p>
            <Field label="Hours that suit you (optional)"><div className="flex flex-wrap gap-1.5">{Array.from({ length: 14 }, (_, k) => 6 + k).map((h) => (
              <button key={h} type="button" aria-pressed={hours.includes(h)} onClick={() => setHours(hours.includes(h) ? hours.filter((x) => x !== h) : [...hours, h])}
                className={`rounded-md border px-2 py-1 text-xs ${hours.includes(h) ? "border-brand-600 bg-brand-600 text-white" : "border-slate-300 text-slate-600"}`}>{String(h).padStart(2, "0")}:00</button>))}</div></Field>
            <button className="btn-secondary btn-sm" disabled={act.busy || !ov.data?.course} onClick={joinWaitlist}>Join the waiting list</button>
            {rows.length > 0 && <p className="text-xs text-slate-400">Past entries: {rows.map((r) => `${label(r.source)} (${label(r.status)})`).join(", ")}</p>}
          </div>
        )}</DataState>
      </Card>
      <Card title="My sick leave requests" bodyClass="">
        <DataState {...reqs}>{(rows) => rows.length ? (
          <Table head={["Lesson", "Reason", "Reported", "Status", "Outcome", ""]}>
            {rows.map((r) => (
              <tr key={r.id}><td className="td">{fmtDateTime(r.lesson_start)}</td><td className="td">{r.reason}</td>
                <td className="td text-xs">{r.method === "VIA_INSTRUCTOR" ? `By ${r.reported_by_name}` : r.method === "OFFICE" ? "By the office" : "By you"} · {fmtDate(r.created_at)}</td>
                <td className="td"><Badge value={r.status} /></td>
                <td className="td text-xs">{r.status === "APPROVED" ? (r.charged ? "Counted as used (policy)" : "Returned to your balance") : r.decision_note ?? "—"}</td>
                <td className="td">{r.status === "PENDING" && <button className="btn-ghost btn-sm" onClick={() => withdraw(r)}>Withdraw</button>}</td></tr>))}
          </Table>) : <Empty text="No sick leave requests." />}</DataState>
      </Card>
      <Modal title="Book a replacement lesson" open={!!bookFor} onClose={() => setBookFor(null)} wide>
        {act.error && <ErrorBox error={act.error} />}
        {bookFor && <BookLesson enrollmentId={bookFor.enrollment_id} bookPath={`/leave/queue/${bookFor.id}/book`} onBooked={() => { setBookFor(null); refresh(); }} />}
      </Modal>
    </div>
  );
}
