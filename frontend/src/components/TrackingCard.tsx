"use client";
import { MapPin, Navigation } from "lucide-react";
import FleetMap from "@/components/FleetMap";
import { Badge, Card, Empty } from "@/components/ui";
import { ago, fmtTime } from "@/lib/api";
import { useApi } from "@/lib/useApi";

/** Learner's live view of the vehicle for their active lesson only (server enforces the time window). */
export function TrackingCard() {
  const t = useApi<any>("/client/tracking", [], 15000);
  if (!t.data?.active) return null;
  const d = t.data, loc = d.location;
  return (
    <Card title="Live vehicle tracking" subtitle={`${d.vehicle.registration_no} · lesson ${fmtTime(d.lesson.start_at)}–${fmtTime(d.lesson.end_at)}`}
      actions={loc?.simulated ? <Badge value="SIMULATED" text="Simulated position" /> : loc ? <Badge value="GPS" text="GPS" /> : null}>
      {loc ? (
        <div className="space-y-3">
          <FleetMap center={[loc.lat, loc.lng]} zoom={15} height={260} points={[
            { id: "v", lat: loc.lat, lng: loc.lng, color: loc.stale ? "#94A3B8" : "#2A52CC", label: d.vehicle.registration_no, detail: `Updated ${ago(loc.recorded_at)}` },
            ...(d.lesson.pickup_lat ? [{ id: "p", lat: d.lesson.pickup_lat, lng: d.lesson.pickup_lng, color: "#059669", label: "Your pickup point", radius: 7 }] : [])]} />
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
            <span className="flex items-center gap-1.5"><Navigation className="h-4 w-4 text-slate-400" />Last update {ago(loc.recorded_at)}{loc.stale && <Badge value="PENDING" text="Signal delayed" />}</span>
            <span>Status: {d.vehicle.status.replace(/_/g, " ").toLowerCase()}</span>
            {d.eta_minutes != null && <span title={d.eta_note}>Estimated arrival in about {d.eta_minutes} min</span>}
          </div>
        </div>
      ) : <Empty text="Waiting for the vehicle's first position for this lesson." icon={MapPin} />}
      <p className="mt-3 text-xs text-slate-400">Tracking is visible from 30 minutes before your lesson until it ends.</p>
    </Card>
  );
}

