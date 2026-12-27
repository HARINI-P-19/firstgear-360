"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { api, type Me } from "@/lib/api";

/** Sends each signed-in user to their own dashboard. */
export default function Index() {
  const router = useRouter();
  useEffect(() => { api<Me>("/auth/me").then((u) => router.replace(u.home)).catch(() => router.replace("/login")); }, [router]);
  return null;
}
