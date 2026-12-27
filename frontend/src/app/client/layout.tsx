"use client";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { CLIENT_NAV } from "@/lib/nav";

export default function Layout({ children }: { children: React.ReactNode }) {
  return <DashboardLayout area="CLIENT" nav={CLIENT_NAV} base="/client">{children}</DashboardLayout>;
}
