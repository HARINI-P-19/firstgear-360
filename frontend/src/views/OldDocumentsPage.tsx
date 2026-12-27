"use client";
import { useState } from "react";
import { Badge, Card, DataState, ErrorBox, Field, PageHeader, Success, Table } from "@/components/ui";
import { api, fmtDateTime, label } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

const TYPES = ["AADHAAR", "PAN", "PASSPORT", "VOTER_ID", "ADDRESS_PROOF", "LEARNER_LICENCE", "DRIVING_LICENCE", "OTHER"];
const FIELDS = [["full_name", "Full name"], ["date_of_birth", "Date of birth"], ["address", "Address"], ["document_number", "Document number"]] as const;

export default function Documents() {
  const students = useApi<any>("/students?limit=200");
  const list = useApi<any[]>("/documents");
  const act = useAction();
  const [file, setFile] = useState<File | null>(null);
  const [docType, setDocType] = useState("AADHAAR");
  const [studentId, setStudentId] = useState("");
  const [doc, setDoc] = useState<any>(null);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [apply, setApply] = useState(true);

  async function extract() {
    if (!file) return act.setError("Choose a JPG, PNG or PDF file");
    if (file.size > 8 * 1024 * 1024) return act.setError("File must be 8 MB or smaller");
    if (!["image/jpeg", "image/png", "application/pdf"].includes(file.type)) return act.setError("Only JPG, PNG or PDF");
    const form = new FormData();
    form.append("file", file); form.append("doc_type", docType);
    if (studentId) form.append("student_id", studentId);
    const r: any = await act.run(() => api("/documents/extract", { form }));
    if (r) { setDoc(r); setVals({ ...(r.extraction?.fields ?? {}) }); list.reload(); }
  }
  async function verify(approve: boolean) {
    const body: any = { approve, apply_to_student: approve && apply && !!doc.student_id };
    for (const [k] of FIELDS) if (vals[k]) body[k] = vals[k];
    const r = await act.run(() => api(`/documents/${doc.id}/verify`, { body }), approve ? "Verified values saved" : "Extraction rejected");
    if (r) { setDoc(null); setFile(null); list.reload(); }
  }
  const ex = doc?.extraction;
  return (
    <>
      <PageHeader title="Gemma AI smart form filling" subtitle="Local OCR + Gemma (Ollama) suggests values. A person verifies every field before anything is saved." />
      {act.error && <div className="mb-4"><ErrorBox error={act.error} /></div>}{act.ok && <div className="mb-4"><Success text={act.ok} /></div>}
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="1 · Upload">
          <div className="space-y-3">
            <Field label="Document type"><select className="input" value={docType} onChange={(e) => setDocType(e.target.value)}>{TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}</select></Field>
            <Field label="Link to student (optional)"><select className="input" value={studentId} onChange={(e) => setStudentId(e.target.value)}><option value="">— none —</option>{(students.data?.items ?? []).map((s: any) => <option key={s.id} value={s.id}>{s.full_name} · {s.phone}</option>)}</select></Field>
            <Field label="File (JPG / PNG / PDF, max 8 MB)"><input type="file" accept="image/jpeg,image/png,application/pdf" className="input" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
            <button className="btn-primary" disabled={act.busy} onClick={extract}>{act.busy ? "Reading document…" : "Upload & extract"}</button>
            <p className="text-xs text-slate-400">Files are stored under random names; document text is never written to logs. Nothing is submitted to any authority.</p>
          </div>
        </Card>
        <Card title="2 · Verify extracted values">
          {!doc ? <p className="text-sm text-slate-400">Upload a document to see suggestions.</p> : (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-2"><Badge value="NEW" text={`Engine: ${ex.engine}`} />{ex.engine.startsWith("fallback") && <Badge value="PENDING" text="Gemma offline: regex fallback" />}{ex.missing_fields?.length > 0 && <Badge value="PENDING" text={`${ex.missing_fields.length} missing / uncertain`} />}</div>
              {ex.message && <p className="text-sm text-amber-700">{ex.message}</p>}
              {FIELDS.map(([k, l]) => {
                const c = ex.extraction_confidence?.[k];
                return (
                  <Field key={k} label={l} hint={c ? `confidence: ${c.replace(/_/g, " ")}` : "not found: enter manually"}>
                    <input className={`input ${!vals[k] ? "border-amber-300 bg-amber-50/40" : c === "medium" ? "border-amber-300" : ""}`} type={k === "date_of_birth" ? "date" : "text"} value={vals[k] ?? ""} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} />
                  </Field>
                );
              })}
              {doc.student_id && <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={apply} onChange={(e) => setApply(e.target.checked)} />Update the student’s record with these confirmed values</label>}
              <div className="flex gap-2"><button className="btn-primary" disabled={act.busy} onClick={() => verify(true)}>Confirm values</button><button className="btn-secondary" disabled={act.busy} onClick={() => verify(false)}>Reject</button></div>
            </div>
          )}
        </Card>
      </div>
      <Card title="Recent documents" className="mt-6">
        <DataState {...list} empty={(d) => (d.length ? null : "No documents yet")}>
          {(d) => <Table head={["Type", "File", "Student", "Status", "Engine", "Uploaded"]}>{d.map((x) => <tr key={x.id}><td className="td">{label(x.doc_type)}</td><td className="td">{x.original_filename}</td><td className="td">{x.student_id ?? "—"}</td><td className="td"><Badge value={x.status} /></td><td className="td text-xs">{x.extraction_engine ?? "—"}</td><td className="td text-xs">{fmtDateTime(x.created_at)}</td></tr>)}</Table>}
        </DataState>
      </Card>
    </>
  );
}
