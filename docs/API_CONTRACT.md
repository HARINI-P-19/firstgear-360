# API contract (v1)

Generated from the running FastAPI app: 167 operations in 25 groups. `docs/openapi.json` is the
machine-readable version; interactive docs at `http://<backend>:8000/docs`. Base path `/api/v1`.

## Authentication
* **Browsers** sign in with `POST /auth/login`; the response sets the httpOnly cookie `fg360_session` (SameSite=Lax,
  `Secure` when `COOKIE_SECURE=true`). The browser reaches the API through the Next.js server (`/api/v1/*` is proxied to
  FastAPI), so the cookie is first-party on any LAN address. Cookie-authenticated `POST/PUT/PATCH/DELETE` must send
  `X-FG-Client: web` (CSRF guard; a cross-site form cannot set it) or get `403`.
* **Scripts and tests** may use `Authorization: Bearer <access_token>` from the same login response (no CSRF header needed).
* `POST /auth/logout?everywhere=true` and password changes/resets bump `users.token_version`, revoking every session.
* Login throttling: 5 failed attempts per email and 30 per client address in 15 minutes → `429` (env-configurable).
* GPS devices and the CARLA bridge post to `/fleet/location` with `X-Device-Key` (no user session).
* `GET /auth/me` returns `dashboard` (CLIENT / INSTRUCTOR / MANAGEMENT) and `home` (the URL the UI redirects to).

## Who can see what (enforced in the backend, not only in the UI)
| Role | Dashboard | Data scope |
|---|---|---|
| ADMIN (owner) | Management | Everything, plus business rules, user accounts, refunds, audit log |
| STAFF (office) | Management | Office operations; no rules editing, user admin, refunds or audit log |
| INSTRUCTOR | Instructor | Only learners they are assigned to or have taught; own lessons; vehicles they are qualified for; never pay or other instructors' details |
| STUDENT | Client | Only their own records; their instructor (licence number masked, no pay); the vehicle of their own lessons; live location only from 30 minutes before their lesson until it ends |

## Errors
`401` not signed in, `403` wrong role / not your record / missing CSRF header, `404` missing, `409` conflict or
hard-constraint violation (`detail.violations`), `402` no lessons left, `413/415` bad upload, `422` validation
(`errors: [{field, message}]`), `429` too many failed logins. Money fields may be serialised as strings ("7500.00") or
numbers; parse with `Number()`.


## auth

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/auth/login` | Login | JSON |
| POST | `/auth/logout` | Logout |  |
| GET | `/auth/me` | Me |  |
| POST | `/auth/change-password` | Change Password | JSON |

## settings & administration

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/settings` | Get Settings View |  |
| PUT | `/settings/{key}` | Put Setting | JSON |
| DELETE | `/settings/{key}` | Reset Setting |  |
| GET | `/users` | List Users |  |
| POST | `/users` | Create User | JSON |
| POST | `/users/for-student/{student_id}` | Login For Student | JSON |
| POST | `/users/for-instructor/{instructor_id}` | Login For Instructor | JSON |
| PATCH | `/users/{user_id}` | Update User | JSON |
| POST | `/users/{user_id}/reset-password` | Reset Password | JSON |

## client portal

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/client/overview` | Overview |  |
| GET | `/client/progress` | Progress |  |
| GET | `/client/tracking` | Tracking |  |
| GET | `/client/licence` | Licence |  |
| GET | `/client/courses` | Courses |  |
| POST | `/client/course-requests` | Request Course | JSON |

## instructor portal

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/instructor/overview` | Overview |  |
| GET | `/instructor/students` | Students |  |
| GET | `/instructor/students/{student_id}` | Student Detail |  |
| GET | `/instructor/vehicles` | My Vehicles |  |
| GET | `/instructor/pending` | Pending |  |
| GET | `/instructor/performance` | Performance |  |

## students

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/students` | Register Student | JSON |
| GET | `/students` | List Students |  |
| GET | `/students/me` | My Profile |  |
| GET | `/students/{student_id}` | Get Student |  |
| PATCH | `/students/{student_id}` | Update Student | JSON |
| POST | `/students/{student_id}/enrollments` | Enroll Student | JSON |
| GET | `/enrollments/{enrollment_id}` | Get Enrollment |  |
| POST | `/enrollments/{enrollment_id}/extra-lessons` | Buy Extra | JSON |
| PATCH | `/enrollments/{enrollment_id}/licence` | Update Licence | JSON |
| GET | `/licences/tracker` | Licence Tracker |  |
| GET | `/enrollments` | List Enrollments |  |

## enquiries

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/enquiries` | Create | JSON |
| GET | `/enquiries` | List Enquiries |  |
| PATCH | `/enquiries/{enquiry_id}` | Update | JSON |
| POST | `/enquiries/{enquiry_id}/convert` | Convert | JSON |

## courses

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/courses` | List Courses |  |
| POST | `/courses` | Create Course | JSON |
| PATCH | `/courses/{course_id}` | Update Course | JSON |

## instructors

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/instructors` | List Instructors |  |
| POST | `/instructors` | Create Instructor | JSON |
| GET | `/instructors/{instructor_id}/overview` | Instructor Detail |  |
| PATCH | `/instructors/{instructor_id}` | Update Instructor | JSON |
| POST | `/instructors/payroll` | Generate Payroll | JSON |
| GET | `/instructors/payroll/list` | List Payroll |  |
| POST | `/instructors/payroll/{payment_id}/mark-paid` | Mark Paid |  |

## lessons

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/lessons` | Create Lesson | JSON |
| GET | `/lessons` | List Lessons |  |
| POST | `/lessons/{lesson_id}/cancel` | Cancel | JSON |
| POST | `/lessons/{lesson_id}/reschedule` | Reschedule | JSON |
| POST | `/lessons/{lesson_id}/attendance` | Mark Attendance | JSON |
| GET | `/lessons/{lesson_id}` | Lesson Detail |  |
| PUT | `/lessons/{lesson_id}/feedback` | Save Feedback | JSON |

## scheduling

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/scheduling/optimize` | Optimize | JSON |
| POST | `/scheduling/apply` | Apply | JSON |
| GET | `/scheduling/available-slots` | Available Slots |  |
| POST | `/scheduling/instructors/{instructor_id}/availability` | Set Instructor Availability | JSON |
| GET | `/scheduling/reallocations` | List Proposals |  |
| POST | `/scheduling/reallocations/{proposal_id}/apply` | Apply Proposal |  |
| POST | `/scheduling/reallocations/{proposal_id}/discard` | Discard Proposal |  |

## leave & recovery

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/leave/sick` | Report Sick | JSON |
| GET | `/leave/sick` | List Sick |  |
| POST | `/leave/sick/{request_id}/decide` | Decide Sick | JSON |
| POST | `/leave/sick/{request_id}/withdraw` | Withdraw Sick |  |
| GET | `/leave/queue` | List Queue |  |
| POST | `/leave/queue` | Join Queue | JSON |
| POST | `/leave/queue/{entry_id}/book` | Book Replacement | JSON |
| POST | `/leave/queue/{entry_id}/cancel` | Leave Queue |  |
| GET | `/leave/offers` | List Offers |  |
| POST | `/leave/offers/{offer_id}/accept` | Accept |  |
| POST | `/leave/offers/{offer_id}/decline` | Decline |  |
| POST | `/leave/instructor` | Request Instructor Leave | JSON |
| GET | `/leave/instructor` | List Instructor Leave |  |
| POST | `/leave/instructor/{request_id}/decide` | Decide Instructor Leave | JSON |
| POST | `/leave/instructor/{request_id}/withdraw` | Withdraw Instructor Leave |  |
| GET | `/leave/substitutions/mine` | My Substitutions |  |
| GET | `/leave/summary` | Summary |  |
| GET | `/substitution/proposals` | Proposals |  |
| POST | `/substitution/proposals/{proposal_id}/apply` | Apply |  |
| POST | `/substitution/proposals/{proposal_id}/discard` | Discard |  |

## vehicles

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/vehicles` | List Vehicles |  |
| POST | `/vehicles` | Create Vehicle | JSON |
| PATCH | `/vehicles/{vehicle_id}` | Update Vehicle | JSON |
| POST | `/vehicles/{vehicle_id}/status` | Set Status | JSON |
| GET | `/vehicles/health` | Fleet Health |  |
| POST | `/vehicles/health/refresh` | Refresh Health |  |
| GET | `/vehicles/{vehicle_id}/health` | Vehicle Health Detail |  |
| POST | `/vehicles/{vehicle_id}/maintenance` | Add Maintenance | JSON |
| POST | `/vehicles/{vehicle_id}/incident` | Report Incident | JSON |
| POST | `/vehicles/maintenance/{record_id}/resolve` | Resolve | JSON |
| POST | `/vehicles/{vehicle_id}/adaptations` | Add Adaptation | JSON |
| POST | `/vehicles/adaptations/{adaptation_id}/verify` | Verify Adaptation | JSON |
| POST | `/vehicles/fines` | Record Fine | JSON |
| GET | `/vehicles/fines/list` | List Fines |  |

## fleet

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/fleet/location` | Post Location | JSON |
| POST | `/fleet/location/batch` | Post Batch | JSON |
| GET | `/fleet/status` | Fleet Status |  |
| GET | `/fleet/{vehicle_id}/history` | History |  |
| POST | `/fleet/simulate/tick` | Simulate Tick |  |

## maintenance & inspections

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/vehicles/{vehicle_id}/inspections` | Submit Inspection | JSON |
| GET | `/vehicles/{vehicle_id}/inspections` | Vehicle Inspections |  |
| GET | `/inspections` | List Inspections |  |
| POST | `/inspections/{inspection_id}/clear` | Clear Inspection | JSON |
| POST | `/inspections/{inspection_id}/photos` | Upload Photos | multipart |
| GET | `/inspections/{inspection_id}/photos/{photo_id}` | Get Photo |  |
| GET | `/maintenance` | Maintenance Register |  |
| POST | `/vehicles/fines/{fine_id}/paid` | Mark Fine Paid |  |

## skills & tests

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/skills/assessment` | Add Assessment | JSON |
| GET | `/skills/{student_id}` | Get Skills |  |
| POST | `/skills/{student_id}/level` | Set Level | JSON |
| POST | `/tests/results` | Record Result | JSON |
| GET | `/tests/results` | List Results |  |
| POST | `/tests/analyze` | Analyze | JSON |
| GET | `/tests/insights` | Cohort Insights |  |

## adaptive routes

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/routes/segments` | List Segments |  |
| POST | `/routes/segments` | Create Segment | JSON |
| POST | `/routes/segments/{segment_id}/verify` | Verify Segment | JSON |
| POST | `/routes/recommend` | Recommend | JSON |
| GET | `/routes/recommendations` | List Recs |  |
| POST | `/routes/recommendations/{rec_id}/decide` | Decide | JSON |

## accessibility

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/accessibility/profile` | Upsert Profile | JSON |
| GET | `/accessibility/profile/{student_id}` | Get Profile |  |
| DELETE | `/accessibility/profile/{student_id}` | Withdraw Consent |  |
| POST | `/accessibility/profile/{student_id}/verify` | Verify | JSON |
| GET | `/accessibility/requests` | List Requests |  |
| GET | `/accessibility/matches/{student_id}` | Matches |  |
| GET | `/accessibility/my-vehicles` | My Compatible Vehicles |  |
| POST | `/accessibility/assessments/{student_id}` | Add Assessment | JSON |
| GET | `/accessibility/assessments/{student_id}` | List Assessments |  |
| GET | `/accessibility/adaptations` | Adaptation Inventory |  |
| POST | `/accessibility/adaptations/{adaptation_id}/inspections` | Inspect Adaptation | JSON |
| GET | `/accessibility/adaptations/{adaptation_id}/inspections` | Adaptation History |  |

## documents & AI form filling

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/documents/upload` | Upload | multipart |
| POST | `/documents/extract` | Upload And Extract | multipart |
| POST | `/documents/{doc_id}/extract` | Re Extract |  |
| POST | `/documents/{doc_id}/verify` | Verify | JSON |
| GET | `/documents` | List Docs |  |
| GET | `/documents/{doc_id}/file` | Download |  |

## documents & licences

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/licences/records` | Licence Records |  |
| GET | `/documents/missing` | Missing |  |
| POST | `/tests/bookings` | Book Test | JSON |
| GET | `/tests/bookings` | List Bookings |  |
| POST | `/tests/bookings/{booking_id}/cancel` | Cancel Booking |  |

## payments & invoices

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/payments` | Record Payment | JSON |
| GET | `/payments` | List Payments |  |
| POST | `/enrollments/{enrollment_id}/invoice` | Create Invoice |  |
| GET | `/invoices` | List Invoices |  |

## finance

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/refunds` | List Refunds |  |
| POST | `/refunds` | Create Refund | JSON |
| POST | `/expenses` | Create Expense | JSON |
| GET | `/expenses` | List Expenses |  |
| GET | `/finance/outstanding` | Outstanding |  |
| GET | `/finance/summary` | Finance Summary |  |

## reports

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/reports` | List Reports |  |
| GET | `/reports/{key}` | Run Report |  |

## analytics

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/analytics/dashboard` | Dashboard |  |
| GET | `/analytics/intelligence` | Intelligence |  |

## notifications

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/notifications` | List Notifications |  |
| GET | `/notifications/unread-count` | Unread Count |  |
| POST | `/notifications/{nid}/read` | Mark Read |  |
| POST | `/notifications/read-all` | Mark All Read |  |
| GET | `/audit-logs` | Audit Logs |  |

## system

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/system/status` | Status |  |
