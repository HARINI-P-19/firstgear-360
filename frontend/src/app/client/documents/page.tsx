"use client";
import { useState } from "react";
import { useAuth } from "@/components/auth";
import TestPanel from "@/components/TestPanel";
import { Badge, Card, DataState, Empty, ErrorBox, Field, KeyValue, Notice, PageHeader, Table } from "@/components/ui";
import { api, fileUrl, fmtDate, label } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

const TYPES = ["AADHAAR", "PAN", "PASSPORT", "VOTER_ID", "ADDRESS_PROOF", "PHOTO", "LEARNER_LICENCE", "DRIVING_LICENCE", "MEDICAL_CERTIFICATE", "OTHER"];
const STAGE: Record<string, string> = { LL_PENDING: "Learner's licence not issued yet", LL_ACTIVE: "Learner's licence active: waiting period running",
  DL_TEST_ELIGIBLE: "Eligible to book the driving test", LICENSED: "Driving licence issued" };

export default function DocumentsLicence() {
  const { user } = useAuth();
  const lic = useApi<any>("/client/licence");
  const docs = useApi<any[]>(user?.student_id ? `/documents?student_id=${user.student_id}` : null, [user?.student_id]);
  const act = useAction();
  const [type, setType] = useState("AADHAAR");
  const [file, setFile] = useState<File | null>(null);
  async function upload(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return act.setError("Choose a file (JPG, PNG or PDF)");
    if (file.size > 10 * 1024 * 1024) return act.setError("The file is larger than 10 MB");
    const form = new FormData();
    form.append("file", file);
    form.append("doc_type", type);
    if (user?.student_id) form.append("student_id", String(user.student_id));
    const r = await act.run(() => api("/documents/upload", { form }), "Uploaded. The office will verify it.");
    if (r) { setFile(null); (e.target as HTMLFormElement).reset(); docs.reload(); lic.reload(); }
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Documents & licence" subtitle="Upload your documents, follow your licence progress and see official RTO results." />
      <DataState {...lic}>{(d) => (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="Licence status" actions={d.stage ? <Badge value={d.stage} text={STAGE[d.stage]} /> : null}>
            {d.enrollment_id ? <KeyValue items={[["Course", d.course], ["Learner's licence no.", d.learner_licence_no ?? "Not issued"],
              ["Issued", d.learner_licence_issued_on ? fmtDate(d.learner_licence_issued_on) : "—"], ["Expires", d.learner_licence_expires_on ? fmtDate(d.learner_licence_expires_on) : "—"],
              ["Driving test from", d.dl_test_eligible_on ? fmtDate(d.dl_test_eligible_on) : "—"], ["Driving licence no.", d.driving_licence_no ?? "—"]]} />
              : <Empty text="Licence tracking starts with a licence course enrolment." />}
            {d.missing_documents.length > 0 && <div className="mt-4"><Notice tone="warn">Still needed: {d.missing_documents.map(label).join(", ")}</Notice></div>}
          </Card>
          <Card title="Driving test bookings & official results">
            {d.test_bookings.length === 0 && d.test_results.length === 0 ? <Empty text="No tests booked or taken yet." /> : (
              <div className="space-y-3 text-sm">
                {d.test_bookings.map((b: any) => <div key={`b${b.id}`} className="flex justify-between"><span>{label(b.test_type)} test · {fmtDate(b.scheduled_on)}{b.slot_time ? ` ${b.slot_time}` : ""}{b.rto_office ? ` · ${b.rto_office}` : ""}</span><Badge value={b.status} /></div>)}
                {d.test_results.map((t: any) => <div key={`t${t.id}`} className="flex justify-between"><span>{label(t.test_type)} attempt {t.attempt_no} · {fmtDate(t.test_date)}{t.retest_eligible_on ? ` · retest from ${fmtDate(t.retest_eligible_on)}` : ""}</span><Badge value={t.outcome} /></div>)}
                <p className="text-xs text-slate-400">Results are recorded by the office from the RTO’s official outcome.</p>
              </div>
            )}
          </Card>
        </div>
      )}</DataState>
      <div className="grid gap-6 lg:grid-cols-[1fr_2fr]">
        <Card title="Upload a document">
          <form onSubmit={upload} className="space-y-3">
            {act.error && <ErrorBox error={act.error} />}
            <Field label="Document type"><select className="input" value={type} onChange={(e) => setType(e.target.value)}>{TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}</select></Field>
            <Field label="File" hint="JPG, PNG or PDF, up to 10 MB"><input type="file" accept="image/jpeg,image/png,application/pdf" className="input" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
            <button className="btn-primary" disabled={act.busy}>{act.busy ? "Uploading…" : "Upload"}</button>
          </form>
        </Card>
        <Card title="My documents" bodyClass="">
          <DataState {...docs}>{(rows) => rows.length ? (
            <Table head={["Type", "Uploaded", "Status", ""]}>{rows.map((x) => (
              <tr key={x.id}><td className="td">{label(x.doc_type)}</td><td className="td text-xs">{fmtDate(x.created_at)}</td><td className="td"><Badge value={x.status} /></td>
                <td className="td"><a className="link text-xs" href={fileUrl(`/documents/${x.id}/file`)} target="_blank" rel="noreferrer">View</a></td></tr>))}</Table>
          ) : <Empty text="No documents uploaded yet." />}</DataState>
        </Card>
      </div>
      {user?.student_id && <Card title="Test preparation"><TestPanel studentId={user.student_id} role="STUDENT" /></Card>}
    </div>
  );
}
