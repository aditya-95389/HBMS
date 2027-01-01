import os
import secrets
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from .db import get_db


def _ts(hours_ago=0):
    return (datetime.now() - timedelta(hours=hours_ago)).strftime("%Y-%m-%d %H:%M:%S")


def _demo_password(env_var):
    """Return password from environment variable or generate a cryptographically random one."""
    val = os.environ.get(env_var, "").strip()
    if val:
        return val, False
    return secrets.token_urlsafe(12), True


def seed_db():
    """Optionally seed sample wards, beds, patients, and demo staff accounts.

    Never embeds hardcoded passwords: reads HBMS_DEMO_*_PASSWORD from the
    environment or generates random one-time passwords and returns them.
    """
    db = get_db()
    existing_users = db.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    if existing_users > 0:
        return {}

    admin_pw, admin_gen = _demo_password("HBMS_DEMO_ADMIN_PASSWORD")
    nurse_pw, nurse_gen = _demo_password("HBMS_DEMO_NURSE_PASSWORD")
    recep_pw, recep_gen = _demo_password("HBMS_DEMO_RECEPTION_PASSWORD")
    doc_env_pw = os.environ.get("HBMS_DEMO_DOCTOR_PASSWORD", "").strip()

    doctor_specs = [
        ("dr.patel", "Dr. Maya Patel"),
        ("dr.kulkarni", "Dr. S. Kulkarni"),
        ("dr.reddy", "Dr. K. Reddy"),
        ("dr.desai", "Dr. N. Desai"),
    ]

    generated = {}
    if admin_gen:
        generated["admin"] = admin_pw
    if nurse_gen:
        generated["nurse"] = nurse_pw
    if recep_gen:
        generated["reception"] = recep_pw

    # Users
    users = [
        ("admin", "Dr. Maya Patel", generate_password_hash(admin_pw), "admin"),
        ("nurse", "Anita Sharma, RN", generate_password_hash(nurse_pw), "nurse"),
        ("reception", "Rohan Kulkarni", generate_password_hash(recep_pw), "receptionist"),
    ]
    for uname, fname in doctor_specs:
        if doc_env_pw:
            pw = doc_env_pw
        else:
            pw = secrets.token_urlsafe(12)
            generated[uname] = pw
        users.append((uname, fname, generate_password_hash(pw), "doctor"))
    db.executemany(
        "INSERT INTO users (username, full_name, password_hash, role) VALUES (?, ?, ?, ?)",
        users,
    )
    admin_id = db.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()["id"]
    nurse_id = db.execute("SELECT id FROM users WHERE username = 'nurse'").fetchone()["id"]
    recep_id = db.execute("SELECT id FROM users WHERE username = 'reception'").fetchone()["id"]

    # Wards
    wards = [
        ("Intensive Care Unit", "ICU", "Floor 2", "Critical monitoring & ventilator support", 8500),
        ("General Medicine", "GEN", "Floor 1", "Adult inpatient recovery & observation", 2800),
        ("Emergency & Trauma", "EMR", "Ground Floor", "Acute triage & stabilization bays", 4500),
        ("Pediatrics", "PED", "Floor 3", "Child & adolescent inpatient care", 3200),
    ]
    db.executemany(
        "INSERT INTO wards (name, code, floor, description, daily_rate) VALUES (?, ?, ?, ?, ?)",
        wards,
    )
    ward_map = {r["code"]: r["id"] for r in db.execute("SELECT id, code FROM wards").fetchall()}

    # 32 Beds
    beds = [
        (ward_map["ICU"], "ICU-01", "icu", "occupied", "Ventilator #2 attached"),
        (ward_map["ICU"], "ICU-02", "icu", "occupied", "Cardiac telemetry"),
        (ward_map["ICU"], "ICU-03", "icu", "occupied", "Post-op monitoring"),
        (ward_map["ICU"], "ICU-04", "icu", "available", "Sterilized & ready"),
        (ward_map["ICU"], "ICU-05", "icu", "cleaning", "Terminal clean in progress"),
        (ward_map["ICU"], "ICU-06", "icu", "maintenance", "Infusion pump calibration"),
        (ward_map["GEN"], "GEN-101", "standard", "occupied", ""),
        (ward_map["GEN"], "GEN-102", "standard", "occupied", ""),
        (ward_map["GEN"], "GEN-103", "standard", "available", "Window bed"),
        (ward_map["GEN"], "GEN-104", "standard", "available", ""),
        (ward_map["GEN"], "GEN-105", "isolation", "occupied", "Airborne precautions"),
        (ward_map["GEN"], "GEN-106", "standard", "cleaning", "Discharged 20 mins ago"),
        (ward_map["GEN"], "GEN-107", "standard", "available", ""),
        (ward_map["GEN"], "GEN-108", "standard", "reserved", "Held for ER transfer"),
        (ward_map["GEN"], "GEN-109", "standard", "occupied", ""),
        (ward_map["GEN"], "GEN-110", "standard", "available", ""),
        (ward_map["EMR"], "EMR-01", "icu", "occupied", "Trauma bay A"),
        (ward_map["EMR"], "EMR-02", "standard", "occupied", "Observation"),
        (ward_map["EMR"], "EMR-03", "standard", "available", "Fast-track bay"),
        (ward_map["EMR"], "EMR-04", "isolation", "cleaning", "Sanitization pending"),
        (ward_map["EMR"], "EMR-05", "standard", "available", ""),
        (ward_map["EMR"], "EMR-06", "standard", "occupied", "Awaiting cardiology consult"),
        (ward_map["EMR"], "EMR-07", "standard", "available", ""),
        (ward_map["EMR"], "EMR-08", "standard", "maintenance", "Monitor wall mount repair"),
        (ward_map["PED"], "PED-301", "pediatric", "occupied", "Parent cot included"),
        (ward_map["PED"], "PED-302", "pediatric", "available", ""),
        (ward_map["PED"], "PED-303", "pediatric", "occupied", ""),
        (ward_map["PED"], "PED-304", "isolation", "available", "Negative pressure ready"),
        (ward_map["PED"], "PED-305", "pediatric", "cleaning", "Linen turnover"),
        (ward_map["PED"], "PED-306", "pediatric", "available", ""),
        (ward_map["PED"], "PED-307", "pediatric", "reserved", "Scheduled tonsillectomy"),
        (ward_map["PED"], "PED-308", "pediatric", "available", ""),
    ]
    db.executemany(
        "INSERT INTO beds (ward_id, bed_code, bed_type, status, notes) VALUES (?, ?, ?, ?, ?)",
        beds,
    )
    bed_map = {r["bed_code"]: r["id"] for r in db.execute("SELECT id, bed_code FROM beds").fetchall()}

    # Patients
    patients = [
        ("MRN-1001", "Arjun Mehta", 64, "Male", "9820011223", "O+", "Priya Mehta (9820011224)", "Penicillin"),
        ("MRN-1002", "Sunita Rao", 52, "Female", "9820022334", "A+", "Vikram Rao (9820022335)", "None"),
        ("MRN-1003", "David Fernandes", 41, "Male", "9820033445", "B+", "Clara Fernandes (9820033446)", "Sulfa drugs"),
        ("MRN-1004", "Kavita Nair", 35, "Female", "9820044556", "AB+", "Suresh Nair (9820044557)", "None"),
        ("MRN-1005", "Imran Shaikh", 29, "Male", "9820055667", "O-", "Zara Shaikh (9820055668)", "Aspirin"),
        ("MRN-1006", "Meera Joshi", 71, "Female", "9820066778", "A-", "Amit Joshi (9820066779)", "Latex"),
        ("MRN-1007", "Karan Verma", 48, "Male", "9820077889", "B-", "Neha Verma (9820077890)", "None"),
        ("MRN-1008", "Aarav Deshmukh", 7, "Male", "9820088990", "O+", "Sneha Deshmukh (9820088991)", "Peanuts"),
        ("MRN-1009", "Diya Kapoor", 11, "Female", "9820099001", "A+", "Raj Kapoor (9820099002)", "None"),
        ("MRN-1010", "Harish Iyer", 58, "Male", "9820100112", "B+", "Lakshmi Iyer (9820100113)", "None"),
        ("MRN-1011", "Nisha Gupta", 33, "Female", "9820111223", "AB-", "Rohit Gupta (9820111224)", "Ibuprofen"),
        ("MRN-1012", "Sanjay Pawar", 66, "Male", "9820122334", "O+", "Anjali Pawar (9820122335)", "None"),
        ("MRN-1013", "Fatima Khan", 44, "Female", "9820133445", "A+", "Tariq Khan (9820133446)", "None"),
        ("MRN-1014", "Vivek Bansal", 55, "Male", "9820144556", "B+", "Pooja Bansal (9820144557)", "None"),
        ("MRN-1015", "Riya Sen", 24, "Female", "9820155667", "O+", "Arup Sen (9820155668)", "None"),
    ]
    db.executemany(
        """INSERT INTO patients (mrn, full_name, age, gender, phone, blood_group, emergency_contact, allergies)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        patients,
    )
    pat_map = {r["mrn"]: r["id"] for r in db.execute("SELECT id, mrn FROM patients").fetchall()}

    active_admissions = [
        (pat_map["MRN-1001"], bed_map["ICU-01"], "Acute respiratory distress", "Dr. Maya Patel", "critical", "active", _ts(36), None, "", admin_id),
        (pat_map["MRN-1002"], bed_map["ICU-02"], "Unstable angina", "Dr. R. Subramanian", "critical", "active", _ts(28), None, "", nurse_id),
        (pat_map["MRN-1003"], bed_map["ICU-03"], "Post-op sepsis watch", "Dr. Maya Patel", "urgent", "active", _ts(14), None, "", admin_id),
        (pat_map["MRN-1004"], bed_map["GEN-101"], "Community-acquired pneumonia", "Dr. S. Kulkarni", "routine", "active", _ts(52), None, "", nurse_id),
        (pat_map["MRN-1005"], bed_map["GEN-102"], "Dengue fever observation", "Dr. S. Kulkarni", "urgent", "active", _ts(19), None, "", recep_id),
        (pat_map["MRN-1006"], bed_map["GEN-105"], "Active TB isolation", "Dr. A. Menon", "urgent", "active", _ts(74), None, "", admin_id),
        (pat_map["MRN-1007"], bed_map["GEN-109"], "Diabetic ketoacidosis recovery", "Dr. R. Subramanian", "routine", "active", _ts(40), None, "", nurse_id),
        (pat_map["MRN-1010"], bed_map["EMR-01"], "Suspected stroke triage", "Dr. K. Reddy", "critical", "active", _ts(3), None, "", nurse_id),
        (pat_map["MRN-1011"], bed_map["EMR-02"], "Acute abdominal pain", "Dr. K. Reddy", "urgent", "active", _ts(5), None, "", recep_id),
        (pat_map["MRN-1012"], bed_map["EMR-06"], "Arrhythmia evaluation", "Dr. R. Subramanian", "urgent", "active", _ts(2), None, "", nurse_id),
        (pat_map["MRN-1008"], bed_map["PED-301"], "Severe asthma exacerbation", "Dr. N. Desai", "urgent", "active", _ts(22), None, "", nurse_id),
        (pat_map["MRN-1009"], bed_map["PED-303"], "Acute gastroenteritis", "Dr. N. Desai", "routine", "active", _ts(16), None, "", recep_id),
    ]
    past_admissions = [
        (pat_map["MRN-1013"], bed_map["GEN-103"], "Hypertensive urgency", "Dr. S. Kulkarni", "urgent", "discharged", _ts(120), _ts(48), "BP stabilized, oral meds prescribed", admin_id),
        (pat_map["MRN-1014"], bed_map["GEN-104"], "Cellulitis left leg", "Dr. A. Menon", "routine", "discharged", _ts(96), _ts(24), "Completed IV antibiotics", nurse_id),
        (pat_map["MRN-1015"], bed_map["GEN-106"], "Acute migraine & dehydration", "Dr. S. Kulkarni", "routine", "discharged", _ts(30), _ts(4), "Hydrated and symptom-free", nurse_id),
    ]
    db.executemany(
        """INSERT INTO admissions
           (patient_id, bed_id, diagnosis, attending_doctor, priority, status, admitted_at, discharged_at, discharge_notes, created_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        active_admissions + past_admissions,
    )

    waitlist = [
        (pat_map["MRN-1013"], ward_map["ICU"], "icu", "critical", "Post-syncope bradycardia requiring continuous ICU telemetry", "waiting", _ts(1)),
        (pat_map["MRN-1014"], ward_map["GEN"], "standard", "urgent", "High fever with low platelet count transferred from OPD", "waiting", _ts(2)),
        (pat_map["MRN-1015"], ward_map["GEN"], "isolation", "routine", "Suspected viral pneumonia requiring single room", "waiting", _ts(4)),
    ]
    db.executemany(
        """INSERT INTO waitlist
           (patient_id, preferred_ward_id, required_bed_type, priority, reason, status, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        waitlist,
    )

    handovers = [
        (nurse_id, ward_map["ICU"], "morning", "ICU-01 ventilated patient stable on FiO2 45%. ICU-05 pending terminal clean before accepting waitlist.", _ts(6)),
        (nurse_id, ward_map["EMR"], "morning", "EMR-01 stroke workup CT completed; neurology consulted. Keep GEN-108 held for step-down.", _ts(4)),
        (admin_id, None, "evening", "Overall hospital occupancy steady. Prioritize ICU-05 turnaround and biomedical check on ICU-06 pump.", _ts(1)),
    ]
    db.executemany(
        """INSERT INTO handover_notes (author_id, ward_id, shift, summary, created_at)
           VALUES (?, ?, ?, ?, ?)""",
        handovers,
    )

    logs = [
        (admin_id, "system_seed", "system", None, "Initialized HBMS database with sample wards, beds, and staff accounts.", _ts(48)),
        (nurse_id, "admit", "bed", bed_map["EMR-01"], "Admitted Harish Iyer (MRN-1010) to EMR-01 [critical].", _ts(3)),
        (nurse_id, "discharge", "bed", bed_map["GEN-106"], "Discharged Riya Sen (MRN-1015) from GEN-106 -> status set to cleaning.", _ts(4)),
        (recep_id, "waitlist_add", "patient", pat_map["MRN-1013"], "Added Fatima Khan (MRN-1013) to triage waitlist [critical].", _ts(1)),
    ]
    db.executemany(
        """INSERT INTO audit_logs (user_id, action, entity_type, entity_id, details, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        logs,
    )

    db.commit()
    return generated
