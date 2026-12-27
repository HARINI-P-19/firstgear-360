"use client";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";

type Tone = "success" | "error" | "info";
type ToastItem = { id: number; tone: Tone; text: string };
type Api = { success: (t: string) => void; error: (t: string) => void; info: (t: string) => void };

const Ctx = createContext<Api>({ success: () => {}, error: () => {}, info: () => {} });
export const useToast = () => useContext(Ctx);

const STYLE: Record<Tone, string> = {
  success: "border-emerald-200 bg-white text-emerald-800", error: "border-rose-200 bg-white text-rose-800", info: "border-brand-200 bg-white text-navy-900",
};
const ICON = { success: CheckCircle2, error: AlertTriangle, info: Info };

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const next = useRef(1);
  const dismiss = useCallback((id: number) => setItems((xs) => xs.filter((x) => x.id !== id)), []);
  const push = useCallback((tone: Tone, text: string) => {
    const id = next.current++;
    setItems((xs) => [...xs.slice(-3), { id, tone, text }]);
    setTimeout(() => dismiss(id), tone === "error" ? 7000 : 4000);
  }, [dismiss]);
  const api = useMemo<Api>(() => ({ success: (t) => push("success", t), error: (t) => push("error", t), info: (t) => push("info", t) }), [push]);
  return (
    <Ctx.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[2000] flex w-[min(92vw,380px)] flex-col gap-2" aria-live="polite" role="status">
        {items.map((t) => {
          const Icon = ICON[t.tone];
          return (
            <div key={t.id} className={`pointer-events-auto flex animate-toast-in items-start gap-2.5 rounded-lg border px-3.5 py-3 text-sm shadow-pop ${STYLE[t.tone]}`}>
              <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
              <div className="flex-1">{t.text}</div>
              <button className="rounded p-0.5 text-slate-400 hover:text-slate-600" onClick={() => dismiss(t.id)} aria-label="Dismiss"><X className="h-3.5 w-3.5" /></button>
            </div>
          );
        })}
      </div>
    </Ctx.Provider>
  );
}
