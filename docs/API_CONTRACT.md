# API contract (v1)

Generated from the live FastAPI app (`docs/openapi.json` is the machine-readable version;
interactive docs at `http://<backend>:8000/docs`). Base path: `/api/v1`. Auth: `Authorization: Bearer <token>` from
`POST /auth/login`, except `/system/status` (public) and fleet ingestion (device header `X-Device-Key`).

Errors: `401` not logged in, `403` wrong role / not your record, `404` missing, `409` conflict or hard-constraint
violation (`detail.violations`), `402` no lessons left, `413/415` bad upload, `422` validation (`errors: [{field, message}]`).
Money fields may be serialised as strings ("7500.00") or numbers; parse with `Number()`.

## auth

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/auth/login` | Login | JSON/form |
| GET | `/auth/me` | Me |  |

## courses

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/courses` | List Courses |  |
| POST | `/courses` | Create Course | JSON/form |
| PATCH | `/courses/{course_id}` | Update Course | JSON/form |

## students

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/enrollments` | List Enrollments |  |
| GET | `/enrollments/{enrollment_id}` | Get Enrollment |  |
| POST | `/enrollments/{enrollment_id}/extra-lessons` | Buy Extra | JSON/form |
| PATCH | `/enrollments/{enrollment_id}/licence` | Update Licence | JSON/form |
| GET | `/licences/tracker` | Licence Tracker |  |
| GET | `/students` | List Students |  |
| POST | `/students` | Register Student | JSON/form |
| GET | `/students/me` | My Profile |  |
| GET | `/students/{student_id}` | Get Student |  |
| PATCH | `/students/{student_id}` | Update Student | JSON/form |
| POST | `/students/{student_id}/enrollments` | Enroll Student | JSON/form |

## enquiries

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/enquiries` | List Enquiries |  |
| POST | `/enquiries` | Create | JSON/form |
| PATCH | `/enquiries/{enquiry_id}` | Update | JSON/form |
| POST | `/enquiries/{enquiry_id}/convert` | Convert | JSON/form |

## instructors

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/instructors` | List Instructors |  |
| POST | `/instructors` | Create Instructor | JSON/form |
| POST | `/instructors/payroll` | Generate Payroll | JSON/form |
| GET | `/instructors/payroll/list` | List Payroll |  |
| POST | `/instructors/payroll/{payment_id}/mark-paid` | Mark Paid |  |
| PATCH | `/instructors/{instructor_id}` | Update Instructor | JSON/form |

## vehicles

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/vehicles` | List Vehicles |  |
| POST | `/vehicles` | Create Vehicle | JSON/form |
| POST | `/vehicles/adaptations/{adaptation_id}/verify` | Verify Adaptation | JSON/form |
| POST | `/vehicles/fines` | Record Fine | JSON/form |
| GET | `/vehicles/fines/list` | List Fines |  |
| GET | `/vehicles/health` | Fleet Health |  |
| POST | `/vehicles/maintenance/{record_id}/resolve` | Resolve | JSON/form |
| PATCH | `/vehicles/{vehicle_id}` | Update Vehicle | JSON/form |
| POST | `/vehicles/{vehicle_id}/adaptations` | Add Adaptation | JSON/form |
| GET | `/vehicles/{vehicle_id}/health` | Vehicle Health Detail |  |
| POST | `/vehicles/{vehicle_id}/incident` | Report Incident | JSON/form |
| POST | `/vehicles/{vehicle_id}/maintenance` | Add Maintenance | JSON/form |
| POST | `/vehicles/{vehicle_id}/status` | Set Status | JSON/form |

## fleet

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/fleet/location` | Post Location | JSON/form |
| POST | `/fleet/location/batch` | Post Batch | JSON/form |
| POST | `/fleet/simulate/tick` | Simulate Tick |  |
| GET | `/fleet/status` | Fleet Status |  |
| GET | `/fleet/{vehicle_id}/history` | History |  |

## lessons

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/lessons` | List Lessons |  |
| POST | `/lessons` | Create Lesson | JSON/form |
| POST | `/lessons/{lesson_id}/attendance` | Mark Attendance | JSON/form |
| POST | `/lessons/{lesson_id}/cancel` | Cancel | JSON/form |
| POST | `/lessons/{lesson_id}/reschedule` | Reschedule | JSON/form |

## scheduling

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/scheduling/apply` | Apply | JSON/form |
| GET | `/scheduling/available-slots` | Available Slots |  |
| POST | `/scheduling/instructors/{instructor_id}/availability` | Set Instructor Availability | JSON/form |
| POST | `/scheduling/optimize` | Optimize | JSON/form |
| GET | `/scheduling/reallocations` | List Proposals |  |
| POST | `/scheduling/reallocations/{proposal_id}/apply` | Apply Proposal |  |
| POST | `/scheduling/reallocations/{proposal_id}/discard` | Discard Proposal |  |

## skills & tests

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/skills/assessment` | Add Assessment | JSON/form |
| GET | `/skills/{student_id}` | Get Skills |  |
| POST | `/skills/{student_id}/level` | Set Level | JSON/form |
| POST | `/tests/analyze` | Analyze | JSON/form |
| GET | `/tests/insights` | Cohort Insights |  |
| POST | `/tests/results` | Record Result | JSON/form |

## accessibility

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/accessibility/matches/{student_id}` | Matches |  |
| POST | `/accessibility/profile` | Upsert Profile | JSON/form |
| DELETE | `/accessibility/profile/{student_id}` | Withdraw Consent |  |
| GET | `/accessibility/profile/{student_id}` | Get Profile |  |
| POST | `/accessibility/profile/{student_id}/verify` | Verify | JSON/form |

## adaptive routes

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/routes/recommend` | Recommend | JSON/form |
| GET | `/routes/recommendations` | List Recs |  |
| POST | `/routes/recommendations/{rec_id}/decide` | Decide | JSON/form |
| GET | `/routes/segments` | List Segments |  |
| POST | `/routes/segments` | Create Segment | JSON/form |
| POST | `/routes/segments/{segment_id}/verify` | Verify Segment | JSON/form |

## documents & AI form filling

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/documents` | List Docs |  |
| POST | `/documents/extract` | Upload And Extract | JSON/form |
| POST | `/documents/upload` | Upload | JSON/form |
| POST | `/documents/{doc_id}/extract` | Re Extract |  |
| GET | `/documents/{doc_id}/file` | Download |  |
| POST | `/documents/{doc_id}/verify` | Verify | JSON/form |

## payments & invoices

| Method | Path | Summary | Body |
|---|---|---|---|
| POST | `/enrollments/{enrollment_id}/invoice` | Create Invoice |  |
| GET | `/invoices` | List Invoices |  |
| GET | `/payments` | List Payments |  |
| POST | `/payments` | Record Payment | JSON/form |

## analytics

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/analytics/dashboard` | Dashboard |  |

## notifications

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/audit-logs` | Audit Logs |  |
| GET | `/notifications` | List Notifications |  |
| POST | `/notifications/{nid}/read` | Mark Read |  |

## system

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/system/status` | Status |  |

## other

| Method | Path | Summary | Body |
|---|---|---|---|
| GET | `/` | Root |  |
