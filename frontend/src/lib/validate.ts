// Client-side validation mirrors the backend rules (the backend re-validates everything).
export const PHONE = /^(\+91)?[6-9]\d{9}$/;
export const NAME = /^[A-Za-z][A-Za-z .'-]{1,119}$/;
export function validatePhone(v: string) { return PHONE.test(v.replace(/[\s-]/g, "")) ? null : "Enter a valid 10-digit Indian mobile number"; }
export function validateName(v: string) { return NAME.test(v.trim()) ? null : "Use letters, spaces, . ' - (2-120 characters)"; }
export function validateDob(v: string) {
  if (!v) return "Date of birth is required";
  const d = new Date(v), now = new Date();
  if (d >= now) return "Date of birth must be in the past";
  const age = now.getFullYear() - d.getFullYear() - (now < new Date(now.getFullYear(), d.getMonth(), d.getDate()) ? 1 : 0);
  if (age < 16) return "Learner must be at least 16";
  if (age > 100) return "Please check the date of birth";
  return null;
}
export function validateAmount(v: string, max?: number) {
  const n = Number(v);
  if (!v || Number.isNaN(n) || n <= 0) return "Enter an amount greater than 0";
  if (!/^\d+(\.\d{1,2})?$/.test(v)) return "Use at most 2 decimals";
  if (max !== undefined && n > max) return `Cannot exceed balance (₹${max})`;
  return null;
}
