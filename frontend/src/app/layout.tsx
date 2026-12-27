import type { Metadata } from "next";
import "leaflet/dist/leaflet.css";
import "./globals.css";
import { ConfirmProvider } from "@/components/ui/ConfirmDialog";
import { ToastProvider } from "@/components/ui/Toast";

export const metadata: Metadata = { title: "FIRSTGEAR 360", description: "Driving school management and intelligent mobility platform" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body><ToastProvider><ConfirmProvider>{children}</ConfirmProvider></ToastProvider></body></html>;
}
