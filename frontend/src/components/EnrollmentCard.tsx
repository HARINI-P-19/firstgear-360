"use client";
import { useState } from "react";
import BookLesson from "./BookLesson";
import { Badge, Card, ErrorBox, Field, Modal, Success, Table } from "./ui";
import { api, fmtDate, money } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import { validateAmount } from "@/lib/validate";

export default function EnrollmentCard({ e, onChange, office }: { e: any; onChange: () => void; office: boolean }) {
  const act = useAction();
  const pays = useApi<any[]>(`/payments?enrollment_id=${e.id}`, [e.amount_paid]);
  const invs = useApi<any[]>(`/invoices?enrollment_id=${e.id}`);
  const [amt, setAmt] = useState("");
  const [method, setMethod] = useState("CASH");
  const [purpose, setPurpose] = useState("COURSE_FEE");
  const [ref, setRef] = useState("");
  const [ll, setLl] = useState({ learner_licence_no: e.learner_licence_no ?? "", learner_licence_issued_on: e.learner_licence_issued_on ?? "", driving_licence_no: e.driving_licence_no ?? "" });
  const [book, setBook] = useState(false);
  const [inv, setInv] = useState<any>(null);
  async function pay() {
    const counts = purpose === "COURSE_FEE" || purpose === "EXTRA_LESSON";
    const err = validateAmount(amt, counts ? Number(e.balance_due) : 1_000_000);
    if (err) return act.setError(err);
    if (method !== "CASH" && ref.trim().length < 3) return act.setError("Enter the UPI / card / bank reference");
    const r = await act.run(() => api("/payments", { body: { enrollment_id: e.id, amount: amt, method, purpose, reference: ref.trim() || null } }), "Payment recorded");
    if (r) { setAmt(""); setRef(""); onChange(); }
  }
  async function invoice() { const r = await act.run(() => api(`/enrollments/${e.id}/invoice`, { method: "POST" })); if (r) { setInv(r); invs.reload(); } }
  async function extra() { const r = await act.run(() => api(`/enrollments/${e.id}/extra-lessons`, { body: { count: 1 } }), "1 extra lesson added to the bill"); if (r) onChange(); }
  async function saveLicence() {
    const body: any = {};
    if (ll.learner_licence_no) body.learner_licence_no = ll.learner_licence_no.toUpperCase();
    if (ll.learner_licence_issued_on) body.learner_licence_issued_on = ll.learner_licence_issued_on;
    if (ll.driving_licence_no) body.driving_licence_no = ll.driving_licence_no.toUpperCase();
    const r = await act.run(() => api(`/enrollments/${e.id}/licence`, { method: "PATCH", body }), "Licence details saved");
    if (r) onChange();
  }
  const pct = Math.round((e.lessons_used / Math.max(1, e.lessons_included + e.extra_lessons_purchased)) * 100);
  return (
    <Card title={`${e.course_name} · enrolled ${fmtDate(e.enrolled_on)}`} actions={<Badge value={e.status} />}>
      {act.error && <div className="mb-3"><ErrorBox error={act.error} /></div>}{act.ok && <div className="mb-3"><Success text={act.ok} /></div>}
      <div className="grid gap-6 lg:grid-cols-3">
        <div>
          <div className="label">Lesson countdown</div>
          <div className="text-3xl font-semibold text-navy-900">{e.lessons_remaining}<span className="text-base font-normal text-slate-400"> of {e.lessons_included + e.extra_lessons_purchased} left</span></div>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full bg-brand-500" style={{ width: `${pct}%` }} /></div>
          <div className="mt-2 text-xs text-slate-500">{e.lessons_completed} completed · {e.lessons_scheduled} scheduled · {e.late_cancelled} late-cancelled/no-show (counted)</div>
          {office && <div className="mt-3 flex flex-wrap gap-2"><button className="btn-primary !py-1.5 text-xs" onClick={() => setBook(true)}>Book lesson</button><button className="btn-secondary !py-1.5 text-xs" onClick={extra} disabled={act.busy}>+1 extra lesson</button></div>}
        </div>
        <div>
          <div className="label">Payments</div>
          <div className="text-sm">Billed {money(e.amount_billed)} · Paid {money(e.amount_paid)}</div>
          <div className={`text-lg font-semibold ${Number(e.balance_due) > 0 ? "text-amber-600" : "text-emerald-600"}`}>Balance {money(e.balance_due)}</div>
          {office && Number(e.balance_due) > 0 && (
            <div className="mt-2 grid grid-cols-2 gap-2">
              <input className="input" placeholder="Amount" inputMode="decimal" value={amt} onChange={(x) => setAmt(x.target.value)} />
              <select className="input" value={method} onChange={(x) => setMethod(x.target.value)} aria-label="Payment method"><option>CASH</option><option>UPI</option><option>CARD</option><option value="BANK_TRANSFER">BANK</option></select>
              <select className="input col-span-2" value={purpose} onChange={(x) => setPurpose(x.target.value)} aria-label="Payment purpose">
                <option value="COURSE_FEE">Course fee</option><option value="EXTRA_LESSON">Extra lessons</option><option value="TEST_FEE">RTO test fee (separate)</option>
                <option value="LICENCE_ASSISTANCE">Licence assistance (separate)</option><option value="OTHER">Other (separate)</option></select>
              {method !== "CASH" && <input className="input col-span-2" placeholder="Reference" value={ref} onChange={(x) => setRef(x.target.value)} />}
              <button className="btn-primary col-span-2 !py-1.5 text-xs" onClick={pay} disabled={act.busy}>Record payment</button>
            </div>
          )}
          <div className="mt-2 max-h-28 overflow-y-auto text-xs text-slate-500">{(pays.data ?? []).map((p) => <div key={p.id}>{fmtDate(p.paid_at)} · {money(p.amount)} · {p.method} · {p.purpose.replace(/_/g, " ").toLowerCase()}{Number(p.refunded) > 0 ? ` · refunded ${money(p.refunded)}` : ""}</div>)}</div>
          {office && <button className="btn-secondary mt-2 !py-1 text-xs" onClick={invoice} disabled={act.busy}>Generate GST invoice</button>}
          {(invs.data ?? []).length > 0 && <div className="mt-1 text-xs">{invs.data!.map((i) => <button key={i.id} className="mr-2 text-brand-700 hover:underline" onClick={() => setInv(i)}>{i.invoice_no}</button>)}</div>}
        </div>
        <div>
          <div className="label">Licence tracking</div>
          {e.learner_licence_expires_on && <div className="mb-2 text-xs text-slate-500">LL expires {fmtDate(e.learner_licence_expires_on)}</div>}
          {office ? (
            <div className="space-y-2">
              <input className="input" placeholder="Learner's licence no." value={ll.learner_licence_no} onChange={(x) => setLl({ ...ll, learner_licence_no: x.target.value })} />
              <Field label="LL issued on"><input type="date" className="input" value={ll.learner_licence_issued_on} onChange={(x) => setLl({ ...ll, learner_licence_issued_on: x.target.value })} /></Field>
              <input className="input" placeholder="Driving licence no. (after pass)" value={ll.driving_licence_no} onChange={(x) => setLl({ ...ll, driving_licence_no: x.target.value })} />
              <button className="btn-secondary !py-1 text-xs" onClick={saveLicence} disabled={act.busy}>Save licence details</button>
            </div>
          ) : <div className="text-sm">{e.learner_licence_no ?? "No learner's licence yet"}</div>}
        </div>
      </div>
      <Modal title={`Book lesson · ${e.course_name}`} open={book} onClose={() => setBook(false)} wide><BookLesson enrollmentId={e.id} allowExtra={office} onBooked={onChange} /></Modal>
      <Modal title={`Tax invoice ${inv?.invoice_no ?? ""}`} open={!!inv} onClose={() => setInv(null)}>
        {inv && (
          <div className="space-y-3 text-sm" id="invoice">
            <div className="flex justify-between"><div><b>{inv.seller.name}</b><div className="text-xs text-slate-500">GSTIN {inv.seller.gstin}</div></div><div className="text-right text-xs">{inv.invoice_no}<br />{fmtDate(inv.issued_at)}</div></div>
            <div className="text-xs">Bill to: {inv.buyer.name} · {inv.buyer.phone}</div>
            <Table head={["Item", "Qty", "Amount"]}>{inv.line_items.map((l: any, k: number) => <tr key={k}><td className="td">{l.description}</td><td className="td">{l.qty}</td><td className="td">{money(l.amount)}</td></tr>)}</Table>
            <div className="ml-auto w-56 space-y-1 text-xs">
              <div className="flex justify-between"><span>Taxable value</span><span>{money(inv.taxable_value)}</span></div>
              <div className="flex justify-between"><span>CGST {Number(inv.gst_rate_percent) / 2}%</span><span>{money(inv.cgst)}</span></div>
              <div className="flex justify-between"><span>SGST {Number(inv.gst_rate_percent) / 2}%</span><span>{money(inv.sgst)}</span></div>
              <div className="flex justify-between border-t pt-1 text-sm font-semibold"><span>Total</span><span>{money(inv.total)}</span></div>
            </div>
            <p className="text-[11px] text-slate-400">Prices are GST-inclusive.</p>
            <button className="btn-secondary" onClick={() => window.print()}>Print</button>
          </div>
        )}
      </Modal>
    </Card>
  );
}

