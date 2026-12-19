# Flagship demo (about 8 minutes)

Before each run: `cd backend && python -m scripts.reset_demo --yes`. Password for all demo accounts: `FirstGear@360`.
Everything below uses real database records and real API calls. Simulated GPS, simulated incidents and
synthetic training scores are labelled in the UI.

| # | Story step | Where / what to click | Say |
|---|---|---|---|
| 1 | Student registers | Office (`office@firstgear.demo`) → Enquiries → new WhatsApp enquiry → **Convert** | "Enquiries from every channel land in one pipeline; conversion is tracked per source." |
| 2 | Gemma reads the document | AI documents → upload `ai-engine/sample_documents/demo_identity_card.png`, link the new student → **Upload & extract** | Show engine badge (Gemma or regex fallback) and confidence per field. "Values not in the OCR text are dropped, never invented." |
| 3 | Student confirms info | Edit any field → **Confirm values** (update student record) | "Human-in-the-loop; nothing is submitted to the RTO automatically." |
| 4 | Accessibility requirement | Students → the student → Accessibility → Short stature + consent → Save; then record verification by a named professional, require Pedal extensions + Seat cushion | "Consent-based, restricted access, we never judge fitness to drive." |
| 5 | Matching | Same tab shows FG-C12 compatible + certified instructors | "Only *verified* adaptations count." |
| 6 | Optimiser allocates | Smart scheduling → pick tomorrow 07:00, select learners incl. the new one → **Run optimiser** → **Book** | Point at the formula, weights, solver status; the accessible learner can only get FG-C12 (verified pedal extensions + seat cushion) with an accessibility-certified instructor. |
| 7 | Live fleet | Live fleet → **Start simulation mode** | "Same ingestion API as a real GPS tracker; these are labelled simulated." (Or run `carla_bridge.py`.) |
| 8 | Incident | Report incident on a car with lessons (e.g. FG-C01) | Vehicle goes to Maintenance, health drops to UNDER_REPAIR. |
| 9 | New allocation proposed | Smart scheduling → proposal → **Confirm & notify** | "Nothing silently overwritten; staff confirm; learners notified; audit logged." |
| 10 | Weak hill start recorded | Instructor (`instructor1@...`) → Students → Asha Krishnan → Skills → **Record assessment**: Hill start 30. (During a live lesson the instructor uses Lessons → **Close lesson**, which records attendance, feedback and scores together.) | Skills update via EWMA; history kept. |
| 11 | Adaptive route | Adaptive routes → **Asha Krishnan** (Student A) → Recommend; then **Bala Murugan** (Student B) | A gets flat-ground clutch work (slopes locked until level 2); B gets parking segments and no arterial road. Read the "why" lines. Approve. |
| 12 | Skill score updates | Students → Asha → Skills → Hill start history chart | |
| 13 | Test result | Students → Asha → Tests: shows the official failure (hill start, clutch), internal scores and the generated plan; record a new result | "Three sources kept separate; no prediction of RTO outcomes." |
| 14 | Owner analytics | Admin (`admin@...`) → Dashboard, Vehicle health | Revenue, dues, conversion, first-attempt pass rate, fleet health: all live SQL. |

Backup: if the LAN fails, run all three services on one laptop (`docker compose up -d --build`).
