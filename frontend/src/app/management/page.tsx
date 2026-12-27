"use client";
import { AlertTriangle, BadgeIndianRupee, CalendarClock, Car, CircleAlert, Info, Inbox, UserCog, Users, Wallet } from "lucide-react";
import Link from "next/link";
import { AnalyticsChart } from "@/components/charts";
import { Badge, Card, DataState, Empty, LoadingSkeleton, PageHeader, Stat, Table } from "@/components/ui";
import { fmtDateTime, label, money } from "@/lib/api";
import { useApi } from "@/lib/useApi";

const SEV = { critical: { icon: CircleAlert, cls: "border-rose-200 bg-rose-50 text-rose-800" }, warning: { icon: AlertTriangle, cls: "border-amber-200 bg-amber-50 text-amber-900" },
  info: { icon: Info, cls: "border-brand-100 bg-brand-50 text-navy-800" } } as const;

export default function ManagementOverview() {
  const q = useApi<any>("/analytics/dashboard", [], 120000);
  return (
    <div>
      <PageHeader title="Operations overview" subtitle={q.data ? `Live from the database · ${fmtDateTime(q.data.generated_at)}` : "Live from the database"}
        actions={<button className="btn-secondary" onClick={q.reload}>Refresh</button>} />
      <DataState {...q} skeleton={<LoadingSkeleton cards={8} rows={6} />}>{(d) => {
        const k = d.kpis;
        return (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              <Stat label="Registered students" value={k.total_students} hint={`${k.active_students} active · ${k.new_students_this_month} new this month`} icon={Users} href="/management/students" />
              <Stat label="New enquiries" value={k.new_enquiries} hint={k.enquiry_conversion_pct != null ? `${k.enquiry_conversion_pct}% conversion` : undefined} icon={Inbox} tone="brand" href="/management/students?tab=enquiries" />
              <Stat label="Instructors available" value={`${k.instructors_available} / ${k.instructors_total}`} hint="Not on leave or marked unavailable" icon={UserCog} href="/management/instructors" />
              <Stat label="Vehicles available" value={`${k.vehicles_available} / ${k.vehicles_total}`} hint={`${k.fleet_utilization_today_pct}% booked today`} icon={Car} tone={k.vehicles_available < k.vehicles_total / 2 ? "warn" : "default"} href="/management/fleet" />
              <Stat label="Today's lessons" value={k.lessons_today} hint={`${k.lessons_completed_today} completed · ${k.lessons_cancelled_today} cancelled`} icon={CalendarClock} href="/management/scheduling?tab=lessons" />
              <Stat label="Revenue this month" value={money(k.revenue_this_month)} icon={BadgeIndianRupee} tone="good" href="/management/finance" />
              <Stat label="Outstanding payments" value={money(k.outstanding_dues)} icon={Wallet} tone={k.outstanding_dues > 0 ? "warn" : "good"} href="/management/finance?tab=outstanding" />
              <Stat label="First-attempt pass rate" value={k.first_attempt_pass_rate_pct != null ? `${k.first_attempt_pass_rate_pct}%` : "—"} hint="Official RTO results" href="/management/intelligence?tab=tests" />
            </div>
            <Card title="Operational alerts" subtitle="Computed from live records; each links to where you act on it" bodyClass="p-4">
              {d.alerts.length ? <div className="grid gap-2 md:grid-cols-2">{d.alerts.map((a: any, i: number) => {
                const s = SEV[a.severity as keyof typeof SEV]; const Icon = s.icon;
                return (
                  <Link key={i} href={a.link} className={`flex items-start gap-2.5 rounded-lg border px-3 py-2.5 text-sm transition hover:shadow-card ${s.cls}`}>
                    <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /><span className="sr-only">{a.severity}</span>
                    <span><span className="font-medium">{a.title}</span><span className="block text-xs opacity-80">{a.detail}</span></span>
                  </Link>);
              })}</div> : <Empty text="No alerts. Leave, fleet, licences, documents and payments are all in order." />}
            </Card>
            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Revenue by month" subtitle="Payments received">{d.revenue_by_month.length ? <AnalyticsChart data={d.revenue_by_month} x="month" y="amount" currency /> : <Empty text="No payments yet." />}</Card>
              <Card title="Instructor workload" subtitle="Lessons booked in the next 7 days">{d.instructor_load_7d.length ? <AnalyticsChart data={d.instructor_load_7d.map((r: any) => ({ ...r, instructor: r.instructor.split(" ")[0] }))} x="instructor" y="lessons" /> : <Empty text="No lessons booked this week." />}</Card>
            </div>
            <div className="grid gap-6 lg:grid-cols-3">
              <Card title="Fleet status" bodyClass="">
                <Table head={["Status", "Vehicles"]}>{Object.entries(d.fleet_status).map(([s, n]: any) => <tr key={s}><td className="td"><Badge value={s} /></td><td className="td tabular-nums">{n}</td></tr>)}</Table>
              </Card>
              <Card title="Vehicle health" bodyClass="">
                <Table head={["Health", "Vehicles"]}>{Object.entries(d.vehicle_health).map(([s, n]: any) => <tr key={s}><td className="td"><Badge value={s} /></td><td className="td tabular-nums">{n}</td></tr>)}</Table>
              </Card>
              <Card title="Enquiry conversion" bodyClass="">
                <Table head={["Source", "Enquiries", "Converted"]}>{d.enquiry_conversion.map((r: any) => <tr key={r.source}><td className="td">{label(r.source)}</td><td className="td tabular-nums">{r.enquiries}</td><td className="td tabular-nums">{r.converted} ({r.rate}%)</td></tr>)}</Table>
              </Card>
            </div>
          </div>
        );
      }}</DataState>
    </div>
  );
}
