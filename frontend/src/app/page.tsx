"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { getStoredUser } from "@/lib/api";

const HOME = { ADMIN: "/dashboard", STAFF: "/dashboard", INSTRUCTOR: "/lessons", STUDENT: "/me" } as const;

export default function Index() {
  const router = useRouter();
  useEffect(() => { const u = getStoredUser(); router.replace(u ? HOME[u.role] : "/login"); }, [router]);
  return null;
}
