"use client";
import { useState } from "react";
import { RoleOnly, useAuth } from "@/components/auth";
import { PasswordCard } from "@/components/shared";
import { Badge, Card, DataState, Empty, ErrorBox, Field, Modal, PageHeader, Table, Tabs } from "@/components/ui";
import { DataTable } from "@/components/ui/DataTable";
import { useConfirm } from "@/components/ui/ConfirmDialog";
import { api, fmtDateTime, label } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

function Rules() {
  const { user } = useAuth();
  const q = useApi<any[]>("/settings");
  const act = useAction({ toastErrors: true });
  const [draft, setDraft] = useState<Record<string, any>>({});
  const admin = user?.role === "ADMIN";
  async function save(r: any) {
    const v = draft[r.key];
    const value = r.kind === "int" || r.kind === "decimal" ? Number(v) : v;
    if (await act.run(() => api(`/settings/${r.key}`, { method: "PUT", body: { value } }), `${r.label} saved`)) { setDraft((d) => { const n = { ...d }; delete n[r.key]; return n; }); q.reload(); }
  }
  async function reset(r: any) { if (await act.run(() => api(`/settings/${r.key}`, { method: "DELETE" }), `${r.label} reset to default`)) q.reload(); }
  return (
    <DataState {...q}>{(rows) => {
      const groups = Array.from(new Set(rows.map((r) => r.group)));
      return (
        <div className="space-y-6">
          {!admin && <p className="text-sm text-slate-500">Only the owner (admin) can change these rules.</p>}
          {groups.map((g) => (
            <Card key={g} title={g} bodyClass="divide-y divide-slate-100">
              {rows.filter((r) => r.group === g).map((r) => {
                const v = r.key in draft ? draft[r.key] : r.value;
                const dirty = r.key in draft;
                return (
                  <div key={r.key} className="grid items-center gap-3 px-5 py-3 md:grid-cols-[1fr_280px_auto]">
                    <div><div className="text-sm font-medium text-slate-800">{r.label}{r.overridden && <span className="ml-2"><Badge value="ACTIVE" text="Changed" /></span>}</div>{r.help && <div className="text-xs text-slate-500">{r.help}</div>}</div>
                    <div>
                      {r.kind === "bool" ? (
                        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" disabled={!admin} checked={!!v} onChange={(e) => setDraft({ ...draft, [r.key]: e.target.checked })} />{v ? "On" : "Off"}</label>
                      ) : r.kind === "doc_list" ? (
                        <div className="flex flex-wrap gap-1">{r.options.map((o: string) => <button key={o} type="button" disabled={!admin} aria-pressed={v.includes(o)}
                          onClick={() => setDraft({ ...draft, [r.key]: v.includes(o) ? v.filter((x: string) => x !== o) : [...v, o] })}
                          className={`rounded-full border px-2 py-0.5 text-[11px] ${v.includes(o) ? "border-brand-600 bg-brand-600 text-white" : "border-slate-300 text-slate-600"}`}>{label(o)}</button>)}</div>
                      ) : <input className="input" disabled={!admin} type={r.kind === "str" ? "text" : "number"} min={r.min ?? undefined} max={r.max ?? undefined} value={v ?? ""} onChange={(e) => setDraft({ ...draft, [r.key]: e.target.value })} />}
                    </div>
                    {admin && <div className="flex gap-1">{dirty && <button className="btn-primary btn-sm" disabled={act.busy} onClick={() => save(r)}>Save</button>}{r.overridden && !dirty && <button className="btn-ghost btn-sm" onClick={() => reset(r)}>Reset</button>}</div>}
                  </div>
                );
              })}
            </Card>
          ))}
        </div>
      );
    }}</DataState>
  );
}

function Users() {
  const { user } = useAuth();
  const q = useApi<any[]>("/users");
  const act = useAction({ toastErrors: true });
  const confirm = useConfirm();
  const [add, setAdd] = useState(false);
  const [f, setF] = useState({ email: "", full_name: "", role: "STAFF", password: "" });
  async function create() {
    if (!/^\S+@\S+\.\S+$/.test(f.email) || f.full_name.trim().length < 2 || f.password.length < 8) return act.setError("Fill name, a valid email and a temporary password of 8+ characters");
    if (await act.run(() => api("/users", { body: f }), "Account created")) { setAdd(false); setF({ email: "", full_name: "", role: "STAFF", password: "" }); q.reload(); }
  }
  async function toggle(u: any) {
    if (!(await confirm({ title: `${u.is_active ? "Deactivate" : "Reactivate"} ${u.full_name}?`, tone: u.is_active ? "danger" : "primary", confirmLabel: u.is_active ? "Deactivate" : "Reactivate",
      message: u.is_active ? "They are signed out everywhere and cannot sign in." : undefined }))) return;
    if (await act.run(() => api(`/users/${u.id}`, { method: "PATCH", body: { is_active: !u.is_active } }), "Account updated")) q.reload();
  }
  async function reset(u: any) {
    const pw = await confirm({ title: `Set a temporary password for ${u.full_name}`, confirmLabel: "Set password", message: "They are signed out everywhere. Share it in person and ask them to change it.",
      reason: { label: "Temporary password (8+ characters)", minLength: 8 } });
    if (typeof pw !== "string") return;
    if (await act.run(() => api(`/users/${u.id}/reset-password`, { body: { new_password: pw } }), "Temporary password set")) q.reload();
  }
  return (
    <Card bodyClass="" title="User accounts" actions={<button className="btn-primary btn-sm" onClick={() => setAdd(true)}>New management account</button>}>
      <DataTable rows={q.data} loading={q.loading} rowKey={(u) => u.id} search={(u) => `${u.full_name} ${u.email}`}
        filters={[{ key: "r", label: "Role", options: ["ADMIN", "STAFF", "INSTRUCTOR", "STUDENT"].map((r) => ({ value: r, label: label(r) })), match: (u, v) => u.role === v }]}
        columns={[{ key: "full_name", header: "Name", sort: (u) => u.full_name }, { key: "email", header: "Email" }, { key: "role", header: "Role", render: (u) => label(u.role) },
          { key: "active", header: "Status", render: (u) => <Badge value={u.is_active ? "ACTIVE" : "OFFLINE"} text={u.is_active ? "Active" : "Deactivated"} /> },
          { key: "created", header: "Created", sort: (u) => u.created_at, render: (u) => fmtDateTime(u.created_at) },
          { key: "act", header: "", render: (u) => u.id === user?.id ? <span className="text-xs text-slate-400">You</span> : <div className="flex gap-1"><button className="btn-ghost btn-sm" onClick={() => reset(u)}>Reset password</button><button className="btn-ghost btn-sm" onClick={() => toggle(u)}>{u.is_active ? "Deactivate" : "Reactivate"}</button></div> }]} />
      <Modal title="New management account" open={add} onClose={() => setAdd(false)}>
        <div className="space-y-3">
          {act.error && <ErrorBox error={act.error} />}
          <Field label="Full name"><input className="input" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
          <Field label="Email"><input className="input" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="Role"><select className="input" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="STAFF">Staff (office)</option><option value="ADMIN">Admin (owner)</option></select></Field>
          <Field label="Temporary password"><input className="input" type="password" autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
          <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => setAdd(false)}>Cancel</button><button className="btn-primary" disabled={act.busy} onClick={create}>Create</button></div>
        </div>
      </Modal>
    </Card>
  );
}

function Audit() {
  const [action, setAction] = useState("");
  const q = useApi<any[]>(`/audit-logs?limit=300${action ? `&action=${encodeURIComponent(action)}` : ""}`, [action]);
  return (
    <Card bodyClass="" title="Audit log" subtitle="Every management override, approval and sensitive change" actions={<input className="input w-56 py-1.5" placeholder="Filter by action, e.g. leave" value={action} onChange={(e) => setAction(e.target.value)} />}>
      <DataState {...q}>{(rows) => rows.length ? (
        <Table head={["When", "Who", "Action", "Record", "Details"]}>{rows.map((a) => <tr key={a.id}><td className="td whitespace-nowrap text-xs">{fmtDateTime(a.created_at)}</td><td className="td text-xs">{a.actor_name ?? "System"}</td>
          <td className="td font-mono text-xs">{a.action}</td><td className="td text-xs">{a.entity_type}{a.entity_id ? ` #${a.entity_id}` : ""}</td><td className="td max-w-md truncate text-xs text-slate-500" title={JSON.stringify(a.details)}>{a.details ? JSON.stringify(a.details) : "—"}</td></tr>)}</Table>
      ) : <Empty text="No matching entries." />}</DataState>
    </Card>
  );
}

export default function Settings() {
  return (
    <div>
      <PageHeader title="Settings & administration" subtitle="Business rules, accounts, audit trail and your own password." />
      <Tabs tabs={[{ key: "rules", label: "Business rules", content: () => <Rules /> },
        { key: "users", label: "Users", content: () => <RoleOnly roles={["ADMIN"]}><Users /></RoleOnly> },
        { key: "audit", label: "Audit log", content: () => <RoleOnly roles={["ADMIN"]}><Audit /></RoleOnly> },
        { key: "profile", label: "My password", content: () => <PasswordCard /> }]} />
    </div>
  );
}
