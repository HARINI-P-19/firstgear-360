"use client";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth";
import { PasswordCard } from "@/components/shared";
import { Card, DataState, ErrorBox, Field, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

export default function Profile() {
  const { user } = useAuth();
  const q = useApi<any>(user?.student_id ? `/students/${user.student_id}` : null, [user?.student_id]);
  const act = useAction();
  const [f, setF] = useState<any>(null);
  useEffect(() => { if (q.data) { const s = q.data.student ?? q.data; setF({ phone: s.phone ?? "", email: s.email ?? "", address: s.address ?? "", needs_pickup: !!s.needs_pickup }); } }, [q.data]);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!/^[6-9]\d{9}$/.test(f.phone)) return act.setError("Enter a 10-digit Indian mobile number");
    if (f.email && !/^\S+@\S+\.\S+$/.test(f.email)) return act.setError("Enter a valid email");
    const r = await act.run(() => api(`/students/${user!.student_id}`, { method: "PATCH", body: { phone: f.phone, email: f.email || null, address: f.address || null, needs_pickup: f.needs_pickup } }), "Profile updated");
    if (r) q.reload();
  }
  return (
    <div className="space-y-6">
      <PageHeader title="My profile" subtitle="Keep your contact details and pickup preference up to date." />
      <DataState {...q}>{(d) => { const s = d.student ?? d; return f && (
        <Card title={`${s.full_name} · FG-${String(s.id).padStart(5, "0")}`}>
          <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
            {act.error && <div className="sm:col-span-2"><ErrorBox error={act.error} /></div>}
            <Field label="Mobile"><input className="input" inputMode="numeric" maxLength={10} value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value.replace(/\D/g, "") })} /></Field>
            <Field label="Email"><input className="input" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
            <Field label="Address" className="sm:col-span-2"><input className="input" maxLength={300} value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} /></Field>
            <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" className="accent-brand-600" checked={f.needs_pickup} disabled={s.pickup_lat == null} onChange={(e) => setF({ ...f, needs_pickup: e.target.checked })} />
              Pick me up from home for lessons{s.pickup_lat == null && <span className="text-xs text-slate-400">(ask the office to set your pickup point first)</span>}</label>
            <div className="sm:col-span-2"><button className="btn-primary" disabled={act.busy}>Save changes</button></div>
          </form>
        </Card>
      ); }}</DataState>
      <PasswordCard />
    </div>
  );
}
