"use client";
import Link from "next/link";
import { VehicleCard } from "@/components/shared";
import { Badge, Card, DataState, Empty, KeyValue, PageHeader, ScoreBar } from "@/components/ui";
import { fmtDate, fmtDateTime, fmtTime } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export default function VehicleAllocation() {
  const q = useApi<any[]>("/instructor/vehicles");
  return (
    <div className="space-y-6">
      <PageHeader title="Vehicle allocation" subtitle="Your assigned vehicle and every vehicle in your lessons over the next 7 days." actions={<Link className="btn-primary" href="/instructor/vehicle-condition">Inspect a vehicle</Link>} />
      <DataState {...q} empty={(d) => (d.length ? null : "No vehicles assigned and no lessons booked in the next 7 days.")}>{(rows) => (
        <div className="grid gap-6 xl:grid-cols-2">
          {rows.map((r) => (
            <VehicleCard key={r.vehicle.id} v={{ ...r.vehicle, status: r.vehicle.display_status }} title={r.assigned_to_me ? "Assigned to you" : "Used in your lessons"} extra={
              <div className="mt-4 space-y-4 border-t border-slate-100 pt-4 text-sm">
                <div className="flex items-center justify-between"><span className="text-slate-500">Health score</span><ScoreBar value={r.health.score} /></div>
                {r.operational_issues.length > 0 && <div className="rounded-lg border border-rose-200 bg-rose-50 p-2 text-xs text-rose-700">{r.operational_issues.join(" · ")}</div>}
                <KeyValue items={[["Last service", r.maintenance.last_service_on ? fmtDate(r.maintenance.last_service_on) : "—"],
                  ["Next service", `in ${r.maintenance.km_to_service.toLocaleString("en-IN")} km`],
                  ["Last inspection", r.last_inspection ? <span key="i" className="inline-flex items-center gap-1">{fmtDate(r.last_inspection.at)} <Badge value={r.last_inspection.result} /></span> : "None yet"],
                  ["Odometer", `${r.vehicle.odometer_km.toLocaleString("en-IN")} km`]]} />
                <div>
                  <div className="label">Scheduled today</div>
                  {r.today.length ? r.today.map((t: any, k: number) => <div key={k} className="text-xs text-slate-600">{fmtTime(t.start_at)}–{fmtTime(t.end_at)} · {t.mine ? t.student_name : "another instructor"}</div>) : <div className="text-xs text-slate-400">Free all day</div>}
                </div>
                {r.my_upcoming.length > 0 && <div><div className="label">Your next lessons in it</div>{r.my_upcoming.map((u: any) => <div key={u.lesson_id} className="text-xs text-slate-600">{fmtDateTime(u.start_at)} · {u.student_name}</div>)}</div>}
              </div>} />
          ))}
        </div>
      )}</DataState>
      {q.data && q.data.length === 0 && <Card><Empty text="Ask the office to assign you a vehicle." /></Card>}
    </div>
  );
}
