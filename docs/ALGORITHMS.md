# Algorithms (how to defend them to judges)

Honesty rules we follow: rule-based calculations are called rule-based; nothing predicts official test outcomes;
CARLA/demo positions are labelled simulated; AI suggestions need human verification.

## 1. Intelligent slot allocation: OR-Tools CP-SAT (`services/scheduler.py`)
**Variables** per request r: `y[r,t]` start slot (15-min grid inside working hours and the requested window),
`z[r,i]` instructor, `w[r,v]` vehicle, with `Σy = Σz = Σw = assigned_r`.

**Hard constraints** (never traded for score):
working hours 06:00-20:00 · instructor qualified for the course's vehicle type · instructor available and on shift ·
vehicle of the right type, operational (fleet status, health, no open breakdown) · verified accessibility adaptations
and certified instructor when the learner's profile is verified · no clash with existing bookings (pre-filtered) ·
`AddNoOverlap` over optional intervals per instructor and per vehicle for new lessons. PostgreSQL exclusion
constraints are the final guard.

**Objective** `C = w1·unassigned + w2·delay_min + w3·max_instructor_load + w4·travel_km + w5·preference_violations`,
weights `10000, 2, 40, 8, 60`. `unassigned` is the conflicts term; `max_instructor_load` balances workload and uses idle
capacity; `travel_km` is instructor base → learner pickup for pickup requests. Weights are in `WEIGHTS` and shown in the UI.

**Example:** 15 car learners at 07:00. Only the 4 instructors on the 06:00 shift are on duty before 08:00, so CP-SAT
spreads lessons over 06:15 / 07:00 / 07:45 / 08:00 instead of failing; 15/15 assigned. The solver usually
returns FEASIBLE (good solution) within the 5 s limit; proving optimality on larger inputs takes longer, which is fine.

**Disruptions** (`services/reallocation.py`): breakdown or instructor absence → resource blocked → future lessons found →
CP-SAT re-run with original time preferred (±2 h) and the same instructor preferred → stored as a **proposal** →
staff confirm → lessons updated, learners notified, audit logged. Unplaceable lessons are listed for a phone call.

**Policy:** cancellation < 3 h before start → `LATE_CANCELLED` (consumes a lesson). Countdown = included + extra − (scheduled + completed + late-cancelled + no-show).
Booking beyond the allowance requires `allow_extra` and bills `EXTRA_LESSON_FEE` (₹450) or the course's per-lesson price (refresher ₹700).

## 2. Vehicle health score (`services/vehicle_health.py`), rule-based
`Score = 100 − service(0..30) − maintenance(0..20) − breakdown(0..30) − compliance(0..40)`, floored at 0.
* service: overdue by km or days → 15 + 5 per 1,000 km / 15 days (cap 30); due within 500 km / 7 days → 5
* maintenance: 5 per repair in 90 days (cap 20)
* breakdown: 30 if unresolved; else 7 per breakdown in 180 days (cap 21)
* compliance: insurance or fitness expired 40, PUC expired 20, any expiring within 15 days 5 each (cap 40)

Status: UNDER_REPAIR (open breakdown) > UNSAFE (insurance/fitness expired or score < 40) > MAINTENANCE_DUE > INSPECTION_REQUIRED > HEALTHY.
UNSAFE / UNDER_REPAIR vehicles cannot be booked; every status change is audited; staff clear restrictions by resolving the breakdown or recording a service.
Not predictive maintenance: there is no historical failure dataset to learn from.

## 3. Skill tracking (`services/skills.py`)
History is append-only (`skill_assessments`). Current score = `0.6 × new + 0.4 × previous` (EWMA) so recent
observations dominate without one lesson erasing history. Levels 1→2→3 auto-advance at score ≥ 70;
**level 4 only by explicit instructor approval** (e.g. steep hill starts). Unassessed skills default to 50 with confidence 0.4.

## 4. Adaptive route intelligence (`services/route_intel.py`)
`gap_i = 100 − score_i`
`S_j = Σ_i gap_i × conf_i × boost_i × exposure_ij × weight_i − 40 × risk_j × (1 − control/100)`
* `exposure_ij` (0..1): how much segment j exercises skill i, from the **instructor-verified** segment dataset
  (we do not assume OSM/Google know where hill starts or parking practice are possible).
* `weight_i`: test importance (e.g. traffic awareness 1.3, hill start 1.2). `boost_i = 1 + 0.25 × severity` if the
  RTO examiner cited the skill in the latest failed test (links Module 05 → 07).
* `control` = mean(vehicle control, traffic awareness): risky segments cost more for less confident learners.

**Eligibility (hard):** VERIFIED segments only · vehicle type allowed · road not POOR · slope level ≤ learner's hill-start
level (FLAT 1, GENTLE 2, MODERATE 3, STEEP 4) · traffic complexity ≥ 4 only if traffic awareness ≥ 50.
**Selection:** CP-SAT knapsack maximising ΣS within the lesson's time budget, at most 2 segments per primary skill,
ordered nearest-neighbour from the depot. Every recommendation is PROPOSED until an instructor approves it.

**Student A** (hill start 25, level 1): slopes are excluded ("needs level 2"), the flat practice ground scores highest
(clutch + hill-start groundwork). **Student B** (reverse parking 30, traffic 45): parking bay / kerb parking lead, the
arterial road is excluded because traffic awareness < 50. Different learners → different, explained routes.

## 5. Test failure intelligence (`services/failure_intel.py`)
Official RTO results, internal assessments and generated plans are stored and shown separately.
`priority_i = gap_i × conf_i × weight_i × (1 + 0.25 × severity_i)`; weak if priority ≥ 30 or cited by the examiner.
Extra lessons = clamp(ceil(Σ weak gaps / 40), 1, 6). Each exercise states *why* it is recommended. Hill-start plans
are progression-aware (level 1 learners get flat-ground clutch work first). Retest eligibility = test date + `RETEST_WAIT_DAYS`.

## 6. Document extraction (`services/documents.py`)
Magic-byte type check → OpenCV (grayscale, upscale, denoise, adaptive threshold) → Tesseract → Gemma with JSON schema,
temperature 0 → **grounding**: a value is kept only if it appears in the OCR text (dates matched in dd/mm/yyyy,
dd-mm-yyyy or ISO), else dropped and listed as missing → human verification. Fallback: regex extractor.

## 7. GST
Course prices are GST-inclusive (assumption, configurable rate 18%): taxable = total / 1.18, CGST = SGST = half the tax, rounded to paise.

## 8. Fine tracing
A challan's vehicle + time is matched (±10 min) against lessons to identify the instructor and learner.
