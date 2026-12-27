"use client";
import { CalendarClock, Car, ShieldCheck } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { api, type Me } from "@/lib/api";
import { ErrorBox, Notice } from "@/components/ui";

// Shortcuts for the seeded demonstration accounts. Hide them in a real deployment with NEXT_PUBLIC_DEMO_LOGINS=false.
const SHOW_DEMO = process.env.NEXT_PUBLIC_DEMO_LOGINS !== "false";
const DEMO = [["Management (owner)", "admin@firstgear.demo"], ["Management (office)", "office@firstgear.demo"],
  ["Instructor", "instructor1@firstgear.demo"], ["Client / learner", "student1@firstgear.demo"]];

function LoginForm() {
  const router = useRouter();
  const sp = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!/^\S+@\S+\.\S+$/.test(email)) return setError("Enter a valid email address");
    if (password.length < 6) return setError("Password must be at least 6 characters");
    setBusy(true); setError(null);
    try {
      const r = await api<{ user: Me }>("/auth/login", { body: { email: email.trim().toLowerCase(), password } });
      router.replace(r.user.home);
    } catch (err: any) { setError(err.message); } finally { setBusy(false); }
  }
  return (
    <form onSubmit={submit} className="w-full max-w-sm space-y-4" noValidate>
      <div>
        <h2 className="text-2xl font-semibold text-navy-900">Sign in</h2>
        <p className="mt-1 text-sm text-slate-500">Learners, instructors and management each land on their own dashboard.</p>
      </div>
      {sp.get("expired") && !error && <Notice tone="warn">Your session ended. Please sign in again.</Notice>}
      {error && <ErrorBox error={error} />}
      <label className="block"><span className="label">Email</span><input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required /></label>
      <label className="block"><span className="label">Password</span><input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
      <button className="btn-primary w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      {SHOW_DEMO && (
        <div className="rounded-lg border border-dashed border-slate-300 p-3">
          <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Demo accounts (seeded demonstration data)</div>
          <div className="grid grid-cols-2 gap-2">
            {DEMO.map(([l, e]) => (
              <button type="button" key={e} className="btn-secondary btn-sm !justify-start !py-1.5" onClick={() => { setEmail(e); setPassword("FirstGear@360"); }}>{l}</button>
            ))}
          </div>
          <div className="mt-2 text-[11px] text-slate-400">Fills the form only. Demo password: FirstGear@360</div>
        </div>
      )}
    </form>
  );
}

export default function Login() {
  return (
    <div className="grid min-h-screen bg-white lg:grid-cols-[1.1fr_1fr]">
      <div className="hidden flex-col justify-between bg-navy-900 p-12 text-white lg:flex">
        <div className="flex items-center gap-3"><div className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand-600 font-bold">FG</div><span className="text-lg font-semibold tracking-wide">FIRSTGEAR 360</span></div>
        <div className="max-w-md">
          <h1 className="text-3xl font-semibold leading-snug">Driving school operations, scheduling and learner progress in one place.</h1>
          <ul className="mt-8 space-y-4 text-sm text-slate-300">
            <li className="flex gap-3"><CalendarClock className="h-5 w-5 shrink-0 text-brand-300" />Constraint-based scheduling, sick-leave recovery and instructor substitution.</li>
            <li className="flex gap-3"><Car className="h-5 w-5 shrink-0 text-brand-300" />Fleet health, inspections and compliance alerts that block unsafe vehicles.</li>
            <li className="flex gap-3"><ShieldCheck className="h-5 w-5 shrink-0 text-brand-300" />Role-based access: every learner, instructor and manager sees only what they need.</li>
          </ul>
        </div>
        <div className="text-xs text-slate-500">Runs on your local network. Optional AI features run on-premise.</div>
      </div>
      <div className="flex items-center justify-center p-6"><Suspense><LoginForm /></Suspense></div>
    </div>
  );
}
