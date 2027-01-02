import os
import sqlite3
import threading
from flask import current_app, g


_VERIFIED_DB_PATHS = set()
_VERIFIED_DB_LOCK = threading.Lock()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'doctor', 'nurse', 'receptionist')),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS wards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    code TEXT UNIQUE NOT NULL,
    floor TEXT NOT NULL,
    description TEXT DEFAULT '',
    daily_rate INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS beds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ward_id INTEGER NOT NULL,
    bed_code TEXT UNIQUE NOT NULL,
    bed_type TEXT NOT NULL CHECK(bed_type IN ('standard', 'icu', 'isolation', 'pediatric', 'maternity')),
    status TEXT NOT NULL DEFAULT 'available' CHECK(status IN ('available', 'occupied', 'cleaning', 'maintenance', 'reserved')),
    notes TEXT DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (ward_id) REFERENCES wards(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mrn TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    age INTEGER NOT NULL,
    gender TEXT NOT NULL CHECK(gender IN ('Male', 'Female', 'Other')),
    phone TEXT DEFAULT '',
    blood_group TEXT DEFAULT 'Unknown',
    emergency_contact TEXT DEFAULT '',
    allergies TEXT DEFAULT 'None',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS admissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    bed_id INTEGER NOT NULL,
    diagnosis TEXT NOT NULL,
    attending_doctor TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'routine' CHECK(priority IN ('routine', 'urgent', 'critical')),
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'discharged', 'transferred')),
    admitted_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    discharged_at TEXT,
    discharge_notes TEXT DEFAULT '',
    created_by INTEGER,
    FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
    FOREIGN KEY (bed_id) REFERENCES beds(id) ON DELETE RESTRICT,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS waitlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    preferred_ward_id INTEGER,
    required_bed_type TEXT NOT NULL DEFAULT 'standard',
    priority TEXT NOT NULL DEFAULT 'routine' CHECK(priority IN ('critical', 'urgent', 'routine')),
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting' CHECK(status IN ('waiting', 'assigned', 'cancelled')),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    resolved_at TEXT,
    FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
    FOREIGN KEY (preferred_ward_id) REFERENCES wards(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id INTEGER,
    details TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS handover_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    author_id INTEGER,
    ward_id INTEGER,
    shift TEXT NOT NULL CHECK(shift IN ('morning', 'evening', 'night')),
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (ward_id) REFERENCES wards(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS vitals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    admission_id INTEGER,
    bp_systolic INTEGER,
    bp_diastolic INTEGER,
    heart_rate INTEGER,
    temperature_c REAL,
    spo2 INTEGER,
    respiratory_rate INTEGER,
    notes TEXT DEFAULT '',
    recorded_by INTEGER,
    recorded_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
    FOREIGN KEY (admission_id) REFERENCES admissions(id) ON DELETE SET NULL,
    FOREIGN KEY (recorded_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS prescriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    admission_id INTEGER,
    medication_name TEXT NOT NULL,
    dosage TEXT NOT NULL,
    frequency TEXT NOT NULL,
    route TEXT NOT NULL DEFAULT 'Oral',
    duration_days INTEGER NOT NULL DEFAULT 1,
    instructions TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'completed', 'discontinued')),
    allergy_alert_triggered INTEGER NOT NULL DEFAULT 0,
    prescribed_by INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
    FOREIGN KEY (admission_id) REFERENCES admissions(id) ON DELETE SET NULL,
    FOREIGN KEY (prescribed_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    doctor_id INTEGER NOT NULL,
    appointment_date TEXT NOT NULL,
    time_slot TEXT NOT NULL,
    visit_type TEXT NOT NULL DEFAULT 'in_person' CHECK(visit_type IN ('in_person', 'teleconsultation')),
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled', 'checked_in', 'completed', 'cancelled')),
    created_by INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_number TEXT UNIQUE NOT NULL,
    patient_id INTEGER NOT NULL,
    admission_id INTEGER,
    bed_days INTEGER NOT NULL DEFAULT 1,
    daily_rate REAL NOT NULL DEFAULT 0,
    bed_charges REAL NOT NULL DEFAULT 0,
    extra_charges REAL NOT NULL DEFAULT 0,
    discount REAL NOT NULL DEFAULT 0,
    total_amount REAL NOT NULL DEFAULT 0,
    paid_amount REAL NOT NULL DEFAULT 0,
    payment_status TEXT NOT NULL DEFAULT 'unpaid' CHECK(payment_status IN ('unpaid', 'partial', 'paid')),
    payment_mode TEXT NOT NULL DEFAULT 'cash' CHECK(payment_mode IN ('cash', 'card', 'upi', 'insurance')),
    notes TEXT DEFAULT '',
    created_by INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
    FOREIGN KEY (admission_id) REFERENCES admissions(id) ON DELETE SET NULL,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS equipment_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_tag TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN ('ventilator', 'monitor', 'infusion_pump', 'defibrillator', 'imaging', 'other')),
    serial_number TEXT DEFAULT '',
    ward_id INTEGER,
    bed_id INTEGER,
    status TEXT NOT NULL DEFAULT 'operational' CHECK(status IN ('operational', 'maintenance_due', 'under_repair', 'decommissioned')),
    next_pm_date TEXT DEFAULT '',
    amc_expiry_date TEXT DEFAULT '',
    vendor_name TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (ward_id) REFERENCES wards(id) ON DELETE SET NULL,
    FOREIGN KEY (bed_id) REFERENCES beds(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS maintenance_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER NOT NULL,
    issue_description TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'routine' CHECK(priority IN ('routine', 'urgent', 'critical')),
    assigned_to TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'resolved')),
    resolution_notes TEXT DEFAULT '',
    reported_by INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    resolved_at TEXT,
    FOREIGN KEY (asset_id) REFERENCES equipment_assets(id) ON DELETE CASCADE,
    FOREIGN KEY (reported_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_beds_status ON beds(status);
CREATE INDEX IF NOT EXISTS idx_beds_ward ON beds(ward_id);
CREATE INDEX IF NOT EXISTS idx_admissions_status ON admissions(status);
CREATE INDEX IF NOT EXISTS idx_admissions_bed ON admissions(bed_id);
CREATE INDEX IF NOT EXISTS idx_waitlist_status_priority ON waitlist(status, priority);
CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_admissions_patient_status ON admissions(patient_id, status);
CREATE INDEX IF NOT EXISTS idx_waitlist_patient_status ON waitlist(patient_id, status);
CREATE INDEX IF NOT EXISTS idx_handover_created_at ON handover_notes(created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_patients_full_name ON patients(full_name);
CREATE INDEX IF NOT EXISTS idx_vitals_patient ON vitals(patient_id, recorded_at DESC);
CREATE INDEX IF NOT EXISTS idx_prescriptions_patient ON prescriptions(patient_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_appointments_doctor_date ON appointments(doctor_id, appointment_date);
CREATE INDEX IF NOT EXISTS idx_invoices_patient ON invoices(patient_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_equipment_ward_status ON equipment_assets(ward_id, status);
CREATE INDEX IF NOT EXISTS idx_tickets_asset_status ON maintenance_tickets(asset_id, status);
"""


def _migrate_users_table_for_doctor_role(conn):
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='users'"
    ).fetchone()
    if not row or not row["sql"]:
        return
    if "'doctor'" in row["sql"]:
        return
    conn.execute("PRAGMA foreign_keys = OFF;")
    try:
        conn.execute("BEGIN")
        conn.execute(
            """CREATE TABLE users_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin', 'doctor', 'nurse', 'receptionist')),
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )"""
        )
        conn.execute(
            """INSERT INTO users_new (id, username, full_name, password_hash, role, is_active, created_at)
               SELECT id, username, full_name, password_hash, role, is_active, created_at FROM users"""
        )
        conn.execute("DROP TABLE users")
        conn.execute("ALTER TABLE users_new RENAME TO users")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON;")


def get_db():
    if "db" not in g:
        db_path = current_app.config["DATABASE_PATH"]
        abs_path = os.path.abspath(db_path)
        existed = os.path.exists(abs_path) and os.path.getsize(abs_path) > 0
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        conn.execute("PRAGMA cache_size = -16000;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        with _VERIFIED_DB_LOCK:
            already_verified = existed and abs_path in _VERIFIED_DB_PATHS
        if not already_verified:
            # Self-heal if database file was deleted, empty, or replaced while the server is running
            has_schema = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='maintenance_tickets'"
            ).fetchone()
            if not has_schema:
                conn.executescript(SCHEMA_SQL)
                conn.commit()
            _migrate_users_table_for_doctor_role(conn)
            with _VERIFIED_DB_LOCK:
                _VERIFIED_DB_PATHS.add(abs_path)
        g.db = conn
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db_path = os.path.abspath(current_app.config["DATABASE_PATH"])
    db = get_db()
    db.executescript(SCHEMA_SQL)
    _migrate_users_table_for_doctor_role(db)
    db.commit()
    with _VERIFIED_DB_LOCK:
        _VERIFIED_DB_PATHS.add(db_path)


def generate_mrn(db):
    prefix = current_app.config.get("MRN_PREFIX", "MRN-")
    start = int(current_app.config.get("MRN_START", 1001))
    row = db.execute("SELECT MAX(id) AS max_id FROM patients").fetchone()
    next_num = start + (row["max_id"] or 0)
    candidate = f"{prefix}{next_num}"
    while db.execute("SELECT 1 FROM patients WHERE mrn = ?", (candidate,)).fetchone():
        next_num += 1
        candidate = f"{prefix}{next_num}"
    return candidate
