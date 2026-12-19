"use client";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, DataState, PageHeader, Stat, Table } from "@/components/ui";
import { label, money } from "@/lib/api";
import { useApi } from "@/lib/useApi";

const BAR = "#0891A2"; // single-series charts: one brand hue, no legend needed

function MoneyBars({ data, x, y }: { data: any[]; x: string; y: string }) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data} margin={{ left: 8, right: 8, top: 8 }} barCategoryGap="30%">
        <CartesianGrid vertical={false} stroke="#EEF2F6" />
        <XAxis dataKey={x} tickLine={false} axisLine={{ stroke: "#CBD5E1" }} tick={{ fontSize: 12, fill: "#64748B" }} />
        <YAxis tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: "#64748B" }} tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} width={48} />
        <Tooltip cursor={{ fill: "#F1F5F9" }} formatter={(v: any) => [money(v), "Revenue"]} />
        <Bar dataKey={y} fill={BAR} radius={[4, 4, 0, 0]} maxBarSize={36} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export default function Dashboard() {
  const q = useApi<any>("/analytics/dashboard");
  return (
    <>
      <PageHeader title="Business dashboard" subtitle="Live figures computed from the database" actions={<button className="btn-secondary" onClick={q.reload}>Refresh</button>} />
      <DataState {...q}>
        {(d) => (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4 xl:grid-cols-5">
              <Stat label="Active students" value={d.kpis.active_students} hint={`${d.kpis.new_students_this_month} new this month`} />
              <Stat label="Revenue this month" value={money(d.kpis.revenue_this_month)} />
              <Stat label="Outstanding dues" value={money(d.kpis.outstanding_dues)} tone={d.kpis.outstanding_dues > 0 ? "warn" : "good"} />
              <Stat label="Lessons today" value={d.kpis.lessons_today} hint={`Fleet utilisation ${d.kpis.fleet_utilization_today_pct}%`} />
              <Stat label="Enquiry conversion" value={d.kpis.enquiry_conversion_pct === null ? "—" : `${d.kpis.enquiry_conversion_pct}%`} />
              <Stat label="First-attempt pass rate" value={d.kpis.first_attempt_pass_rate_pct === null ? "—" : `${d.kpis.first_attempt_pass_rate_pct}%`} hint={`${d.first_attempt.pass} pass · ${d.first_attempt.fail} fail`} />
              <Stat label="Pending reallocations" value={d.kpis.open_reallocations} tone={d.kpis.open_reallocations ? "warn" : "default"} />
              <Stat label="Unpaid traffic fines" value={d.kpis.unpaid_fines} tone={d.kpis.unpaid_fines ? "warn" : "default"} />
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Revenue by month (payments received)">{d.revenue_by_month.length ? <MoneyBars data={d.revenue_by_month} x="month" y="amount" /> : <p className="text-sm text-slate-400">No payments yet.</p>}</Card>
              <Card title="Revenue by course">{d.revenue_by_course.length ? <MoneyBars data={d.revenue_by_course} x="course" y="amount" /> : <p className="text-sm text-slate-400">No payments yet.</p>}</Card>
            </div>
            <div className="grid gap-6 lg:grid-cols-3">
              <Card title="Enquiry conversion by source">
                <Table head={["Source", "Enquiries", "Converted", "Rate"]}>
                  {d.enquiry_conversion.map((r: any) => (
                    <tr key={r.source}><td className="td">{label(r.source)}</td><td className="td tabular-nums">{r.enquiries}</td><td className="td tabular-nums">{r.converted}</td><td className="td tabular-nums">{r.rate}%</td></tr>
                  ))}
                </Table>
              </Card>
              <Card title="Fleet">
                <div className="mb-3 text-xs font-semibold uppercase text-slate-500">Operational status</div>
                <div className="flex flex-wrap gap-2">{Object.entries(d.fleet_status).map(([k, v]) => <Badge key={k} value={k} text={`${label(k)}: ${v}`} />)}</div>
                <div className="mb-3 mt-5 text-xs font-semibold uppercase text-slate-500">Vehicle health</div>
                <div className="flex flex-wrap gap-2">{Object.entries(d.vehicle_health).map(([k, v]) => <Badge key={k} value={k} text={`${label(k)}: ${v}`} />)}</div>
                <div className="mb-2 mt-5 text-xs font-semibold uppercase text-slate-500">Expenses (last 6 months)</div>
                {d.maintenance_cost.map((m: any) => <div key={m.kind} className="flex justify-between text-sm"><span>{label(m.kind)}</span><span className="tabular-nums">{money(m.amount)}</span></div>)}
              </Card>
              <Card title="Instructor workload (last 7 days + upcoming)">
                <Table head={["Instructor", "Lessons"]}>
                  {d.instructor_load_7d.map((r: any) => <tr key={r.instructor}><td className="td">{r.instructor}</td><td className="td tabular-nums">{r.lessons}</td></tr>)}
                </Table>
              </Card>
            </div>
          </div>
        )}
      </DataState>
    </>
  );
}
