"use client";
import Link from "next/link";
import { useState } from "react";
import { Card, DataState, Modal, PageHeader, Table } from "@/components/ui";
import StudentForm from "@/components/StudentForm";
import { useAuth } from "@/components/auth";
import { useApi } from "@/lib/useApi";

export default function Students() {
  const { user } = useAuth();
  const [search, setSearch] = useState("");
  const [term, setTerm] = useState("");
  const q = useApi<any>(`/students?limit=200${term ? `&q=${encodeURIComponent(term)}` : ""}`, [term]);
  const [open, setOpen] = useState(false);
  return (
    <>
      <PageHeader title="Students" subtitle="Registration, enrollment, lesson countdown and progress"
        actions={user?.role !== "INSTRUCTOR" && <button className="btn-primary" onClick={() => setOpen(true)}>Register student</button>} />
      <Card>
        <form className="mb-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); setTerm(search.trim()); }}>
          <input className="input max-w-sm" placeholder="Search name or phone" value={search} onChange={(e) => setSearch(e.target.value)} maxLength={60} />
          <button className="btn-secondary">Search</button>
        </form>
        <DataState {...q} empty={(d) => (d.items.length ? null : "No students found")}>
          {(d) => (
            <Table head={["Name", "Phone", "Course", "Lessons left", "Pickup", ""]}>
              {d.items.map((s: any) => (
                <tr key={s.id}>
                  <td className="td font-medium">{s.full_name}{s.is_demo && <span className="ml-1 text-[10px] text-fuchsia-600">demo</span>}</td>
                  <td className="td">{s.phone}</td><td className="td">{s.current_course ?? "—"}</td>
                  <td className="td tabular-nums">{s.lessons_remaining ?? "—"}</td><td className="td">{s.needs_pickup ? "Yes" : "No"}</td>
                  <td className="td text-right"><Link className="text-brand-700 hover:underline" href={`/management/students/${s.id}`}>Open</Link></td>
                </tr>
              ))}
            </Table>
          )}
        </DataState>
      </Card>
      <Modal title="Register student" open={open} onClose={() => setOpen(false)} wide>
        <StudentForm onDone={(s) => { setOpen(false); window.location.href = `/students/${s.id}`; }} />
      </Modal>
    </>
  );
}
