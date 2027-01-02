"""Idempotent sample data loader for the 4 PRD modules (vitals, Rx, appointments, billing, biomedical)."""

from datetime import datetime, timedelta
from .db import get_db


def _date(days_offset=0):
    return (datetime.now() + timedelta(days=days_offset)).strftime("%Y-%m-%d")


def load_sample_prd_data():
    """Insert sample vitals, prescriptions, appointments, invoices, and biomedical assets if empty."""
    db = get_db()
    admin = db.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1").fetchone()
    doc = db.execute("SELECT id FROM users WHERE role = 'doctor' ORDER BY id ASC LIMIT 1").fetchone()
    user_id = admin["id"] if admin else None
    doc_id = doc["id"] if doc else user_id
    if not user_id:
        return False

    patients = db.execute("SELECT id, mrn FROM patients ORDER BY id ASC LIMIT 5").fetchall()
    if not patients:
        return False

    # Vitals
    if db.execute("SELECT COUNT(*) AS c FROM vitals").fetchone()["c"] == 0:
        for idx, p in enumerate(patients[:3]):
            db.execute(
                """INSERT INTO vitals (patient_id, bp_systolic, bp_diastolic, heart_rate, temperature_c, spo2, respiratory_rate, notes, recorded_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (p["id"], 122 + idx * 6, 78 + idx * 3, 76 + idx * 5, 36.8 + idx * 0.4, 98 - idx, 16 + idx, "Routine shift check", user_id),
            )

    # Prescriptions
    if db.execute("SELECT COUNT(*) AS c FROM prescriptions").fetchone()["c"] == 0:
        db.execute(
            """INSERT INTO prescriptions (patient_id, medication_name, dosage, frequency, route, duration_days, instructions, status, allergy_alert_triggered, prescribed_by)
               VALUES (?, 'Ceftriaxone', '1g', 'Twice daily', 'IV', 5, 'Monitor temperature trend', 'active', 0, ?)""",
            (patients[0]["id"], doc_id),
        )
        db.execute(
            """INSERT INTO prescriptions (patient_id, medication_name, dosage, frequency, route, duration_days, instructions, status, allergy_alert_triggered, prescribed_by)
               VALUES (?, 'Paracetamol', '500mg', 'Every 6 hours PRN', 'Oral', 3, 'For fever > 38C', 'active', 0, ?)""",
            (patients[1]["id"], doc_id),
        )

    # Appointments
    if db.execute("SELECT COUNT(*) AS c FROM appointments").fetchone()["c"] == 0 and doc:
        db.executemany(
            """INSERT INTO appointments (patient_id, doctor_id, appointment_date, time_slot, visit_type, reason, status, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (patients[0]["id"], doc["id"], _date(0), "10:00", "in_person", "Post-discharge respiratory follow-up", "scheduled", user_id),
                (patients[1]["id"], doc["id"], _date(0), "11:30", "teleconsultation", "Cardiology medication review", "checked_in", user_id),
                (patients[2]["id"], doc["id"], _date(1), "09:30", "in_person", "Routine OPD checkup", "scheduled", user_id),
            ],
        )

    # Invoices
    if db.execute("SELECT COUNT(*) AS c FROM invoices").fetchone()["c"] == 0:
        adm = db.execute(
            """SELECT a.id, a.patient_id, w.daily_rate
               FROM admissions a JOIN beds b ON b.id = a.bed_id JOIN wards w ON w.id = b.ward_id
               LIMIT 2"""
        ).fetchall()
        for idx, a in enumerate(adm):
            days = 2 + idx
            rate = float(a["daily_rate"] or 3000)
            bed_chg = days * rate
            extra = 1200.0
            total = bed_chg + extra
            paid = total if idx == 0 else 2000.0
            status = "paid" if paid >= total else "partial"
            db.execute(
                """INSERT INTO invoices (invoice_number, patient_id, admission_id, bed_days, daily_rate, bed_charges, extra_charges, discount, total_amount, paid_amount, payment_status, payment_mode, notes, created_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?)""",
                (f"INV-{1001 + idx}", a["patient_id"], a["id"], days, rate, bed_chg, extra, total, paid, status, "upi" if idx == 0 else "insurance", "Auto-captured bed & consumables", user_id),
            )

    # Biomedical Equipment
    if db.execute("SELECT COUNT(*) AS c FROM equipment_assets").fetchone()["c"] == 0:
        icu = db.execute("SELECT id FROM wards WHERE code = 'ICU'").fetchone()
        emr = db.execute("SELECT id FROM wards WHERE code = 'EMR'").fetchone()
        gen = db.execute("SELECT id FROM wards WHERE code = 'GEN'").fetchone()
        icu_id = icu["id"] if icu else None
        emr_id = emr["id"] if emr else None
        gen_id = gen["id"] if gen else None

        db.executemany(
            """INSERT INTO equipment_assets (asset_tag, name, category, serial_number, ward_id, status, next_pm_date, amc_expiry_date, vendor_name)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                ("BIO-1001", "Draeger Evita V600 Ventilator", "ventilator", "DRG-88412", icu_id, "operational", _date(25), _date(180), "Draeger Medical"),
                ("BIO-1002", "Philips IntelliVue MX700", "monitor", "PHL-55209", icu_id, "maintenance_due", _date(3), _date(90), "Philips Healthcare"),
                ("BIO-1003", "B. Braun Infusomat Space Pump", "infusion_pump", "BBR-33104", icu_id, "under_repair", _date(10), _date(240), "B. Braun"),
                ("BIO-1004", "Zoll R Series Defibrillator", "defibrillator", "ZOL-99210", emr_id, "operational", _date(45), _date(300), "Zoll Medical"),
                ("BIO-1005", "GE Portable X-Ray Unit", "imaging", "GEX-11028", gen_id, "operational", _date(60), _date(150), "GE HealthCare"),
            ],
        )
        pump = db.execute("SELECT id FROM equipment_assets WHERE asset_tag = 'BIO-1003'").fetchone()
        if pump:
            db.execute(
                """INSERT INTO maintenance_tickets (asset_id, issue_description, priority, assigned_to, status, reported_by)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (pump["id"], "Occlusion sensor calibration error during self-test", "urgent", "Biomed Team A", "open", user_id),
            )

    db.commit()
    return True
