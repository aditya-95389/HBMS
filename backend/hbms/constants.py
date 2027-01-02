"""Centralized domain constants shared by routes, validation, and Jinja2 templates."""

ROLES = ("admin", "doctor", "nurse", "receptionist")

BED_TYPES = (
    ("standard", "Standard"),
    ("icu", "ICU"),
    ("isolation", "Isolation"),
    ("pediatric", "Pediatric"),
    ("maternity", "Maternity"),
)
BED_TYPE_VALUES = tuple(v for v, _ in BED_TYPES)

BED_STATUSES = (
    ("available", "Available"),
    ("occupied", "Occupied"),
    ("cleaning", "Cleaning"),
    ("reserved", "Reserved"),
    ("maintenance", "Maintenance"),
)
BED_STATUS_VALUES = tuple(v for v, _ in BED_STATUSES)
MANUAL_BED_STATUSES = tuple((v, label) for v, label in BED_STATUSES if v != "occupied")
MANUAL_BED_STATUS_VALUES = tuple(v for v, _ in MANUAL_BED_STATUSES)

PRIORITIES = (
    ("routine", "Routine"),
    ("urgent", "Urgent"),
    ("critical", "Critical"),
)
PRIORITY_VALUES = tuple(v for v, _ in PRIORITIES)

SHIFTS = (
    ("morning", "Morning"),
    ("evening", "Evening"),
    ("night", "Night"),
)
SHIFT_VALUES = tuple(v for v, _ in SHIFTS)

GENDERS = ("Male", "Female", "Other")
BLOOD_GROUPS = ("Unknown", "O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-")

CSV_DATASETS = ("occupancy", "admissions", "waitlist", "audit", "billing", "equipment")

VISIT_TYPES = (
    ("in_person", "In-Person"),
    ("teleconsultation", "Teleconsultation"),
)
VISIT_TYPE_VALUES = tuple(v for v, _ in VISIT_TYPES)

APPOINTMENT_STATUSES = (
    ("scheduled", "Scheduled"),
    ("checked_in", "Checked In"),
    ("completed", "Completed"),
    ("cancelled", "Cancelled"),
)
APPOINTMENT_STATUS_VALUES = tuple(v for v, _ in APPOINTMENT_STATUSES)

PRESCRIPTION_ROUTES = ("Oral", "IV", "IM", "Topical", "Inhaled", "Subcutaneous")
PRESCRIPTION_STATUSES = ("active", "completed", "discontinued")

PAYMENT_MODES = (
    ("cash", "Cash"),
    ("card", "Card"),
    ("upi", "UPI"),
    ("insurance", "Insurance / TPA"),
)
PAYMENT_MODE_VALUES = tuple(v for v, _ in PAYMENT_MODES)

EQUIPMENT_CATEGORIES = (
    ("ventilator", "Ventilator"),
    ("monitor", "Patient Monitor"),
    ("infusion_pump", "Infusion Pump"),
    ("defibrillator", "Defibrillator"),
    ("imaging", "Imaging (CT/MRI/X-Ray)"),
    ("other", "Other"),
)
EQUIPMENT_CATEGORY_VALUES = tuple(v for v, _ in EQUIPMENT_CATEGORIES)

EQUIPMENT_STATUSES = (
    ("operational", "Operational"),
    ("maintenance_due", "Maintenance Due"),
    ("under_repair", "Under Repair"),
    ("decommissioned", "Decommissioned"),
)
EQUIPMENT_STATUS_VALUES = tuple(v for v, _ in EQUIPMENT_STATUSES)

TICKET_STATUSES = ("open", "in_progress", "resolved")
