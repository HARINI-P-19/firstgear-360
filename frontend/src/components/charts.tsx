"use client";
// Chart palette validated with the dataviz validator (light surface): series-1 #2A52CC, series-2 #E8A33D.
// Series-2 is below 3:1 contrast, so every two-series chart sits beside a table or carries direct labels.
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { label, money } from "@/lib/api";

export const SERIES = ["#2A52CC", "#E8A33D"];
const AXIS = { tickLine: false, axisLine: { stroke: "#CBD5E1" }, tick: { fontSize: 12, fill: "#64748B" } } as const;

/** Single-measure bar chart (one hue, no legend). */
export function AnalyticsChart({ data, x, y, height = 240, currency, format }: {
  data: any[]; x: string; y: string; height?: number; currency?: boolean; format?: (v: number) => string;
}) {
  const fmt = format ?? (currency ? (v: number) => money(v) : (v: number) => String(v));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ left: 4, right: 8, top: 8 }} barCategoryGap="30%">
        <CartesianGrid vertical={false} stroke="#EEF2F6" />
        <XAxis dataKey={x} {...AXIS} tickFormatter={(v) => (typeof v === "string" && v.includes("_") ? label(v) : v)} interval={0} />
        <YAxis tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: "#64748B" }} width={52}
          tickFormatter={(v) => (currency ? `₹${v >= 1000 ? `${Math.round(v / 1000)}k` : v}` : v)} allowDecimals={false} />
        <Tooltip cursor={{ fill: "#F1F5F9" }} formatter={(v: any) => [fmt(Number(v)), label(y)]} labelFormatter={(l) => (typeof l === "string" ? label(l) : l)} />
        <Bar dataKey={y} fill={SERIES[0]} radius={[4, 4, 0, 0]} maxBarSize={36} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Previous vs current score per skill (two series: legend + table view on the same page). */
export function SkillProgressChart({ skills }: { skills: { skill: string; previous_score: number | null; latest_score: number | null }[] }) {
  const data = skills.filter((s) => s.latest_score !== null).map((s) => ({ skill: label(s.skill), Previous: s.previous_score ?? undefined, Current: s.latest_score }));
  if (!data.length) return null;
  return (
    <ResponsiveContainer width="100%" height={Math.max(220, data.length * 34)}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16, top: 4 }} barGap={2} barCategoryGap="28%">
        <CartesianGrid horizontal={false} stroke="#EEF2F6" />
        <XAxis type="number" domain={[0, 100]} {...AXIS} />
        <YAxis type="category" dataKey="skill" width={130} tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: "#334155" }} />
        <Tooltip cursor={{ fill: "#F8FAFC" }} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Bar dataKey="Previous" fill={SERIES[1]} radius={[0, 4, 4, 0]} maxBarSize={12} />
        <Bar dataKey="Current" fill={SERIES[0]} radius={[0, 4, 4, 0]} maxBarSize={12} />
      </BarChart>
    </ResponsiveContainer>
  );
}
