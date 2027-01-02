"""PRD v1.0 feature modules blueprint:
- 4.2 Clinical EHR: Vitals, E-Prescriptions (allergy alerts), Discharge Summary
- 4.1 OPD Appointment Scheduling
- 4.5 Automated Bed Charge Capture & Billing
- 4.7 Biomedical Equipment Maintenance Scheduling
"""

import csv
import io
import math
import re
import sqlite3
from datetime import datetime
from flask import Blueprint, Response, g, jsonify, request
from .. import constants
from ..audit_helper import log_action
from ..db import get_db
from ..security import auth_required, roles_required

bp = Blueprint("prd_api", __name__)


def _json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _str(data, key, default=""):
    val = data.get(key)
    return default if val is None else str(val).strip()


def _int_or_none(value):
    if value is None or isinstance(value, bool) or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _float_or_none(value):
    if value is None or isinstance(value, bool) or value == "":
        return None
    try:
        num = float(value)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def _csv_safe(value):
    if value is None:
        return ""
    s = str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _check_allergy_conflict(allergies_text, medication_name):
    if not allergies_text or not medication_name:
        return False
    norm_allergies = allergies_text.strip().lower()
    if norm_allergies in ("none", "n/a", "nil", "no known allergies"):
        return False
    med_lower = medication_name.strip().lower()
    tokens = [t.strip() for t in re.split(r"[,;/|\n]+", norm_allergies) if len(t.strip()) >= 3]
    for tok in tokens:
        if tok in med_lower or med_lower in tok:
            return True
    return False


def _generate_code(db, table, column, prefix, start=1001):
    row = db.execute(f"SELECT MAX(id) AS max_id FROM {table}").fetchone()
    next_num = start + (row["max_id"] or 0)
    candidate = f"{prefix}{next_num}"
    while db.execute(f"SELECT 1 FROM {table} WHERE {column} = ?", (candidate,)).fetchone():
        next_num += 1
        candidate = f"{prefix}{next_num}"
    return candidate


def _compute_bed_days(admitted_at, discharged_at=None):
    try:
        start = datetime.strptime(admitted_at[:19], "%Y-%m-%d %H:%M:%S")
        end = datetime.strptime(discharged_at[:19], "%Y-%m-%d %H:%M:%S") if discharged_at else datetime.now()
        hours = max(1.0, (end - start).total_seconds() / 3600.0)
        return max(1, math.ceil(hours / 24.0))
    except (TypeError, ValueError):
        return 1


# ---------------------------------------------------------------------------
# PRD 4.2 — Vitals, E-Prescriptions (CPOE), & Auto-Populated Discharge Summary
# ---------------------------------------------------------------------------
@bp.route("/patients/<int:patient_id>/vitals", methods=["GET", "POST"])
@auth_required
def patient_vitals(patient_id):
    db = get_db()
    patient = db.execute("SELECT id, full_name, mrn FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if not patient:
        return jsonify({"error": "Patient not found."}), 404

    if request.method == "POST":
        if g.user["role"] not in ("admin", "doctor", "nurse"):
            return jsonify({"error": "Only clinical staff can record vitals."}), 403
        data = _json_body()
        bp_sys = _int_or_none(data.get("bp_systolic"))
        bp_dia = _int_or_none(data.get("bp_diastolic"))
        hr = _int_or_none(data.get("heart_rate"))
        temp_c = _float_or_none(data.get("temperature_c"))
        spo2 = _int_or_none(data.get("spo2"))
        rr = _int_or_none(data.get("respiratory_rate"))
        notes = _str(data, "notes")

        if bp_sys is None and hr is None and temp_c is None and spo2 is None and rr is None:
            return jsonify({"error": "Provide at least one vital sign reading."}), 400
        if spo2 is not None and not (0 <= spo2 <= 100):
            return jsonify({"error": "SpO2 must be between 0 and 100."}), 400
        if hr is not None and not (20 <= hr <= 300):
            return jsonify({"error": "Heart rate must be between 20 and 300 bpm."}), 400

        active_adm = db.execute(
            "SELECT id FROM admissions WHERE patient_id = ? AND status = 'active' LIMIT 1", (patient_id,)
        ).fetchone()
        adm_id = active_adm["id"] if active_adm else None

        cur = db.execute(
            """INSERT INTO vitals
               (patient_id, admission_id, bp_systolic, bp_diastolic, heart_rate, temperature_c, spo2, respiratory_rate, notes, recorded_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (patient_id, adm_id, bp_sys, bp_dia, hr, temp_c, spo2, rr, notes, g.user["id"]),
        )
        log_action("vitals_record", "patient", patient_id, f"Recorded vitals for {patient['full_name']} ({patient['mrn']}).")
        db.commit()
        return jsonify({"message": "Vitals recorded.", "id": cur.lastrowid}), 201

    rows = db.execute(
        """SELECT v.*, u.full_name AS recorded_by_name, u.role AS recorded_by_role
           FROM vitals v LEFT JOIN users u ON u.id = v.recorded_by
           WHERE v.patient_id = ? ORDER BY v.recorded_at DESC, v.id DESC LIMIT 50""",
        (patient_id,),
    ).fetchall()
    return jsonify({"vitals": [dict(r) for r in rows]})


@bp.route("/patients/<int:patient_id>/prescriptions", methods=["GET", "POST"])
@auth_required
def patient_prescriptions(patient_id):
    db = get_db()
    patient = db.execute("SELECT id, full_name, mrn, allergies FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if not patient:
        return jsonify({"error": "Patient not found."}), 404

    if request.method == "POST":
        if g.user["role"] not in ("admin", "doctor"):
            return jsonify({"error": "Only doctors or admins can issue prescriptions."}), 403
        data = _json_body()
        med = _str(data, "medication_name")
        dosage = _str(data, "dosage")
        frequency = _str(data, "frequency")
        route = _str(data, "route", "Oral")
        duration = _int_or_none(data.get("duration_days")) or 1
        instructions = _str(data, "instructions")

        if not med or not dosage or not frequency:
            return jsonify({"error": "Medication name, dosage, and frequency are required."}), 400
        if route not in constants.PRESCRIPTION_ROUTES:
            route = "Oral"
        duration = max(1, min(duration, 365))

        conflict = _check_allergy_conflict(patient["allergies"], med)
        active_adm = db.execute(
            "SELECT id FROM admissions WHERE patient_id = ? AND status = 'active' LIMIT 1", (patient_id,)
        ).fetchone()
        adm_id = active_adm["id"] if active_adm else None

        cur = db.execute(
            """INSERT INTO prescriptions
               (patient_id, admission_id, medication_name, dosage, frequency, route, duration_days, instructions, status, allergy_alert_triggered, prescribed_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)""",
            (patient_id, adm_id, med, dosage, frequency, route, duration, instructions, 1 if conflict else 0, g.user["id"]),
        )
        alert_note = " [ALLERGY ALERT]" if conflict else ""
        log_action("rx_create", "patient", patient_id, f"Prescribed {med} {dosage} for {patient['full_name']} ({patient['mrn']}){alert_note}.")
        db.commit()
        msg = f"Prescription saved for {med}."
        if conflict:
            msg += f" Warning: possible allergy conflict with '{patient['allergies']}'."
        return jsonify({"message": msg, "id": cur.lastrowid, "allergy_alert": conflict}), 201

    rows = db.execute(
        """SELECT rx.*, u.full_name AS prescribed_by_name
           FROM prescriptions rx LEFT JOIN users u ON u.id = rx.prescribed_by
           WHERE rx.patient_id = ? ORDER BY rx.created_at DESC, rx.id DESC LIMIT 50""",
        (patient_id,),
    ).fetchall()
    return jsonify({"prescriptions": [dict(r) for r in rows]})


@bp.route("/prescriptions/<int:rx_id>", methods=["PATCH"])
@roles_required("admin", "doctor")
def update_prescription(rx_id):
    status = _str(_json_body(), "status")
    if status not in constants.PRESCRIPTION_STATUSES:
        return jsonify({"error": "Invalid prescription status."}), 400
    db = get_db()
    rx = db.execute("SELECT * FROM prescriptions WHERE id = ?", (rx_id,)).fetchone()
    if not rx:
        return jsonify({"error": "Prescription not found."}), 404
    db.execute("UPDATE prescriptions SET status = ? WHERE id = ?", (status, rx_id))
    log_action("rx_status", "prescription", rx_id, f"Updated prescription {rx['medication_name']} to '{status}'.")
    db.commit()
    return jsonify({"message": f"Prescription marked {status}."})


@bp.route("/admissions/<int:admission_id>/discharge-summary", methods=["GET"])
@auth_required
def discharge_summary(admission_id):
    db = get_db()
    adm = db.execute(
        """SELECT a.*, p.mrn, p.full_name, p.age, p.gender, p.blood_group, p.allergies, p.phone, p.emergency_contact,
                  b.bed_code, b.bed_type, w.name AS ward_name, w.code AS ward_code, w.daily_rate
           FROM admissions a
           JOIN patients p ON p.id = a.patient_id
           JOIN beds b ON b.id = a.bed_id
           JOIN wards w ON w.id = b.ward_id
           WHERE a.id = ?""",
        (admission_id,),
    ).fetchone()
    if not adm:
        return jsonify({"error": "Admission not found."}), 404

    vitals = [dict(r) for r in db.execute(
        "SELECT * FROM vitals WHERE patient_id = ? ORDER BY recorded_at DESC LIMIT 5", (adm["patient_id"],)
    ).fetchall()]
    prescriptions = [dict(r) for r in db.execute(
        "SELECT * FROM prescriptions WHERE patient_id = ? ORDER BY created_at DESC LIMIT 20", (adm["patient_id"],)
    ).fetchall()]
    bed_days = _compute_bed_days(adm["admitted_at"], adm["discharged_at"])
    est_bed_charges = round(bed_days * float(adm["daily_rate"] or 0), 2)

    return jsonify({
        "summary": {
            "admission": dict(adm),
            "bed_days": bed_days,
            "estimated_bed_charges": est_bed_charges,
            "latest_vitals": vitals,
            "prescriptions": prescriptions,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    })


# ---------------------------------------------------------------------------
# PRD 4.1 — OPD Appointment Scheduling
# ---------------------------------------------------------------------------
@bp.route("/appointments", methods=["GET", "POST"])
@auth_required
def appointments():
    db = get_db()
    if request.method == "POST":
        data = _json_body()
        patient_id = _int_or_none(data.get("patient_id"))
        doctor_id = _int_or_none(data.get("doctor_id"))
        appt_date = _str(data, "appointment_date")
        time_slot = _str(data, "time_slot")
        visit_type = _str(data, "visit_type", "in_person")
        reason = _str(data, "reason")

        if not patient_id or not doctor_id or not appt_date or not time_slot or not reason:
            return jsonify({"error": "Patient, doctor, date, time slot, and reason are required."}), 400
        if visit_type not in constants.VISIT_TYPE_VALUES:
            visit_type = "in_person"

        patient = db.execute("SELECT id, full_name, mrn FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if not patient:
            return jsonify({"error": "Selected patient does not exist."}), 400
        doctor = db.execute("SELECT id, full_name FROM users WHERE id = ? AND role = 'doctor' AND is_active = 1", (doctor_id,)).fetchone()
        if not doctor:
            return jsonify({"error": "Selected doctor does not exist or is inactive."}), 400

        # Double-booking guard
        clash = db.execute(
            """SELECT 1 FROM appointments
               WHERE doctor_id = ? AND appointment_date = ? AND time_slot = ? AND status != 'cancelled'""",
            (doctor_id, appt_date, time_slot),
        ).fetchone()
        if clash:
            return jsonify({"error": f"{doctor['full_name']} already has an appointment at {appt_date} {time_slot}."}), 409

        cur = db.execute(
            """INSERT INTO appointments (patient_id, doctor_id, appointment_date, time_slot, visit_type, reason, status, created_by)
               VALUES (?, ?, ?, ?, ?, ?, 'scheduled', ?)""",
            (patient_id, doctor_id, appt_date, time_slot, visit_type, reason, g.user["id"]),
        )
        log_action("appointment_create", "appointment", cur.lastrowid, f"Booked {patient['full_name']} with {doctor['full_name']} on {appt_date} {time_slot}.")
        db.commit()
        return jsonify({"message": f"Appointment booked with {doctor['full_name']} for {appt_date} {time_slot}.", "id": cur.lastrowid}), 201

    date_filter = request.args.get("date", "").strip()
    doctor_filter = _int_or_none(request.args.get("doctor_id"))
    status_filter = request.args.get("status", "all").strip()
    sql = """
        SELECT ap.*, p.full_name AS patient_name, p.mrn, u.full_name AS doctor_name
        FROM appointments ap
        JOIN patients p ON p.id = ap.patient_id
        JOIN users u ON u.id = ap.doctor_id
        WHERE 1=1
    """
    params = []
    if date_filter:
        sql += " AND ap.appointment_date = ?"
        params.append(date_filter)
    if doctor_filter:
        sql += " AND ap.doctor_id = ?"
        params.append(doctor_filter)
    if status_filter and status_filter != "all":
        sql += " AND ap.status = ?"
        params.append(status_filter)
    sql += " ORDER BY ap.appointment_date DESC, ap.time_slot ASC"
    rows = [dict(r) for r in db.execute(sql, params).fetchall()]
    patients_list = [dict(r) for r in db.execute("SELECT id, mrn, full_name FROM patients ORDER BY full_name").fetchall()]
    doctors_list = [dict(r) for r in db.execute("SELECT id, username, full_name FROM users WHERE role = 'doctor' AND is_active = 1 ORDER BY full_name").fetchall()]
    return jsonify({"appointments": rows, "patients": patients_list, "doctors": doctors_list})


@bp.route("/appointments/<int:appt_id>", methods=["PATCH"])
@auth_required
def update_appointment(appt_id):
    status = _str(_json_body(), "status")
    if status not in constants.APPOINTMENT_STATUS_VALUES:
        return jsonify({"error": "Invalid appointment status."}), 400
    db = get_db()
    ap = db.execute("SELECT * FROM appointments WHERE id = ?", (appt_id,)).fetchone()
    if not ap:
        return jsonify({"error": "Appointment not found."}), 404
    db.execute("UPDATE appointments SET status = ? WHERE id = ?", (status, appt_id))
    log_action("appointment_status", "appointment", appt_id, f"Updated appointment #{appt_id} to '{status}'.")
    db.commit()
    return jsonify({"message": f"Appointment marked {status.replace('_', ' ')}."})


# ---------------------------------------------------------------------------
# PRD 4.5 — Automated Bed Charge Capture & Billing
# ---------------------------------------------------------------------------
@bp.route("/billing/invoices", methods=["GET", "POST"])
@auth_required
def invoices():
    db = get_db()
    if request.method == "POST":
        data = _json_body()
        admission_id = _int_or_none(data.get("admission_id"))
        patient_id = _int_or_none(data.get("patient_id"))
        extra_charges = max(0.0, _float_or_none(data.get("extra_charges")) or 0.0)
        discount = max(0.0, _float_or_none(data.get("discount")) or 0.0)
        payment_mode = _str(data, "payment_mode", "cash")
        notes = _str(data, "notes")
        if payment_mode not in constants.PAYMENT_MODE_VALUES:
            payment_mode = "cash"

        bed_days = 1
        daily_rate = max(0.0, _float_or_none(data.get("daily_rate")) or 0.0)
        if admission_id:
            adm = db.execute(
                """SELECT a.*, w.daily_rate AS ward_rate
                   FROM admissions a
                   JOIN beds b ON b.id = a.bed_id
                   JOIN wards w ON w.id = b.ward_id
                   WHERE a.id = ?""",
                (admission_id,),
            ).fetchone()
            if not adm:
                return jsonify({"error": "Admission not found."}), 404
            patient_id = adm["patient_id"]
            bed_days = _compute_bed_days(adm["admitted_at"], adm["discharged_at"])
            daily_rate = float(adm["ward_rate"] or 0)

        if not patient_id or not db.execute("SELECT 1 FROM patients WHERE id = ?", (patient_id,)).fetchone():
            return jsonify({"error": "Select a valid patient or admission."}), 400

        bed_charges = round(bed_days * daily_rate, 2)
        total_amount = round(max(0.0, bed_charges + extra_charges - discount), 2)
        inv_num = _generate_code(db, "invoices", "invoice_number", "INV-", 1001)

        cur = db.execute(
            """INSERT INTO invoices
               (invoice_number, patient_id, admission_id, bed_days, daily_rate, bed_charges, extra_charges, discount, total_amount, paid_amount, payment_status, payment_mode, notes, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 'unpaid', ?, ?, ?)""",
            (inv_num, patient_id, admission_id, bed_days, daily_rate, bed_charges, extra_charges, discount, total_amount, payment_mode, notes, g.user["id"]),
        )
        log_action("invoice_create", "invoice", cur.lastrowid, f"Generated invoice {inv_num} totaling {total_amount:.2f}.")
        db.commit()
        return jsonify({"message": f"Invoice {inv_num} generated ({total_amount:.2f}).", "id": cur.lastrowid, "invoice_number": inv_num}), 201

    rows = [dict(r) for r in db.execute(
        """SELECT inv.*, p.full_name AS patient_name, p.mrn, b.bed_code, w.code AS ward_code
           FROM invoices inv
           JOIN patients p ON p.id = inv.patient_id
           LEFT JOIN admissions a ON a.id = inv.admission_id
           LEFT JOIN beds b ON b.id = a.bed_id
           LEFT JOIN wards w ON w.id = b.ward_id
           ORDER BY inv.created_at DESC, inv.id DESC"""
    ).fetchall()]
    admissions_list = [dict(r) for r in db.execute(
        """SELECT a.id, a.patient_id, a.status, a.admitted_at, a.discharged_at,
                  p.full_name AS patient_name, p.mrn, b.bed_code, w.code AS ward_code, w.daily_rate
           FROM admissions a
           JOIN patients p ON p.id = a.patient_id
           JOIN beds b ON b.id = a.bed_id
           JOIN wards w ON w.id = b.ward_id
           ORDER BY a.admitted_at DESC LIMIT 50"""
    ).fetchall()]
    totals = {
        "total_billed": round(sum(float(r["total_amount"]) for r in rows), 2),
        "total_collected": round(sum(float(r["paid_amount"]) for r in rows), 2),
        "total_outstanding": round(sum(max(0.0, float(r["total_amount"]) - float(r["paid_amount"])) for r in rows), 2),
    }
    return jsonify({"invoices": rows, "admissions": admissions_list, "totals": totals})


@bp.route("/billing/invoices/<int:invoice_id>/pay", methods=["POST"])
@auth_required
def pay_invoice(invoice_id):
    data = _json_body()
    amount = _float_or_none(data.get("amount"))
    mode = _str(data, "payment_mode", "cash")
    if mode not in constants.PAYMENT_MODE_VALUES:
        mode = "cash"
    if amount is None or amount <= 0:
        return jsonify({"error": "Payment amount must be greater than 0."}), 400

    db = get_db()
    inv = db.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    if not inv:
        return jsonify({"error": "Invoice not found."}), 404

    new_paid = round(min(float(inv["total_amount"]), float(inv["paid_amount"]) + amount), 2)
    status = "paid" if new_paid >= float(inv["total_amount"]) else "partial"
    db.execute(
        "UPDATE invoices SET paid_amount = ?, payment_status = ?, payment_mode = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
        (new_paid, status, mode, invoice_id),
    )
    log_action("invoice_payment", "invoice", invoice_id, f"Recorded payment {amount:.2f} ({mode}) on {inv['invoice_number']} -> {status}.")
    db.commit()
    return jsonify({"message": f"Payment recorded on {inv['invoice_number']} ({status})."})


@bp.route("/billing/export.csv", methods=["GET"])
@auth_required
def export_billing_csv():
    db = get_db()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Invoice #", "MRN", "Patient", "Bed Days", "Daily Rate", "Bed Charges", "Extra", "Discount", "Total", "Paid", "Status", "Mode", "Created At"])
    for r in db.execute(
        """SELECT inv.invoice_number, p.mrn, p.full_name, inv.bed_days, inv.daily_rate, inv.bed_charges,
                  inv.extra_charges, inv.discount, inv.total_amount, inv.paid_amount, inv.payment_status, inv.payment_mode, inv.created_at
           FROM invoices inv JOIN patients p ON p.id = inv.patient_id
           ORDER BY inv.created_at DESC"""
    ).fetchall():
        writer.writerow([_csv_safe(v) for v in r])
    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="hbms_billing.csv"'},
    )


# ---------------------------------------------------------------------------
# PRD 4.7 — Biomedical Equipment Maintenance Scheduling
# ---------------------------------------------------------------------------
@bp.route("/equipment", methods=["GET", "POST"])
@auth_required
def equipment():
    db = get_db()
    if request.method == "POST":
        if g.user["role"] not in ("admin", "doctor", "nurse"):
            return jsonify({"error": "You do not have permission to register equipment."}), 403
        data = _json_body()
        name = _str(data, "name")
        category = _str(data, "category", "other")
        serial = _str(data, "serial_number")
        ward_id = _int_or_none(data.get("ward_id"))
        bed_id = _int_or_none(data.get("bed_id"))
        next_pm = _str(data, "next_pm_date")
        amc_expiry = _str(data, "amc_expiry_date")
        vendor = _str(data, "vendor_name")
        if category not in constants.EQUIPMENT_CATEGORY_VALUES:
            category = "other"
        if not name:
            return jsonify({"error": "Equipment name is required."}), 400
        if ward_id is not None and not db.execute("SELECT 1 FROM wards WHERE id = ?", (ward_id,)).fetchone():
            return jsonify({"error": "Selected ward does not exist."}), 400

        tag = _str(data, "asset_tag").upper() or _generate_code(db, "equipment_assets", "asset_tag", "BIO-", 1001)
        try:
            cur = db.execute(
                """INSERT INTO equipment_assets
                   (asset_tag, name, category, serial_number, ward_id, bed_id, status, next_pm_date, amc_expiry_date, vendor_name)
                   VALUES (?, ?, ?, ?, ?, ?, 'operational', ?, ?, ?)""",
                (tag, name, category, serial, ward_id, bed_id, next_pm, amc_expiry, vendor),
            )
            log_action("equipment_create", "equipment", cur.lastrowid, f"Registered biomedical asset {tag} ({name}).")
            db.commit()
            return jsonify({"message": f"Asset {tag} registered.", "id": cur.lastrowid, "asset_tag": tag}), 201
        except sqlite3.IntegrityError:
            db.rollback()
            return jsonify({"error": f"Asset tag '{tag}' already exists."}), 409

    assets = [dict(r) for r in db.execute(
        """SELECT ea.*, w.code AS ward_code, w.name AS ward_name, b.bed_code,
                  (SELECT COUNT(*) FROM maintenance_tickets mt WHERE mt.asset_id = ea.id AND mt.status != 'resolved') AS open_tickets
           FROM equipment_assets ea
           LEFT JOIN wards w ON w.id = ea.ward_id
           LEFT JOIN beds b ON b.id = ea.bed_id
           ORDER BY ea.asset_tag"""
    ).fetchall()]
    tickets = [dict(r) for r in db.execute(
        """SELECT mt.*, ea.asset_tag, ea.name AS asset_name, u.full_name AS reported_by_name
           FROM maintenance_tickets mt
           JOIN equipment_assets ea ON ea.id = mt.asset_id
           LEFT JOIN users u ON u.id = mt.reported_by
           ORDER BY CASE mt.status WHEN 'open' THEN 1 WHEN 'in_progress' THEN 2 ELSE 3 END, mt.created_at DESC"""
    ).fetchall()]
    wards = [dict(r) for r in db.execute("SELECT id, code, name FROM wards ORDER BY code").fetchall()]
    beds = [dict(r) for r in db.execute("SELECT id, bed_code, ward_id FROM beds ORDER BY bed_code").fetchall()]
    return jsonify({"assets": assets, "tickets": tickets, "wards": wards, "beds": beds})


@bp.route("/equipment/<int:asset_id>", methods=["PATCH"])
@roles_required("admin", "doctor", "nurse")
def update_equipment(asset_id):
    data = _json_body()
    status = _str(data, "status")
    if status not in constants.EQUIPMENT_STATUS_VALUES:
        return jsonify({"error": "Invalid equipment status."}), 400
    db = get_db()
    asset = db.execute("SELECT * FROM equipment_assets WHERE id = ?", (asset_id,)).fetchone()
    if not asset:
        return jsonify({"error": "Asset not found."}), 404
    next_pm = _str(data, "next_pm_date", asset["next_pm_date"] or "")
    db.execute("UPDATE equipment_assets SET status = ?, next_pm_date = ? WHERE id = ?", (status, next_pm, asset_id))
    log_action("equipment_status", "equipment", asset_id, f"Asset {asset['asset_tag']} status -> '{status}'.")
    db.commit()
    return jsonify({"message": f"Asset {asset['asset_tag']} updated to {status.replace('_', ' ')}."})


@bp.route("/equipment/<int:asset_id>/tickets", methods=["POST"])
@auth_required
def create_ticket(asset_id):
    data = _json_body()
    issue = _str(data, "issue_description")
    priority = _str(data, "priority", "urgent")
    assigned_to = _str(data, "assigned_to")
    if priority not in constants.PRIORITY_VALUES:
        priority = "urgent"
    if not issue:
        return jsonify({"error": "Issue description is required."}), 400

    db = get_db()
    asset = db.execute("SELECT * FROM equipment_assets WHERE id = ?", (asset_id,)).fetchone()
    if not asset:
        return jsonify({"error": "Asset not found."}), 404

    cur = db.execute(
        """INSERT INTO maintenance_tickets (asset_id, issue_description, priority, assigned_to, status, reported_by)
           VALUES (?, ?, ?, ?, 'open', ?)""",
        (asset_id, issue, priority, assigned_to, g.user["id"]),
    )
    db.execute("UPDATE equipment_assets SET status = 'under_repair' WHERE id = ?", (asset_id,))
    log_action("ticket_create", "equipment", asset_id, f"Opened {priority} breakdown ticket on {asset['asset_tag']}: {issue}.")
    db.commit()
    return jsonify({"message": f"Ticket opened for {asset['asset_tag']}.", "id": cur.lastrowid}), 201


@bp.route("/tickets/<int:ticket_id>", methods=["PATCH"])
@roles_required("admin", "doctor", "nurse")
def update_ticket(ticket_id):
    data = _json_body()
    status = _str(data, "status")
    notes = _str(data, "resolution_notes")
    if status not in constants.TICKET_STATUSES:
        return jsonify({"error": "Invalid ticket status."}), 400

    db = get_db()
    ticket = db.execute(
        "SELECT mt.*, ea.asset_tag FROM maintenance_tickets mt JOIN equipment_assets ea ON ea.id = mt.asset_id WHERE mt.id = ?",
        (ticket_id,),
    ).fetchone()
    if not ticket:
        return jsonify({"error": "Ticket not found."}), 404

    resolved_clause = ", resolved_at = datetime('now', 'localtime')" if status == "resolved" else ""
    db.execute(
        f"UPDATE maintenance_tickets SET status = ?, resolution_notes = ?{resolved_clause} WHERE id = ?",
        (status, notes or ticket["resolution_notes"], ticket_id),
    )
    if status == "resolved":
        remaining = db.execute(
            "SELECT COUNT(*) AS c FROM maintenance_tickets WHERE asset_id = ? AND status != 'resolved'",
            (ticket["asset_id"],),
        ).fetchone()["c"]
        if remaining == 0:
            db.execute("UPDATE equipment_assets SET status = 'operational' WHERE id = ?", (ticket["asset_id"],))
    log_action("ticket_update", "equipment", ticket["asset_id"], f"Ticket #{ticket_id} ({ticket['asset_tag']}) -> '{status}'.")
    db.commit()
    return jsonify({"message": f"Ticket updated to {status.replace('_', ' ')}."})


@bp.route("/equipment/export.csv", methods=["GET"])
@auth_required
def export_equipment_csv():
    db = get_db()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Asset Tag", "Name", "Category", "Serial", "Ward", "Bed", "Status", "Next PM Date", "AMC Expiry", "Vendor"])
    for r in db.execute(
        """SELECT ea.asset_tag, ea.name, ea.category, ea.serial_number, COALESCE(w.code, ''), COALESCE(b.bed_code, ''),
                  ea.status, ea.next_pm_date, ea.amc_expiry_date, ea.vendor_name
           FROM equipment_assets ea
           LEFT JOIN wards w ON w.id = ea.ward_id
           LEFT JOIN beds b ON b.id = ea.bed_id
           ORDER BY ea.asset_tag"""
    ).fetchall():
        writer.writerow([_csv_safe(v) for v in r])
    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="hbms_equipment.csv"'},
    )
