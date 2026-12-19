"use client";
import { useState } from "react";
import { api, label, type Role } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, ErrorBox, Field, Loading, Success } from "./ui";

const NEEDS = ["SHORT_STATURE", "LIMITED_LEG_MOBILITY", "LIMITED_ARM_MOBILITY", "REDUCED_GRIP", "HEARING_IMPAIRMENT", "VISUAL_ACCESSIBILITY", "POSTURE_SUPPORT"];
const ADAPT = ["HAND_CONTROLS", "STEERING_KNOB", "PEDAL_EXTENSIONS", "ADJUSTABLE_SEAT_CUSHION", "LUMBAR_SUPPORT", "AUTOMATIC_TRANSMISSION", "PANORAMIC_MIRRORS", "VISUAL_INSTRUCTION_DISPLAY"];

export default function AccessibilityPanel({ studentId, role }: { studentId: number; role: Role }) {
  const q = useApi<any>(`/accessibility/profile/${studentId}`);
  const isOffice = role === "ADMIN" || role === "STAFF";
  const matches = useApi<any>(isOffice && q.data?.status === "VERIFIED" ? `/accessibility/matches/${studentId}` : null, [q.data?.status]);
  const act = useAction();
  const [needs, setNeeds] = useState<string[]>([]);
  const [consent, setConsent] = useState(false);
  const [notes, setNotes] = useState("");
  const [verifier, setVerifier] = useState("");
  const [req, setReq] = useState<string[]>([]);
  const toggle = (arr: string[], v: string, set: (a: string[]) => void) => set(arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v]);

  async function save() {
    if (!consent) return act.setError("The learner's explicit consent is required");
    if (!needs.length) return act.setError("Select at least one requirement");
    const r = await act.run(() => api("/accessibility/profile", { body: { student_id: studentId, consent_given: true, needs, notes: notes || null } }), "Profile saved, awaiting professional verification");
    if (r) q.reload();
  }
  async function verify(approve: boolean) {
    if (verifier.trim().length < 3) return act.setError("Enter the qualified professional's name");
    const r = await act.run(() => api(`/accessibility/profile/${studentId}/verify`, { body: { approve, verifier_name: verifier.trim(), required_adaptations: req } }), approve ? "Verified" : "Rejected");
    if (r) q.reload();
  }
  async function withdraw() {
    if (!window.confirm("Withdraw consent and delete this accessibility profile?")) return;
    const r = await act.run(() => api(`/accessibility/profile/${studentId}`, { method: "DELETE" }).then(() => true), "Profile deleted");
    if (r) q.setData(null), q.reload();
  }

  if (q.loading && !q.data) return <Loading />;
  const p = q.data;
  return (
    <div className="space-y-4">
      <p className="rounded-lg bg-slate-50 p-3 text-xs text-slate-500">Voluntary and consent-based. Visible only to office staff, the learner, and instructors who teach them. FirstGear 360 never decides fitness to drive: adaptations and fitness need a qualified professional.</p>
      {act.error && <ErrorBox error={act.error} />}{act.ok && <Success text={act.ok} />}
      {!p ? (
        role === "INSTRUCTOR" ? <p className="text-sm text-slate-400">No accessibility profile.</p> : (
          <div className="space-y-3">
            <div className="label">Requirements</div>
            <div className="flex flex-wrap gap-2">{NEEDS.map((n) => <button type="button" key={n} onClick={() => toggle(needs, n, setNeeds)} className={`rounded-full border px-3 py-1 text-xs ${needs.includes(n) ? "border-brand-600 bg-brand-600 text-white" : "border-slate-300 text-slate-600"}`}>{label(n)}</button>)}</div>
            <Field label="Notes (need-to-know only)"><input className="input" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={500} /></Field>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={consent} onChange={(e) => setConsent(e.target.checked)} />The learner consents to FirstGear storing this information for lesson arrangements</label>
            <button className="btn-primary" disabled={act.busy} onClick={save}>Save profile</button>
          </div>
        )
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2"><Badge value={p.status} />{p.needs.map((n: string) => <Badge key={n} value="NEW" text={label(n)} />)}{p.visual_instructions && <Badge value="NEW" text="Visual instructions" />}</div>
          {p.verifier_name && <div className="text-xs text-slate-500">Verified by {p.verifier_name}. Required verified adaptations: {p.required_adaptations.length ? p.required_adaptations.map(label).join(", ") : "none"}</div>}
          <div className="space-y-1">{p.considerations.map((c: any) => <div key={c.need} className="text-xs text-slate-600"><b>{label(c.need)}:</b> {c.guidance} Suggested: {c.suggested_adaptations.map(label).join(", ")}</div>)}</div>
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
          {role !== "INSTRUCTOR" && <button className="btn-ghost text-xs text-rose-700" onClick={withdraw}>Withdraw consent & delete</button>}
        </div>
      )}
    </div>
  );
}
