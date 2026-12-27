"use client";
import { useState } from "react";
import { CloseLessonModal, LessonDetailModal, ScheduleCalendar } from "@/components/shared";
import { Card, DataState, KeyValue, Modal, PageHeader, Badge } from "@/components/ui";
import { addDays, fmtDateTime, fmtTime, todayStr } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export default function InstructorSchedule() {
  const [mode, setMode] = useState<"day" | "week">("day");
  const [day, setDay] = useState(todayStr());
  const to = addDays(day, mode === "day" ? 0 : 6);
  const q = useApi<any[]>(`/lessons?date_from=${day}&date_to=${to}&limit=500`, [day, mode]);
  const [pick, setPick] = useState<any>(null);
  const [closing, setClosing] = useState<any>(null);
  const [detail, setDetail] = useState<number | null>(null);
  return (
    <div className="space-y-4">
      <PageHeader title="My schedule" subtitle="Your lessons only. Double-booking is blocked by the database, so every slot shown is yours alone." />
      <Card bodyClass="">
        <DataState {...q} skeleton={<div className="skeleton m-4 h-80" />}>{(rows) => <ScheduleCalendar lessons={rows} mode={mode} onMode={setMode} day={day} onDay={setDay} onPick={setPick} />}</DataState>
      </Card>
      <Modal title={pick ? `${pick.student_name} · ${fmtDateTime(pick.start_at)}` : ""} open={!!pick} onClose={() => setPick(null)}>
        {pick && <div className="space-y-4">
          <KeyValue items={[["Time", `${fmtTime(pick.start_at)}–${fmtTime(pick.end_at)}`], ["Status", <Badge key="s" value={pick.status} />], ["Vehicle", `${pick.vehicle_code} · ${pick.vehicle_registration}`],
            ["Pickup", pick.pickup_address ?? "At the school"], ["Source", pick.allocation_source === "REALLOCATION" ? "Substitution" : pick.allocation_source.toLowerCase()],
            ...(pick.support_notes ? [["Support notes", pick.support_notes] as [string, any]] : [])]} />
          <div className="flex justify-end gap-2">
            <button className="btn-secondary" onClick={() => { setDetail(pick.id); setPick(null); }}>Feedback & scores</button>
            {pick.status === "SCHEDULED" && new Date(pick.start_at).getTime() <= Date.now() + 15 * 60000 && <button className="btn-primary" onClick={() => { setClosing(pick); setPick(null); }}>Close lesson</button>}
          </div>
        </div>}
      </Modal>
      <CloseLessonModal lesson={closing} onClose={() => setClosing(null)} onDone={q.reload} />
      <LessonDetailModal lessonId={detail} onClose={() => setDetail(null)} />
    </div>
  );
}
