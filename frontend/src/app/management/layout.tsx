"use client";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { MANAGEMENT_NAV } from "@/lib/nav";

export default function Layout({ children }: { children: React.ReactNode }) {
  return <DashboardLayout area="MANAGEMENT" nav={MANAGEMENT_NAV} base="/management">{children}</DashboardLayout>;
}
