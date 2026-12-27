"""Intelligent slot allocation with Google OR-Tools CP-SAT.

Decision variables per request r (separable formulation, keeps the model small):
  y[r,t] = 1 if r starts at 15-min slot t     z[r,i] = 1 if instructor i teaches r     w[r,v] = 1 if vehicle v is used
  sum_t y = sum_i z = sum_v w = assigned_r
Hard constraints:
  * only slots inside working hours and the requested window; learner not already booked
  * z[r,i] AND y[r,t] forbidden when i is unqualified / unavailable / off-shift / already booked at t, or when the
    learner's VERIFIED accessibility profile needs a certified instructor
  * w[r,v] only for operational vehicles of the right type with the verified adaptations; w AND y forbidden when v is busy
  * AddNoOverlap over optional intervals per instructor and per vehicle (new lessons never clash with each other)
These are constraints, not penalties, so the solver can never trade one for a better score.

Objective (all integer, minimised):
  C = w1*unassigned + w2*delay_min + w3*max_instructor_load + w4*travel_km + w5*preference_violations
  - unassigned          request could not be served (the "conflicts" term)
  - delay_min           |start - preferred start| in minutes (learner waiting / preferred time)
  - max_instructor_load the busiest instructor's lesson count: minimising it balances workload and
                        spreads demand across idle capacity (the "unused capacity" term)
  - travel_km           instructor base -> learner pickup distance, only for pickup requests
  - preference_violations  preferred instructor not used
"""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from ortools.sat.python import cp_model
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import rules
from app.core.time import local_tz
from app.models import Enrollment, Instructor, Lesson, Vehicle
from app.services import booking
from app.services.geo import haversine_m

SLOT_MIN = 15
WEIGHTS = {"unassigned": 10000, "delay": 2, "load": 40, "travel": 8, "preference": 60}


@dataclass
class Request:
    enrollment_id: int
    preferred_start: datetime          # timezone-aware
    window_minutes: int = 120          # how far from preferred we may move the lesson
    preferred_instructor_id: int | None = None
    pickup: tuple[float, float] | None = None
    lesson_id: int | None = None       # set when re-allocating an existing lesson
    available_hours: list[int] | None = None  # learner availability: start hours they can make (None = any)


@dataclass
class Assignment:
    enrollment_id: int
    student_id: int
    student_name: str
    instructor_id: int
    instructor_name: str
    vehicle_id: int
    vehicle_code: str
    start_at: datetime
    end_at: datetime
    delay_minutes: int
    travel_km: float
    preferred_instructor_met: bool | None
    lesson_id: int | None = None


@dataclass
class Result:
    status: str
    objective: float | None
    assignments: list[Assignment] = field(default_factory=list)
    unassigned: list[dict] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    weights: dict = field(default_factory=lambda: dict(WEIGHTS))


def _slots(day: date, minutes: int) -> list[datetime]:
    tz = local_tz()
    t = datetime.combine(day, time(rules.get("open_hour")), tz)
    close = datetime.combine(day, time(0), tz) + timedelta(hours=rules.get("close_hour"))
    out = []
    while t + timedelta(minutes=minutes) <= close:
        out.append(t)
        t += timedelta(minutes=SLOT_MIN)
    return out


def optimize(db: Session, requests: list[Request], *, exclude_lesson_ids: tuple[int, ...] = (),
             excluded_vehicle_ids: set[int] = frozenset(), excluded_instructor_ids: set[int] = frozenset(),
             time_limit_s: float = 10.0) -> Result:
    instructors = [i for i in db.scalars(select(Instructor).order_by(Instructor.id)) if i.id not in excluded_instructor_ids]
    vehicles = [v for v in db.scalars(select(Vehicle).order_by(Vehicle.id)).unique() if v.id not in excluded_vehicle_ids]
    operational = {v.id: not booking.vehicle_operational(db, v) for v in vehicles}
    busy = None
    leave: dict[int, set] = {}
    if requests:
        lo = min(r.preferred_start for r in requests) - timedelta(hours=14)
        hi = max(r.preferred_start for r in requests) + timedelta(hours=14)
        busy = booking.BusyIndex(db, lo, hi, exclude_lesson_ids)
        leave = booking.leave_days(db, lo.astimezone(local_tz()).date(), hi.astimezone(local_tz()).date())

    m = cp_model.CpModel()
    W = WEIGHTS
    unassigned_vars, obj_terms, infos, reasons_by_req = [], [], [], {}
    # per-resource optional intervals for NoOverlap
    inst_iv: dict[int, list] = {}
    veh_iv: dict[int, list] = {}
    load_terms: dict[int, list] = {}
    chosen = []  # (r_idx, slots, y, z, w, start_var)
    n_vars = 0
    for r_idx, req in enumerate(requests):
        enr = db.get(Enrollment, req.enrollment_id)
        reasons: set[str] = set()
        p = m.NewBoolVar(f"p{r_idx}")  # assigned?
        u = m.NewBoolVar(f"u{r_idx}")
        m.Add(p + u == 1)
        unassigned_vars.append(u)
        if enr is None or enr.status.value != "ACTIVE":
            m.Add(p == 0)
            reasons_by_req[r_idx] = ["Enrollment not found or not active"]
            infos.append(None)
            chosen.append(None)
            continue
        course, minutes = enr.course, enr.course.lesson_minutes
        profile = booking.verified_profile(db, enr.student_id)
        pickup = req.pickup or ((enr.student.pickup_lat, enr.student.pickup_lng)
                                if enr.student.needs_pickup and enr.student.pickup_lat is not None else None)
        pref_instr = req.preferred_instructor_id or enr.student.preferred_instructor_id
        infos.append((enr, minutes, pickup, pref_instr))
        day = req.preferred_start.astimezone(local_tz()).date()
        slots = [t for t in _slots(day, minutes) if abs((t - req.preferred_start).total_seconds()) <= req.window_minutes * 60
                 and busy.free("s", enr.student_id, t, t + timedelta(minutes=minutes))
                 and (not req.available_hours or t.astimezone(local_tz()).hour in req.available_hours)]
        if not slots:
            reasons.add("Learner unavailable or no working-hours slot in window")
        # feasible instructor/slot and vehicle/slot pairs (separable hard constraints)
        i_ok = {i.id: [k for k, t in enumerate(slots)
                       if not booking.instructor_static_errors(course, profile, i, t, t + timedelta(minutes=minutes), leave.get(i.id))
                       and busy.free("i", i.id, t, t + timedelta(minutes=minutes))] for i in instructors}
        for i in instructors:
            if not i_ok[i.id] and slots:
                errs = booking.instructor_static_errors(course, profile, i, slots[0], slots[0] + timedelta(minutes=minutes), leave.get(i.id))
                reasons.add(errs[0] if errs else f"{i.full_name} fully booked in window")
        v_ok = {}
        for v in vehicles:
            errs = booking.vehicle_static_errors(db, course, profile, v, check_vehicle=False)
            if not operational[v.id]:
                errs = errs or [f"{v.code} not operational"]
            if errs:
                if v.vehicle_type == course.vehicle_type:
                    reasons.add(errs[0])
                continue
            v_ok[v.id] = [k for k, t in enumerate(slots) if busy.free("v", v.id, t, t + timedelta(minutes=minutes))]
        i_ids = [i for i, ks in i_ok.items() if ks]
        v_ids = [v for v, ks in v_ok.items() if ks]
        if not i_ids or not v_ids or not slots:
            m.Add(p == 0)
            reasons_by_req[r_idx] = sorted(reasons)[:5] or ["No qualified instructor or suitable vehicle free"]
            chosen.append(None)
            continue
        y = [m.NewBoolVar(f"y{r_idx}_{k}") for k in range(len(slots))]
        z = {i: m.NewBoolVar(f"z{r_idx}_{i}") for i in i_ids}
        w = {v: m.NewBoolVar(f"w{r_idx}_{v}") for v in v_ids}
        n_vars += len(y) + len(z) + len(w)
        m.Add(sum(y) == p)
        m.Add(sum(z.values()) == p)
        m.Add(sum(w.values()) == p)
        base = int(slots[0].timestamp() // 60)
        start = m.NewIntVar(0, 24 * 60, f"s{r_idx}")
        m.Add(start == sum(int((t.timestamp() // 60) - base) * y[k] for k, t in enumerate(slots)))
        for i, ks in i_ok.items():
            if i in z:
                for k in set(range(len(slots))) - set(ks):
                    m.AddBoolOr([z[i].Not(), y[k].Not()])
        for v, ks in v_ok.items():
            if v in w:
                for k in set(range(len(slots))) - set(ks):
                    m.AddBoolOr([w[v].Not(), y[k].Not()])
        abs_start = m.NewIntVar(base, base + 24 * 60, f"as{r_idx}")
        m.Add(abs_start == start + base)
        for i, zv in z.items():
            inst_iv.setdefault(i, []).append(m.NewOptionalFixedSizeIntervalVar(abs_start, minutes, zv, f"ii{r_idx}_{i}"))
            load_terms.setdefault(i, []).append(zv)
        for v, wv in w.items():
            veh_iv.setdefault(v, []).append(m.NewOptionalFixedSizeIntervalVar(abs_start, minutes, wv, f"vi{r_idx}_{v}"))
        # objective pieces
        for k, t in enumerate(slots):
            obj_terms.append(W["delay"] * int(abs((t - req.preferred_start).total_seconds()) // 60) * y[k])
        imap = {i.id: i for i in instructors}
        for i, zv in z.items():
            ins = imap[i]
            km = haversine_m(ins.base_lat, ins.base_lng, pickup[0], pickup[1]) / 1000 if pickup and ins.base_lat is not None else 0.0
            cost = int(round(W["travel"] * km)) + (W["preference"] if pref_instr is not None and pref_instr != i else 0)
            if cost:
                obj_terms.append(cost * zv)
        chosen.append((slots, y, z, w))
    for ivs in list(inst_iv.values()) + list(veh_iv.values()):
        if len(ivs) > 1:
            m.AddNoOverlap(ivs)
    max_load = m.NewIntVar(0, max(1, len(requests)), "max_load")
    for terms in load_terms.values():
        m.Add(max_load >= sum(terms))
    m.Minimize(W["unassigned"] * sum(unassigned_vars) + sum(obj_terms) + W["load"] * max_load)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_s
    solver.parameters.num_workers = 8
    status = solver.Solve(m)
    result = Result(status=solver.StatusName(status), objective=None,
                    stats={"requests": len(requests), "decision_variables": n_vars, "wall_time_s": round(solver.WallTime(), 3)})
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        result.unassigned = [{"request_index": k, "enrollment_id": r.enrollment_id, "lesson_id": r.lesson_id,
                              "reasons": ["Solver found no solution within the time limit"]} for k, r in enumerate(requests)]
        return result
    result.objective = solver.ObjectiveValue()
    tz = local_tz()
    imap = {i.id: i for i in instructors}
    vmap = {v.id: v for v in vehicles}
    for r_idx, ch in enumerate(chosen):
        if ch is None or solver.Value(unassigned_vars[r_idx]):
            result.unassigned.append({"request_index": r_idx, "enrollment_id": requests[r_idx].enrollment_id,
                                      "lesson_id": requests[r_idx].lesson_id,
                                      "reasons": reasons_by_req.get(r_idx, ["Capacity taken by other requests in this window"])})
            continue
        slots, y, z, w = ch
        enr, minutes, pickup, pref_instr = infos[r_idx]
        t = next(slots[k] for k in range(len(slots)) if solver.Value(y[k]))
        iid = next(i for i, zv in z.items() if solver.Value(zv))
        vid = next(v for v, wv in w.items() if solver.Value(wv))
        ins = imap[iid]
        km = haversine_m(ins.base_lat, ins.base_lng, pickup[0], pickup[1]) / 1000 if pickup and ins.base_lat is not None else 0.0
        result.assignments.append(Assignment(
            enrollment_id=enr.id, student_id=enr.student_id, student_name=enr.student.full_name, instructor_id=iid,
            instructor_name=ins.full_name, vehicle_id=vid, vehicle_code=vmap[vid].code, start_at=t.astimezone(tz),
            end_at=(t + timedelta(minutes=minutes)).astimezone(tz),
            delay_minutes=int(abs((t - requests[r_idx].preferred_start).total_seconds()) // 60), travel_km=round(km, 2),
            preferred_instructor_met=None if pref_instr is None else pref_instr == iid, lesson_id=requests[r_idx].lesson_id))
    result.assignments.sort(key=lambda a: a.start_at)
    result.stats["max_instructor_load"] = solver.Value(max_load)
    return result


def available_slots(db: Session, enrollment: Enrollment, day: date, limit_per_slot: int = 3) -> list[dict]:
    """Every start time on `day` with at least one valid instructor+vehicle pair."""
    course = enrollment.course
    profile = booking.verified_profile(db, enrollment.student_id)
    instructors = list(db.scalars(select(Instructor)))
    vehicles = [v for v in db.scalars(select(Vehicle)) if v.vehicle_type == course.vehicle_type and not booking.vehicle_operational(db, v)]
    from app.core.time import now_utc
    slots = _slots(day, course.lesson_minutes)
    busy = booking.BusyIndex(db, slots[0], slots[-1] + timedelta(hours=2)) if slots else None
    leave = booking.leave_days(db, day, day)
    out = []
    for t in _slots(day, course.lesson_minutes):
        if t < now_utc():
            continue
        end = t + timedelta(minutes=course.lesson_minutes)
        options = []
        for i in instructors:
            for v in vehicles:
                if booking.static_errors(db, course, profile, i, v, t, end, check_vehicle=False, on_leave=leave.get(i.id, set())):
                    continue
                if not (busy.free("i", i.id, t, end) and busy.free("v", v.id, t, end) and busy.free("s", enrollment.student_id, t, end)):
                    continue
                options.append({"instructor_id": i.id, "instructor_name": i.full_name, "vehicle_id": v.id, "vehicle_code": v.code})
                break  # one vehicle per instructor is enough for display
            if len(options) >= limit_per_slot:
                break
        if options:
            out.append({"start_at": t, "end_at": end, "options": options})
    return out
