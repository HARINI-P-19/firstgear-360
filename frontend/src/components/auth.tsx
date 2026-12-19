"use client";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { clearSession, getStoredUser, getToken, type Me, type Role } from "@/lib/api";

const Ctx = createContext<{ user: Me | null; logout: () => void }>({ user: null, logout: () => {} });
export const useAuth = () => useContext(Ctx);

export function AuthGate({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const u = getStoredUser();
    if (!getToken() || !u) { router.replace("/login"); return; }
    setUser(u);
    setReady(true);
  }, [router]);
  const logout = () => { clearSession(); router.replace("/login"); };
  if (!ready || !user) return null;
  if (roles && !roles.includes(user.role)) {
    return <div className="p-10 text-sm text-slate-500">This page is not available for the {user.role.toLowerCase()} role.</div>;
  }
  return <Ctx.Provider value={{ user, logout }}>{children}</Ctx.Provider>;
}
