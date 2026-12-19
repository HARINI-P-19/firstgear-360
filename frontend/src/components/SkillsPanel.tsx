"use client";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useState } from "react";
import { api, fmtDate, label, type Role } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, DataState, ErrorBox, ScoreBar, Success, Table } from "./ui";

export default function SkillsPanel({ studentId, role }: { studentId: number; role: Role }) {
  const q = useApi<any>(`/skills/${studentId}`);
  const act = useAction();
  const [skill, setSkill] = useState("HILL_START");
  const [score, setScore] = useState("");
  const [notes, setNotes] = useState("");
  async function record() {
    const n = Number(score);
    if (score === "" || Number.isNaN(n) || n < 0 || n > 100) return act.setError("Score must be between 0 and 100");
    const r = await act.run(() => api("/skills/assessment", { body: { student_id: studentId, skill, score: n, notes: notes || null } }), `${label(skill)} assessment recorded`);
    if (r) { setScore(""); setNotes(""); q.reload(); }
  }
  async function approveL4(s: string) {
    const r = await act.run(() => api(`/skills/${studentId}/level`, { body: { skill: s, level: 4 } }), "Level 4 approved");
    if (r) q.reload();
  }
  return (
    <DataState {...q}>
      {(d) => {
        const hist = d.history.filter((h: any) => h.skill === skill).map((h: any) => ({ date: fmtDate(h.assessed_at), score: h.score, source: h.source }));
        return (
          <div className="space-y-5">
            {act.error && <ErrorBox error={act.error} />}{act.ok && <Success text={act.ok} />}
            <Table head={["Skill", "Score", "Level", "Assessments", ""]}>
              {d.skills.map((s: any) => (
                <tr key={s.skill} className={skill === s.skill ? "bg-brand-50/50" : ""}>
                  <td className="td"><button className="text-left hover:underline" onClick={() => setSkill(s.skill)}>{label(s.skill)}</button></td>
                  <td className="td">{s.assessed ? <ScoreBar value={s.score} /> : <span className="text-xs text-slate-400">not yet assessed</span>}</td>
                  <td className="td text-xs">{s.level}{s.level_label ? ` · ${s.level_label}` : ""}</td>
                  <td className="td tabular-nums">{s.assessments}</td>
                  <td className="td">{role !== "STUDENT" && s.level === 3 && s.score >= 70 && <button className="btn-secondary !py-1 text-xs" onClick={() => approveL4(s.skill)}>Approve level 4</button>}</td>
                </tr>
              ))}
            </Table>
            {role !== "STUDENT" && (
              <div className="flex flex-wrap items-end gap-2 rounded-lg border border-slate-200 p-3">
                <div className="text-sm font-medium text-navy-900">Record assessment: {label(skill)}</div>
                <input className="input !w-24" type="number" min={0} max={100} placeholder="0-100" value={score} onChange={(e) => setScore(e.target.value)} />
                <input className="input !w-64" placeholder="Notes (optional)" maxLength={300} value={notes} onChange={(e) => setNotes(e.target.value)} />
                <button className="btn-primary" disabled={act.busy} onClick={record}>Record assessment</button>
                <span className="text-xs text-slate-400">Click a skill name to choose it</span>
              </div>
            )}
            <div>
              <div className="mb-2 text-sm font-medium text-navy-900">{label(skill)}: assessment history (kept, never overwritten)</div>
              {hist.length ? (
                <ResponsiveContainer width="100%" height={200}>
                  <LineChart data={hist} margin={{ left: 0, right: 12, top: 8 }}>
                    <CartesianGrid vertical={false} stroke="#EEF2F6" />
                    <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#64748B" }} tickLine={false} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#64748B" }} tickLine={false} axisLine={false} width={32} />
                    <Tooltip formatter={(v: any, _n, p: any) => [v, `Score (${label(p.payload.source)})`]} />
                    <Line type="monotone" dataKey="score" stroke="#0891A2" strokeWidth={2} dot={{ r: 4 }} />
                  </LineChart>
                </ResponsiveContainer>
              ) : <p className="text-sm text-slate-400">No assessments for this skill yet.</p>}
              <p className="mt-1 text-xs text-slate-400">{d.method}. Sources: {[...new Set(d.history.map((h: any) => h.source))].map((s: any) => <Badge key={s} value={s === "SYNTHETIC_DEMO" ? "DEMO" : "NEW"} text={label(s)} />)}</p>
            </div>
          </div>
        );
      }}
    </DataState>
  );
}
