"use client";
// Leaflet map rendered client-side only. Uses CircleMarkers/Polylines so no external icon images are needed (offline-friendly).
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip } from "react-leaflet";

export interface MapPoint { id: string | number; lat: number; lng: number; color: string; label: string; detail?: string; radius?: number }
export interface MapLine { id: string | number; path: [number, number][]; color: string; label: string; weight?: number; dashed?: boolean }

const TILE = process.env.NEXT_PUBLIC_TILE_URL || "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";

export default function LeafletMap({ center, points = [], lines = [], height = 480, zoom = 14 }: {
  center: [number, number]; points?: MapPoint[]; lines?: MapLine[]; height?: number; zoom?: number;
}) {
  return (
    <MapContainer center={center} zoom={zoom} style={{ height, width: "100%", borderRadius: 12 }} scrollWheelZoom>
      <TileLayer url={TILE} attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' />
      {lines.map((l) => (
        <Polyline key={l.id} positions={l.path} pathOptions={{ color: l.color, weight: l.weight ?? 6, opacity: 0.85, dashArray: l.dashed ? "6 8" : undefined }}>
          <Tooltip sticky>{l.label}</Tooltip>
        </Polyline>
      ))}
      {points.map((p) => (
        <CircleMarker key={p.id} center={[p.lat, p.lng]} radius={p.radius ?? 9} pathOptions={{ color: "#fff", weight: 2, fillColor: p.color, fillOpacity: 1 }}>
          <Tooltip direction="top" offset={[0, -6]}><div className="text-xs"><b>{p.label}</b>{p.detail && <div>{p.detail}</div>}</div></Tooltip>
        </CircleMarker>
      ))}
    </MapContainer>
  );
}
