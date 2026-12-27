"use client";
import { AlertTriangle } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

export type ConfirmOptions = {
  title: string; message?: ReactNode; confirmLabel?: string; tone?: "danger" | "primary";
  /** Ask for a typed reason (replaces window.prompt). The promise resolves to the text. */
  reason?: { label: string; placeholder?: string; minLength?: number };
};
type Resolver = (v: string | boolean | null) => void;
const Ctx = createContext<(o: ConfirmOptions) => Promise<string | boolean | null>>(async () => null);
/** const confirm = useConfirm(); const ok = await confirm({...}); null/false = cancelled; a string when a reason was asked. */
export const useConfirm = () => useContext(Ctx);

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [opts, setOpts] = useState<ConfirmOptions | null>(null);
  const [text, setText] = useState("");
  const resolver = useRef<Resolver | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const ask = useCallback((o: ConfirmOptions) => new Promise<string | boolean | null>((res) => { resolver.current = res; setText(""); setOpts(o); }), []);
  const close = (v: string | boolean | null) => { resolver.current?.(v); resolver.current = null; setOpts(null); };
  useEffect(() => { if (opts?.reason) setTimeout(() => input.current?.focus(), 30); }, [opts]);
  const min = opts?.reason?.minLength ?? 3;
  const valid = !opts?.reason || text.trim().length >= min;
  return (
    <Ctx.Provider value={ask}>
      {children}
      {opts && (
        <div className="fixed inset-0 z-[1500] flex items-start justify-center bg-navy-950/50 p-4 pt-24" role="alertdialog" aria-modal="true" aria-labelledby="confirm-title"
          onKeyDown={(e) => { if (e.key === "Escape") close(null); }}>
          <div className="card w-full max-w-md p-5">
            <div className="flex gap-3">
              {opts.tone === "danger" && <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-rose-50"><AlertTriangle className="h-4 w-4 text-rose-600" /></div>}
              <div className="flex-1">
                <h2 id="confirm-title" className="font-semibold text-navy-900">{opts.title}</h2>
                {opts.message && <div className="mt-1 text-sm text-slate-600">{opts.message}</div>}
                {opts.reason && (
                  <label className="mt-4 block">
                    <span className="label">{opts.reason.label}</span>
                    <textarea ref={input} className="input min-h-[76px]" value={text} placeholder={opts.reason.placeholder} maxLength={300}
                      onChange={(e) => setText(e.target.value)} />
                    {text && !valid && <span className="mt-1 block text-xs text-rose-600">At least {min} characters</span>}
                  </label>
                )}
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button className="btn-secondary" onClick={() => close(null)}>Cancel</button>
              <button className={opts.tone === "danger" ? "btn-danger" : "btn-primary"} disabled={!valid}
                onClick={() => close(opts.reason ? text.trim() : true)}>{opts.confirmLabel ?? "Confirm"}</button>
            </div>
          </div>
        </div>
      )}
    </Ctx.Provider>
  );
}
