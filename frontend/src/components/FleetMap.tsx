"use client";
/* Map provider switch. Default: Leaflet + OpenStreetMap tiles (works offline with a local tile server).
   Optional: Google Maps JavaScript API when NEXT_PUBLIC_GOOGLE_MAPS_API_KEY is set. The Google adapter needs internet
   and a key restricted to your domain; it was written against the documented Maps JS API and has not been tested here. */
import dynamic from "next/dynamic";
import { useEffect, useRef } from "react";
import type { MapLine, MapPoint } from "./LeafletMap";

export type { MapLine, MapPoint };
const LeafletMap = dynamic(() => import("./LeafletMap"), { ssr: false, loading: () => <div className="skeleton h-full min-h-[240px] w-full rounded-xl" /> });
const GOOGLE_KEY = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY ?? "";

declare global { interface Window { google?: any; __fgMapsLoading?: Promise<void> } }

function loadGoogle(): Promise<void> {
  if (window.google?.maps) return Promise.resolve();
  if (!window.__fgMapsLoading) {
    window.__fgMapsLoading = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(GOOGLE_KEY)}`;
      s.async = true;
      s.onload = () => resolve();
      s.onerror = () => reject(new Error("Google Maps failed to load"));
      document.head.appendChild(s);
    });
  }
  return window.__fgMapsLoading;
}

function GoogleMap({ center, points = [], lines = [], height = 480, zoom = 14 }: { center: [number, number]; points?: MapPoint[]; lines?: MapLine[]; height?: number; zoom?: number }) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let cancelled = false;
    const drawn: any[] = [];
    loadGoogle().then(() => {
      if (cancelled || !el.current) return;
      const g = window.google.maps;
      const map = new g.Map(el.current, { center: { lat: center[0], lng: center[1] }, zoom, streetViewControl: false, mapTypeControl: false });
      lines.forEach((l) => drawn.push(new g.Polyline({ map, path: l.path.map(([lat, lng]) => ({ lat, lng })), strokeColor: l.color, strokeWeight: l.weight ?? 5 })));
      points.forEach((p) => drawn.push(new g.Marker({ map, position: { lat: p.lat, lng: p.lng }, title: `${p.label}${p.detail ? ` · ${p.detail}` : ""}`,
        icon: { path: g.SymbolPath.CIRCLE, scale: (p.radius ?? 9) * 0.9, fillColor: p.color, fillOpacity: 1, strokeColor: "#fff", strokeWeight: 2 } })));
    }).catch(() => { if (el.current) el.current.innerText = "Google Maps could not load (check the key and internet access)."; });
    return () => { cancelled = true; drawn.forEach((d) => d.setMap?.(null)); };
  }, [center, points, lines, zoom]);
  return <div ref={el} style={{ height, width: "100%", borderRadius: 12 }} className="bg-slate-100" />;
}

export default function FleetMap(props: { center: [number, number]; points?: MapPoint[]; lines?: MapLine[]; height?: number; zoom?: number }) {
  return GOOGLE_KEY ? <GoogleMap {...props} /> : <div style={{ height: props.height ?? 480 }}><LeafletMap {...props} /></div>;
}
