import enum


class RoleName(str, enum.Enum):
    ADMIN = "ADMIN"
    STAFF = "STAFF"
    INSTRUCTOR = "INSTRUCTOR"
    STUDENT = "STUDENT"


class VehicleType(str, enum.Enum):
    CAR = "CAR"
    SCOOTER = "SCOOTER"


class FleetStatus(str, enum.Enum):
    AVAILABLE = "AVAILABLE"
    ASSIGNED = "ASSIGNED"
    ON_LESSON = "ON_LESSON"
    RETURNING = "RETURNING"
    MAINTENANCE = "MAINTENANCE"
    OFFLINE = "OFFLINE"


class HealthStatus(str, enum.Enum):
    HEALTHY = "HEALTHY"
    INSPECTION_REQUIRED = "INSPECTION_REQUIRED"
    MAINTENANCE_DUE = "MAINTENANCE_DUE"
    UNSAFE = "UNSAFE"
    UNDER_REPAIR = "UNDER_REPAIR"


class EnquirySource(str, enum.Enum):
    WHATSAPP = "WHATSAPP"
    CALL = "CALL"
    WALK_IN = "WALK_IN"
    WEBSITE = "WEBSITE"
    REFERRAL = "REFERRAL"


class EnquiryStatus(str, enum.Enum):
    NEW = "NEW"
    CONTACTED = "CONTACTED"
    FOLLOW_UP = "FOLLOW_UP"
    CONVERTED = "CONVERTED"
    LOST = "LOST"


class EnrollmentStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class LessonStatus(str, enum.Enum):
    SCHEDULED = "SCHEDULED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"          # >= 3h notice, lesson not consumed
    LATE_CANCELLED = "LATE_CANCELLED"  # < 3h notice, lesson consumed
    NO_SHOW = "NO_SHOW"


class AllocationSource(str, enum.Enum):
    MANUAL = "MANUAL"
    OPTIMIZER = "OPTIMIZER"
    REALLOCATION = "REALLOCATION"
    RECOVERY = "RECOVERY"            # replacement slot taken from the recovery queue


class LocationSource(str, enum.Enum):
    GPS = "GPS"
    CARLA_SIM = "CARLA_SIM"
    DEMO_SIM = "DEMO_SIM"


class MaintenanceKind(str, enum.Enum):
    SERVICE = "SERVICE"
    REPAIR = "REPAIR"
    BREAKDOWN = "BREAKDOWN"
    INSPECTION = "INSPECTION"
    FUEL = "FUEL"


class SkillCode(str, enum.Enum):
    CLUTCH_CONTROL = "CLUTCH_CONTROL"
    STEERING = "STEERING"
    BRAKING = "BRAKING"
    HILL_START = "HILL_START"
    REVERSE_PARKING = "REVERSE_PARKING"
    PARALLEL_PARKING = "PARALLEL_PARKING"
    LANE_DISCIPLINE = "LANE_DISCIPLINE"
    TRAFFIC_AWARENESS = "TRAFFIC_AWARENESS"
    ROAD_SIGNS = "ROAD_SIGNS"
    JUNCTION_HANDLING = "JUNCTION_HANDLING"
    VEHICLE_CONTROL = "VEHICLE_CONTROL"
    NORMAL_ROAD_DRIVING = "NORMAL_ROAD_DRIVING"


class AssessmentSource(str, enum.Enum):
    INSTRUCTOR = "INSTRUCTOR"        # internal instructor assessment
    RTO_DERIVED = "RTO_DERIVED"      # derived from an official RTO failure reason
    SYNTHETIC_DEMO = "SYNTHETIC_DEMO"  # demo data, clearly labelled


class TestType(str, enum.Enum):
    LEARNER = "LEARNER"
    DRIVING = "DRIVING"


class TestOutcome(str, enum.Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    ABSENT = "ABSENT"


class AccessibilityNeed(str, enum.Enum):
    SHORT_STATURE = "SHORT_STATURE"
    LIMITED_LEG_MOBILITY = "LIMITED_LEG_MOBILITY"
    LIMITED_ARM_MOBILITY = "LIMITED_ARM_MOBILITY"
    REDUCED_GRIP = "REDUCED_GRIP"
    HEARING_IMPAIRMENT = "HEARING_IMPAIRMENT"
    VISUAL_ACCESSIBILITY = "VISUAL_ACCESSIBILITY"
    POSTURE_SUPPORT = "POSTURE_SUPPORT"
    PEDAL_REACH = "PEDAL_REACH"
    SEAT_ADJUSTMENT = "SEAT_ADJUSTMENT"
    STEERING_REACH = "STEERING_REACH"
    OTHER = "OTHER"


class AdaptationType(str, enum.Enum):
    HAND_CONTROLS = "HAND_CONTROLS"
    STEERING_KNOB = "STEERING_KNOB"
    PEDAL_EXTENSIONS = "PEDAL_EXTENSIONS"
    ADJUSTABLE_SEAT_CUSHION = "ADJUSTABLE_SEAT_CUSHION"
    LUMBAR_SUPPORT = "LUMBAR_SUPPORT"
    AUTOMATIC_TRANSMISSION = "AUTOMATIC_TRANSMISSION"
    PANORAMIC_MIRRORS = "PANORAMIC_MIRRORS"
    VISUAL_INSTRUCTION_DISPLAY = "VISUAL_INSTRUCTION_DISPLAY"
    TELESCOPIC_STEERING = "TELESCOPIC_STEERING"


class VerificationStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class DocumentStatus(str, enum.Enum):
    UPLOADED = "UPLOADED"
    EXTRACTED = "EXTRACTED"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class PaymentMethod(str, enum.Enum):
    CASH = "CASH"
    UPI = "UPI"
    CARD = "CARD"
    BANK_TRANSFER = "BANK_TRANSFER"


class PaymentPurpose(str, enum.Enum):
    COURSE_FEE = "COURSE_FEE"
    EXTRA_LESSON = "EXTRA_LESSON"
    TEST_FEE = "TEST_FEE"
    LICENCE_ASSISTANCE = "LICENCE_ASSISTANCE"
    OTHER = "OTHER"


class RouteRecStatus(str, enum.Enum):
    PROPOSED = "PROPOSED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class SlopeCategory(str, enum.Enum):
    FLAT = "FLAT"
    GENTLE = "GENTLE"
    MODERATE = "MODERATE"
    STEEP = "STEEP"


class ReallocationStatus(str, enum.Enum):
    PROPOSED = "PROPOSED"
    APPLIED = "APPLIED"
    DISCARDED = "DISCARDED"


# Purposes that pay off the course balance (others are separate fees: test fees, licence assistance).
BALANCE_PURPOSES = (PaymentPurpose.COURSE_FEE, PaymentPurpose.EXTRA_LESSON)


class DisplayStatus(str, enum.Enum):
    """Single fleet status shown to people, derived from fleet_status + health_status + live lessons."""
    AVAILABLE = "AVAILABLE"
    ASSIGNED = "ASSIGNED"
    ON_LESSON = "ON_LESSON"
    RETURNING = "RETURNING"
    MAINTENANCE_DUE = "MAINTENANCE_DUE"
    INSPECTION_REQUIRED = "INSPECTION_REQUIRED"
    UNSAFE = "UNSAFE"
    UNDER_REPAIR = "UNDER_REPAIR"
    OFFLINE = "OFFLINE"


class CancelCategory(str, enum.Enum):
    STUDENT = "STUDENT"
    SICK_LEAVE = "SICK_LEAVE"
    SCHOOL = "SCHOOL"            # school-side reason: the learner is owed a replacement


class LeaveStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class SickLeaveMethod(str, enum.Enum):
    PORTAL = "PORTAL"                # method A: learner submits in the portal
    VIA_INSTRUCTOR = "VIA_INSTRUCTOR"  # method B: instructor reports on the learner's behalf
    OFFICE = "OFFICE"                # recorded by office staff (phone call / walk-in)


class QueueSource(str, enum.Enum):
    SICK_LEAVE = "SICK_LEAVE"        # priority 1
    SCHOOL_MISSED = "SCHOOL_MISSED"  # priority 2
    WAITLIST = "WAITLIST"            # priority 3


QUEUE_PRIORITY = {QueueSource.SICK_LEAVE: 1, QueueSource.SCHOOL_MISSED: 2, QueueSource.WAITLIST: 3}


class QueueStatus(str, enum.Enum):
    WAITING = "WAITING"
    OFFERED = "OFFERED"
    BOOKED = "BOOKED"
    CANCELLED = "CANCELLED"


class OfferStatus(str, enum.Enum):
    OPEN = "OPEN"
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"
    EXPIRED = "EXPIRED"
    WITHDRAWN = "WITHDRAWN"


class InspectionResult(str, enum.Enum):
    PASS = "PASS"
    ATTENTION = "ATTENTION"
    FAIL = "FAIL"


INSPECTION_ITEMS = ("TYRES", "BRAKES", "LIGHTS", "ENGINE_INDICATORS", "MIRRORS", "FUEL", "CLUTCH", "DOCUMENTS")


class ExpenseCategory(str, enum.Enum):
    FUEL = "FUEL"
    INSURANCE = "INSURANCE"
    RENT = "RENT"
    UTILITIES = "UTILITIES"
    MARKETING = "MARKETING"
    EQUIPMENT = "EQUIPMENT"
    OTHER = "OTHER"


class LicenceType(str, enum.Enum):
    LEARNER = "LEARNER"
    DRIVING = "DRIVING"


class TestBookingStatus(str, enum.Enum):
    BOOKED = "BOOKED"
    ATTENDED = "ATTENDED"
    CANCELLED = "CANCELLED"


class AdaptationCheck(str, enum.Enum):
    OK = "OK"
    NEEDS_SERVICE = "NEEDS_SERVICE"
    FAILED = "FAILED"
