"""Adaptive Route Intelligence (rule-based scoring + CP-SAT selection; no ML claims).

1. Skill gap        gap_i = 100 - score_i                 (unassessed skills: score 50, flagged)
2. Segment score    S_j = SUM_i gap_i * conf_i * boost_i * exposure_ij * weight_i  -  safety_penalty_j
                    conf_i = 1 if assessed else 0.4;  boost_i = 1 + 0.25 * severity of skill i in the latest
                    failed official test (links Module 05 to Module 07)
                    safety_penalty_j = 40 * safety_risk_j * (1 - control_j / 100)
                    where control_j = mean(VEHICLE_CONTROL, TRAFFIC_AWARENESS) scores: riskier segments cost
                    more for less confident learners.
3. Eligibility (hard): segment VERIFIED by an instructor, allowed for the vehicle type, road condition not POOR,
                    slope level <= learner's HILL_START level (FLAT=1 .. STEEP=4),
                    traffic_complexity >= 4 only if TRAFFIC_AWARENESS >= 50, min_level <= learner's best level.
4. Selection        CP-SAT picks the subset maximising SUM S_j within the lesson's time budget,
                    with at most 2 segments whose top skill is the same (diversity). Order: nearest neighbour.
5. Every recommendation is PROPOSED until an instructor approves it.
"""
import math

from ortools.sat.python import cp_model
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RouteSegment
from app.models.enums import SkillCode, SlopeCategory, VerificationStatus
from app.services.geo import haversine_m

SLOPE_LEVEL = {SlopeCategory.FLAT: 1, SlopeCategory.GENTLE: 2, SlopeCategory.MODERATE: 3, SlopeCategory.STEEP: 4}
TRAINING_SPEED_KMH = 15.0
PRACTICE_MIN_PER_SEGMENT = 6.0
DETOUR_FACTOR = 1.3  # straight-line -> road distance when no local OSRM is configured


def segment_minutes(seg: RouteSegment) -> float:
    return seg.length_m / 1000 / TRAINING_SPEED_KMH * 60 + PRACTICE_MIN_PER_SEGMENT


def eligibility(seg: RouteSegment, skills: dict, vehicle_type: str) -> list[str]:
    why = []
    if seg.verification_status != VerificationStatus.VERIFIED:
        why.append("segment not instructor-verified")
    if vehicle_type not in seg.allowed_vehicle_types:
        why.append(f"not allowed for {vehicle_type}")
    if seg.road_condition == "POOR":
        why.append("poor road condition")
    hill_level = skills[SkillCode.HILL_START]["level"]
    if SLOPE_LEVEL[seg.slope] > hill_level:
        why.append(f"{seg.slope.value} slope needs hill-start level {SLOPE_LEVEL[seg.slope]} (learner at {hill_level})")
    if seg.traffic_complexity >= 4 and skills[SkillCode.TRAFFIC_AWARENESS]["score"] < 50:
        why.append("heavy traffic requires traffic awareness >= 50")
    best_level = max(s["level"] for s in skills.values())
    if seg.min_level > best_level:
        why.append(f"requires level {seg.min_level}")
    return why


def score_segment(seg: RouteSegment, skills: dict, boost: dict | None = None) -> tuple[float, list[dict], float]:
    contributions = []
    boost = boost or {}
    for code_str, exposure in seg.exposure.items():
        code = SkillCode(code_str)
        s = skills[code]
        b = boost.get(code, 1.0)
        pts = s["effective_gap"] * exposure * s["weight"] * b
        if pts > 0:
            contributions.append({"skill": code.value, "gap": s["gap"], "exposure": exposure, "weight": s["weight"],
                                  "confidence": s["confidence"], "test_boost": b, "points": round(pts, 1), "assessed": s["assessed"]})
    contributions.sort(key=lambda c: -c["points"])
    control = (skills[SkillCode.VEHICLE_CONTROL]["score"] + skills[SkillCode.TRAFFIC_AWARENESS]["score"]) / 2
    penalty = 40 * seg.safety_risk * (1 - control / 100)
    return round(sum(c["points"] for c in contributions) - penalty, 1), contributions, round(penalty, 1)


def recommend(db: Session, skills: dict, *, vehicle_type: str, budget_minutes: float, start: tuple[float, float],
              focus: list[SkillCode] | None = None, boost: dict | None = None) -> dict:
    segs = list(db.scalars(select(RouteSegment)))
    if focus:  # instructor asked to focus: zero-out other skills' gaps for scoring
        skills = {k: ({**v, "effective_gap": v["effective_gap"] if k in focus else 0}) for k, v in skills.items()}
    scored, excluded = [], []
    for seg in segs:
        why = eligibility(seg, skills, vehicle_type)
        if why:
            excluded.append({"segment_id": seg.id, "code": seg.code, "name": seg.name, "reasons": why})
            continue
        sc, contrib, pen = score_segment(seg, skills, boost)
        if sc <= 0:
            continue
        scored.append((seg, sc, contrib, pen))

    chosen = []
    if scored:
        m = cp_model.CpModel()
        y = [m.NewBoolVar(f"y{k}") for k in range(len(scored))]
        # time budget incl. an approximate connector cost: distance from start
        cost = [int(round(segment_minutes(s) + haversine_m(start[0], start[1], s.start_lat, s.start_lng) / 1000 * DETOUR_FACTOR
                          / TRAINING_SPEED_KMH * 60 * 0.5)) for s, *_ in scored]
        m.Add(sum(c * v for c, v in zip(cost, y)) <= int(budget_minutes))
        by_top: dict[str, list] = {}
        for k, (_, _, contrib, _) in enumerate(scored):
            by_top.setdefault(contrib[0]["skill"], []).append(y[k])
        for vars_ in by_top.values():
            m.Add(sum(vars_) <= 2)
        m.Maximize(sum(int(sc * 10) * v for v, (_, sc, _, _) in zip(y, scored)))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 5
        solver.Solve(m)
        chosen = [scored[k] for k in range(len(scored)) if solver.Value(y[k])]

    # nearest-neighbour ordering from the start point
    ordered, cur, remaining = [], start, chosen[:]
    total_len = 0.0
    while remaining:
        nxt = min(remaining, key=lambda t: haversine_m(cur[0], cur[1], t[0].start_lat, t[0].start_lng))
        total_len += haversine_m(cur[0], cur[1], nxt[0].start_lat, nxt[0].start_lng) * DETOUR_FACTOR + nxt[0].length_m
        ordered.append(nxt)
        cur = tuple(nxt[0].path[-1])
        remaining.remove(nxt)
    total_len += haversine_m(cur[0], cur[1], start[0], start[1]) * DETOUR_FACTOR if ordered else 0
    est_minutes = total_len / 1000 / TRAINING_SPEED_KMH * 60 + PRACTICE_MIN_PER_SEGMENT * len(ordered)

    segments_out = []
    for seg, sc, contrib, pen in ordered:
        top = contrib[:3]
        text = "; ".join(f"{c['skill'].replace('_', ' ').title()}: gap {c['gap']:.0f} x exposure {c['exposure']} x weight {c['weight']}"
                         + (f" x test-failure boost {c['test_boost']}" if c["test_boost"] != 1 else "")
                         + ("" if c["assessed"] else f" x {c['confidence']} (not yet assessed)") + f" = {c['points']}" for c in top)
        segments_out.append({"segment_id": seg.id, "code": seg.code, "name": seg.name, "score": sc, "safety_penalty": pen,
                             "slope": seg.slope.value, "traffic_complexity": seg.traffic_complexity, "path": seg.path,
                             "length_m": round(seg.length_m), "targets": top, "why": text, "is_demo": seg.is_demo})
    primary = max(segments_out, key=lambda x: x["score"])["code"] if segments_out else None
    return {"segments": segments_out, "primary_segment": primary, "excluded": excluded, "total_score": round(sum(s["score"] for s in segments_out), 1),
            "total_length_m": round(total_len), "est_minutes": round(est_minutes, 1), "budget_minutes": budget_minutes,
            "routing": "straight-line x1.3 estimate (configure OSRM_URL for road routing)",
            "formula": "S_j = SUM_i gap_i x conf_i x boost_i x exposure_ij x weight_i - 40 x risk_j x (1 - control/100)"}
