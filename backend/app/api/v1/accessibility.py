"""Special care & accessibility. Sensitive data: consent required, minimal fields, strict access:
management (for verification), the learner themself, and instructors only for learners they teach.
The system never decides fitness to drive and never prescribes a modification; it records what qualified
professionals verified and matches *verified* arrangements only."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ANY, OFFICE, get_or_404, instructor_of, require_roles, require_student, student_of, teaches
from app.core.time import now_utc
from app.models import (AccessibilityAssessment, AccessibilityProfile, AccessibilityRequirement, AdaptationInspection, Instructor,
                        Student, User, Vehicle, VehicleAdaptation)
from app.models.enums import AccessibilityNeed, AdaptationCheck, AdaptationType, RoleName, VerificationStatus
from app.services import booking
from app.services.audit import audit, notify

router = APIRouter(prefix="/accessibility", tags=["accessibility"])

# Considerations shown to the verifying professional. Suggestions only, never decisions.
CONSIDERATIONS = {
    AccessibilityNeed.SHORT_STATURE: (["ADJUSTABLE_SEAT_CUSHION", "PEDAL_EXTENSIONS"], "Check seat height, pedal reach and forward visibility."),
    AccessibilityNeed.PEDAL_REACH: (["PEDAL_EXTENSIONS", "ADJUSTABLE_SEAT_CUSHION"], "Professionally approved pedal extensions; confirm safe clearance under the pedals."),
    AccessibilityNeed.SEAT_ADJUSTMENT: (["ADJUSTABLE_SEAT_CUSHION", "LUMBAR_SUPPORT"], "Check the seat range, cushion height and support."),
    AccessibilityNeed.STEERING_REACH: (["TELESCOPIC_STEERING", "STEERING_KNOB"], "Check steering reach and angle; consider a steering aid."),
    AccessibilityNeed.LIMITED_LEG_MOBILITY: (["HAND_CONTROLS", "AUTOMATIC_TRANSMISSION"], "Consider professionally approved hand controls; automatic transmission."),
    AccessibilityNeed.LIMITED_ARM_MOBILITY: (["STEERING_KNOB"], "Consider a professionally approved steering aid."),
    AccessibilityNeed.REDUCED_GRIP: (["STEERING_KNOB"], "Consider a steering knob / grip aid."),
    AccessibilityNeed.HEARING_IMPAIRMENT: (["VISUAL_INSTRUCTION_DISPLAY", "PANORAMIC_MIRRORS"], "Use captions and visual or hand-signal instructions; agree signals before driving."),
    AccessibilityNeed.VISUAL_ACCESSIBILITY: (["PANORAMIC_MIRRORS"], "Large-print material; legal vision standards must be confirmed by a qualified professional."),
    AccessibilityNeed.POSTURE_SUPPORT: (["LUMBAR_SUPPORT", "ADJUSTABLE_SEAT_CUSHION"], "Check seating posture and support."),
    AccessibilityNeed.OTHER: ([], "Discuss the learner's own description with a qualified professional."),
}
DISCLAIMER = "Suggestions for a qualified professional. FIRSTGEAR 360 never decides fitness to drive or prescribes modifications."


class ProfileIn(BaseModel):
    student_id: int
    consent_given: bool
    needs: list[AccessibilityNeed] = Field(min_length=1, max_length=11)
    other_details: str | None = Field(default=None, max_length=300, description="Learner's own description (needed for OTHER)")
    visual_instructions: bool = False
    written_instructions: bool = False
    notes: str | None = Field(default=None, max_length=500)


class VerifyIn(BaseModel):
    approve: bool
    verifier_name: str = Field(min_length=3, max_length=120, description="Qualified professional who assessed the learner")
    required_adaptations: list[AdaptationType] = Field(default_factory=list, max_length=9)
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
        if me and teaches(db, me.id, student_id):
            return
    raise HTTPException(403, "Accessibility information is restricted")


def out(p: AccessibilityProfile, for_instructor: bool = False) -> dict:
    needs = p.needs
    base = {"student_id": p.student_id, "needs": needs, "required_adaptations": p.required_adaptations,
            "visual_instructions": p.visual_instructions, "written_instructions": p.written_instructions,
            "requires_accessibility_certified_instructor": p.requires_accessibility_certified_instructor, "notes": p.notes,
            "status": p.status.value, "verified_at": p.verified_at,
            "other_details": next((r.details for r in p.requirements if r.need == AccessibilityNeed.OTHER), None)}
    if for_instructor:  # need-to-know only
        return {**base, "lesson_guidance": [CONSIDERATIONS[AccessibilityNeed(n)][1] for n in needs]}
    return {**base, "consent_given": p.consent_given, "consent_at": p.consent_at, "verifier_name": p.verifier_name,
            "considerations": [{"need": n, "suggested_adaptations": CONSIDERATIONS[AccessibilityNeed(n)][0],
                                "guidance": CONSIDERATIONS[AccessibilityNeed(n)][1]} for n in needs],
            "disclaimer": DISCLAIMER}


@router.post("/profile", status_code=201)
def upsert_profile(body: ProfileIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    """A learner's voluntary request for support (or office entry on their behalf, with their consent)."""
    if user.role_name == RoleName.INSTRUCTOR:
        raise HTTPException(403, "Instructors cannot create accessibility profiles")
    _can_read(db, user, body.student_id)
    st = get_or_404(db, Student, body.student_id)
    if not body.consent_given:
        raise HTTPException(422, "The learner's explicit consent is required to store accessibility information")
    if AccessibilityNeed.OTHER in body.needs and not (body.other_details or "").strip():
        raise HTTPException(422, "Describe the support you need under 'Other'")
    p = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == body.student_id))
    if p is None:
        p = AccessibilityProfile(student_id=body.student_id, required_adaptations=[], consent_given=True)
        db.add(p)
        db.flush()
    p.consent_given, p.consent_at = True, now_utc()
    wanted = {n.value for n in body.needs}
    for r in list(p.requirements):
        if r.need.value not in wanted:
            p.requirements.remove(r)
    have = {r.need.value for r in p.requirements}
    for n in sorted(wanted - have):
        p.requirements.append(AccessibilityRequirement(need=AccessibilityNeed(n)))
    for r in p.requirements:
        r.details = body.other_details.strip() if r.need == AccessibilityNeed.OTHER and body.other_details else None
    p.visual_instructions = body.visual_instructions or AccessibilityNeed.HEARING_IMPAIRMENT in body.needs
    p.written_instructions = body.written_instructions
    p.notes = body.notes
    p.status = VerificationStatus.PENDING  # any change needs re-verification
    db.flush()
    audit(db, user.id, "accessibility.profile_saved", "student", body.student_id)  # no sensitive details in the log
    for role in ("ADMIN", "STAFF"):
        notify(db, role=role, kind="ACCESSIBILITY_REQUEST", title="Accessibility support request",
               body=f"{st.full_name} asked for support; review and arrange a professional assessment", entity_type="student", entity_id=st.id)
    db.commit()
    db.refresh(p)
    return out(p)


@router.get("/profile/{student_id}")
def get_profile(student_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*ANY))):
    _can_read(db, user, student_id)
    p = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == student_id))
    if p is None:
        raise HTTPException(404, "No accessibility profile")
    if user.role_name == RoleName.INSTRUCTOR:
        if p.status != VerificationStatus.VERIFIED:
            raise HTTPException(404, "No verified accessibility arrangements")
        return out(p, for_instructor=True)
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
    """Management records the professional's verification; this is what allows accessibility-related allocation."""
    p = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == student_id))
    if p is None:
        raise HTTPException(404, "No accessibility profile")
    p.status = VerificationStatus.VERIFIED if body.approve else VerificationStatus.REJECTED
    p.required_adaptations = sorted({a.value for a in body.required_adaptations})
    p.requires_accessibility_certified_instructor = body.requires_accessibility_certified_instructor
    p.verifier_name, p.verified_by_user_id, p.verified_at = body.verifier_name, user.id, now_utc()
    audit(db, user.id, "accessibility.verified", "student", student_id, approved=body.approve)
    st = db.get(Student, student_id)
    if st.user_id:
        notify(db, user_id=st.user_id, kind="ACCESSIBILITY_VERIFIED", title="Accessibility arrangements reviewed",
               body="Your support arrangements are verified" if body.approve else "Your request needs changes; the office will contact you",
               entity_type="student", entity_id=student_id)
    db.commit()
    return out(p)


@router.get("/requests")
def list_requests(status: VerificationStatus | None = None, db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    q = select(AccessibilityProfile).order_by(AccessibilityProfile.updated_at.desc())
    if status:
        q = q.where(AccessibilityProfile.status == status)
    rows = []
    for p in db.scalars(q):
        st = db.get(Student, p.student_id)
        rows.append({**out(p), "student_name": st.full_name, "updated_at": p.updated_at})
    return rows


def _vehicle_match(db: Session, p: AccessibilityProfile, v: Vehicle) -> dict:
    have = {a.adaptation.value for a in v.adaptations if a.is_verified}
    missing = [a for a in p.required_adaptations if a not in have]
    op = booking.vehicle_operational(db, v)
    return {"vehicle_id": v.id, "code": v.code, "make_model": v.make_model, "vehicle_type": v.vehicle_type.value,
            "transmission": v.transmission, "compatible": not missing and not op, "verified_adaptations": sorted(have),
            "missing": missing, "operational_issues": op}


@router.get("/matches/{student_id}")
def matches(student_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    """Compatible vehicles and instructors for a verified profile, with reasons for every exclusion."""
    p = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == student_id))
    if p is None or p.status != VerificationStatus.VERIFIED:
        raise HTTPException(409, "Profile must be verified by a qualified professional before matching")
    vehicles = [_vehicle_match(db, p, v) for v in db.scalars(select(Vehicle).order_by(Vehicle.code)).unique()]
    instructors = []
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


@router.get("/my-vehicles")
def my_compatible_vehicles(db: Session = Depends(get_db), user: User = Depends(require_roles(RoleName.STUDENT))):
    """The learner's own view: which school vehicles carry their verified adaptations."""
    me = require_student(db, user)
    p = db.scalar(select(AccessibilityProfile).where(AccessibilityProfile.student_id == me.id))
    if p is None or p.status != VerificationStatus.VERIFIED:
        return {"verified": False, "vehicles": []}
    rows = [_vehicle_match(db, p, v) for v in db.scalars(select(Vehicle).order_by(Vehicle.code)).unique()]
    return {"verified": True, "required_adaptations": p.required_adaptations,
            "vehicles": [{k: r[k] for k in ("code", "make_model", "vehicle_type", "transmission", "verified_adaptations")}
                         for r in rows if r["compatible"]]}


# ---------- professional assessments ----------
class AssessmentIn(BaseModel):
    assessor_name: str = Field(min_length=3, max_length=120)
    assessor_qualification: str | None = Field(default=None, max_length=120)
    assessed_on: date
    recommended_adaptations: list[AdaptationType] = Field(default_factory=list, max_length=9)
    notes: str | None = Field(default=None, max_length=2000)
    document_id: int | None = None


def assess_out(a: AccessibilityAssessment) -> dict:
    return {"id": a.id, "student_id": a.student_id, "assessor_name": a.assessor_name, "assessor_qualification": a.assessor_qualification,
            "assessed_on": a.assessed_on, "recommended_adaptations": a.recommended_adaptations, "notes": a.notes,
            "document_id": a.document_id, "created_at": a.created_at}


@router.post("/assessments/{student_id}", status_code=201)
def add_assessment(student_id: int, body: AssessmentIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*OFFICE))):
    get_or_404(db, Student, student_id)
    if body.assessed_on > date.today():
        raise HTTPException(422, "Assessment date cannot be in the future")
    a = AccessibilityAssessment(student_id=student_id, **body.model_dump(exclude={"recommended_adaptations"}),
                                recommended_adaptations=sorted({x.value for x in body.recommended_adaptations}), recorded_by=user.id)
    db.add(a)
    db.flush()
    audit(db, user.id, "accessibility.assessment_recorded", "student", student_id, assessment=a.id)
    db.commit()
    return assess_out(a)


@router.get("/assessments/{student_id}")
def list_assessments(student_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    return [assess_out(a) for a in db.scalars(select(AccessibilityAssessment).where(AccessibilityAssessment.student_id == student_id)
                                              .order_by(AccessibilityAssessment.assessed_on.desc()))]


# ---------- adaptation inventory & equipment inspections ----------
@router.get("/adaptations")
def adaptation_inventory(db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    out_rows = []
    for a in db.scalars(select(VehicleAdaptation).order_by(VehicleAdaptation.vehicle_id, VehicleAdaptation.adaptation)):
        last = db.scalar(select(AdaptationInspection).where(AdaptationInspection.adaptation_id == a.id)
                         .order_by(AdaptationInspection.inspected_on.desc(), AdaptationInspection.id.desc()).limit(1))
        v = db.get(Vehicle, a.vehicle_id)
        out_rows.append({"id": a.id, "vehicle_id": v.id, "vehicle_code": v.code, "adaptation": a.adaptation.value,
                         "is_verified": a.is_verified, "verified_by": a.verified_by, "verified_on": a.verified_on,
                         "last_inspected_on": last.inspected_on if last else None, "last_result": last.result.value if last else None,
                         "next_due_on": last.next_due_on if last else None})
    return out_rows


class AdaptationInspectionIn(BaseModel):
    inspected_on: date
    inspector_name: str = Field(min_length=3, max_length=120)
    result: AdaptationCheck
    notes: str | None = Field(default=None, max_length=500)
    next_due_on: date | None = None


@router.post("/adaptations/{adaptation_id}/inspections", status_code=201)
def inspect_adaptation(adaptation_id: int, body: AdaptationInspectionIn, db: Session = Depends(get_db),
                       user: User = Depends(require_roles(*OFFICE))):
    """Equipment check / maintenance. FAILED withdraws the adaptation's verification so it stops counting as compatible."""
    a = get_or_404(db, VehicleAdaptation, adaptation_id)
    if body.inspected_on > date.today():
        raise HTTPException(422, "Inspection date cannot be in the future")
    rec = AdaptationInspection(adaptation_id=a.id, recorded_by=user.id, **body.model_dump())
    db.add(rec)
    if body.result == AdaptationCheck.FAILED:
        a.is_verified = False
    elif body.result == AdaptationCheck.OK and not a.is_verified:
        a.is_verified, a.verified_by, a.verified_on = True, body.inspector_name, body.inspected_on
    db.flush()
    audit(db, user.id, "adaptation.inspected", "vehicle", a.vehicle_id, adaptation=a.adaptation.value, result=body.result.value)
    db.commit()
    return {"id": rec.id, "adaptation_id": a.id, "result": rec.result.value, "is_verified": a.is_verified}


@router.get("/adaptations/{adaptation_id}/inspections")
def adaptation_history(adaptation_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles(*OFFICE))):
    return [{"id": r.id, "inspected_on": r.inspected_on, "inspector_name": r.inspector_name, "result": r.result.value, "notes": r.notes,
             "next_due_on": r.next_due_on} for r in db.scalars(select(AdaptationInspection).where(AdaptationInspection.adaptation_id == adaptation_id)
                                                              .order_by(AdaptationInspection.inspected_on.desc()))]
