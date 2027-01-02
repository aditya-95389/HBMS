import csv
import io
import sqlite3
from flask import Blueprint, Response, current_app, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash
from .. import constants
from ..audit_helper import log_action
from ..charts import build_donut_segments, build_trend_chart
from ..db import generate_mrn, get_db
from ..sample_data import load_sample_clinical_data
from ..security import auth_required, create_access_token, roles_required

bp = Blueprint("api", __name__)


def _json_body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def _str(data, key, default=""):
    val = data.get(key)
    return default if val is None else str(val).strip()


def _raw_str(data, key, default=""):
    val = data.get(key)
    return default if val is None else str(val)


def _int_or_none(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _csv_safe(value):
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return value
    s = str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _has_users():
    return get_db().execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"] > 0


def _fetch_doctors(db):
    return [
        dict(r)
        for r in db.execute(
            "SELECT id, username, full_name FROM users WHERE role = 'doctor' AND is_active = 1 ORDER BY full_name"
        ).fetchall()
    ]


# ---------------------------------------------------------------------------
# Public metadata & bootstrap
# ---------------------------------------------------------------------------
@bp.route("/meta", methods=["GET"])
def meta():
    return jsonify({
        "app_name": current_app.config["APP_NAME"],
        "app_short_name": current_app.config["APP_SHORT_NAME"],
        "app_tagline": current_app.config["APP_TAGLINE"],
        "needs_setup": not _has_users(),
        "constants": {
            "roles": list(constants.ROLES),
            "bed_types": [{"value": v, "label": l} for v, l in constants.BED_TYPES],
            "bed_statuses": [{"value": v, "label": l} for v, l in constants.BED_STATUSES],
            "manual_bed_statuses": [{"value": v, "label": l} for v, l in constants.MANUAL_BED_STATUSES],
            "priorities": [{"value": v, "label": l} for v, l in constants.PRIORITIES],
            "shifts": [{"value": v, "label": l} for v, l in constants.SHIFTS],
            "genders": list(constants.GENDERS),
            "blood_groups": list(constants.BLOOD_GROUPS),
            "visit_types": [{"value": v, "label": l} for v, l in constants.VISIT_TYPES],
            "appointment_statuses": [{"value": v, "label": l} for v, l in constants.APPOINTMENT_STATUSES],
            "prescription_routes": list(constants.PRESCRIPTION_ROUTES),
            "payment_modes": [{"value": v, "label": l} for v, l in constants.PAYMENT_MODES],
            "equipment_categories": [{"value": v, "label": l} for v, l in constants.EQUIPMENT_CATEGORIES],
            "equipment_statuses": [{"value": v, "label": l} for v, l in constants.EQUIPMENT_STATUSES],
        },
    })


@bp.route("/setup", methods=["POST"])
def setup():
    if _has_users():
        return jsonify({"error": "Initial setup has already been completed."}), 409
    data = _json_body()
    username = _str(data, "username").lower()
    full_name = _str(data, "full_name")
    password = _raw_str(data, "password")
    if not username or not full_name:
        return jsonify({"error": "Username and full name are required."}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters long."}), 400

    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO users (username, full_name, password_hash, role) VALUES (?, ?, ?, 'admin')",
            (username, full_name, generate_password_hash(password)),
        )
        log_action("initial_setup", "user", cur.lastrowid, f"Created initial admin account '{username}'.", user_id=cur.lastrowid)
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return jsonify({"error": "An administrator account was already created."}), 409

    token = create_access_token(cur.lastrowid, "admin")
    return jsonify({
        "message": "Administrator account created.",
        "token": token,
        "user": {"id": cur.lastrowid, "username": username, "full_name": full_name, "role": "admin"},
    }), 201


@bp.route("/auth/login", methods=["POST"])
def login():
    data = _json_body()
    username = _str(data, "username").lower()
    password = _raw_str(data, "password")
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if not user or not user["is_active"] or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid username or password, or account is inactive."}), 401

    log_action("login", "user", user["id"], f"User '{user['username']}' ({user['role']}) signed in.", user_id=user["id"])
    db.commit()
    token = create_access_token(user["id"], user["role"])
    return jsonify({
        "token": token,
        "user": {
            "id": user["id"],
            "username": user["username"],
            "full_name": user["full_name"],
            "role": user["role"],
        },
    })


@bp.route("/auth/me", methods=["GET"])
@auth_required
def me():
    return jsonify({"user": dict(g.user)})


@bp.route("/auth/logout", methods=["POST"])
@auth_required
def logout():
    log_action("logout", "user", g.user["id"], f"User '{g.user['username']}' signed out.")
    get_db().commit()
    return jsonify({"message": "Signed out."})


@bp.route("/auth/change-password", methods=["POST"])
@auth_required
def change_password():
    data = _json_body()
    current_password = _raw_str(data, "current_password")
    new_password = _raw_str(data, "new_password")
    if len(new_password) < 8:
        return jsonify({"error": "New password must be at least 8 characters long."}), 400
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (g.user["id"],)).fetchone()
    if not user or not check_password_hash(user["password_hash"], current_password):
        return jsonify({"error": "Current password is incorrect."}), 401
    db.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new_password), g.user["id"]),
    )
    log_action("password_change", "user", g.user["id"], f"User '{g.user['username']}' changed their password.")
    db.commit()
    return jsonify({"message": "Your password has been updated."})


@bp.route("/doctors", methods=["GET"])
@auth_required
def list_doctors():
    return jsonify({"doctors": _fetch_doctors(get_db())})


# ---------------------------------------------------------------------------
# Dashboard & Beds
# ---------------------------------------------------------------------------
def _fetch_beds(ward_code=None, status=None, bed_type=None, query=None):
    sql = """
        SELECT b.id, b.bed_code, b.bed_type, b.status, b.notes, b.updated_at,
               w.id AS ward_id, w.name AS ward_name, w.code AS ward_code, w.floor,
               a.id AS admission_id, a.diagnosis, a.attending_doctor, a.priority, a.admitted_at,
               p.id AS patient_id, p.mrn, p.full_name AS patient_name, p.age, p.gender, p.allergies
        FROM beds b
        JOIN wards w ON w.id = b.ward_id
        LEFT JOIN admissions a ON a.bed_id = b.id AND a.status = 'active'
        LEFT JOIN patients p ON p.id = a.patient_id
        WHERE 1=1
    """
    params = []
    if ward_code and ward_code != "all":
        sql += " AND w.code = ?"
        params.append(ward_code)
    if status and status != "all":
        sql += " AND b.status = ?"
        params.append(status)
    if bed_type and bed_type != "all":
        sql += " AND b.bed_type = ?"
        params.append(bed_type)
    if query:
        like = f"%{query}%"
        sql += " AND (b.bed_code LIKE ? OR p.full_name LIKE ? OR p.mrn LIKE ? OR a.diagnosis LIKE ? OR w.name LIKE ?)"
        params.extend([like, like, like, like, like])
    sql += " ORDER BY w.code, b.bed_code"
    return [dict(r) for r in get_db().execute(sql, params).fetchall()]


@bp.route("/dashboard", methods=["GET"])
@auth_required
def dashboard():
    db = get_db()
    wards = [dict(r) for r in db.execute("SELECT * FROM wards ORDER BY code").fetchall()]
    beds = _fetch_beds()
    patients = [dict(r) for r in db.execute("SELECT id, mrn, full_name, age, gender FROM patients ORDER BY full_name").fetchall()]

    counts = {"total": len(beds), "available": 0, "occupied": 0, "cleaning": 0, "maintenance": 0, "reserved": 0}
    for b in beds:
        counts[b["status"]] += 1
    occupancy_pct = round((counts["occupied"] / counts["total"]) * 100, 1) if counts["total"] else 0.0
    waitlist_count = db.execute("SELECT COUNT(*) AS c FROM waitlist WHERE status = 'waiting'").fetchone()["c"]

    wards_grouped = []
    for w in wards:
        wb = [b for b in beds if b["ward_id"] == w["id"]]
        w_occ = sum(1 for b in wb if b["status"] == "occupied")
        w_avail = sum(1 for b in wb if b["status"] == "available")
        w_clean = sum(1 for b in wb if b["status"] == "cleaning")
        w_other = len(wb) - w_occ - w_avail - w_clean
        denom = len(wb) or 1
        wards_grouped.append({
            "ward": w,
            "beds": wb,
            "occupied": w_occ,
            "available": w_avail,
            "cleaning": w_clean,
            "other": w_other,
            "total": len(wb),
            "occ_pct": round((w_occ / denom) * 100, 1) if wb else 0.0,
            "avail_pct": round((w_avail / denom) * 100, 1) if wb else 0.0,
            "clean_pct": round((w_clean / denom) * 100, 1) if wb else 0.0,
            "other_pct": round((w_other / denom) * 100, 1) if wb else 0.0,
        })

    donut_segments, donut_circumference = build_donut_segments(counts)
    return jsonify({
        "wards": wards,
        "wards_grouped": wards_grouped,
        "beds": beds,
        "available_beds": [b for b in beds if b["status"] in ("available", "reserved")],
        "patients": patients,
        "doctors": _fetch_doctors(db),
        "counts": counts,
        "occupancy_pct": occupancy_pct,
        "waitlist_count": waitlist_count,
        "donut_segments": donut_segments,
        "donut_circumference": donut_circumference,
    })


@bp.route("/beds", methods=["GET"])
@auth_required
def list_beds():
    return jsonify({
        "beds": _fetch_beds(
            request.args.get("ward", "all").strip(),
            request.args.get("status", "all").strip(),
            request.args.get("type", "all").strip(),
            request.args.get("q", "").strip(),
        )
    })


@bp.route("/beds/<int:bed_id>/status", methods=["PATCH", "POST"])
@roles_required("admin", "doctor", "nurse")
def update_bed_status(bed_id):
    data = _json_body()
    new_status = _str(data, "status")
    notes = _str(data, "notes")
    if new_status not in constants.MANUAL_BED_STATUS_VALUES:
        return jsonify({"error": "Invalid bed status requested."}), 400

    db = get_db()
    bed = db.execute("SELECT * FROM beds WHERE id = ?", (bed_id,)).fetchone()
    if not bed:
        return jsonify({"error": "Bed not found."}), 404
    if bed["status"] == "occupied":
        return jsonify({"error": f"{bed['bed_code']} is occupied. Discharge or transfer first."}), 409

    old_status = bed["status"]
    db.execute(
        "UPDATE beds SET status = ?, notes = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
        (new_status, notes if notes != "" else bed["notes"], bed_id),
    )
    log_action("bed_status", "bed", bed_id, f"Bed {bed['bed_code']} changed from '{old_status}' to '{new_status}'.")
    db.commit()
    return jsonify({"message": f"Bed {bed['bed_code']} updated to {new_status.title()}."})


# ---------------------------------------------------------------------------
# Patients & Admissions
# ---------------------------------------------------------------------------
@bp.route("/patients", methods=["GET", "POST"])
@auth_required
def patients():
    db = get_db()
    if request.method == "POST":
        data = _json_body()
        full_name = _str(data, "full_name")
        age = _int_or_none(data.get("age"))
        if age is None or not (0 <= age <= 130):
            return jsonify({"error": "Please enter a valid age (0–130)."}), 400
        gender = _str(data, "gender", "Other")
        if gender not in constants.GENDERS:
            gender = "Other"
        phone = _str(data, "phone")
        blood_group = _str(data, "blood_group", "Unknown")
        if blood_group not in constants.BLOOD_GROUPS:
            blood_group = "Unknown"
        emergency_contact = _str(data, "emergency_contact")
        allergies = _str(data, "allergies") or "None"

        if not full_name:
            return jsonify({"error": "Valid patient name and age (0–130) are required."}), 400

        mrn = generate_mrn(db)
        cur = db.execute(
            """INSERT INTO patients (mrn, full_name, age, gender, phone, blood_group, emergency_contact, allergies)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (mrn, full_name, age, gender, phone, blood_group, emergency_contact, allergies),
        )
        log_action("patient_register", "patient", cur.lastrowid, f"Registered patient {full_name} ({mrn}).")
        db.commit()
        return jsonify({"message": f"Patient {full_name} registered ({mrn}).", "id": cur.lastrowid, "mrn": mrn}), 201

    q = request.args.get("q", "").strip()
    sql = """
        SELECT p.*, b.bed_code AS active_bed, w.code AS active_ward,
               a.id AS active_admission_id, a.priority AS active_priority
        FROM patients p
        LEFT JOIN admissions a ON a.patient_id = p.id AND a.status = 'active'
        LEFT JOIN beds b ON b.id = a.bed_id
        LEFT JOIN wards w ON w.id = b.ward_id
        WHERE 1=1
    """
    params = []
    if q:
        like = f"%{q}%"
        sql += " AND (p.full_name LIKE ? OR p.mrn LIKE ? OR p.phone LIKE ?)"
        params.extend([like, like, like])
    sql += " ORDER BY p.id DESC"
    return jsonify({"patients": [dict(r) for r in db.execute(sql, params).fetchall()]})


@bp.route("/patients/<int:patient_id>", methods=["GET"])
@auth_required
def patient_detail(patient_id):
    db = get_db()
    patient = db.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if not patient:
        return jsonify({"error": "Patient record not found."}), 404
    history = db.execute(
        """SELECT a.*, b.bed_code, w.name AS ward_name, w.code AS ward_code, u.full_name AS admitted_by_name
           FROM admissions a
           JOIN beds b ON b.id = a.bed_id
           JOIN wards w ON w.id = b.ward_id
           LEFT JOIN users u ON u.id = a.created_by
           WHERE a.patient_id = ?
           ORDER BY a.admitted_at DESC""",
        (patient_id,),
    ).fetchall()
    waitlist_items = db.execute(
        """SELECT wl.*, w.name AS ward_name
           FROM waitlist wl
           LEFT JOIN wards w ON w.id = wl.preferred_ward_id
           WHERE wl.patient_id = ?
           ORDER BY wl.created_at DESC""",
        (patient_id,),
    ).fetchall()
    return jsonify({
        "patient": dict(patient),
        "history": [dict(r) for r in history],
        "waitlist_items": [dict(r) for r in waitlist_items],
    })


@bp.route("/admissions", methods=["POST"])
@roles_required("admin", "doctor", "nurse", "receptionist")
def new_admission():
    db = get_db()
    data = _json_body()
    bed_id = _int_or_none(data.get("bed_id"))
    patient_id = _int_or_none(data.get("patient_id"))
    new_patient_name = _str(data, "new_patient_name")
    diagnosis = _str(data, "diagnosis")
    attending_doctor = _str(data, "attending_doctor")
    priority = _str(data, "priority", "routine")
    if priority not in constants.PRIORITY_VALUES:
        priority = "routine"

    if not bed_id or not diagnosis or not attending_doctor:
        return jsonify({"error": "Bed, diagnosis, and attending doctor are required."}), 400

    bed = db.execute("SELECT * FROM beds WHERE id = ?", (bed_id,)).fetchone()
    if not bed or bed["status"] not in ("available", "reserved"):
        return jsonify({"error": "Selected bed is not available for admission."}), 409

    if not patient_id and new_patient_name:
        parsed_age = _int_or_none(data.get("new_patient_age"))
        age = max(0, min(parsed_age if parsed_age is not None else 0, 130))
        gender = _str(data, "new_patient_gender", "Other")
        if gender not in constants.GENDERS:
            gender = "Other"
        mrn = generate_mrn(db)
        cur_p = db.execute(
            "INSERT INTO patients (mrn, full_name, age, gender, phone, allergies) VALUES (?, ?, ?, ?, ?, 'None')",
            (mrn, new_patient_name, age, gender, _str(data, "new_patient_phone")),
        )
        patient_id = cur_p.lastrowid
        log_action("patient_register", "patient", patient_id, f"Registered patient {new_patient_name} ({mrn}) during admission.")

    patient = db.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if not patient:
        return jsonify({"error": "Select an existing patient or provide a new patient name."}), 400

    if db.execute("SELECT 1 FROM admissions WHERE patient_id = ? AND status = 'active'", (patient_id,)).fetchone():
        return jsonify({"error": f"{patient['full_name']} already has an active admission."}), 409

    cur = db.execute(
        """INSERT INTO admissions (patient_id, bed_id, diagnosis, attending_doctor, priority, status, created_by)
           VALUES (?, ?, ?, ?, ?, 'active', ?)""",
        (patient_id, bed_id, diagnosis, attending_doctor, priority, g.user["id"]),
    )
    db.execute("UPDATE beds SET status = 'occupied', updated_at = datetime('now', 'localtime') WHERE id = ?", (bed_id,))
    db.execute(
        "UPDATE waitlist SET status = 'assigned', resolved_at = datetime('now', 'localtime') WHERE patient_id = ? AND status = 'waiting'",
        (patient_id,),
    )
    log_action("admit", "admission", cur.lastrowid, f"Admitted {patient['full_name']} ({patient['mrn']}) to {bed['bed_code']} [{priority}] — {diagnosis}.")
    db.commit()
    return jsonify({"message": f"{patient['full_name']} admitted to {bed['bed_code']}.", "id": cur.lastrowid}), 201


@bp.route("/admissions/<int:admission_id>/transfer", methods=["POST"])
@roles_required("admin", "doctor", "nurse")
def transfer_admission(admission_id):
    db = get_db()
    data = _json_body()
    target_bed_id = _int_or_none(data.get("target_bed_id"))
    reason = _str(data, "reason")

    adm = db.execute(
        """SELECT a.*, b.bed_code AS old_bed_code, p.full_name, p.mrn
           FROM admissions a
           JOIN beds b ON b.id = a.bed_id
           JOIN patients p ON p.id = a.patient_id
           WHERE a.id = ? AND a.status = 'active'""",
        (admission_id,),
    ).fetchone()
    if not adm:
        return jsonify({"error": "Active admission not found."}), 404

    new_bed = db.execute("SELECT * FROM beds WHERE id = ?", (target_bed_id,)).fetchone()
    if not new_bed or new_bed["status"] != "available":
        return jsonify({"error": "Target bed must be currently available."}), 409

    db.execute(
        "UPDATE admissions SET status = 'transferred', discharged_at = datetime('now', 'localtime'), discharge_notes = ? WHERE id = ?",
        (f"Transferred to {new_bed['bed_code']}. {reason}".strip(), admission_id),
    )
    db.execute("UPDATE beds SET status = 'cleaning', updated_at = datetime('now', 'localtime') WHERE id = ?", (adm["bed_id"],))
    cur = db.execute(
        """INSERT INTO admissions (patient_id, bed_id, diagnosis, attending_doctor, priority, status, created_by)
           VALUES (?, ?, ?, ?, ?, 'active', ?)""",
        (adm["patient_id"], target_bed_id, adm["diagnosis"], adm["attending_doctor"], adm["priority"], g.user["id"]),
    )
    db.execute("UPDATE beds SET status = 'occupied', updated_at = datetime('now', 'localtime') WHERE id = ?", (target_bed_id,))
    log_action("transfer", "admission", cur.lastrowid, f"Transferred {adm['full_name']} ({adm['mrn']}) from {adm['old_bed_code']} (now cleaning) to {new_bed['bed_code']}.")
    db.commit()
    return jsonify({"message": f"Transferred {adm['full_name']} from {adm['old_bed_code']} to {new_bed['bed_code']}."})


@bp.route("/admissions/<int:admission_id>/discharge", methods=["POST"])
@roles_required("admin", "doctor", "nurse")
def discharge_admission(admission_id):
    db = get_db()
    notes = _str(_json_body(), "discharge_notes")
    adm = db.execute(
        """SELECT a.*, b.bed_code, p.full_name, p.mrn
           FROM admissions a
           JOIN beds b ON b.id = a.bed_id
           JOIN patients p ON p.id = a.patient_id
           WHERE a.id = ? AND a.status = 'active'""",
        (admission_id,),
    ).fetchone()
    if not adm:
        return jsonify({"error": "Active admission not found."}), 404

    db.execute(
        "UPDATE admissions SET status = 'discharged', discharged_at = datetime('now', 'localtime'), discharge_notes = ? WHERE id = ?",
        (notes, admission_id),
    )
    db.execute("UPDATE beds SET status = 'cleaning', updated_at = datetime('now', 'localtime') WHERE id = ?", (adm["bed_id"],))
    log_action("discharge", "admission", admission_id, f"Discharged {adm['full_name']} ({adm['mrn']}) from {adm['bed_code']} -> status set to cleaning.")
    db.commit()
    return jsonify({"message": f"{adm['full_name']} discharged. {adm['bed_code']} marked for cleaning."})


# ---------------------------------------------------------------------------
# Waitlist
# ---------------------------------------------------------------------------
@bp.route("/waitlist", methods=["GET", "POST"])
@auth_required
def waitlist():
    db = get_db()
    if request.method == "POST":
        data = _json_body()
        patient_id = _int_or_none(data.get("patient_id"))
        new_patient_name = _str(data, "new_patient_name")
        raw_ward_id = data.get("preferred_ward_id")
        preferred_ward_id = _int_or_none(raw_ward_id)
        if raw_ward_id not in (None, "") and preferred_ward_id is None:
            return jsonify({"error": "Invalid preferred ward ID."}), 400
        required_bed_type = _str(data, "required_bed_type", "standard")
        if required_bed_type not in constants.BED_TYPE_VALUES:
            required_bed_type = "standard"
        priority = _str(data, "priority", "routine")
        reason = _str(data, "reason")

        if priority not in constants.PRIORITY_VALUES:
            priority = "routine"
        if not reason:
            return jsonify({"error": "Clinical reason is required."}), 400
        if preferred_ward_id is not None and not db.execute("SELECT 1 FROM wards WHERE id = ?", (preferred_ward_id,)).fetchone():
            return jsonify({"error": "Selected preferred ward does not exist."}), 400

        if not patient_id and new_patient_name:
            parsed_age = _int_or_none(data.get("new_patient_age"))
            age = max(0, min(parsed_age if parsed_age is not None else 0, 130))
            gender = _str(data, "new_patient_gender", "Other")
            if gender not in constants.GENDERS:
                gender = "Other"
            mrn = generate_mrn(db)
            cur_p = db.execute(
                "INSERT INTO patients (mrn, full_name, age, gender, allergies) VALUES (?, ?, ?, ?, 'None')",
                (mrn, new_patient_name, age, gender),
            )
            patient_id = cur_p.lastrowid

        patient = db.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if not patient:
            return jsonify({"error": "Select an existing patient or provide a new patient name."}), 400

        cur = db.execute(
            """INSERT INTO waitlist (patient_id, preferred_ward_id, required_bed_type, priority, reason, status)
               VALUES (?, ?, ?, ?, ?, 'waiting')""",
            (patient_id, preferred_ward_id, required_bed_type, priority, reason),
        )
        log_action("waitlist_add", "waitlist", cur.lastrowid, f"Added {patient['full_name']} ({patient['mrn']}) to waitlist [{priority}].")
        db.commit()
        return jsonify({"message": f"{patient['full_name']} added to triage waitlist.", "id": cur.lastrowid}), 201

    queue = db.execute(
        """SELECT wl.*, p.mrn, p.full_name, p.age, p.gender, p.allergies,
                  w.name AS ward_name, w.code AS ward_code
           FROM waitlist wl
           JOIN patients p ON p.id = wl.patient_id
           LEFT JOIN wards w ON w.id = wl.preferred_ward_id
           WHERE wl.status = 'waiting'
           ORDER BY CASE wl.priority WHEN 'critical' THEN 1 WHEN 'urgent' THEN 2 ELSE 3 END, wl.created_at ASC"""
    ).fetchall()
    resolved = db.execute(
        """SELECT wl.*, p.mrn, p.full_name, w.code AS ward_code
           FROM waitlist wl
           JOIN patients p ON p.id = wl.patient_id
           LEFT JOIN wards w ON w.id = wl.preferred_ward_id
           WHERE wl.status != 'waiting'
           ORDER BY wl.resolved_at DESC LIMIT 15"""
    ).fetchall()
    wards = db.execute("SELECT * FROM wards ORDER BY code").fetchall()
    patients_list = db.execute("SELECT id, mrn, full_name, age FROM patients ORDER BY full_name").fetchall()
    available_beds = db.execute(
        """SELECT b.id, b.bed_code, b.bed_type, w.code AS ward_code, w.name AS ward_name
           FROM beds b JOIN wards w ON w.id = b.ward_id
           WHERE b.status IN ('available', 'reserved')
           ORDER BY w.code, b.bed_code"""
    ).fetchall()
    return jsonify({
        "queue": [dict(r) for r in queue],
        "resolved": [dict(r) for r in resolved],
        "wards": [dict(r) for r in wards],
        "patients": [dict(r) for r in patients_list],
        "doctors": _fetch_doctors(db),
        "available_beds": [dict(r) for r in available_beds],
    })


@bp.route("/waitlist/<int:item_id>/assign", methods=["POST"])
@roles_required("admin", "doctor", "nurse", "receptionist")
def waitlist_assign(item_id):
    db = get_db()
    data = _json_body()
    bed_id = _int_or_none(data.get("bed_id"))
    attending_doctor = _str(data, "attending_doctor")
    if not bed_id or not attending_doctor:
        return jsonify({"error": "Bed and attending doctor are required."}), 400

    item = db.execute(
        "SELECT wl.*, p.full_name, p.mrn FROM waitlist wl JOIN patients p ON p.id = wl.patient_id WHERE wl.id = ? AND wl.status = 'waiting'",
        (item_id,),
    ).fetchone()
    if not item:
        return jsonify({"error": "Waitlist item not found or already resolved."}), 404

    if db.execute("SELECT 1 FROM admissions WHERE patient_id = ? AND status = 'active'", (item["patient_id"],)).fetchone():
        return jsonify({"error": f"{item['full_name']} already has an active admission."}), 409

    bed = db.execute("SELECT * FROM beds WHERE id = ?", (bed_id,)).fetchone()
    if not bed or bed["status"] not in ("available", "reserved"):
        return jsonify({"error": "Selected bed is not available."}), 409

    cur = db.execute(
        """INSERT INTO admissions (patient_id, bed_id, diagnosis, attending_doctor, priority, status, created_by)
           VALUES (?, ?, ?, ?, ?, 'active', ?)""",
        (item["patient_id"], bed_id, item["reason"], attending_doctor, item["priority"], g.user["id"]),
    )
    db.execute("UPDATE beds SET status = 'occupied', updated_at = datetime('now', 'localtime') WHERE id = ?", (bed_id,))
    db.execute("UPDATE waitlist SET status = 'assigned', resolved_at = datetime('now', 'localtime') WHERE id = ?", (item_id,))
    log_action("waitlist_assign", "admission", cur.lastrowid, f"Assigned waitlist patient {item['full_name']} ({item['mrn']}) to {bed['bed_code']}.")
    db.commit()
    return jsonify({"message": f"{item['full_name']} assigned to {bed['bed_code']}."})


@bp.route("/waitlist/<int:item_id>/cancel", methods=["POST"])
@roles_required("admin", "doctor", "nurse", "receptionist")
def waitlist_cancel(item_id):
    db = get_db()
    item = db.execute(
        "SELECT wl.*, p.full_name, p.mrn FROM waitlist wl JOIN patients p ON p.id = wl.patient_id WHERE wl.id = ?",
        (item_id,),
    ).fetchone()
    if not item:
        return jsonify({"error": "Waitlist item not found."}), 404
    db.execute("UPDATE waitlist SET status = 'cancelled', resolved_at = datetime('now', 'localtime') WHERE id = ?", (item_id,))
    log_action("waitlist_cancel", "waitlist", item_id, f"Cancelled waitlist entry for {item['full_name']} ({item['mrn']}).")
    db.commit()
    return jsonify({"message": f"Waitlist entry for {item['full_name']} cancelled."})


# ---------------------------------------------------------------------------
# Reports & CSV Exports
# ---------------------------------------------------------------------------
def _ward_summary(db):
    return db.execute(
        """SELECT w.id, w.code, w.name, w.floor, w.daily_rate,
                  COUNT(b.id) AS total_beds,
                  SUM(CASE WHEN b.status = 'occupied' THEN 1 ELSE 0 END) AS occupied,
                  SUM(CASE WHEN b.status = 'available' THEN 1 ELSE 0 END) AS available,
                  SUM(CASE WHEN b.status = 'cleaning' THEN 1 ELSE 0 END) AS cleaning,
                  SUM(CASE WHEN b.status = 'maintenance' THEN 1 ELSE 0 END) AS maintenance,
                  SUM(CASE WHEN b.status = 'reserved' THEN 1 ELSE 0 END) AS reserved
           FROM wards w LEFT JOIN beds b ON b.ward_id = w.id
           GROUP BY w.id ORDER BY w.code"""
    ).fetchall()


@bp.route("/reports", methods=["GET"])
@auth_required
def reports():
    db = get_db()
    ward_stats = []
    overall_counts = {"occupied": 0, "available": 0, "cleaning": 0, "reserved": 0, "maintenance": 0}
    for w in _ward_summary(db):
        total = w["total_beds"] or 0
        occ = w["occupied"] or 0
        pct = round((occ / total) * 100, 1) if total else 0.0
        ward_stats.append({**dict(w), "occupancy_pct": pct})
        for k in overall_counts:
            overall_counts[k] += (w[k] or 0)

    total_beds_all = sum(overall_counts.values())
    occupancy_pct = round((overall_counts["occupied"] / total_beds_all) * 100, 1) if total_beds_all else 0.0
    bed_types = [dict(r) for r in db.execute(
        """SELECT bed_type, COUNT(*) AS total,
                  SUM(CASE WHEN status = 'occupied' THEN 1 ELSE 0 END) AS occupied,
                  SUM(CASE WHEN status = 'available' THEN 1 ELSE 0 END) AS available
           FROM beds GROUP BY bed_type ORDER BY bed_type"""
    ).fetchall()]
    recent_discharges = [dict(r) for r in db.execute(
        """SELECT a.id, p.mrn, p.full_name, b.bed_code, w.code AS ward_code,
                  a.diagnosis, a.admitted_at, a.discharged_at, a.discharge_notes
           FROM admissions a
           JOIN patients p ON p.id = a.patient_id
           JOIN beds b ON b.id = a.bed_id
           JOIN wards w ON w.id = b.ward_id
           WHERE a.status = 'discharged'
           ORDER BY a.discharged_at DESC LIMIT 10"""
    ).fetchall()]
    daily_admissions = db.execute(
        """SELECT date(admitted_at) AS day, COUNT(*) AS count
           FROM admissions
           WHERE date(admitted_at) >= date('now', 'localtime', '-6 days')
           GROUP BY date(admitted_at) ORDER BY day ASC"""
    ).fetchall()

    donut_segments, _ = build_donut_segments(overall_counts)
    trend_chart = build_trend_chart(daily_admissions)
    return jsonify({
        "ward_stats": ward_stats,
        "bed_types": bed_types,
        "recent_discharges": recent_discharges,
        "overall_counts": overall_counts,
        "occupancy_pct": occupancy_pct,
        "donut_segments": donut_segments,
        "trend_chart": trend_chart,
    })


@bp.route("/reports/export/<dataset>.csv", methods=["GET"])
@auth_required
def export_csv(dataset):
    db = get_db()
    buf = io.StringIO()
    writer = csv.writer(buf)

    if dataset == "occupancy":
        writer.writerow(["Ward Code", "Ward Name", "Floor", "Total Beds", "Occupied", "Available", "Cleaning", "Maintenance", "Reserved", "Occupancy %"])
        for w in _ward_summary(db):
            total = w["total_beds"] or 0
            occ = w["occupied"] or 0
            pct = round((occ / total) * 100, 1) if total else 0.0
            writer.writerow([_csv_safe(v) for v in (w["code"], w["name"], w["floor"], total, occ, w["available"], w["cleaning"], w["maintenance"], w["reserved"], pct)])
        filename = "hbms_ward_occupancy.csv"
    elif dataset == "admissions":
        writer.writerow(["ID", "MRN", "Patient Name", "Bed", "Ward", "Diagnosis", "Doctor", "Priority", "Status", "Admitted At", "Discharged At", "Notes"])
        for r in db.execute(
            """SELECT a.id, p.mrn, p.full_name, b.bed_code, w.code, a.diagnosis, a.attending_doctor,
                      a.priority, a.status, a.admitted_at, a.discharged_at, a.discharge_notes
               FROM admissions a JOIN patients p ON p.id = a.patient_id
               JOIN beds b ON b.id = a.bed_id JOIN wards w ON w.id = b.ward_id
               ORDER BY a.admitted_at DESC"""
        ).fetchall():
            writer.writerow([_csv_safe(v) for v in r])
        filename = "hbms_admissions.csv"
    elif dataset == "waitlist":
        writer.writerow(["ID", "MRN", "Patient Name", "Preferred Ward", "Bed Type", "Priority", "Reason", "Status", "Created At", "Resolved At"])
        for r in db.execute(
            """SELECT wl.id, p.mrn, p.full_name, COALESCE(w.code, 'Any'), wl.required_bed_type,
                      wl.priority, wl.reason, wl.status, wl.created_at, wl.resolved_at
               FROM waitlist wl JOIN patients p ON p.id = wl.patient_id
               LEFT JOIN wards w ON w.id = wl.preferred_ward_id
               ORDER BY wl.created_at DESC"""
        ).fetchall():
            writer.writerow([_csv_safe(v) for v in r])
        filename = "hbms_waitlist.csv"
    elif dataset == "audit":
        if g.user["role"] != "admin":
            return jsonify({"error": "You do not have permission to perform this action."}), 403
        writer.writerow(["ID", "Timestamp", "User", "Action", "Entity Type", "Entity ID", "Details"])
        for r in db.execute(
            """SELECT al.id, al.created_at, COALESCE(u.username, 'system'), al.action,
                      al.entity_type, al.entity_id, al.details
               FROM audit_logs al LEFT JOIN users u ON u.id = al.user_id
               ORDER BY al.created_at DESC"""
        ).fetchall():
            writer.writerow([_csv_safe(v) for v in r])
        filename = "hbms_audit_log.csv"
    else:
        return jsonify({"error": "Unknown dataset."}), 404

    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Audit & Handover
# ---------------------------------------------------------------------------
@bp.route("/audit", methods=["GET"])
@roles_required("admin")
def audit_log():
    db = get_db()
    action_filter = request.args.get("action", "all").strip()
    q = request.args.get("q", "").strip()
    sql = """
        SELECT al.*, u.username, u.full_name, u.role
        FROM audit_logs al LEFT JOIN users u ON u.id = al.user_id WHERE 1=1
    """
    params = []
    if action_filter and action_filter != "all":
        sql += " AND al.action = ?"
        params.append(action_filter)
    if q:
        like = f"%{q}%"
        sql += " AND (al.details LIKE ? OR u.username LIKE ? OR u.full_name LIKE ?)"
        params.extend([like, like, like])
    sql += " ORDER BY al.created_at DESC, al.id DESC LIMIT 200"
    logs = [dict(r) for r in db.execute(sql, params).fetchall()]
    actions = [r["action"] for r in db.execute("SELECT DISTINCT action FROM audit_logs ORDER BY action").fetchall()]
    return jsonify({"logs": logs, "actions": actions})


@bp.route("/handover", methods=["GET", "POST"])
@auth_required
def handover():
    db = get_db()
    if request.method == "POST":
        if g.user["role"] == "admin":
            return jsonify({"error": "Admins have read-only access to shift handover notes."}), 403
        data = _json_body()
        raw_ward_id = data.get("ward_id")
        ward_id = _int_or_none(raw_ward_id)
        if raw_ward_id not in (None, "") and ward_id is None:
            return jsonify({"error": "Invalid ward ID."}), 400
        shift = _str(data, "shift", "morning")
        summary = _str(data, "summary")
        if shift not in constants.SHIFT_VALUES:
            shift = "morning"
        if not summary:
            return jsonify({"error": "Handover summary is required."}), 400
        if ward_id is not None and not db.execute("SELECT 1 FROM wards WHERE id = ?", (ward_id,)).fetchone():
            return jsonify({"error": "Selected ward does not exist."}), 400
        cur = db.execute(
            "INSERT INTO handover_notes (author_id, ward_id, shift, summary) VALUES (?, ?, ?, ?)",
            (g.user["id"], ward_id, shift, summary),
        )
        log_action("handover_post", "handover", cur.lastrowid, f"Posted {shift} shift handover note.")
        db.commit()
        return jsonify({"message": "Shift handover note posted.", "id": cur.lastrowid}), 201

    notes = [dict(r) for r in db.execute(
        """SELECT h.*, u.full_name, u.role, w.name AS ward_name, w.code AS ward_code
           FROM handover_notes h
           LEFT JOIN users u ON u.id = h.author_id
           LEFT JOIN wards w ON w.id = h.ward_id
           ORDER BY h.created_at DESC, h.id DESC LIMIT 50"""
    ).fetchall()]
    wards = [dict(r) for r in db.execute("SELECT * FROM wards ORDER BY code").fetchall()]
    return jsonify({"notes": notes, "wards": wards})


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------
@bp.route("/admin", methods=["GET"])
@roles_required("admin")
def admin_overview():
    db = get_db()
    wards = [dict(r) for r in db.execute(
        """SELECT w.*, COUNT(b.id) AS bed_count
           FROM wards w LEFT JOIN beds b ON b.ward_id = w.id
           GROUP BY w.id ORDER BY w.code"""
    ).fetchall()]
    users = [dict(r) for r in db.execute("SELECT id, username, full_name, role, is_active, created_at FROM users ORDER BY role, username").fetchall()]
    return jsonify({"wards": wards, "users": users})


@bp.route("/admin/wards", methods=["POST"])
@roles_required("admin")
def admin_add_ward():
    data = _json_body()
    name = _str(data, "name")
    code = _str(data, "code").upper()
    floor = _str(data, "floor")
    description = _str(data, "description")
    parsed_rate = _int_or_none(data.get("daily_rate"))
    daily_rate = max(0, parsed_rate if parsed_rate is not None else 0)
    if not name or not code or not floor:
        return jsonify({"error": "Ward name, code, and floor are required."}), 400
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO wards (name, code, floor, description, daily_rate) VALUES (?, ?, ?, ?, ?)",
            (name, code, floor, description, daily_rate),
        )
        log_action("ward_create", "ward", cur.lastrowid, f"Created ward {name} ({code}) on {floor}.")
        db.commit()
        return jsonify({"message": f"Ward {name} ({code}) created.", "id": cur.lastrowid}), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "A ward with that name or code already exists."}), 409


@bp.route("/admin/beds", methods=["POST"])
@roles_required("admin")
def admin_add_bed():
    data = _json_body()
    ward_id = _int_or_none(data.get("ward_id"))
    bed_code = _str(data, "bed_code").upper()
    bed_type = _str(data, "bed_type", "standard")
    notes = _str(data, "notes")
    if bed_type not in constants.BED_TYPE_VALUES:
        bed_type = "standard"
    if not ward_id or not bed_code:
        return jsonify({"error": "Ward and bed code are required."}), 400
    db = get_db()
    if not db.execute("SELECT 1 FROM wards WHERE id = ?", (ward_id,)).fetchone():
        return jsonify({"error": "Selected ward does not exist."}), 404
    try:
        cur = db.execute(
            "INSERT INTO beds (ward_id, bed_code, bed_type, status, notes) VALUES (?, ?, ?, 'available', ?)",
            (ward_id, bed_code, bed_type, notes),
        )
        log_action("bed_create", "bed", cur.lastrowid, f"Added bed {bed_code} ({bed_type}).")
        db.commit()
        return jsonify({"message": f"Bed {bed_code} added.", "id": cur.lastrowid}), 201
    except sqlite3.IntegrityError:
        db.rollback()
        return jsonify({"error": f"Bed code {bed_code} already exists."}), 409


@bp.route("/admin/users", methods=["POST"])
@roles_required("admin")
def admin_add_user():
    data = _json_body()
    username = _str(data, "username").lower()
    full_name = _str(data, "full_name")
    password = _raw_str(data, "password")
    role = _str(data, "role", "nurse")
    if role not in constants.ROLES:
        role = "nurse"
    if not username or not full_name or len(password) < 6:
        return jsonify({"error": "Username, full name, and a password of at least 6 characters are required."}), 400
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO users (username, full_name, password_hash, role) VALUES (?, ?, ?, ?)",
            (username, full_name, generate_password_hash(password), role),
        )
        log_action("user_create", "user", cur.lastrowid, f"Created user '{username}' ({role}).")
        db.commit()
        return jsonify({"message": f"Staff account '{username}' created.", "id": cur.lastrowid}), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": f"Username '{username}' is already taken."}), 409


@bp.route("/admin/users/<int:user_id>/toggle", methods=["POST"])
@roles_required("admin")
def admin_toggle_user(user_id):
    if user_id == g.user["id"]:
        return jsonify({"error": "You cannot deactivate your own active account."}), 400
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        return jsonify({"error": "User not found."}), 404
    new_state = 0 if user["is_active"] else 1
    db.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_state, user_id))
    log_action("user_toggle", "user", user_id, f"{'Activated' if new_state else 'Deactivated'} user '{user['username']}'.")
    db.commit()
    return jsonify({"message": f"User '{user['username']}' {'activated' if new_state else 'deactivated'}."})


@bp.route("/admin/users/<int:user_id>/reset-password", methods=["POST"])
@roles_required("admin")
def admin_reset_password(user_id):
    data = _json_body()
    new_password = _raw_str(data, "new_password")
    if len(new_password) < 8:
        return jsonify({"error": "New password must be at least 8 characters long."}), 400
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        return jsonify({"error": "User not found."}), 404
    db.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new_password), user_id),
    )
    log_action("password_reset", "user", user_id, f"Admin '{g.user['username']}' reset password for '{user['username']}'.")
    db.commit()
    return jsonify({"message": f"Password reset for '{user['username']}'."})


@bp.route("/admin/load-sample-data", methods=["POST"])
@roles_required("admin")
def admin_load_sample_data():
    inserted = load_sample_clinical_data(created_by_user_id=g.user["id"])
    if inserted:
        return jsonify({"message": "Loaded 4 sample wards, 32 beds, 15 patients, admissions, waitlist, and handover notes."})
    return jsonify({"message": "Sample data skipped because wards already exist."})
