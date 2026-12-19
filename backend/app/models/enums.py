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


class AdaptationType(str, enum.Enum):
    HAND_CONTROLS = "HAND_CONTROLS"
    STEERING_KNOB = "STEERING_KNOB"
    PEDAL_EXTENSIONS = "PEDAL_EXTENSIONS"
    ADJUSTABLE_SEAT_CUSHION = "ADJUSTABLE_SEAT_CUSHION"
    LUMBAR_SUPPORT = "LUMBAR_SUPPORT"
    AUTOMATIC_TRANSMISSION = "AUTOMATIC_TRANSMISSION"
    PANORAMIC_MIRRORS = "PANORAMIC_MIRRORS"
    VISUAL_INSTRUCTION_DISPLAY = "VISUAL_INSTRUCTION_DISPLAY"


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
