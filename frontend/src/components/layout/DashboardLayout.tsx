"use client";
import { ChevronsLeft, ChevronsRight, KeyRound, LogOut, Menu, UserRound } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useRef, useState, type ReactNode } from "react";
import { AuthGate, useAuth } from "@/components/auth";
import { Avatar } from "@/components/ui";
import type { Dashboard } from "@/lib/api";
import { AREA_LABEL, type NavItem } from "@/lib/nav";
import { NotificationDropdown } from "./NotificationDropdown";

const COLLAPSE_KEY = "fg360.sidebar.collapsed";
function readCollapsed(): boolean { try { return localStorage.getItem(COLLAPSE_KEY) === "1"; } catch { return false; } }
function saveCollapsed(v: boolean) { try { localStorage.setItem(COLLAPSE_KEY, v ? "1" : "0"); } catch { /* private mode */ } }

function AppSidebar({ nav, base, collapsed, setCollapsed, open, setOpen, area }: {
  nav: NavItem[]; base: string; collapsed: boolean; setCollapsed: (v: boolean) => void; open: boolean; setOpen: (v: boolean) => void; area: Dashboard;
}) {
  const path = usePathname();
  const { user } = useAuth();
  const items = nav.filter((n) => !n.roles || (user && n.roles.includes(user.role)));
  return (
    <aside className={`fixed inset-y-0 left-0 z-40 flex flex-col bg-navy-900 text-slate-200 transition-all duration-200 lg:sticky lg:top-0 lg:h-screen lg:translate-x-0
      ${open ? "translate-x-0" : "-translate-x-full"} ${collapsed ? "w-[72px]" : "w-64"}`} aria-label="Main navigation">
      <div className={`flex items-center gap-2.5 px-4 py-5 ${collapsed ? "justify-center" : ""}`}>
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">FG</div>
        {!collapsed && <div className="min-w-0"><div className="font-semibold tracking-wide text-white">FIRSTGEAR 360</div><div className="truncate text-[11px] text-slate-400">{AREA_LABEL[area]}</div></div>}
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 pb-3">
        {items.map(({ href, label, icon: Icon }) => {
          const active = href === base ? path === base : path === href || path.startsWith(href + "/");
          return (
            <Link key={href} href={href} onClick={() => setOpen(false)} title={collapsed ? label : undefined} aria-current={active ? "page" : undefined}
              className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${collapsed ? "justify-center" : ""}
                ${active ? "bg-white/10 font-medium text-white shadow-[inset_3px_0_0] shadow-brand-400" : "text-slate-300 hover:bg-white/5 hover:text-white"}`}>
              <Icon className="h-4 w-4 shrink-0" aria-hidden />{!collapsed && <span className="truncate">{label}</span>}
            </Link>
          );
        })}
      </nav>
      <button onClick={() => { setCollapsed(!collapsed); saveCollapsed(!collapsed); }} className="mx-3 mb-4 hidden items-center gap-2 rounded-lg px-3 py-2 text-xs text-slate-400 hover:bg-white/5 hover:text-white lg:flex"
        aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
        {collapsed ? <ChevronsRight className="h-4 w-4" /> : <><ChevronsLeft className="h-4 w-4" />Collapse</>}
      </button>
    </aside>
  );
}

function UserMenu({ profileHref }: { profileHref: string }) {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  if (!user) return null;
  return (
    <div className="relative" ref={box}>
      <button className="flex items-center gap-2 rounded-lg p-1 pr-2 hover:bg-slate-100" onClick={() => setOpen(!open)} aria-expanded={open} aria-label="Account menu">
        <Avatar name={user.full_name} size={32} />
        <span className="hidden text-left sm:block"><span className="block text-sm font-medium leading-tight text-slate-800">{user.full_name}</span><span className="block text-[11px] leading-tight text-slate-500">{user.role.charAt(0) + user.role.slice(1).toLowerCase()}</span></span>
      </button>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-56 overflow-hidden rounded-xl border border-slate-200 bg-white py-1 text-sm shadow-pop">
          <div className="border-b border-slate-100 px-3 py-2 text-xs text-slate-500">{user.email}</div>
          <Link href={profileHref} onClick={() => setOpen(false)} className="flex items-center gap-2 px-3 py-2 hover:bg-slate-50"><UserRound className="h-4 w-4" />Profile & password</Link>
          <button onClick={() => logout(true)} className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-slate-50"><KeyRound className="h-4 w-4" />Sign out on all devices</button>
          <button onClick={() => logout()} className="flex w-full items-center gap-2 px-3 py-2 text-left text-rose-700 hover:bg-rose-50"><LogOut className="h-4 w-4" />Sign out</button>
        </div>
      )}
    </div>
  );
}

function Frame({ nav, base, area, children }: { nav: NavItem[]; base: string; area: Dashboard; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  useEffect(() => setCollapsed(readCollapsed()), []);
  const path = usePathname();
  const current = [...nav].sort((a, b) => b.href.length - a.href.length).find((n) => path === n.href || path.startsWith(n.href + "/"));
  return (
    <div className="flex min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">Skip to content</a>
      <AppSidebar nav={nav} base={base} collapsed={collapsed} setCollapsed={setCollapsed} open={open} setOpen={setOpen} area={area} />
      {open && <div className="fixed inset-0 z-30 bg-navy-950/40 lg:hidden" onClick={() => setOpen(false)} />}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-slate-200 bg-white/90 px-4 py-2.5 backdrop-blur lg:px-8">
          <div className="flex items-center gap-2">
            <button className="btn-ghost !p-1.5 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
            <span className="text-sm font-medium text-slate-500">{current?.label ?? AREA_LABEL[area]}</span>
          </div>
          <div className="flex items-center gap-1">
            <NotificationDropdown allHref={`${base}/notifications`} />
            <UserMenu profileHref={area === "MANAGEMENT" ? `${base}/settings?tab=profile` : `${base}/profile`} />
          </div>
        </header>
        <main id="main" className="mx-auto w-full max-w-7xl flex-1 p-4 lg:p-8"><Suspense>{children}</Suspense></main>
      </div>
    </div>
  );
}

export function DashboardLayout({ area, nav, base, children }: { area: Dashboard; nav: NavItem[]; base: string; children: ReactNode }) {
  return <AuthGate dashboard={area}><Frame nav={nav} base={base} area={area}>{children}</Frame></AuthGate>;
}
