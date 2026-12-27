"use client";
import { useState } from "react";
import { api, fmtTime, todayStr } from "@/lib/api";
import { useAction, useApi } from "@/lib/useApi";
import { ErrorBox, Field, Loading } from "./ui";

/** Available-slot search + booking for one enrollment. Used by office staff and by students. */
export default function BookLesson({ enrollmentId, onBooked, allowExtra = false, bookPath }: {
  enrollmentId: number; onBooked?: () => void; allowExtra?: boolean; /** e.g. /leave/queue/5/book for a recovery-queue replacement */ bookPath?: string;
}) {
  const [day, setDay] = useState(todayStr(1));
  const slots = useApi<any>(`/scheduling/available-slots?enrollment_id=${enrollmentId}&day=${day}`, [day]);
  const act = useAction();
  const [extra, setExtra] = useState(false);
  async function book(start: string, o: any) {
    const body = bookPath ? { instructor_id: o.instructor_id, vehicle_id: o.vehicle_id, start_at: start }
      : { enrollment_id: enrollmentId, instructor_id: o.instructor_id, vehicle_id: o.vehicle_id, start_at: start, allow_extra: extra };
    const r = await act.run(() => api(bookPath ?? "/lessons", { body }),
      `Booked ${fmtTime(start)} with ${o.instructor_name} in ${o.vehicle_code}`);
    if (r) { slots.reload(); onBooked?.(); }
  }
  return (
    <div className="space-y-3">
      <Field label="Day"><input type="date" className="input" value={day} min={todayStr()} onChange={(e) => setDay(e.target.value)} /></Field>
      {allowExtra && <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={extra} onChange={(e) => setExtra(e.target.checked)} />Allow a billed extra lesson if the course allowance is used up</label>}
      {act.error && <ErrorBox error={act.error} />}
      {slots.loading && !slots.data ? <Loading text="Searching free instructor + vehicle combinations…" /> : slots.error ? <ErrorBox error={slots.error} /> : (
        slots.data?.slots?.length ? (
          <div className="grid max-h-96 gap-2 overflow-y-auto sm:grid-cols-2">
            {slots.data.slots.map((s: any) => (
              <div key={s.start_at} className="rounded-lg border border-slate-200 p-2">
                <div className="text-sm font-medium text-navy-900">{fmtTime(s.start_at)}–{fmtTime(s.end_at)}</div>
                <div className="mt-1 flex flex-wrap gap-1">
                  {s.options.map((o: any) => (
                    <button key={o.instructor_id} className="btn-secondary !px-2 !py-1 text-xs" disabled={act.busy} onClick={() => book(s.start_at, o)}>{o.instructor_name.split(" ")[0]} · {o.vehicle_code}</button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        ) : <p className="text-sm text-slate-400">No free slots on this day that satisfy every constraint.</p>
      )}
    </div>
  );
}
