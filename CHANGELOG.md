# Changelog

## 2.0.0: three dashboards on one backend (FIRSTGEAR 360)

The single role-filtered app became three dashboards (Client, Instructor, Management) served by the same FastAPI
backend and PostgreSQL database. Existing modules (scheduler, fleet, health scoring, skills, routes, documents AI,
failure analysis, billing) were kept and reused; new work is additive and covered by tests.

### Decisions taken as defaults (change them if they don't fit)
| Question | Default chosen | Where to change |
|---|---|---|
| Map provider | Leaflet + OpenStreetMap (works with a local tile server offline). Google Maps is used only when `NEXT_PUBLIC_GOOGLE_MAPS_API_KEY` is set. | `frontend/.env.local`, `NEXT_PUBLIC_TILE_URL` |
| Four roles vs three dashboards | ADMIN and STAFF both use the Management dashboard; STAFF cannot edit business rules, manage accounts, refund or read the audit log. | `app/core/deps.py` (`OFFICE`, `ADMIN`) |
| "Assigned instructor" | Management sets each learner's instructor (`students.preferred_instructor_id`). The learner sees that instructor; the vehicle shown is the vehicle of their next lesson. | Student profile in Management |
| Sick leave | Requires office approval; an approved sick leave returns the lesson to the learner's balance (does not count as used). | Management → Settings → Leave |
| Slot offers | Freed slots are offered to the top 3 eligible learners in the recovery queue; first to accept gets it; offers expire after 12 h. | Settings → Leave |
| Required documents | Aadhaar, address proof, photo. | Settings → Licences |

### Security (Stage 0)
* httpOnly session cookie (`fg360_session`, SameSite=Lax) instead of a token in `localStorage`; Next.js proxies `/api/v1`
  so the cookie is first-party on any LAN address. Bearer tokens still work for scripts and tests.
* CSRF guard: cookie-authenticated writes must send `X-FG-Client: web`.
* Session revocation via `users.token_version` (logout everywhere, password change, admin reset, deactivation, role change).
* Login throttling stored in the database (5 failures per email, 30 per client address, 15 minutes → 429).
  `X-Forwarded-For` is trusted only from `TRUSTED_PROXIES`.
* The API refuses to start outside development/test with the default JWT secret or fleet key.
* Instructors only see learners they are assigned to or have taught, and only their own lessons; they cannot upload
  learner documents or record official RTO results. Learners see only their own instructor (licence masked, no pay)
  and only their own lesson's vehicle; live location only from 30 minutes before their lesson until it ends.
* Fleet device key compared in constant time. Notification read state is per user (shared reads were a leak).
* Invoice numbers come from an atomic per-financial-year counter (`FG/2026-27/00001`), fixing a race.
* Reading vehicle health no longer writes to the database; snapshots are stored only when the score changes.

### New modules
* **Leave & recovery**: learner sick leave (portal or reported by phone), approval, recovery queue
  (priority 1 sick leave, 2 school-side miss, 3 waiting list), automatic slot offers with first-accept-wins locking,
  office booking from the queue. Instructor leave: request, approval, approved leave becomes a hard scheduling
  constraint, CP-SAT substitution proposals that management reviews before anything changes.
* **Vehicle inspections**: instructor checklist with photos; a failed inspection blocks the vehicle from allocation
  until management records what was repaired (audited).
* **Finance**: refunds (admin), expenses, outstanding balances, period summary, payment purposes (course fee, extra
  lesson, test fee, licence assistance, other). Course discounts applied at enrolment.
* **Licences**: licence records per learner, missing-document report, RTO test bookings (recording only; nothing is
  submitted to any government system).
* **Accessibility**: structured requirements (pedal reach, seat, steering reach, grip, hearing, vision, posture,
  other), professional assessments, adaptation inventory with inspections. The system never decides fitness to drive.
* **Business rules at runtime**: hours, fees, GST, leave policy, offer limits, licence intervals and required documents
  are editable by the owner in Settings (stored in `app_settings`, audited).
* **Users & audit**: account management, temporary password reset, audit log viewer.
* **Reports**: 10 reports (enrolment, enquiry conversion, instructor workload, vehicle utilisation, maintenance,
  test results, skill performance, revenue and expenses, course profitability, recovery efficiency) with CSV export.
* **Client portal / Instructor portal** endpoints that return exactly what each dashboard needs.

### Frontend
* Next.js App Router route groups `/client`, `/instructor`, `/management`; wrong-role URLs redirect to the user's own
  dashboard (the backend enforces access regardless).
* Shared design system: collapsible sidebar, top bar with notifications and user menu, URL-synced tabs, data tables
  with search/filter/sort/paging, toasts, confirmation dialogs (no `window.prompt`), skeletons and empty/error states.
* Every number on screen comes from the API. Synthetic demo values are labelled "Demo data".
* Old URLs (`/dashboard`, `/students/12`, …) redirect to their new places.

### Database
Migrations `4d9bf5a51531` (leave, recovery, inspections, settings, finance, licences, accessibility; moves accessibility
needs from JSON into rows and copies enrolment licence numbers into `licence_records`; reversible) and `bf2dcfcaf001`
(course description, duration, simulator sessions, pickup option, discount). 47 tables in total.

### Verified in the build environment
Backend 59 tests; frontend lint, typecheck, 6 unit tests and production build; `alembic check` (no drift); seed and
reset; every page of all three dashboards opened in headless Chrome as admin, instructor and learner with no page
errors; cookie login, CSRF guard and role scoping exercised through the Next.js proxy; expense entry and a business-rule
change round-tripped through the UI.

### Not verified (needs your hardware, accounts or network)
* **SMS gateway adapter** (`app/services/messaging.py`): written for a generic HTTP gateway, never called against a
  real provider. Off unless `SMS_GATEWAY_URL` is set; in-app notifications always work.
* **Google Maps adapter** in `FleetMap.tsx`: needs a key and internet; not exercised. Leaflet/OSM is the tested path.
* **Docker images**: `docker compose config` validated; images not built here (no Docker daemon).
* Real Gemma inference, CARLA and OSM tiles, as before (see `docs/ENVIRONMENT_REPORT.md`).

### Upgrade notes
1. Back up the database, then `alembic upgrade head`.
2. Backend `.env`: set a long `JWT_SECRET`; set `TRUSTED_PROXIES` to the address of the machine running Next.js;
   `COOKIE_SECURE=true` if you serve over HTTPS.
3. Frontend `.env.local`: replace `NEXT_PUBLIC_API_URL` with `API_PROXY_TARGET=http://<backend-host>:8000`.
   The browser now only talks to the frontend.
