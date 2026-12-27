"use client";
import { NotificationsView } from "@/components/shared";
import { PageHeader } from "@/components/ui";

export default function Notifications() {
  return <div><PageHeader title="Notifications" subtitle="Lesson changes, offers, approvals and reminders." /><NotificationsView /></div>;
}
