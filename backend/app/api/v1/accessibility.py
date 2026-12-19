"""Special care & accessibility. Sensitive data: consent required, minimal fields, strict access:
admin + staff (for verification), the learner themself, and instructors only for learners they teach.
The system never decides fitness to drive; it only matches *verified* arrangements."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ADMIN, ANY, OFFICE, get_or_404, instructor_of, require_roles, student_of
from app.core.time import now_utc
from app.models import AccessibilityProfile, Instructor, Lesson, Student, User, Vehicle
from app.models.enums import AccessibilityNeed, AdaptationType, RoleName, VerificationStatus
from app.services import booking
from app.services.audit import audit

router = APIRouter(prefix="/accessibility", tags=["accessibility"])

# Considerations shown to the verifying professional. Suggestions only, never decisions.
CONSIDERATIONS = {
    AccessibilityNeed.SHORT_STATURE: (["ADJUSTABLE_SEAT_CUSHION", "PEDAL_EXTENSIONS"], "Check seat height, pedal reach and forward visibility."),
    AccessibilityNeed.LIMITED_LEG_MOBILITY: (["HAND_CONTROLS", "AUTOMATIC_TRANSMISSION"], "Consider professionally approved hand controls; automatic transmission."),
    AccessibilityNeed.LIMITED_ARM_MOBILITY: (["STEERING_KNOB"], "Consider a professionally approved steering aid."),
    AccessibilityNeed.REDUCED_GRIP: (["STEERING_KNOB"], "Consider a steering knob / grip aid."),
    AccessibilityNeed.HEARING_IMPAIRMENT: (["VISUAL_INSTRUCTION_DISPLAY", "PANORAMIC_MIRRORS"], "Use captions and visual/hand-signal instructions; agree signals before driving."),
    AccessibilityNeed.VISUAL_ACCESSIBILITY: (["PANORAMIC_MIRRORS"], "Large-print material; legal vision standards must be confirmed by a qualified professional."),
    AccessibilityNeed.POSTURE_SUPPORT: (["LUMBAR_SUPPORT", "ADJUSTABLE_SEAT_CUSHION"], "Check seating posture and support."),
}


class ProfileIn(BaseModel):
    student_id: int
    consent_given: bool
    needs: list[AccessibilityNeed] = Field(min_length=1, max_length=7)
    visual_instructions: bool = False
    notes: str | None = Field(default=None, max_length=500)


class VerifyIn(BaseModel):
    approve: bool
    verifier_name: str = Field(min_length=3, max_length=120, description="Qualified professional who assessed the learner")
    required_adaptations: list[AdaptationType] = Field(default_factory=list, max_length=8)
    requires_accessibility_certified_instructor: bool = True


def _can_read(db: Session, user: User, student_id: int) -> None:
    if user.role_name in (RoleName.ADMIN, RoleName.STAFF):
        return
    if user.role_name == RoleName.STUDENT:
        me = student_of(db, user)
        if me and me.id == student_id:
            return
    if user.role_name == RoleName.INSTRUCTOR:
        me = instructor_of(db, user)
        if me and db.scalar(select(Lesson.id).where(Lesson.instructor_id == me.id, Lesson.student_id == student_id).limit(1)):
            return
    raise HTTPException(403, "Accessibility information is restricted")


def out(p: AccessibilityProfile) -> dict:
    return {"student_id": p.student_id, "consent_given": p.consent_given, "consent_at": p.consent_at, "needs": p.needs,
            "required_adaptations": p.required_adaptations, "visual_instructions": p.visual_instructions,
            "requires_accessibility_certified_instructor": p.requires_accessibility_certified_instructor,
            "notes": p.notes, "status": p.status.value, "verifier_name": p.verifier_name, "verified_at": p.verified_at,
            "considerations": [{"need": n, "suggested_adaptations": CONSIDERATIONS[AccessibilityNeed(n)][0],
                                "guidance": CONSIDERATIONS[AccessibilityNeed(n)][1]} for n in p.needs],
            "disclaimer": "Suggestions for a qualified professional. FirstGear 360 never decides fitness to drive."}


@router.post("/profile", status_code=201)
def upsert_profile(body: ProfileIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Instructors cannot create accessibility profiles")
    _can_read(db, user, body.student_id)
    get_or_404(db, Student, body.student_id)
    if not body.consent_given:
        raise HTTPException(422, "The learner's explicit consent is required to store accessibility information")
    p = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == body.student_id))
    if p is None:
        p = AccessibilityProfile(student_id=body.student_id, required_adaptations=[], consent_given=True)
        db.add(p)
    p.consent_given, p.consent_at = True, now_utc()
    p.needs = sorted({n.value for n in body.needs})
    p.visual_instructions = body.visual_instructions or AccessibilityNeed.HEARING_IMPAIRMENT in body.needs
    p.notes = body.notes
    p.status = VerificationStatus.PENDING  # any change needs re-verification
    db.flush()
    audit(db, user.id, "accessibility.profile_saved", "student", body.student_id)  # no sensitive details in the log
    db.commit()
    return out(p)


@router.get("/profile/{student_id}")
def get_profile(student_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    _can_read(db, user, student_id)
    p = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == student_id))
    if p is None:
        raise HTTPException(404, "No accessibility profile")
    return out(p)


@router.delete("/profile/{student_id}", status_code=204)
def withdraw_consent(student_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    """Consent withdrawal deletes the profile (data minimisation)."""
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Not allowed")
    _can_read(db, user, student_id)
    p = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == student_id))
    if p:
        db.delete(p)
        audit(db, user.id, "accessibility.profile_deleted", "student", student_id)
        db.commit()


@router.post("/profile/{student_id}/verify")
def verify(student_id: int, body: VerifyIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    p = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == student_id))
    if p is None:
        raise HTTPException(404, "No accessibility profile")
    p.status = VerificationStatus.VERIFIED if body.approve else VerificationStatus.REJECTED
    p.required_adaptations = sorted({a.value for a in body.required_adaptations})
    p.requires_accessibility_certified_instructor = body.requires_accessibility_certified_instructor
    p.verifier_name, p.verified_by_user_id, p.verified_at = body.verifier_name, user.id, now_utc()
    audit(db, user.id, "accessibility.verified", "student", student_id, approved=body.approve)
    db.commit()
    return out(p)


@router.get("/matches/{student_id}")
def matches(student_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Compatible vehicles and instructors for a verified profile, with reasons for every exclusion."""
    p = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == student_id))
    if p is None or p.status != VerificationStatus.VERIFIED:
        raise HTTPException(409, "Profile must be verified by a qualified professional before matching")
    vehicles, instructors = [], []
    for v in db.scalars(select(Vehicle).order_by(Vehicle.code)).unique():
        have = {a.adaptation.value for a in v.adaptations if a.is_verified}
        missing = [a for a in p.required_adaptations if a not in have]
        op = booking.vehicle_operational(db, v)
        vehicles.append({"vehicle_id": v.id, "code": v.code, "vehicle_type": v.vehicle_type.value, "compatible": not missing and not op,
                         "verified_adaptations": sorted(have), "missing": missing, "operational_issues": op})
    for i in db.scalars(select(Instructor).order_by(Instructor.id)):
        reasons = []
        if p.requires_accessibility_certified_instructor and not i.accessibility_certified:
            reasons.append("not accessibility-certified")
        if p.visual_instructions and AccessibilityNeed.HEARING_IMPAIRMENT.value in p.needs and not i.sign_language_basic:
            reasons.append("no basic sign language (preferred, not required)")
        hard = [r for r in reasons if "preferred" not in r]
        instructors.append({"instructor_id": i.id, "name": i.full_name, "compatible": not hard and i.is_available, "notes": reasons})
    vehicles.sort(key=lambda r: not r["compatible"])
    instructors.sort(key=lambda r: (not r["compatible"], len(r["notes"])))
    return {"student_id": student_id, "required_adaptations": p.required_adaptations, "vehicles": vehicles, "instructors": instructors}
