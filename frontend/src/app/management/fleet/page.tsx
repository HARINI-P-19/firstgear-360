"use client";
import { PageHeader, Tabs } from "@/components/ui";
import FleetRegister from "@/views/FleetRegister";
import LiveFleet from "@/views/OldFleetPage";
import VehicleHealth from "@/views/OldVehiclesPage";

export default function FleetManagement() {
  return (
    <div>
      <PageHeader title="Vehicle & fleet management" subtitle="Register, assignment, live GPS, health, adaptations, compliance and fines." />
      <Tabs tabs={[
        { key: "register", label: "Vehicles", content: () => <FleetRegister /> },
        { key: "map", label: "Live map", content: () => <LiveFleet /> },
        { key: "health", label: "Health, maintenance & fines", content: () => <VehicleHealth /> },
      ]} />
    </div>
  );
}
