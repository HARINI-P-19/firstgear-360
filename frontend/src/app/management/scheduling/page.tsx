"use client";
import { PageHeader, Tabs } from "@/components/ui";
import Lessons from "@/views/OldLessonsPage";
import Scheduling from "@/views/OldSchedulingPage";

export default function SmartScheduling() {
  return (
    <div>
      <PageHeader title="Smart scheduling" subtitle="OR-Tools CP-SAT recommendations, manual bookings, overrides and reallocation history. Hard constraints are never relaxed." />
      <Tabs tabs={[{ key: "optimizer", label: "Scheduling engine", content: () => <Scheduling /> }, { key: "lessons", label: "Day view & bookings", content: () => <Lessons /> }]} />
    </div>
  );
}
