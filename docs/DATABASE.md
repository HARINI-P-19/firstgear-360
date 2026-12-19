# Database design

PostgreSQL 16, SQLAlchemy 2 models in `backend/app/models/`, migrations in `backend/alembic/versions/`.
Enumerations are stored as VARCHAR + CHECK (non-native enums) so adding a value is a one-line migration.

## Entities (30 tables)
| Group | Tables |
|---|---|
| Identity | `roles`, `users` |
| People & sales | `students`, `instructors`, `enquiries`, `courses`, `enrollments`, `instructor_payments` |
| Lessons | `lessons`, `lesson_attendance`, `lesson_feedback`, `reallocation_proposals` |
| Fleet | `vehicles`, `vehicle_adaptations`, `vehicle_locations`, `vehicle_health`, `maintenance_records`, `traffic_fines` |
| Skills & tests | `learner_skills` (current), `skill_assessments` (append-only history), `test_results`, `test_failure_reasons` |
| Accessibility | `accessibility_profiles` (+ `vehicle_adaptations`) |
| Routes | `route_segments`, `route_recommendations` |
| Admin | `documents`, `payments`, `invoices`, `notifications`, `audit_logs` |

## Key relationships
```
users 1─1 students / instructors (optional login)
students 1─* enrollments *─1 courses
enrollments 1─* lessons *─1 instructors, *─1 vehicles
lessons 1─1 lesson_attendance, 1─1 lesson_feedback, 1─* skill_assessments
students 1─1 learner_skills(per skill) ; students 1─* skill_assessments (history)
students 1─* test_results 1─* test_failure_reasons
students 1─1 accessibility_profiles ; vehicles 1─* vehicle_adaptations
vehicles 1─* vehicle_locations / maintenance_records / vehicle_health / traffic_fines
enrollments 1─* payments, invoices
traffic_fines *─1 lessons (traced by vehicle + time)
```

## Integrity rules enforced by the database
* `lessons`: three **EXCLUDE USING gist** constraints: no overlapping `tstzrange(start_at,end_at)` for the same
  instructor, vehicle or student while status is SCHEDULED/COMPLETED. Cancelled lessons free the slot.
* `CHECK end_at > start_at`, skill scores `0..100`, progression level `1..4`.
* Unique: user email, vehicle code + registration, course code, invoice number, challan number,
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
```
