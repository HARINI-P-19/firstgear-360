"""Seed realistic DEMONSTRATION data. Every demo row is flagged is_demo=True (or SYNTHETIC_DEMO / DEMO_SIM /
is_simulated) so it can never be confused with real records. Deterministic (random seed 360).

Usage:  python -m scripts.seed            (refuses to run if the database already has users)
"""
import random
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.core.time import local_tz, now_utc
from app.models import (AccessibilityProfile, AccessibilityRequirement, Course, Enquiry, Enrollment, Expense, Instructor,
                        InstructorLeaveRequest, LessonAttendance, LessonFeedback, Lesson, MaintenanceRecord, Payment, Role, RouteSegment,
                        SickLeaveRequest, SlotRecoveryEntry, Student, TestBooking, TestFailureReason, TestResult, TrafficFine, User,
                        Vehicle, VehicleAdaptation, VehicleInspection, VehicleLocation)
from app.models.enums import (AllocationSource, AssessmentSource, EnquirySource, EnquiryStatus, ExpenseCategory, FleetStatus,
                              InspectionResult, LeaveStatus, LessonStatus, LocationSource, MaintenanceKind, PaymentMethod, QueueSource,
                              QueueStatus, RoleName, SickLeaveMethod, SkillCode, SlopeCategory, TestBookingStatus, TestOutcome, TestType,
                              VehicleType, VerificationStatus)
from app.services import licences as licence_svc
from app.services import skills as skill_svc, vehicle_health
from app.services.geo import path_length_m

R = random.Random(360)
S = get_settings()
TZ = local_tz()
TODAY = datetime.now(TZ).date()
DEMO_PASSWORD = "FirstGear@360"

FIRST = ["Aarav", "Diya", "Karthik", "Meera", "Rahul", "Ananya", "Vikram", "Priya", "Arjun", "Kavya", "Siddharth", "Lakshmi",
         "Rohan", "Nila", "Aditya", "Sneha", "Harish", "Divya", "Naveen", "Pooja", "Suresh", "Keerthana", "Manoj", "Swathi",
         "Ganesh", "Ishita", "Varun", "Janani", "Pranav", "Nandini", "Ajay", "Revathi", "Dinesh", "Bhavya", "Sanjay", "Mithra"]
LAST = ["Kumar", "Sharma", "Iyer", "Reddy", "Nair", "Raman", "Pillai", "Menon", "Rao", "Subramanian", "Krishnan", "Joseph", "Das", "Bose"]


def dt(d: date, hh: int, mm: int = 0) -> datetime:
    return datetime.combine(d, time(hh, mm), TZ)


def phone() -> str:
    return str(R.choice([9, 8, 7])) + "".join(str(R.randint(0, 9)) for _ in range(9))


def offset_path(lat: float, lng: float, dlat: float, dlng: float, n: int = 6, wobble: float = 0.0004) -> list[list[float]]:
    return [[round(lat + dlat * k / (n - 1) + (R.uniform(-wobble, wobble) if 0 < k < n - 1 else 0), 6),
             round(lng + dlng * k / (n - 1) + (R.uniform(-wobble, wobble) if 0 < k < n - 1 else 0), 6)] for k in range(n)]


def place(busy: dict, d: date, minutes: int, ilist, vlist, student_id: int, offset: int = 0):
    """First free (instructor, vehicle, start) for the seed, honouring shifts and no-overlap."""
    for hh in range(7, 19):
        for mm in (0, 30):
            st = dt(d, hh, mm)
            en = st + timedelta(minutes=minutes)
            for n in range(len(ilist)):
                i = ilist[(n + offset) % len(ilist)]
                if st.time() < i.shift_start or en.time() > i.shift_end:
                    continue
                if any(a < en and b > st for a, b in busy.get(("i", i.id), [])) or any(a < en and b > st for a, b in busy.get(("s", student_id), [])):
                    continue
                for m in range(len(vlist)):
                    v = vlist[(m + offset) % len(vlist)]
                    if any(a < en and b > st for a, b in busy.get(("v", v.id), [])):
                        continue
                    for key in (("i", i.id), ("v", v.id), ("s", student_id)):
                        busy.setdefault(key, []).append((st, en))
                    return i, v, st
    return None


def main() -> None:
    db = SessionLocal()
    if db.scalar(select(func.count()).select_from(User)):
        print("Database already has users; use scripts/reset_demo.py to rebuild the demo.")
        sys.exit(1)

    roles = {r: Role(name=r, description=d) for r, d in [(RoleName.ADMIN, "Owner / administrator"), (RoleName.STAFF, "Office staff"),
                                                          (RoleName.INSTRUCTOR, "Driving instructor"), (RoleName.STUDENT, "Learner")]}
    db.add_all(roles.values())
    db.flush()
    pw = hash_password(DEMO_PASSWORD)

    def user(email, name, role):
        u = User(email=email, full_name=name, password_hash=pw, role_id=roles[role].id)
        db.add(u)
        db.flush()
        return u

    admin = user("admin@firstgear.demo", "Owner Admin", RoleName.ADMIN)
    staff = user("office@firstgear.demo", "Office Staff", RoleName.STAFF)

    # ---- courses (FirstGear spec) ----
    courses = {
        "TW": Course(code="TW", name="Two-Wheeler", vehicle_type=VehicleType.SCOOTER, lesson_count=10, lesson_minutes=30, price=Decimal("3500"),
                     duration_weeks=3, description="Scooter basics to confident city riding"),
        "CL": Course(code="CL", name="Car Learner", vehicle_type=VehicleType.CAR, lesson_count=20, lesson_minutes=45, price=Decimal("7500"),
                     duration_weeks=6, simulator_sessions=2, description="Complete car training from first drive to city traffic"),
        "CLL": Course(code="CLL", name="Car + Licence", vehicle_type=VehicleType.CAR, lesson_count=20, lesson_minutes=45, price=Decimal("10500"), includes_licence=True,
                      duration_weeks=8, simulator_sessions=2, description="Car training plus learner's and driving licence assistance"),
        "REF": Course(code="REF", name="Refresher", vehicle_type=VehicleType.CAR, lesson_count=0, lesson_minutes=60, price=Decimal("700"), per_lesson_price=Decimal("700"),
                      pickup_option="INCLUDED", description="Pay-per-lesson refresher for licence holders"),
    }
    db.add_all(courses.values())

    # ---- instructors (10) ----
    inames = ["Ravi Shankar", "Fathima Begum", "Senthil Kumar", "Deepa Raghavan", "Mohammed Irfan", "Anitha Joseph", "Prakash Rao",
              "Kalpana Devi", "Vignesh Waran", "Selvi Murugan"]
    instructors = []
    for k, n in enumerate(inames):
        i = Instructor(full_name=n, phone=phone(), licence_no=f"TN09{2010 + k}{R.randint(100000, 999999)}",
                       can_teach_car=k < 8, can_teach_scooter=k >= 6 or k in (1, 3), accessibility_certified=k in (1, 4),
                       sign_language_basic=k == 1, per_lesson_pay=Decimal("150" if k < 8 else "100"), experience_years=3 + (k * 7) % 15,
                       base_lat=S.school_lat + R.uniform(-0.02, 0.02), base_lng=S.school_lng + R.uniform(-0.02, 0.02), is_demo=True,
                       shift_start=time(6, 0) if k % 2 == 0 else time(8, 0), shift_end=time(14, 0) if k % 2 == 0 else time(20, 0))
        if k in (0, 1, 6):
            i.user_id = user(f"instructor{k + 1}@firstgear.demo", n, RoleName.INSTRUCTOR).id
        instructors.append(i)
    db.add_all(instructors)
    db.flush()

    # ---- vehicles: 12 dual-control cars, 6 scooters ----
    models = ["Maruti Swift Dzire", "Hyundai i20", "Maruti Baleno", "Tata Tiago", "Honda Amaze", "Hyundai Grand i10"]
    vehicles = []
    for k in range(12):
        auto = k >= 10
        odo = R.randint(18000, 72000)
        last_km = odo - R.randint(1000, 4500)
        v = Vehicle(code=f"FG-C{k + 1:02d}", registration_no=f"TN09DL{4100 + k}", vehicle_type=VehicleType.CAR,
                    make_model=models[k % len(models)] + (" AT" if auto else ""), transmission="AUTOMATIC" if auto else "MANUAL",
                    dual_control=True, odometer_km=odo, last_service_on=TODAY - timedelta(days=R.randint(20, 150)), last_service_km=last_km,
                    insurance_expires_on=TODAY + timedelta(days=R.randint(60, 300)), puc_expires_on=TODAY + timedelta(days=R.randint(30, 170)),
                    fitness_expires_on=TODAY + timedelta(days=R.randint(200, 700)), assigned_instructor_id=instructors[k % 8].id, is_demo=True)
        vehicles.append(v)
    for k in range(6):
        odo = R.randint(6000, 30000)
        vehicles.append(Vehicle(code=f"FG-S{k + 1:02d}", registration_no=f"TN09SC{7200 + k}", vehicle_type=VehicleType.SCOOTER,
                                make_model=["Honda Activa 6G", "TVS Jupiter", "Suzuki Access 125"][k % 3], transmission="AUTOMATIC",
                                odometer_km=odo, last_service_on=TODAY - timedelta(days=R.randint(10, 120)), last_service_km=odo - R.randint(500, 2500),
                                service_interval_km=3000, insurance_expires_on=TODAY + timedelta(days=R.randint(60, 300)),
                                puc_expires_on=TODAY + timedelta(days=R.randint(30, 170)), is_demo=True))
    # deliberate demo conditions so health scoring has something to show
    vehicles[3].last_service_km = vehicles[3].odometer_km - 6900          # service overdue
    vehicles[5].puc_expires_on = TODAY + timedelta(days=6)                  # PUC expiring
    vehicles[8].insurance_expires_on = TODAY - timedelta(days=3)            # insurance expired -> UNSAFE
    vehicles[8].fleet_status = FleetStatus.MAINTENANCE
    vehicles[16].fleet_status = FleetStatus.OFFLINE
    for k, v in enumerate(vehicles):
        v.fuel_level_pct = R.choice([35, 50, 65, 80, 95]) if k != 4 else 18
    db.add_all(vehicles)
    db.flush()
    # adaptations (verified by a certifying workshop) on the two automatics
    db.add_all([
        VehicleAdaptation(vehicle_id=vehicles[10].id, adaptation=a, is_verified=True, verified_by="Chennai Mobility Adaptations (demo)", verified_on=TODAY - timedelta(days=40))
        for a in ("HAND_CONTROLS", "AUTOMATIC_TRANSMISSION", "STEERING_KNOB")] + [
        VehicleAdaptation(vehicle_id=vehicles[11].id, adaptation=a, is_verified=True, verified_by="Chennai Mobility Adaptations (demo)", verified_on=TODAY - timedelta(days=40))
        for a in ("PEDAL_EXTENSIONS", "ADJUSTABLE_SEAT_CUSHION", "AUTOMATIC_TRANSMISSION", "PANORAMIC_MIRRORS", "VISUAL_INSTRUCTION_DISPLAY")] + [
        VehicleAdaptation(vehicle_id=vehicles[2].id, adaptation="LUMBAR_SUPPORT", is_verified=False)])

    # maintenance & expenses (past 5 months)
    for v in vehicles:
        for _ in range(R.randint(2, 6)):
            db.add(MaintenanceRecord(vehicle_id=v.id, kind=MaintenanceKind.FUEL, description="Fuel refill", cost=Decimal(R.randint(400, 2200)),
                                     occurred_at=now_utc() - timedelta(days=R.randint(1, 140)), resolved=True))
        db.add(MaintenanceRecord(vehicle_id=v.id, kind=MaintenanceKind.SERVICE, description="Periodic service",
                                 cost=Decimal(R.randint(1500, 6500) if v.vehicle_type == VehicleType.CAR else R.randint(600, 1500)),
                                 odometer_km=v.last_service_km, occurred_at=datetime.combine(v.last_service_on, time(10), TZ), resolved=True))
    db.add(MaintenanceRecord(vehicle_id=vehicles[6].id, kind=MaintenanceKind.REPAIR, description="Clutch plate replaced", cost=Decimal("7800"),
                             occurred_at=now_utc() - timedelta(days=25), resolved=True))
    db.add(MaintenanceRecord(vehicle_id=vehicles[6].id, kind=MaintenanceKind.BREAKDOWN, description="Battery failure at Anna Nagar (demo)",
                             occurred_at=now_utc() - timedelta(days=60), resolved=True, resolved_at=now_utc() - timedelta(days=59), is_simulated=True))

    # ---- route segments: DEMO geometry around the depot; instructors must verify on ground before real use ----
    lat0, lng0 = S.school_lat, S.school_lng
    segdefs = [
        ("SEG-FLAT-GROUND", "School practice ground (flat)", 0.002, 0.000, "GROUND", SlopeCategory.FLAT, 1, 0, True, 12, 0.05,
         {"CLUTCH_CONTROL": 0.9, "HILL_START": 0.3, "STEERING": 0.6, "VEHICLE_CONTROL": 0.8, "BRAKING": 0.5}, ["CAR", "SCOOTER"]),
        ("SEG-GENTLE-SLOPE-1", "Gentle incline, residential lane", 0.000, 0.006, "RESIDENTIAL", SlopeCategory.GENTLE, 2, 1, False, 7, 0.15,
         {"HILL_START": 0.8, "CLUTCH_CONTROL": 0.7}, ["CAR"]),
        ("SEG-GENTLE-SLOPE-2", "Flyover service-road ramp (gentle)", -0.004, 0.004, "SERVICE", SlopeCategory.GENTLE, 2, 1, False, 8, 0.2,
         {"HILL_START": 0.7, "CLUTCH_CONTROL": 0.6, "LANE_DISCIPLINE": 0.3}, ["CAR", "SCOOTER"]),
        ("SEG-MOD-SLOPE", "Subway approach ramp (moderate)", 0.006, 0.006, "COLLECTOR", SlopeCategory.MODERATE, 3, 2, False, 9, 0.35,
         {"HILL_START": 1.0, "CLUTCH_CONTROL": 0.6, "TRAFFIC_AWARENESS": 0.3}, ["CAR"]),
        ("SEG-STEEP-SLOPE", "Bridge approach (steep, approval only)", 0.008, -0.004, "ARTERIAL", SlopeCategory.STEEP, 4, 1, False, 10, 0.5,
         {"HILL_START": 1.0, "CLUTCH_CONTROL": 0.5}, ["CAR"]),
        ("SEG-PARKING-BAY", "Mall car park (marked bays, off-peak)", -0.003, -0.003, "SERVICE", SlopeCategory.FLAT, 1, 0, True, 9, 0.1,
         {"REVERSE_PARKING": 1.0, "PARALLEL_PARKING": 0.4, "STEERING": 0.5}, ["CAR"]),
        ("SEG-PARALLEL-STREET", "Wide residential street, kerb parking", 0.003, -0.006, "RESIDENTIAL", SlopeCategory.FLAT, 2, 2, True, 9, 0.15,
         {"PARALLEL_PARKING": 1.0, "REVERSE_PARKING": 0.5, "TRAFFIC_AWARENESS": 0.2}, ["CAR"]),
        ("SEG-ARTERIAL", "Arterial road, moderate traffic", -0.008, 0.002, "ARTERIAL", SlopeCategory.FLAT, 4, 5, False, 14, 0.45,
         {"TRAFFIC_AWARENESS": 1.0, "LANE_DISCIPLINE": 0.9, "JUNCTION_HANDLING": 0.6, "NORMAL_ROAD_DRIVING": 0.8}, ["CAR", "SCOOTER"]),
        ("SEG-ROUNDABOUT", "Roundabout and T-junction circuit", 0.005, 0.002, "COLLECTOR", SlopeCategory.FLAT, 3, 6, False, 10, 0.3,
         {"JUNCTION_HANDLING": 1.0, "TRAFFIC_AWARENESS": 0.7, "ROAD_SIGNS": 0.6}, ["CAR", "SCOOTER"]),
        ("SEG-SIGNAGE", "School-zone road with dense signage", -0.005, -0.006, "RESIDENTIAL", SlopeCategory.FLAT, 2, 3, False, 8, 0.15,
         {"ROAD_SIGNS": 1.0, "BRAKING": 0.6, "TRAFFIC_AWARENESS": 0.4}, ["CAR", "SCOOTER"]),
        ("SEG-QUIET-LOOP", "Quiet residential loop", 0.001, 0.009, "RESIDENTIAL", SlopeCategory.FLAT, 1, 2, False, 7, 0.08,
         {"NORMAL_ROAD_DRIVING": 0.8, "STEERING": 0.6, "LANE_DISCIPLINE": 0.4, "BRAKING": 0.4}, ["CAR", "SCOOTER"]),
        ("SEG-MARKET", "Market street (unverified)", -0.002, 0.008, "COLLECTOR", SlopeCategory.FLAT, 5, 4, False, 6, 0.7,
         {"TRAFFIC_AWARENESS": 1.0, "BRAKING": 0.7}, ["CAR", "SCOOTER"]),
    ]
    trainer_user = db.scalar(select(User).where(User.email == "instructor1@firstgear.demo"))
    segments = []
    for code, name, dlat, dlng, rtype, slope, tc, jc, park, width, risk, exp, vt in segdefs:
        start_lat, start_lng = lat0 + R.uniform(-0.006, 0.006), lng0 + R.uniform(-0.006, 0.006)
        path = offset_path(start_lat, start_lng, dlat or 0.0015, dlng or 0.0015)
        verified = code != "SEG-MARKET"
        segments.append(RouteSegment(code=code, name=name, path=path, start_lat=path[0][0], start_lng=path[0][1], length_m=path_length_m(path),
                                     road_type=rtype, slope=slope, traffic_complexity=tc, junction_count=jc, parking_available=park,
                                     road_width_m=width, road_condition="GOOD", exposure=exp, safety_risk=risk,
                                     min_level=1, allowed_vehicle_types=vt, is_demo=True,
                                     verification_status=VerificationStatus.VERIFIED if verified else VerificationStatus.PENDING,
                                     verified_by_user_id=trainer_user.id if verified else None))
    db.add_all(segments)

    # ---- students, enrollments, payments ----
    students: list[tuple[Student, Enrollment]] = []
    used_names = set()
    course_mix = ["CL"] * 12 + ["CLL"] * 12 + ["TW"] * 9 + ["REF"] * 3
    for k, code in enumerate(course_mix):
        while True:
            nm = f"{R.choice(FIRST)} {R.choice(LAST)}"
            if nm not in used_names:
                used_names.add(nm)
                break
        s = Student(full_name=nm, phone=phone(), email=None, date_of_birth=date(R.randint(1975, 2007), R.randint(1, 12), R.randint(1, 28)),
                    address=f"{R.randint(1, 200)}, {R.choice(['2nd Avenue', 'Main Road', 'Cross Street', 'Lake View Road'])}, Chennai (demo)",
                    pickup_lat=lat0 + R.uniform(-0.03, 0.03), pickup_lng=lng0 + R.uniform(-0.03, 0.03), needs_pickup=R.random() < 0.3,
                    preferred_start_hour=R.choice([None, 7, 8, 17]), is_demo=True)
        s.created_at = now_utc() - timedelta(days=R.randint(3, 150))
        db.add(s)
        db.flush()
        c = courses[code]
        n = c.lesson_count or R.randint(2, 5)
        e = Enrollment(student_id=s.id, course_id=c.id, lessons_included=n, fee_total=(c.per_lesson_price or c.price) * (1 if c.lesson_count else n),
                       enrolled_on=s.created_at.date())
        if c.includes_licence or R.random() < 0.3:
            issued = TODAY - timedelta(days=R.randint(10, 175))
            e.learner_licence_no, e.learner_licence_issued_on = f"LL/TN09/{2026}/{R.randint(10000, 99999)}", issued
            e.learner_licence_expires_on = issued + timedelta(days=S.ll_validity_days)
        db.add(e)
        db.flush()
        paid = e.fee_total if R.random() < 0.55 else (e.fee_total / 2).quantize(Decimal("1"))
        db.add(Payment(enrollment_id=e.id, amount=paid, method=R.choice(list(PaymentMethod)), reference=None if R.random() < 0.5 else f"UPI{R.randint(10**9, 10**10)}",
                       paid_at=s.created_at + timedelta(hours=2), received_by=staff.id))
        students.append((s, e))

    # Named personas from the brief (SYNTHETIC training scores, clearly labelled)
    persona_scores = {
        "Student A (demo)": {"NORMAL_ROAD_DRIVING": 90, "HILL_START": 25, "REVERSE_PARKING": 80, "TRAFFIC_AWARENESS": 85, "CLUTCH_CONTROL": 45},
        "Student B (demo)": {"NORMAL_ROAD_DRIVING": 85, "HILL_START": 90, "REVERSE_PARKING": 30, "TRAFFIC_AWARENESS": 45, "CLUTCH_CONTROL": 80},
    }
    for idx, (label, scores) in enumerate(persona_scores.items()):
        s, e = students[idx]
        s.full_name = ["Asha Krishnan", "Bala Murugan"][idx]
        s.address = f"{label}: synthetic persona"
        for sk, sc in scores.items():
            skill_svc.record(db, student_id=s.id, skill=SkillCode(sk), score=sc, source=AssessmentSource.SYNTHETIC_DEMO, assessor_user_id=None,
                             notes=f"{label} synthetic score")
    # student logins
    for idx in (0, 1):
        s = students[idx][0]
        s.user_id = user(f"student{idx + 1}@firstgear.demo", s.full_name, RoleName.STUDENT).id

    # Accessibility persona: verified profile for student 3 (short stature) -> FG-C12
    acc_student = students[2][0]
    db.add(AccessibilityProfile(student_id=acc_student.id, consent_given=True, consent_at=now_utc() - timedelta(days=20),
                                requirements=[AccessibilityRequirement(need="SHORT_STATURE"), AccessibilityRequirement(need="PEDAL_REACH")],
                                required_adaptations=["PEDAL_EXTENSIONS", "ADJUSTABLE_SEAT_CUSHION"],
                                requires_accessibility_certified_instructor=True, visual_instructions=False,
                                notes="Prefers seat set before lesson (demo)", status=VerificationStatus.VERIFIED,
                                verified_by_user_id=admin.id, verifier_name="Dr. R. Sundar, OT (demo)", verified_at=now_utc() - timedelta(days=18)))

    # ---- historical lessons (past 21 days) with SYNTHETIC instructor assessments ----
    car_i = [i for i in instructors if i.can_teach_car]
    scoot_i = [i for i in instructors if i.can_teach_scooter and not i.can_teach_car] + [i for i in instructors if i.can_teach_scooter and i.can_teach_car]
    cars = [v for v in vehicles if v.vehicle_type == VehicleType.CAR and v.code not in ("FG-C09",)]
    scooters = [v for v in vehicles if v.vehicle_type == VehicleType.SCOOTER and v.code != "FG-S05"]
    lesson_count = 0
    busy: dict = {}
    for day_back in range(21, 0, -1):
        d = TODAY - timedelta(days=day_back)
        pool = R.sample(students[2:], 14)
        for slot, (s, e) in enumerate(pool):
            course = db.get(Course, e.course_id)
            is_car = course.vehicle_type == VehicleType.CAR
            ilist, vlist = (car_i, cars) if is_car else (scoot_i, scooters)
            pick = place(busy, d, course.lesson_minutes, ilist, vlist, s.id, offset=slot)
            if pick is None:
                continue
            i, v, st = pick
            l = Lesson(enrollment_id=e.id, student_id=s.id, instructor_id=i.id, vehicle_id=v.id, start_at=st,
                       end_at=st + timedelta(minutes=course.lesson_minutes),
                       status=LessonStatus.COMPLETED if R.random() > 0.08 else R.choice([LessonStatus.NO_SHOW, LessonStatus.LATE_CANCELLED, LessonStatus.CANCELLED]),
                       allocation_source=AllocationSource.MANUAL, created_by=staff.id)
            db.add(l)
            try:
                db.flush()
            except Exception:
                db.rollback()
                raise
            lesson_count += 1
            if l.status == LessonStatus.COMPLETED:
                db.add(LessonAttendance(lesson_id=l.id, attended=True, marked_by=staff.id, km_driven=round(R.uniform(5, 14), 1)))
                for sk in R.sample(list(SkillCode), 3):
                    skill_svc.record(db, student_id=s.id, skill=sk, score=R.randint(35, 92), source=AssessmentSource.SYNTHETIC_DEMO,
                                     assessor_user_id=i.user_id, lesson_id=l.id, notes="synthetic demo assessment")
            elif l.status in (LessonStatus.CANCELLED, LessonStatus.LATE_CANCELLED):
                l.cancelled_at, l.cancel_reason = l.start_at - timedelta(hours=1 if l.status == LessonStatus.LATE_CANCELLED else 20), "Demo cancellation"

    # ---- upcoming lessons today & tomorrow (breakdown demo hits FG-C01) ----
    future_slots = [(TODAY, 15), (TODAY, 16), (TODAY, 17), (TODAY + timedelta(days=1), 7), (TODAY + timedelta(days=1), 9), (TODAY + timedelta(days=1), 11)]
    car_students = [(s, e) for s, e in students[3:] if db.get(Course, e.course_id).vehicle_type == VehicleType.CAR]
    k = 0
    for d, hh in future_slots:
        for j, i in enumerate([x for x in car_i if x.shift_start <= time(hh) and x.shift_end >= time(hh + 1)][:4]):
            s, e = car_students[k % len(car_students)]
            k += 1
            st = dt(d, hh)
            if st < now_utc() + timedelta(minutes=10):
                continue
            db.add(Lesson(enrollment_id=e.id, student_id=s.id, instructor_id=i.id, vehicle_id=cars[j].id, start_at=st,
                          end_at=st + timedelta(minutes=45), status=LessonStatus.SCHEDULED, allocation_source=AllocationSource.MANUAL,
                          created_by=staff.id))
            db.flush()

    # ---- demo personas for the three dashboards ----
    # Student A (student1 login) is assigned to Ravi (instructor1); Student B (student2) to Fathima (instructor2)
    (sA, eA), (sB, eB) = students[0], students[1]
    sA.preferred_instructor_id, sB.preferred_instructor_id = instructors[0].id, instructors[1].id
    sA.needs_pickup = True
    ravi, carA = instructors[0], cars[0]
    for n, back in enumerate((9, 6, 3)):
        st = dt(TODAY - timedelta(days=back), 12)
        l = Lesson(enrollment_id=eA.id, student_id=sA.id, instructor_id=ravi.id, vehicle_id=carA.id, start_at=st, end_at=st + timedelta(minutes=45),
                   status=LessonStatus.COMPLETED, allocation_source=AllocationSource.MANUAL, created_by=staff.id)
        db.add(l)
        db.flush()
        lesson_count += 1
        db.add(LessonAttendance(lesson_id=l.id, attended=True, marked_by=ravi.user_id, km_driven=8.5))
        db.add(LessonFeedback(lesson_id=l.id, instructor_id=ravi.id, summary=["Good first road session (demo).", "Smoother clutch work (demo).",
                                                                            "Confident in traffic; hill starts still roll back (demo)."][n],
                              observations=["Checks mirrors well", "Biting point found faster", "Good lane discipline"][n],
                              weaknesses=["Clutch release abrupt", "Rolls back on slopes", "Hill start under pressure"][n],
                              recommended_practice=["Biting-point drill", "Handbrake hill starts on a gentle slope", "Progressive slopes"][n]))
        for sk, base in (("CLUTCH_CONTROL", 40), ("HILL_START", 20), ("STEERING", 60), ("TRAFFIC_AWARENESS", 65)):
            skill_svc.record(db, student_id=sA.id, skill=SkillCode(sk), score=base + 8 * n, source=AssessmentSource.SYNTHETIC_DEMO,
                             assessor_user_id=ravi.user_id, lesson_id=l.id, notes=f"Lesson {n + 1} (synthetic demo)")
    upcoming_a = [dt(TODAY + timedelta(days=1), 12), dt(TODAY + timedelta(days=2), 8), dt(TODAY + timedelta(days=3), 8)]
    now_l = datetime.now(TZ)
    base = (now_l + timedelta(minutes=20)).replace(second=0, microsecond=0)
    nxt = base + timedelta(minutes=(30 - base.minute % 30) % 30)
    if nxt.date() == TODAY and nxt.hour >= 6 and nxt + timedelta(minutes=45) <= dt(TODAY, 14):
        upcoming_a.insert(0, nxt)  # a lesson about to start, so live tracking has something to show
    for st in upcoming_a:
        db.add(Lesson(enrollment_id=eA.id, student_id=sA.id, instructor_id=ravi.id, vehicle_id=carA.id, start_at=st,
                      end_at=st + timedelta(minutes=45), status=LessonStatus.SCHEDULED, allocation_source=AllocationSource.MANUAL,
                      created_by=staff.id, pickup_lat=sA.pickup_lat, pickup_lng=sA.pickup_lng))
        db.flush()
    stB = dt(TODAY + timedelta(days=2), 10)
    db.add(Lesson(enrollment_id=eB.id, student_id=sB.id, instructor_id=instructors[1].id, vehicle_id=cars[1].id, start_at=stB,
                  end_at=stB + timedelta(minutes=45), status=LessonStatus.SCHEDULED, allocation_source=AllocationSource.MANUAL, created_by=staff.id))
    db.flush()

    # a pending sick-leave request (reported by phone) and a pending instructor leave request
    l_sick = db.scalars(select(Lesson).where(Lesson.status == LessonStatus.SCHEDULED, Lesson.start_at > now_utc() + timedelta(hours=6),
                                             Lesson.student_id != sA.id).order_by(Lesson.start_at)).first()
    if l_sick:
        db.add(SickLeaveRequest(student_id=l_sick.student_id, lesson_id=l_sick.id, method=SickLeaveMethod.OFFICE, reported_by=staff.id,
                                reason="Fever (demo)", details="Called the office in the morning (demo)"))
    db.add(InstructorLeaveRequest(instructor_id=instructors[1].id, start_date=TODAY + timedelta(days=2), end_date=TODAY + timedelta(days=2),
                                  reason="Family function (demo)", requested_by=instructors[1].user_id))
    # waiting-list learners (priority 3) for the recovery queue
    for s, e in students[5:8]:
        db.add(SlotRecoveryEntry(student_id=s.id, enrollment_id=e.id, source=QueueSource.WAITLIST, priority=3, status=QueueStatus.WAITING,
                                 note="Wants an earlier slot (demo)", created_by=staff.id))
    # an inspection that flagged low fuel on FG-C05 (attention, not blocking)
    items = {k: {"status": "OK", "note": None} for k in ("TYRES", "BRAKES", "LIGHTS", "ENGINE_INDICATORS", "MIRRORS", "FUEL", "CLUTCH", "DOCUMENTS")}
    items["FUEL"] = {"status": "ATTENTION", "note": "Fuel below a quarter (demo)"}
    db.add(VehicleInspection(vehicle_id=vehicles[4].id, inspector_user_id=ravi.user_id, items=items, result=InspectionResult.ATTENTION,
                             fuel_level_pct=18, odometer_km=vehicles[4].odometer_km, remarks="Refuel before the afternoon (demo)", cleared=True))
    # running costs (fuel goes to expenses from now on; older fuel records stay in the maintenance register)
    for back, (cat, amt, desc) in enumerate([(ExpenseCategory.RENT, "45000", "Office and yard rent (demo)"),
                                             (ExpenseCategory.UTILITIES, "6200", "Electricity and internet (demo)"),
                                             (ExpenseCategory.MARKETING, "8000", "Local newspaper advert (demo)")]):
        db.add(Expense(category=cat, amount=Decimal(amt), spent_on=TODAY.replace(day=1) - timedelta(days=30 * back), description=desc,
                       recorded_by=admin.id))
    for k in range(5):
        v = vehicles[k]
        db.add(Expense(category=ExpenseCategory.FUEL, amount=Decimal(R.randint(900, 2400)), spent_on=TODAY - timedelta(days=R.randint(1, 20)),
                       description="Fuel refill (demo)", vehicle_id=v.id, litres=Decimal(R.randint(9, 24)), recorded_by=staff.id))

    # ---- RTO test results ----
    reasons_pool = [SkillCode.HILL_START, SkillCode.CLUTCH_CONTROL, SkillCode.REVERSE_PARKING, SkillCode.TRAFFIC_AWARENESS,
                    SkillCode.JUNCTION_HANDLING, SkillCode.ROAD_SIGNS, SkillCode.PARALLEL_PARKING]
    for s, e in students[3:22]:
        outcome = TestOutcome.PASS if R.random() < 0.62 else TestOutcome.FAIL
        td = TODAY - timedelta(days=R.randint(5, 80))
        tr = TestResult(student_id=s.id, enrollment_id=e.id, test_type=TestType.DRIVING, attempt_no=1, test_date=td, outcome=outcome,
                        rto_office="RTO Chennai (West) (demo)", recorded_by=staff.id,
                        retest_eligible_on=td + timedelta(days=S.retest_wait_days) if outcome == TestOutcome.FAIL else None)
        if outcome == TestOutcome.FAIL:
            for sk in R.sample(reasons_pool, R.randint(1, 2)):
                tr.failure_reasons.append(TestFailureReason(skill=sk, severity=R.randint(1, 3), description="Recorded by examiner (demo)"))
        db.add(tr)
        if outcome == TestOutcome.FAIL and R.random() < 0.5:
            db.add(TestResult(student_id=s.id, enrollment_id=e.id, test_type=TestType.DRIVING, attempt_no=2,
                              test_date=min(TODAY, td + timedelta(days=R.randint(8, 20))), outcome=TestOutcome.PASS,
                              rto_office="RTO Chennai (West) (demo)", recorded_by=staff.id))
    # Student A failed on hill start + clutch (the flagship scenario)
    sA, eA = students[0]
    trA = TestResult(student_id=sA.id, enrollment_id=eA.id, test_type=TestType.DRIVING, attempt_no=1, test_date=TODAY - timedelta(days=4),
                     outcome=TestOutcome.FAIL, rto_office="RTO Chennai (West) (demo)", examiner_remarks="Rolled back on gradient; stalled twice",
                     retest_eligible_on=TODAY - timedelta(days=4) + timedelta(days=S.retest_wait_days), recorded_by=staff.id)
    trA.failure_reasons += [TestFailureReason(skill=SkillCode.HILL_START, severity=3, description="Rolled back on incline"),
                            TestFailureReason(skill=SkillCode.CLUTCH_CONTROL, severity=2, description="Stalled twice")]
    db.add(trA)

    # ---- enquiries (conversion tracking) ----
    for k in range(70):
        src = R.choice(list(EnquirySource))
        st = R.choices([EnquiryStatus.CONVERTED, EnquiryStatus.NEW, EnquiryStatus.CONTACTED, EnquiryStatus.FOLLOW_UP, EnquiryStatus.LOST],
                       weights=[38, 10, 15, 12, 25])[0]
        en = Enquiry(name=f"{R.choice(FIRST)} {R.choice(LAST)}", phone=phone(), source=src, course_interest_id=R.choice(list(courses.values())).id,
                     status=st, follow_up_on=TODAY + timedelta(days=R.randint(0, 5)) if st == EnquiryStatus.FOLLOW_UP else None,
                     notes="Demo enquiry", handled_by=staff.id, is_demo=True)
        en.created_at = now_utc() - timedelta(days=R.randint(0, 150))
        db.add(en)

    # ---- a driving test booked for a licence learner who is eligible ----
    for s, e in students:
        if db.get(Course, e.course_id).includes_licence and e.learner_licence_issued_on and \
                e.learner_licence_issued_on <= TODAY - timedelta(days=S.ll_min_days_before_dl_test) and \
                not db.scalar(select(TestResult.id).where(TestResult.student_id == s.id)):
            db.add(TestBooking(student_id=s.id, enrollment_id=e.id, test_type=TestType.DRIVING, scheduled_on=TODAY + timedelta(days=9),
                               slot_time="10:30", rto_office="RTO Chennai (West) (demo)", status=TestBookingStatus.BOOKED, created_by=staff.id))
            break
    for s, e in students:
        licence_svc.sync_from_enrollment(db, e, staff.id)

    # ---- a traffic fine traced to a past lesson ----
    past = db.scalars(select(Lesson).where(Lesson.status == LessonStatus.COMPLETED).limit(5)).all()
    if past:
        l = past[2]
        db.add(TrafficFine(vehicle_id=l.vehicle_id, challan_no=f"TN-CH-{R.randint(100000, 999999)}", offence="Signal jump (demo)",
                           amount=Decimal("1000"), occurred_at=l.start_at + timedelta(minutes=20), lesson_id=l.id,
                           instructor_id=l.instructor_id, student_id=l.student_id))

    # ---- initial simulated positions ----
    for idx, v in enumerate(vehicles):
        db.add(VehicleLocation(vehicle_id=v.id, lat=lat0 + 0.0004 * (idx % 5), lng=lng0 + 0.0004 * (idx // 5), speed_kmh=0,
                               source=LocationSource.DEMO_SIM, recorded_at=now_utc()))
    db.flush()
    for v in vehicles:
        vehicle_health.recompute(db, v, admin.id)
    db.commit()
    print(f"Seeded demo data: {len(students)} students, {len(instructors)} instructors, {len(vehicles)} vehicles, "
          f"{len(segments)} route segments, {lesson_count} past lessons.")
    print(f"Logins (password {DEMO_PASSWORD}): admin@firstgear.demo, office@firstgear.demo, instructor1@firstgear.demo, "
          "instructor2@firstgear.demo, student1@firstgear.demo, student2@firstgear.demo")


if __name__ == "__main__":
    main()
