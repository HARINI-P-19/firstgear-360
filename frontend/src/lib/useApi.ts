"use client";
import { useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/ui/Toast";
import { api } from "./api";

/** Loads data from the API with loading / error state and a reload function. Optional polling. */
export function useApi<T = any>(path: string | null, deps: unknown[] = [], pollMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(!!path);
  const load = useCallback(async (quiet = false) => {
    if (!path) { setLoading(false); return; }
    if (!quiet) setLoading(true);
    setError(null);
    try { setData(await api<T>(path)); } catch (e: any) { setError(e.message); } finally { setLoading(false); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!pollMs || !path) return;
    const t = setInterval(() => { if (document.visibilityState === "visible") load(true); }, pollMs);
    return () => clearInterval(t);
  }, [load, pollMs, path]);
  return { data, error, loading, reload: () => load(true), setData };
}

/** Wraps a mutating call with busy + error state. Success messages appear as toasts; errors are returned
 *  for inline display and, with toastErrors, also shown as a toast. */
export function useAction(opts: { toastErrors?: boolean } = {}) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const run = useCallback(async <T,>(fn: () => Promise<T>, success?: string): Promise<T | undefined> => {
    setBusy(true); setError(null); setOk(null);
    try { const r = await fn(); if (success) { setOk(success); toast.success(success); } return r; }
    catch (e: any) { setError(e.message); if (opts.toastErrors) toast.error(e.message); return undefined; }
    finally { setBusy(false); }
  }, [toast, opts.toastErrors]);
  const setOkToast = useCallback((m: string | null) => { setOk(m); if (m) toast.success(m); }, [toast]);
  return { busy, error, ok, run, setError, setOk: setOkToast };
}
