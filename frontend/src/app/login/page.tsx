"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api, saveSession, type Me } from "@/lib/api";
import { ErrorBox } from "@/components/ui";

const HOME = { ADMIN: "/dashboard", STAFF: "/dashboard", INSTRUCTOR: "/lessons", STUDENT: "/me" } as const;
const DEMO = [["Owner / admin", "admin@firstgear.demo"], ["Office staff", "office@firstgear.demo"], ["Instructor", "instructor1@firstgear.demo"], ["Student", "student1@firstgear.demo"]];

export default function Login() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!/^\S+@\S+\.\S+$/.test(email)) return setError("Enter a valid email");
    if (password.length < 6) return setError("Password must be at least 6 characters");
    setBusy(true); setError(null);
    try {
      const r = await api<{ access_token: string; user: Me }>("/auth/login", { body: { email: email.trim().toLowerCase(), password } });
      saveSession(r.access_token, r.user);
      router.replace(HOME[r.user.role]);
    } catch (err: any) { setError(err.message); } finally { setBusy(false); }
  }
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden flex-col justify-between bg-navy-900 p-12 text-white lg:flex">
        <div className="flex items-center gap-3"><div className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand-500 font-bold">FG</div><span className="text-lg font-semibold">FirstGear 360</span></div>
        <div>
          <h1 className="text-4xl font-semibold leading-tight">Beyond Driving Lessons.<br />Intelligent Mobility.<br /><span className="text-brand-500">Personalized Learning.</span></h1>
          <p className="mt-4 max-w-md text-slate-300">One offline-first operating system for enquiries, scheduling, fleet, licences and adaptive skill training.</p>
        </div>
        <div className="text-xs text-slate-500">Runs fully on the local network. AI runs on-premise with Gemma via Ollama.</div>
      </div>
      <div className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-4" noValidate>
          <h2 className="text-2xl font-semibold text-navy-900">Sign in</h2>
          {error && <ErrorBox error={error} />}
          <label className="block"><span className="label">Email</span><input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" /></label>
          <label className="block"><span className="label">Password</span><input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></label>
          <button className="btn-primary w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
          <div className="rounded-lg border border-dashed border-slate-300 p-3">
            <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Demo accounts (seeded demo data)</div>
            <div className="grid grid-cols-2 gap-2">
              {DEMO.map(([l, e]) => (
                <button type="button" key={e} className="btn-secondary !justify-start !px-2 !py-1.5 text-xs" onClick={() => { setEmail(e); setPassword("FirstGear@360"); }}>{l}</button>
              ))}
            </div>
            <div className="mt-2 text-[11px] text-slate-400">Password: FirstGear@360</div>
          </div>
        </form>
      </div>
    </div>
  );
}
