"use client";
import { useParams } from "next/navigation";
import OldStudentDetail from "@/views/OldStudentDetailPage";
import StudentAdminPanel from "@/views/StudentAdminPanel";

export default function StudentDetail() {
  const { id } = useParams<{ id: string }>();
  return <><OldStudentDetail /><StudentAdminPanel id={Number(id)} /></>;
}
