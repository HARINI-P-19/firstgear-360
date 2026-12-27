# Database design

PostgreSQL 16, SQLAlchemy 2 models in `backend/app/models/`, migrations in `backend/alembic/versions/`.
Enumerations are stored as VARCHAR + CHECK (non-native enums) so adding a value is a one-line migration.

## Entities (47 tables)
| Group | Tables |
|---|---|
| Identity & security | `roles`, `users` (+ `token_version`), `login_attempts` |
| People & sales | `students` (+ `preferred_instructor_id`), `instructors` (+ `experience_years`), `enquiries`, `courses`, `enrollments`, `instructor_payments` |
| Lessons | `lessons` (+ `cancel_category`), `lesson_attendance`, `lesson_feedback` (+ observations, weaknesses, recommended practice), `reallocation_proposals` |
| Leave & recovery | `sick_leave_requests`, `instructor_leave_requests`, `slot_recovery_queue`, `slot_offers` |
| Fleet | `vehicles` (+ `fuel_level_pct`), `vehicle_adaptations`, `vehicle_locations`, `vehicle_health`, `vehicle_inspections`, `inspection_photos`, `maintenance_records`, `traffic_fines` |
| Skills & tests | `learner_skills` (current), `skill_assessments` (append-only history), `test_results`, `test_failure_reasons`, `test_bookings` |
| Accessibility | `accessibility_profiles`, `accessibility_requirements`, `accessibility_assessments`, `adaptation_inspections` (+ `vehicle_adaptations`) |
| Routes | `route_segments`, `route_recommendations` |
| Documents & licences | `documents`, `licence_records` |
| Finance | `payments` (+ purpose), `refunds`, `invoices`, `invoice_counters`, `expenses` |
| Admin | `app_settings`, `notifications`, `notification_reads`, `audit_logs` |

## Key relationships
```
users 1─1 students / instructors (optional login)
students *─1 instructors (preferred_instructor_id: the instructor management assigns)
students 1─* enrollments *─1 courses
enrollments 1─* lessons *─1 instructors, *─1 vehicles
lessons 1─1 lesson_attendance, 1─1 lesson_feedback, 1─* skill_assessments
lessons 1─* sick_leave_requests (at most one PENDING/APPROVED per lesson)
students 1─* slot_recovery_queue 1─* slot_offers *─1 lessons (the released slot it offers)
instructors 1─* instructor_leave_requests ; approved leave → reallocation_proposals (substitutions)
students 1─1 learner_skills(per skill) ; students 1─* skill_assessments (history)
students 1─* test_results 1─* test_failure_reasons ; students 1─* test_bookings, licence_records
students 1─1 accessibility_profiles 1─* accessibility_requirements ; students 1─* accessibility_assessments
vehicles 1─* vehicle_adaptations 1─* adaptation_inspections
vehicles 1─* vehicle_locations / maintenance_records / vehicle_health / vehicle_inspections / traffic_fines
vehicle_inspections 1─* inspection_photos
enrollments 1─* payments 1─* refunds ; enrollments 1─* invoices
notifications 1─* notification_reads (per user)
traffic_fines *─1 lessons (traced by vehicle + time)
```

## Integrity rules enforced by the database
* `lessons`: three **EXCLUDE USING gist** constraints: no overlapping `tstzrange(start_at,end_at)` for the same
  instructor, vehicle or student while status is SCHEDULED/COMPLETED. Cancelled lessons free the slot.
* `CHECK end_at > start_at`, skill scores `0..100`, progression level `1..4`.
* Partial unique index: one PENDING/APPROVED sick-leave request per lesson. `CHECK priority BETWEEN 1 AND 3` on the
  recovery queue (one open entry per enrolment is enforced in `services/leave.py`, which upgrades priority instead of duplicating).
* `invoice_counters`: one row per financial year, incremented atomically (`INSERT … ON CONFLICT DO UPDATE … RETURNING`).
* Unique: user email, vehicle code + registration, course code, invoice number, challan number, `(notification, user)` read,
  `(student, skill)` in learner_skills, `(student, test_type, attempt_no)`, `(instructor, period_start)` payroll.
* Indexes on lesson start time, vehicle location `(vehicle_id, recorded_at)`, notifications `(user_id, read_at)`, audit `(entity_type, entity_id)`.

## Demo vs real data
Every seeded row is flagged: `is_demo=True` (students, instructors, vehicles, enquiries, route segments),
`source=SYNTHETIC_DEMO` (skill assessments), `source=DEMO_SIM/CARLA_SIM` (locations), `is_simulated=True` (incidents).
Tests use a separate database (`TEST_DATABASE_URL`), rebuilt per test, and refuse to run against a non-test URL.

## Migrations
```bash
cd backend
alembic upgrade head                               # apply
alembic revision --autogenerate -m "add x"         # after changing models; review the file before committing
alembic check                                      # fails if models and migrations disagree
```
| Revision | Contents |
|---|---|
| `d8ae0e0456a2` | initial schema |
| `4d9bf5a51531` | 2.0: leave and recovery, inspections, settings, login attempts, notification reads, invoice counters, expenses, refunds, licence records, test bookings, accessibility requirements/assessments, adaptation inspections. Data steps: accessibility `needs` JSON → `accessibility_requirements` rows; enrolment licence numbers → `licence_records`. Downgrade reverses both. |
| `bf2dcfcaf001` | course description, duration in weeks, simulator sessions, pickup option, discount percent |
