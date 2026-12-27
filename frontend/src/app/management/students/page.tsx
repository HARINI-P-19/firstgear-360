"use client";
import { PageHeader, Tabs } from "@/components/ui";
import Enquiries from "@/views/OldEnquiriesPage";
import Students from "@/views/OldStudentsPage";

export default function StudentManagement() {
  return (
    <div>
      <PageHeader title="Student management" subtitle="Registration, enquiries, enrolment, assignment, attendance, payments and licence status." />
      <Tabs tabs={[{ key: "students", label: "Students", content: () => <Students /> }, { key: "enquiries", label: "Enquiries", content: () => <Enquiries /> }]} />
    </div>
  );
}
