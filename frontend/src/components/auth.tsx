"use client";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { api, setUnauthorizedHandler, type Dashboard, type Me, type Role } from "@/lib/api";
import { LoadingSkeleton } from "@/components/ui";

const Ctx = createContext<{ user: Me | null; logout: (everywhere?: boolean) => Promise<void>; refresh: () => Promise<void> }>({
  user: null, logout: async () => {}, refresh: async () => {},
});
export const useAuth = () => useContext(Ctx);

/** Loads the signed-in user from the httpOnly session cookie (/auth/me). Redirects to /login when there is none. */
export function AuthGate({ dashboard, roles, children }: { dashboard?: Dashboard; roles?: Role[]; children: ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<Me | null>(null);
  const load = useCallback(async () => {
    try { setUser(await api<Me>("/auth/me")); } catch { router.replace("/login"); }
  }, [router]);
  useEffect(() => {
    setUnauthorizedHandler(() => router.replace("/login?expired=1"));
    load();
    return () => setUnauthorizedHandler(null);
  }, [load, router]);
  const logout = useCallback(async (everywhere = false) => {
    try { await api(`/auth/logout${everywhere ? "?everywhere=true" : ""}`, { method: "POST" }); } catch { /* signed out anyway */ }
    router.replace("/login");
  }, [router]);
  // Each role has its own dashboard: a wrong-role URL goes to the user's own home instead of an error page.
  useEffect(() => { if (user && dashboard && user.dashboard !== dashboard) router.replace(user.home); }, [user, dashboard, router]);
  if (!user || (dashboard && user.dashboard !== dashboard)) return <div className="mx-auto max-w-5xl p-8"><LoadingSkeleton cards={4} /></div>;
  if (roles && !roles.includes(user.role)) return <div className="p-10 text-sm text-slate-500">This page is not available for your role.</div>;
  return <Ctx.Provider value={{ user, logout, refresh: load }}>{children}</Ctx.Provider>;
}

/** Hides controls a role cannot use (the backend enforces the same rule; this only avoids dead buttons). */
export function RoleOnly({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user } = useAuth();
  return user && roles.includes(user.role) ? <>{children}</> : null;
}
