"use client";
import { Download } from "lucide-react";
import { useState } from "react";
import { AnalyticsChart } from "@/components/charts";
import { Card, DataState, Empty, Field, PageHeader, Table } from "@/components/ui";
import { addDays, fileUrl, todayStr } from "@/lib/api";
import { useApi } from "@/lib/useApi";

// Which column each report charts (a numeric column against the first column); others are table-only.
const CHART: Record<string, string> = { "enquiry-conversion": "Conversion %", "instructor-workload": "Hours taught", "vehicle-utilization": "Utilisation %",
  "maintenance-expenditure": "Total ₹", "skill-performance": "Average current score", "revenue-expenses": "Result ₹", "course-profitability": "Contribution ₹", "recovery-efficiency": "Recovery %" };

export default function Reports() {
  const list = useApi<any[]>("/reports");
  const [key, setKey] = useState("revenue-expenses");
  const [from, setFrom] = useState(addDays(todayStr(), -180));
  const [to, setTo] = useState(todayStr());
  const q = useApi<any>(`/reports/${key}?date_from=${from}&date_to=${to}`, [key, from, to]);
  const col = CHART[key];
  return (
    <div className="space-y-6">
      <PageHeader title="Reports & analytics" subtitle="Each report is computed from the database for the period you choose and can be exported as CSV." />
      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Report" className="min-w-[240px] flex-1"><select className="input" value={key} onChange={(e) => setKey(e.target.value)}>{(list.data ?? []).map((r) => <option key={r.key} value={r.key}>{r.title}</option>)}</select></Field>
          <Field label="From"><input type="date" className="input" value={from} max={to} onChange={(e) => setFrom(e.target.value)} /></Field>
          <Field label="To"><input type="date" className="input" value={to} min={from} max={todayStr()} onChange={(e) => setTo(e.target.value)} /></Field>
          <a className="btn-secondary" href={fileUrl(`/reports/${key}?date_from=${from}&date_to=${to}&format=csv`)}><Download className="h-4 w-4" />Export CSV</a>
        </div>
      </Card>
      <DataState {...q}>{(d) => (
        <>
          {col && d.rows.length > 0 && (() => {
            const i = d.columns.indexOf(col);
            const data = d.rows.map((r: any[]) => ({ name: String(r[0]), value: Number(r[i] ?? 0) }));
            return <Card title={`${d.title}: ${col}`}><AnalyticsChart data={data} x="name" y="value" /></Card>;
          })()}
          <Card title={d.title} subtitle={d.note} bodyClass="">
            {d.rows.length ? <Table head={d.columns}>{d.rows.map((r: any[], k: number) => <tr key={k}>{r.map((c, j) => <td key={j} className={`td ${j > 0 && typeof c === "number" ? "tabular-nums" : ""}`}>{c ?? "—"}</td>)}</tr>)}</Table>
              : <Empty text="No data in this period." />}
          </Card>
        </>
      )}</DataState>
    </div>
  );
}
