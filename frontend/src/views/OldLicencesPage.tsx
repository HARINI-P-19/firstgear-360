"use client";
import Link from "next/link";
import { Badge, Card, DataState, PageHeader, Table } from "@/components/ui";
import { fmtDate } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export default function Licences() {
  const q = useApi<any[]>("/licences/tracker");
  return (
    <>
      <PageHeader title="Licence tracker" subtitle="Learner's licence validity and driving-test eligibility (rules configurable in backend .env)" />
      <Card>
        <DataState {...q} empty={(d) => (d.length ? null : "No licence-track enrollments")}>
          {(d) => (
            <Table head={["Learner", "Course", "LL number", "Issued", "Expires", "DL test from", "Stage", "Alert"]}>
              {d.map((r) => (
                <tr key={r.enrollment_id} className={r.alert ? "bg-amber-50/40" : ""}>
                  <td className="td font-medium"><Link className="hover:underline" href={`/management/students/${r.student_id}`}>{r.student_name}</Link></td>
                  <td className="td text-xs">{r.course}</td><td className="td text-xs">{r.learner_licence_no ?? "—"}</td>
                  <td className="td text-xs">{r.issued_on ? fmtDate(r.issued_on) : "—"}</td><td className="td text-xs">{r.expires_on ? fmtDate(r.expires_on) : "—"}</td>
                  <td className="td text-xs">{r.dl_test_eligible_on ? fmtDate(r.dl_test_eligible_on) : "—"}</td>
                  <td className="td"><Badge value={r.stage === "LICENSED" ? "VERIFIED" : r.stage === "LL_PENDING" ? "PENDING" : "ACTIVE"} text={r.stage.replace(/_/g, " ")} /></td>
                  <td className="td text-xs font-medium text-amber-700">{r.alert ?? ""}</td>
                </tr>
              ))}
            </Table>
          )}
        </DataState>
      </Card>
    </>
  );
}
