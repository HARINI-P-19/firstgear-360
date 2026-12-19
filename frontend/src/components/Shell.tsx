"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { Bell, BookOpen, CalendarClock, Car, ClipboardList, FileText, Gauge, GraduationCap, IdCard, LogOut, Map, Menu,
  MessageSquare, Route, Users, UserCog, Wallet, Wrench } from "lucide-react";
import { api, type Role } from "@/lib/api";
import { useAuth } from "./auth";

type Item = { href: string; label: string; icon: any; roles: Role[] };
const NAV: Item[] = [
  { href: "/dashboard", label: "Dashboard", icon: Gauge, roles: ["ADMIN", "STAFF"] },
  { href: "/fleet", label: "Live fleet", icon: Map, roles: ["ADMIN", "STAFF"] },
  { href: "/scheduling", label: "Smart scheduling", icon: CalendarClock, roles: ["ADMIN", "STAFF"] },
  { href: "/lessons", label: "Lessons", icon: ClipboardList, roles: ["ADMIN", "STAFF", "INSTRUCTOR"] },
  { href: "/enquiries", label: "Enquiries", icon: MessageSquare, roles: ["ADMIN", "STAFF"] },
  { href: "/students", label: "Students", icon: Users, roles: ["ADMIN", "STAFF", "INSTRUCTOR"] },
  { href: "/documents", label: "AI documents", icon: FileText, roles: ["ADMIN", "STAFF"] },
  { href: "/licences", label: "Licence tracker", icon: IdCard, roles: ["ADMIN", "STAFF"] },
  { href: "/routes", label: "Adaptive routes", icon: Route, roles: ["ADMIN", "STAFF", "INSTRUCTOR"] },
  { href: "/tests", label: "Test intelligence", icon: GraduationCap, roles: ["ADMIN", "STAFF", "INSTRUCTOR"] },
  { href: "/vehicles", label: "Vehicle health", icon: Wrench, roles: ["ADMIN", "STAFF", "INSTRUCTOR"] },
  { href: "/instructors", label: "Instructors", icon: UserCog, roles: ["ADMIN", "STAFF"] },
  { href: "/courses", label: "Courses", icon: BookOpen, roles: ["ADMIN", "STAFF"] },
  { href: "/payroll", label: "Instructor pay", icon: Wallet, roles: ["ADMIN"] },
  { href: "/me", label: "My learning", icon: Car, roles: ["STUDENT"] },
];

function SystemStatus() {
  const [s, setS] = useState<any>(null);
  useEffect(() => { api("/system/status").then(setS).catch(() => setS({ database: false })); }, []);
  if (!s) return null;
  const dot = (ok: boolean | null | undefined) => <span className={`inline-block h-1.5 w-1.5 rounded-full ${ok ? "bg-emerald-400" : "bg-amber-400"}`} />;
  return (
    <div className="space-y-1 rounded-lg bg-navy-800/60 p-3 text-[11px] text-slate-300" title="Optional services degrade gracefully">
      <div className="flex items-center gap-2">{dot(s.database)} Database</div>
      <div className="flex items-center gap-2">{dot(s.ai?.model_installed)} Gemma {s.ai?.model_installed ? "online" : "offline (fallback)"}</div>
      <div className="flex items-center gap-2">{dot(s.ocr)} OCR {s.ocr ? "ready" : "not installed"}</div>
    </div>
  );
}

export default function Shell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  useEffect(() => { api<any[]>("/notifications?unread_only=true").then((n) => setUnread(n.length)).catch(() => {}); }, [path]);
  if (!user) return null;
  const items = NAV.filter((n) => n.roles.includes(user.role));
  return (
    <div className="flex min-h-screen">
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-navy-900 text-slate-200 transition-transform lg:static lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="flex items-center gap-2 px-5 py-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-500 font-bold text-white">FG</div>
          <div><div className="font-semibold text-white">FirstGear 360</div><div className="text-[11px] text-slate-400">Intelligent driving school</div></div>
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-3">
          {items.map(({ href, label, icon: Icon }) => {
            const active = path === href || path.startsWith(href + "/");
            return (
              <Link key={href} href={href} onClick={() => setOpen(false)}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${active ? "bg-brand-600 text-white" : "text-slate-300 hover:bg-navy-800 hover:text-white"}`}>
                <Icon className="h-4 w-4" />{label}
              </Link>
            );
          })}
        </nav>
        <div className="space-y-3 p-4">
          <SystemStatus />
          <div className="flex items-center justify-between">
            <div className="min-w-0"><div className="truncate text-sm text-white">{user.full_name}</div><div className="text-[11px] text-slate-400">{user.role}</div></div>
            <button onClick={logout} className="rounded-lg p-2 text-slate-400 hover:bg-navy-800 hover:text-white" aria-label="Log out"><LogOut className="h-4 w-4" /></button>
          </div>
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-black/30 lg:hidden" onClick={() => setOpen(false)} />}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-slate-200 bg-white/80 px-4 py-2.5 backdrop-blur lg:px-8">
          <button className="btn-ghost lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
          <div className="text-xs text-slate-400">Beyond Driving Lessons. Intelligent Mobility. Personalized Learning.</div>
          <Link href="/notifications" className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100" aria-label="Notifications">
            <Bell className="h-5 w-5" />
            {unread > 0 && <span className="absolute -right-0.5 -top-0.5 rounded-full bg-rose-500 px-1.5 text-[10px] font-semibold text-white">{unread > 99 ? "99+" : unread}</span>}
          </Link>
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
