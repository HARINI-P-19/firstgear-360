"use client";
import { useState } from "react";
import StudentForm from "@/components/StudentForm";
import { Badge, Card, DataState, ErrorBox, Field, Modal, PageHeader, Success, Table } from "@/components/ui";
import { api, fmtDate, label } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import { validateName, validatePhone } from "@/lib/validate";

const SOURCES = ["WHATSAPP", "CALL", "WALK_IN", "WEBSITE", "REFERRAL"];
const STATUSES = ["NEW", "CONTACTED", "FOLLOW_UP", "LOST"];

export default function Enquiries() {
  const [filter, setFilter] = useState("");
  const q = useApi<any>(`/enquiries?limit=300${filter ? `&status=${filter}` : ""}`, [filter]);
  const courses = useApi<any[]>("/courses");
  const act = useAction();
  const [f, setF] = useState({ name: "", phone: "", source: "WHATSAPP", course_interest_id: "", notes: "", follow_up_on: "" });
  const [errs, setErrs] = useState<Record<string, string | null>>({});
  const [convert, setConvert] = useState<any>(null);
  async function add(e: React.FormEvent) {
    e.preventDefault();
    const v = { name: validateName(f.name), phone: validatePhone(f.phone) };
    setErrs(v);
    if (v.name || v.phone) return;
    const r = await act.run(() => api("/enquiries", { body: { ...f, course_interest_id: f.course_interest_id ? Number(f.course_interest_id) : null, notes: f.notes || null, follow_up_on: f.follow_up_on || null } }), "Enquiry captured");
    if (r) { setF({ name: "", phone: "", source: f.source, course_interest_id: "", notes: "", follow_up_on: "" }); q.reload(); }
  }
  async function setStatus(id: number, status: string) { const r = await act.run(() => api(`/enquiries/${id}`, { method: "PATCH", body: { status } })); if (r) q.reload(); }
  const cname = (id: number | null) => courses.data?.find((c) => c.id === id)?.name ?? "—";
  return (
    <>
      <PageHeader title="Enquiries" subtitle="One inbox for WhatsApp, calls, walk-ins and web: nothing gets lost" />
      {act.error && !convert && <div className="mb-4"><ErrorBox error={act.error} /></div>}{act.ok && <div className="mb-4"><Success text={act.ok} /></div>}
      <div className="grid gap-6 xl:grid-cols-[340px_1fr]">
        <Card title="New enquiry">
          <form className="space-y-3" onSubmit={add} noValidate>
            <Field label="Name *" error={errs.name}><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
            <Field label="Mobile *" error={errs.phone}><input className="input" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></Field>
            <Field label="Source"><select className="input" value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })}>{SOURCES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</select></Field>
            <Field label="Interested in"><select className="input" value={f.course_interest_id} onChange={(e) => setF({ ...f, course_interest_id: e.target.value })}><option value="">Not sure</option>{(courses.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
            <Field label="Follow up on"><input type="date" className="input" value={f.follow_up_on} onChange={(e) => setF({ ...f, follow_up_on: e.target.value })} /></Field>
            <Field label="Notes"><textarea className="input" rows={2} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} maxLength={1000} /></Field>
            <button className="btn-primary w-full" disabled={act.busy}>Save enquiry</button>
          </form>
        </Card>
        <Card title="Pipeline" actions={<select className="input !w-auto !py-1 text-xs" value={filter} onChange={(e) => setFilter(e.target.value)}><option value="">All statuses</option>{[...STATUSES, "CONVERTED"].map((s) => <option key={s} value={s}>{label(s)}</option>)}</select>}>
          <DataState {...q} empty={(d) => (d.items.length ? null : "No enquiries")}>
            {(d) => (
              <Table head={["Received", "Name", "Phone", "Source", "Course", "Status", ""]}>
                {d.items.map((e: any) => (
                  <tr key={e.id}>
                    <td className="td text-xs">{fmtDate(e.created_at)}</td><td className="td font-medium">{e.name}</td><td className="td">{e.phone}</td>
                    <td className="td text-xs">{label(e.source)}</td><td className="td text-xs">{cname(e.course_interest_id)}</td><td className="td"><Badge value={e.status} /></td>
                    <td className="td">{e.status !== "CONVERTED" && (
                      <div className="flex justify-end gap-1">
                        <select className="rounded-md border border-slate-300 px-1 py-1 text-xs" value={e.status} onChange={(x) => setStatus(e.id, x.target.value)}>{STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</select>
                        <button className="btn-primary !px-2 !py-1 text-xs" onClick={() => { act.setError(null); setConvert(e); }}>Convert</button>
                      </div>)}
                    </td>
                  </tr>
                ))}
              </Table>
            )}
          </DataState>
        </Card>
      </div>
      <Modal title={`Convert ${convert?.name} to student`} open={!!convert} onClose={() => setConvert(null)} wide>
        {convert && <StudentForm submitPath={`/enquiries/${convert.id}/convert`} initial={{ full_name: convert.name, phone: convert.phone, course_id: convert.course_interest_id ? String(convert.course_interest_id) : "" }}
          onDone={(s) => { setConvert(null); window.location.href = `/students/${s.id}`; }} />}
      </Modal>
    </>
  );
}
