# Flagship demo (about 10 minutes)

Before each run: `cd backend && python -m scripts.reset_demo --yes`. Password for all demo accounts: `FirstGear@360`.
Run the reset before 14:00 school time if you want step 3 to show live tracking (it seeds a lesson about to start).
Everything below uses real database records and real API calls. Simulated GPS, simulated incidents and synthetic
training scores are labelled in the UI ("Demo data", "Simulated").

Tip: use three browser profiles (or one normal + two private windows) so the three dashboards stay signed in side by side.

| # | Story step | Where / what to click | Say |
|---|---|---|---|
| 1 | One system, three dashboards | Sign in as `admin@`, `instructor1@`, `student1@` in three windows | "One backend and one database. Each person lands on their own dashboard; the server decides what they may see." |
| 2 | Learner's view | Client → Overview | Course, balance, next lesson with countdown, *their* instructor (licence masked, no pay), *their* lesson's vehicle. |
| 3 | Live tracking, privately | Client → Overview tracking card | "Location is visible only from 30 minutes before the learner's own lesson until it ends; no other vehicles." |
| 4 | New enquiry → student | Management → Student Management → Enquiries tab → new WhatsApp enquiry → **Convert** | "Every channel lands in one pipeline; conversion is tracked per source." |
| 5 | Gemma reads the document | Management → Documents & Licences → AI extraction → upload `ai-engine/sample_documents/demo_identity_card.png`, link the student → **Upload & extract** → confirm values | "Values not in the OCR text are dropped, never invented. A person confirms; nothing goes to the RTO." Then show the **Missing documents** tab. |
| 6 | Accessibility | Client → Special care & accessibility (as a learner) or Management → Accessibility → request → verify with a named professional | "Consent-based. The system never decides fitness to drive; a qualified professional does." |
| 7 | Optimiser allocates | Management → Smart Scheduling → tomorrow 07:00 → select learners → **Run optimiser** → **Book** | The accessible learner only gets a verified-adapted car with a certified instructor. |
| 8 | Sick leave → recovery | Management → Leave & Substitution → Sick leave → approve the phoned-in request | "The slot is released to the recovery queue: sick leave first, then school-side misses, then the waiting list. The top learners get an offer; first to accept gets it." Show Recovery queue tab and Open slot offers. |
| 9 | Learner accepts an offer | (as a queued learner, or the office on their behalf) Leave & Substitution → Open slot offers → **Accept** | "Row locks make it first-accept-wins; the others' offers are withdrawn." |
| 10 | Instructor leave → substitution | Instructor (`instructor2@`, Fathima) has a pending request; Management → Leave → Instructor leave → **Approve** → Substitution proposals | "Approved leave becomes a hard constraint. CP-SAT proposes substitutes for Bala's lesson; nothing changes until the office applies it; learner and both instructors are notified." |
| 11 | Pre-drive inspection | Instructor → Vehicle Condition → inspect FG-C01 → mark Brakes *Fail* with a note (photo optional) → submit | Vehicle drops out of allocation immediately. Management → Maintenance → Inspections → **Clear vehicle** with what was repaired (audited). |
| 12 | Incident & reallocation | Management → Vehicle & Fleet → report a breakdown on a car with lessons → Smart Scheduling proposal → **Confirm & notify** | "Nothing silently overwritten; staff confirm; learners notified; audit logged." |
| 13 | Close a lesson | Instructor → My Schedule → a lesson → **Close lesson**: attendance, observations, weakness (hill start), recommended practice, scores | Learner sees the feedback on Client → Progress; skill history updates via EWMA. |
| 14 | Adaptive route | Management → Driving Intelligence → Routes → Asha (Student A) vs Bala (Student B) | A gets flat-ground clutch work (slopes locked until level 2); B gets parking segments. Read the "why" lines. |
| 15 | Test result & retest | Management → Student → Tests: official failure (hill start, clutch), internal scores, generated plan; Documents & Licences → Test bookings | "Three sources kept separate; no prediction of RTO outcomes." |
| 16 | Owner's numbers | Management → Overview alerts, Finance → Summary, Reports → Revenue and expenses → **Export CSV** | All live SQL. Settings → Business rules: change the offer expiry, show it in the audit log, reset it. |

Backup: if the LAN fails, run everything on one laptop (`docker compose up -d --build`, or the no-Docker quick start).
