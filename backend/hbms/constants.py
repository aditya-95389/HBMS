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

CSV_DATASETS = ("occupancy", "admissions", "waitlist", "audit")
