"use client";
import { useState } from "react";
import { ErrorBox, Field } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import { validateDob, validateName, validatePhone } from "@/lib/validate";

export default function StudentForm({ onDone, initial, submitPath = "/students" }: { onDone: (s: any) => void; initial?: Partial<Record<string, string>>; submitPath?: string }) {
  const courses = useApi<any[]>("/courses");
  const act = useAction();
  const [f, setF] = useState<Record<string, any>>({ full_name: "", phone: "", email: "", date_of_birth: "", address: "", course_id: "", needs_pickup: false, pickup_lat: "", pickup_lng: "", create_login: false, password: "", ...initial });
  const [errs, setErrs] = useState<Record<string, string | null>>({});
  const set = (k: string, v: any) => setF({ ...f, [k]: v });
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const v: Record<string, string | null> = { full_name: validateName(f.full_name), phone: validatePhone(f.phone), date_of_birth: validateDob(f.date_of_birth) };
    if (f.needs_pickup && (!f.pickup_lat || !f.pickup_lng)) v.pickup_lat = "Pickup coordinates required for home pickup";
    if (f.pickup_lat && (Number(f.pickup_lat) < -90 || Number(f.pickup_lat) > 90)) v.pickup_lat = "Latitude must be -90..90";
    if (f.create_login && (!f.email || f.password.length < 8)) v.password = "Email and an 8+ character password are needed for a login";
    setErrs(v);
    if (Object.values(v).some(Boolean)) return;
    const body = { ...f, email: f.email || null, address: f.address || null, course_id: f.course_id ? Number(f.course_id) : null,
      pickup_lat: f.pickup_lat ? Number(f.pickup_lat) : null, pickup_lng: f.pickup_lng ? Number(f.pickup_lng) : null, password: f.create_login ? f.password : null };
    const r = await act.run(() => api(submitPath, { body }));
    if (r) onDone(r);
  }
  return (
    <form onSubmit={submit} className="space-y-3" noValidate>
      {act.error && <ErrorBox error={act.error} />}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Full name *" error={errs.full_name}><input className="input" value={f.full_name} onChange={(e) => set("full_name", e.target.value)} /></Field>
        <Field label="Mobile *" error={errs.phone}><input className="input" value={f.phone} onChange={(e) => set("phone", e.target.value)} placeholder="98765 43210" /></Field>
        <Field label="Date of birth *" error={errs.date_of_birth}><input type="date" className="input" value={f.date_of_birth} onChange={(e) => set("date_of_birth", e.target.value)} /></Field>
        <Field label="Email"><input className="input" type="email" value={f.email} onChange={(e) => set("email", e.target.value)} /></Field>
        <Field label="Course"><select className="input" value={f.course_id} onChange={(e) => set("course_id", e.target.value)}><option value="">Enrol later</option>{(courses.data ?? []).filter((c) => c.is_active).map((c) => <option key={c.id} value={c.id}>{c.name} · ₹{Number(c.price)}{c.lesson_count ? "" : "/lesson"}</option>)}</select></Field>
        <Field label="Address"><input className="input" value={f.address} onChange={(e) => set("address", e.target.value)} maxLength={500} /></Field>
      </div>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={f.needs_pickup} onChange={(e) => set("needs_pickup", e.target.checked)} />Home pickup requested</label>
      {f.needs_pickup && <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Pickup latitude" error={errs.pickup_lat}><input className="input" value={f.pickup_lat} onChange={(e) => set("pickup_lat", e.target.value)} placeholder="13.0850" /></Field>
        <Field label="Pickup longitude"><input className="input" value={f.pickup_lng} onChange={(e) => set("pickup_lng", e.target.value)} placeholder="80.2101" /></Field>
      </div>}
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={f.create_login} onChange={(e) => set("create_login", e.target.checked)} />Create a student portal login</label>
      {f.create_login && <Field label="Initial password (8+ chars)" error={errs.password}><input className="input" type="password" value={f.password} onChange={(e) => set("password", e.target.value)} /></Field>}
      <div className="flex justify-end"><button className="btn-primary" disabled={act.busy}>{act.busy ? "Saving…" : "Register student"}</button></div>
    </form>
  );
}

