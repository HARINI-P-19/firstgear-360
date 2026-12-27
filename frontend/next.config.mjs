/** @type {import('next').NextConfig} */
// The browser only ever talks to this Next.js server. /api/v1/* is proxied to the FastAPI backend, so the
// httpOnly session cookie is first-party on any LAN address. API_PROXY_TARGET is read at build/start time.
const target = process.env.API_PROXY_TARGET ?? "http://localhost:8000";

const nextConfig = {
  reactStrictMode: true,
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${target}/api/v1/:path*` }];
  },
  async redirects() {
    // URLs from the previous single-shell app keep working
    const m = (from, to) => ({ source: from, destination: to, permanent: false });
    return [
      m("/dashboard", "/management"), m("/fleet", "/management/fleet?tab=map"), m("/scheduling", "/management/scheduling"),
      m("/lessons", "/management/scheduling?tab=lessons"), m("/enquiries", "/management/students?tab=enquiries"),
      m("/students", "/management/students"), m("/students/:id", "/management/students/:id"), m("/documents", "/management/documents"),
      m("/licences", "/management/documents?tab=licences"), m("/routes", "/management/intelligence?tab=routes"),
      m("/tests", "/management/intelligence?tab=tests"), m("/vehicles", "/management/fleet"), m("/instructors", "/management/instructors"),
      m("/courses", "/management/courses"), m("/payroll", "/management/finance?tab=payroll"), m("/me", "/client"),
      m("/notifications", "/"),
    ];
  },
};
export default nextConfig;
