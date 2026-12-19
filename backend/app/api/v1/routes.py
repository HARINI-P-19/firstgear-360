from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import ANY, TEACHING, ensure_student_access, get_or_404, require_roles
from app.core.time import now_utc
from app.models import Enrollment, RouteRecommendation, RouteSegment, Student, User
from app.models.enums import EnrollmentStatus, RouteRecStatus, SkillCode, SlopeCategory, VehicleType, VerificationStatus
from app.schemas.common import Lat, Lng
from app.services import route_intel, skills as skill_svc, failure_intel
from app.services.audit import audit
from app.services.geo import path_length_m

router = APIRouter(prefix="/routes", tags=["adaptive routes"])


def seg_out(s: RouteSegment) -> dict:
    return {"id": s.id, "code": s.code, "name": s.name, "path": s.path, "length_m": round(s.length_m), "road_type": s.road_type,
            "slope": s.slope.value, "traffic_complexity": s.traffic_complexity, "junction_count": s.junction_count,
            "parking_available": s.parking_available, "road_width_m": s.road_width_m, "road_condition": s.road_condition,
            "exposure": s.exposure, "safety_risk": s.safety_risk, "min_level": s.min_level,
            "allowed_vehicle_types": s.allowed_vehicle_types, "verification_status": s.verification_status.value, "is_demo": s.is_demo}


@router.get("/segments")
def list_segments(db: Session = Depends(get_db), _: User = Depends(require_roles(*ANY))):
    return [seg_out(s) for s in db.scalars(select(RouteSegment).order_by(RouteSegment.code))]


class SegmentIn(BaseModel):
    code: str = Field(pattern=r"^SEG-[A-Z0-9-]{2,20}$")
    name: str = Field(min_length=3, max_length=120)
    path: list[tuple[Lat, Lng]] = Field(min_length=2, max_length=500)
    road_type: str = Field(pattern=r"^(RESIDENTIAL|ARTERIAL|SERVICE|GROUND|HIGHWAY|COLLECTOR)$")
    slope: SlopeCategory
    traffic_complexity: int = Field(ge=1, le=5)
    junction_count: int = Field(0, ge=0, le=50)
    parking_available: bool = False
    road_width_m: float = Field(ge=2, le=40)
    road_condition: str = Field("GOOD", pattern=r"^(GOOD|FAIR|POOR)$")
    exposure: dict[SkillCode, float]
    safety_risk: float = Field(ge=0, le=1)
    min_level: int = Field(1, ge=1, le=4)
    allowed_vehicle_types: list[VehicleType] = Field(min_length=1)

    @field_validator("exposure")
    @classmethod
    def exp(cls, v):
        if not v or any(not 0 <= x <= 1 for x in v.values()):
            raise ValueError("Exposure values must be between 0 and 1")
        return v


@router.post("/segments", status_code=201)
def create_segment(body: SegmentIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    path = [list(p) for p in body.path]
    s = RouteSegment(**body.model_dump(exclude={"path", "exposure", "allowed_vehicle_types"}), path=path,
                     start_lat=path[0][0], start_lng=path[0][1], length_m=path_length_m(path),
                     exposure={k.value: v for k, v in body.exposure.items()},
                     allowed_vehicle_types=[t.value for t in body.allowed_vehicle_types],
                     verification_status=VerificationStatus.PENDING)
    db.add(s)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Segment code exists")
    audit(db, user.id, "route_segment.created", "route_segment", s.id)
    db.commit()
    return seg_out(s)


class VerifySegIn(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=300)


@router.post("/segments/{segment_id}/verify")
def verify_segment(segment_id: int, body: VerifySegIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    """Instructor ground-truth verification: only VERIFIED segments are ever recommended."""
    s = get_or_404(db, RouteSegment, segment_id)
    s.verification_status = VerificationStatus.VERIFIED if body.approve else VerificationStatus.REJECTED
    s.verified_by_user_id = user.id
    audit(db, user.id, "route_segment.verified", "route_segment", s.id, approved=body.approve, note=body.note)
    db.commit()
    return seg_out(s)


class RecommendIn(BaseModel):
    student_id: int
    budget_minutes: float | None = Field(default=None, ge=15, le=120)
    focus_skills: list[SkillCode] | None = None
    start_lat: Lat | None = None
    start_lng: Lng | None = None


def rec_out(r: RouteRecommendation, db: Session) -> dict:
    segs = {s.id: s for s in db.scalars(select(RouteSegment).where(RouteSegment.id.in_(r.segment_ids or [0])))}
    return {"id": r.id, "student_id": r.student_id, "status": r.status.value, "total_score": r.total_score,
            "total_length_m": r.total_length_m, "est_minutes": r.est_minutes, "explanation": r.explanation,
            "skill_snapshot": r.skill_snapshot, "created_at": r.created_at, "approved_at": r.approved_at,
            "segments": [{**seg_out(segs[x["segment_id"]]), **x} for x in r.explanation["segments"] if x["segment_id"] in segs],
            "excluded": r.explanation.get("excluded", []), "formula": r.explanation.get("formula"),
            "primary_segment": r.explanation.get("primary_segment"), "routing": r.explanation.get("routing")}


@router.post("/recommend", status_code=201)
def recommend(body: RecommendIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    st = get_or_404(db, Student, body.student_id)
    enr = db.scalar(select(Enrollment).where(Enrollment.student_id == st.id, Enrollment.status == EnrollmentStatus.ACTIVE)
                    .order_by(Enrollment.id.desc()))
    if enr is None:
        raise HTTPException(409, "Student has no active enrollment")
    s = get_settings()
    skills = skill_svc.profile(db, st.id)
    budget = body.budget_minutes or enr.course.lesson_minutes
    start = (body.start_lat, body.start_lng) if body.start_lat is not None and body.start_lng is not None else (s.school_lat, s.school_lng)
    res = route_intel.recommend(db, skills, vehicle_type=enr.course.vehicle_type.value, budget_minutes=budget, start=start,
                                focus=body.focus_skills, boost=failure_intel.failure_boost(db, st.id))
    if not res["segments"]:
        raise HTTPException(409, {"message": "No eligible verified segment matches this learner's needs", "excluded": res["excluded"]})
    r = RouteRecommendation(student_id=st.id, requested_by=user.id, segment_ids=[x["segment_id"] for x in res["segments"]],
                            total_score=res["total_score"], total_length_m=res["total_length_m"], est_minutes=res["est_minutes"],
                            explanation=res, skill_snapshot={k.value: v["score"] for k, v in skills.items()})
    db.add(r)
    db.flush()
    audit(db, user.id, "route.recommended", "route_recommendation", r.id, student_id=st.id)
    db.commit()
    return rec_out(r, db)


@router.get("/recommendations")
def list_recs(student_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    ensure_student_access(db, user, student_id)
    rows = db.scalars(select(RouteRecommendation).where(RouteRecommendation.student_id == student_id)
                      .order_by(RouteRecommendation.id.desc()).limit(20))
    return [rec_out(r, db) for r in rows]


class DecideIn(BaseModel):
    approve: bool


@router.post("/recommendations/{rec_id}/decide")
def decide(rec_id: int, body: DecideIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*TEACHING))):
    r = get_or_404(db, RouteRecommendation, rec_id)
    if r.status != RouteRecStatus.PROPOSED:
        raise HTTPException(409, f"Already {r.status.value}")
    r.status = RouteRecStatus.APPROVED if body.approve else RouteRecStatus.REJECTED
    r.approved_by, r.approved_at = user.id, now_utc()
    audit(db, user.id, "route.decided", "route_recommendation", r.id, approved=body.approve)
    db.commit()
    return rec_out(r, db)
