"use client";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { INSTRUCTOR_NAV } from "@/lib/nav";

export default function Layout({ children }: { children: React.ReactNode }) {
  return <DashboardLayout area="INSTRUCTOR" nav={INSTRUCTOR_NAV} base="/instructor">{children}</DashboardLayout>;
}
