"use client";
import { useState } from "react";
import { CloseLessonModal } from "@/components/shared";
import { Card, DataState, Empty, ErrorBox, Field, Modal, PageHeader } from "@/components/ui";
import { api, fmtDateTime, label } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";

const SKILLS = ["STEERING", "CLUTCH_CONTROL", "BRAKING", "HILL_START", "REVERSE_PARKING", "PARALLEL_PARKING", "LANE_DISCIPLINE", "TRAFFIC_AWARENESS", "ROAD_SIGNS", "JUNCTION_HANDLING"];

function AssessModal({ lesson, onClose, onDone }: { lesson: any | null; onClose: () => void; onDone: () => void }) {
  const act = useAction();
  const [scores, setScores] = useState<Record<string, { score: string; notes: string }>>({});
  const [fb, setFb] = useState({ summary: "", observations: "", weaknesses: "", recommended_practice: "" });
  async function save() {
    const entries = Object.entries(scores).filter(([, v]) => v.score !== "");
    if (!entries.length && fb.summary.trim().length < 3) return act.setError("Record at least one skill score or the lesson feedback");
    if (entries.some(([, v]) => isNaN(Number(v.score)) || Number(v.score) < 0 || Number(v.score) > 100)) return act.setError("Scores must be between 0 and 100");
    const ok = await act.run(async () => {
      for (const [skill, v] of entries) await api("/skills/assessment", { body: { student_id: lesson.student_id, lesson_id: lesson.id, skill, score: Number(v.score), notes: v.notes.trim() || null } });
      if (fb.summary.trim().length >= 3) await api(`/lessons/${lesson.id}/feedback`, { method: "PUT", body: { summary: fb.summary.trim(), observations: fb.observations.trim() || null, weaknesses: fb.weaknesses.trim() || null, recommended_practice: fb.recommended_practice.trim() || null } });
      return true;
    }, "Assessment saved. The learner can see it in their progress.");
    if (ok) { setScores({}); setFb({ summary: "", observations: "", weaknesses: "", recommended_practice: "" }); onDone(); onClose(); }
  }
  return (
    <Modal title={lesson ? `Assess ${lesson.student_name} · ${fmtDateTime(lesson.start_at)}` : ""} open={!!lesson} onClose={onClose} wide>
      <div className="space-y-4">
        {act.error && <ErrorBox error={act.error} />}
        <div className="grid gap-2">
          {SKILLS.map((s) => (
            <div key={s} className="grid items-center gap-2 sm:grid-cols-[170px_90px_1fr]">
              <span className="text-sm">{label(s)}</span>
              <input className="input py-1" type="number" min={0} max={100} placeholder="0-100" value={scores[s]?.score ?? ""} onChange={(e) => setScores({ ...scores, [s]: { score: e.target.value, notes: scores[s]?.notes ?? "" } })} aria-label={`${label(s)} score`} />
              <input className="input py-1" placeholder="Feedback for this skill (optional)" maxLength={300} value={scores[s]?.notes ?? ""} onChange={(e) => setScores({ ...scores, [s]: { score: scores[s]?.score ?? "", notes: e.target.value } })} aria-label={`${label(s)} notes`} />
            </div>))}
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Lesson feedback"><input className="input" value={fb.summary} onChange={(e) => setFb({ ...fb, summary: e.target.value })} /></Field>
          <Field label="Driving observations"><input className="input" value={fb.observations} onChange={(e) => setFb({ ...fb, observations: e.target.value })} /></Field>
          <Field label="Weaknesses"><input className="input" value={fb.weaknesses} onChange={(e) => setFb({ ...fb, weaknesses: e.target.value })} /></Field>
          <Field label="Recommended practice"><input className="input" value={fb.recommended_practice} onChange={(e) => setFb({ ...fb, recommended_practice: e.target.value })} /></Field>
        </div>
        <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={act.busy} onClick={save}>Save assessment</button></div>
      </div>
    </Modal>
  );
}

export default function StudentAssessment() {
  const q = useApi<any>("/instructor/pending");
  const [closing, setClosing] = useState<any>(null);
  const [assess, setAssess] = useState<any>(null);
  return (
    <div className="space-y-6">
      <PageHeader title="Student assessment" subtitle="Close finished lessons and score skills. Only you, as the learner's instructor, can submit official internal assessments; history is kept." />
      <DataState {...q}>{(d) => (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="Lessons to close" subtitle="Started or finished, attendance not recorded" bodyClass="">
            {d.to_close.length ? <ul className="divide-y divide-slate-100">{d.to_close.map((l: any) => (
              <li key={l.id} className="flex items-center justify-between px-5 py-3 text-sm"><span>{fmtDateTime(l.start_at)} · {l.student_name}</span><button className="btn-primary btn-sm" onClick={() => setClosing(l)}>Close lesson</button></li>))}</ul>
              : <Empty text="Every lesson is closed." />}
          </Card>
          <Card title="Completed lessons without scores" subtitle="Last 14 days" bodyClass="">
            {d.to_assess.length ? <ul className="divide-y divide-slate-100">{d.to_assess.map((l: any) => (
              <li key={l.id} className="flex items-center justify-between px-5 py-3 text-sm"><span>{fmtDateTime(l.start_at)} · {l.student_name}</span><button className="btn-secondary btn-sm" onClick={() => setAssess(l)}>Assess</button></li>))}</ul>
              : <Empty text="All recent lessons are assessed." />}
          </Card>
        </div>
      )}</DataState>
      <CloseLessonModal lesson={closing} onClose={() => setClosing(null)} onDone={q.reload} />
      <AssessModal lesson={assess} onClose={() => setAssess(null)} onDone={q.reload} />
    </div>
  );
}
