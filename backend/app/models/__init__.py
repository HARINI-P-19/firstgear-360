from app.models.admin import AuditLog, Document, Invoice, Notification, Payment  # noqa: F401
from app.models.fleet import MaintenanceRecord, TrafficFine, Vehicle, VehicleAdaptation, VehicleHealthSnapshot, VehicleLocation  # noqa: F401
from app.models.learning import (  # noqa: F401
    AccessibilityProfile, LearnerSkill, Lesson, LessonAttendance, LessonFeedback, ReallocationProposal,
    RouteRecommendation, RouteSegment, SkillAssessment, TestFailureReason, TestResult,
)
from app.models.people import Course, Enquiry, Enrollment, Instructor, InstructorPayment, Role, Student, User  # noqa: F401
