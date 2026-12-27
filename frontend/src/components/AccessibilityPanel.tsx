"use client";
import { useState } from "react";
import { api, label, type Role } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, ErrorBox, Field, Loading, Notice } from "./ui";
import { useConfirm } from "./ui/ConfirmDialog";

export const NEEDS: [string, string][] = [["SHORT_STATURE", "Height-related support"], ["PEDAL_REACH", "Difficulty reaching pedals"],
  ["SEAT_ADJUSTMENT", "Difficulty adjusting the seat"], ["STEERING_REACH", "Steering reach"], ["LIMITED_LEG_MOBILITY", "Limited leg mobility"],
  ["LIMITED_ARM_MOBILITY", "Limited arm mobility"], ["REDUCED_GRIP", "Limited hand / grip strength"], ["HEARING_IMPAIRMENT", "Hearing accessibility"],
  ["VISUAL_ACCESSIBILITY", "Visual accessibility"], ["POSTURE_SUPPORT", "Posture support"], ["OTHER", "Other (describe)"]];
const NEED_LABEL = Object.fromEntries(NEEDS);
export const ADAPT = ["ADJUSTABLE_SEAT_CUSHION", "PEDAL_EXTENSIONS", "TELESCOPIC_STEERING", "STEERING_KNOB", "HAND_CONTROLS", "LUMBAR_SUPPORT",
  "AUTOMATIC_TRANSMISSION", "PANORAMIC_MIRRORS", "VISUAL_INSTRUCTION_DISPLAY"];

export default function AccessibilityPanel({ studentId, role }: { studentId: number; role: Role }) {
  const q = useApi<any>(`/accessibility/profile/${studentId}`);
  const isOffice = role === "ADMIN" || role === "STAFF";
  const matches = useApi<any>(isOffice && q.data?.status === "VERIFIED" ? `/accessibility/matches/${studentId}` : null, [q.data?.status]);
  const act = useAction();
  const confirm = useConfirm();
  const [needs, setNeeds] = useState<string[]>([]);
  const [other, setOther] = useState("");
  const [written, setWritten] = useState(false);
  const [visual, setVisual] = useState(false);
  const [consent, setConsent] = useState(false);
  const [notes, setNotes] = useState("");
  const [verifier, setVerifier] = useState("");
  const [req, setReq] = useState<string[]>([]);
  const toggle = (arr: string[], v: string, set: (a: string[]) => void) => set(arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v]);

  async function save() {
    if (!consent) return act.setError("The learner's explicit consent is required");
    if (!needs.length) return act.setError("Select at least one requirement");
    if (needs.includes("OTHER") && other.trim().length < 3) return act.setError("Describe the support you need under 'Other'");
    const r = await act.run(() => api("/accessibility/profile", { body: { student_id: studentId, consent_given: true, needs, notes: notes || null,
      other_details: needs.includes("OTHER") ? other.trim() : null, written_instructions: written, visual_instructions: visual } }),
      "Request saved. The office will arrange a review with a qualified professional");
    if (r) q.reload();
  }
  async function verify(approve: boolean) {
    if (verifier.trim().length < 3) return act.setError("Enter the qualified professional's name");
    const r = await act.run(() => api(`/accessibility/profile/${studentId}/verify`, { body: { approve, verifier_name: verifier.trim(), required_adaptations: req } }), approve ? "Verified" : "Rejected");
    if (r) q.reload();
  }
  async function withdraw() {
    if (!(await confirm({ title: "Withdraw consent?", message: "This deletes the accessibility profile. Lessons will no longer be matched to adapted vehicles.", confirmLabel: "Withdraw and delete", tone: "danger" }))) return;
    const r = await act.run(() => api(`/accessibility/profile/${studentId}`, { method: "DELETE" }).then(() => true), "Profile deleted");
    if (r) { q.setData(null); q.reload(); }
  }

  if (q.loading && !q.data) return <Loading />;
  const p = q.data;
  if (role === "INSTRUCTOR") {
    if (!p) return <p className="text-sm text-slate-400">No verified accessibility arrangements for this learner.</p>;
    return (
      <div className="space-y-2 text-sm">
        <div className="flex flex-wrap gap-1.5">{p.needs.map((n: string) => <Badge key={n} value="ACTIVE" text={NEED_LABEL[n] ?? label(n)} />)}</div>
        {p.required_adaptations.length > 0 && <div><span className="text-slate-500">Use a vehicle with:</span> {p.required_adaptations.map(label).join(", ")}</div>}
        {p.visual_instructions && <div>Use visual / hand-signal instructions agreed before driving.</div>}
        {p.written_instructions && <div>Give written lesson instructions.</div>}
        {p.notes && <div className="text-slate-600">Note: {p.notes}</div>}
        <ul className="list-disc pl-5 text-xs text-slate-500">{p.lesson_guidance.map((g: string) => <li key={g}>{g}</li>)}</ul>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <Notice>Voluntary and consent-based. Visible only to management, the learner, and instructors who teach them (verified arrangements only). FIRSTGEAR 360 never decides whether anyone can drive and never prescribes modifications: a qualified professional does.</Notice>
      {act.error && <ErrorBox error={act.error} />}
      {!p ? (
        (

          <div className="space-y-3">
            <div className="label">Requirements</div>
            <div className="flex flex-wrap gap-2">{NEEDS.map(([n, l]) => <button type="button" key={n} aria-pressed={needs.includes(n)} onClick={() => toggle(needs, n, setNeeds)} className={`rounded-full border px-3 py-1 text-xs ${needs.includes(n) ? "border-brand-600 bg-brand-600 text-white" : "border-slate-300 text-slate-600 hover:border-slate-400"}`}>{l}</button>)}</div>
            {needs.includes("OTHER") && <Field label="Describe the support you need"><input className="input" value={other} onChange={(e) => setOther(e.target.value)} maxLength={300} /></Field>}
            <div className="flex flex-wrap gap-4">
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={visual} onChange={(e) => setVisual(e.target.checked)} />Visual instruction support</label>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={written} onChange={(e) => setWritten(e.target.checked)} />Written lesson instructions</label>
            </div>
            <Field label="Anything the instructor should know (optional, keep it brief)"><input className="input" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={500} /></Field>
            <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-0.5 accent-brand-600" checked={consent} onChange={(e) => setConsent(e.target.checked)} />I consent to FIRSTGEAR 360 storing this information so the school can arrange suitable lessons and vehicles. I can withdraw it at any time.</label>
            <button className="btn-primary" disabled={act.busy} onClick={save}>Request support</button>
          </div>
        )
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2"><Badge value={p.status} />{p.needs.map((n: string) => <Badge key={n} value="NEW" text={NEED_LABEL[n] ?? label(n)} />)}{p.visual_instructions && <Badge value="NEW" text="Visual instructions" />}{p.written_instructions && <Badge value="NEW" text="Written instructions" />}</div>
          {p.verifier_name && <div className="text-xs text-slate-500">Verified by {p.verifier_name}. Required verified adaptations: {p.required_adaptations.length ? p.required_adaptations.map(label).join(", ") : "none"}</div>}
          <div className="space-y-1">{p.considerations.map((c: any) => <div key={c.need} className="text-xs text-slate-600"><b>{NEED_LABEL[c.need] ?? label(c.need)}:</b> {c.guidance} Suggested: {c.suggested_adaptations.map(label).join(", ")}</div>)}</div>
          {isOffice && p.status !== "VERIFIED" && (
            <div className="rounded-lg border border-slate-200 p-3">
              <div className="mb-2 text-sm font-medium">Record professional verification</div>
              <Field label="Qualified professional"><input className="input" value={verifier} onChange={(e) => setVerifier(e.target.value)} placeholder="e.g. Dr. R. Sundar, Occupational Therapist" /></Field>
              <div className="label mt-3">Adaptations the professional requires</div>
              <div className="flex flex-wrap gap-2">{ADAPT.map((a) => <button type="button" key={a} onClick={() => toggle(req, a, setReq)} className={`rounded-full border px-3 py-1 text-xs ${req.includes(a) ? "border-brand-600 bg-brand-600 text-white" : "border-slate-300 text-slate-600"}`}>{label(a)}</button>)}</div>
              <div className="mt-3 flex gap-2"><button className="btn-primary" disabled={act.busy} onClick={() => verify(true)}>Verify</button><button className="btn-secondary" disabled={act.busy} onClick={() => verify(false)}>Reject</button></div>
            </div>
          )}
          {matches.data && (
            <div className="grid gap-4 md:grid-cols-2">
              <div><div className="label">Compatible vehicles</div>{matches.data.vehicles.map((v: any) => <div key={v.vehicle_id} className="flex justify-between text-xs"><span>{v.code}</span>{v.compatible ? <Badge value="VERIFIED" text="Compatible" /> : <span className="text-slate-400">{v.missing.length ? `missing ${v.missing.map(label).join(", ")}` : v.operational_issues[0]}</span>}</div>)}</div>
              <div><div className="label">Instructors</div>{matches.data.instructors.map((i: any) => <div key={i.instructor_id} className="flex justify-between text-xs"><span>{i.name}</span>{i.compatible ? <Badge value="VERIFIED" text="Suitable" /> : <span className="text-slate-400">{i.notes[0] ?? "unavailable"}</span>}</div>)}</div>
            </div>
          )}
          {<button className="btn-ghost text-xs text-rose-700" onClick={withdraw}>Withdraw consent & delete</button>}
        </div>
      )}
    </div>
  );
}
