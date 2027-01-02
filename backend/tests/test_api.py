import os
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from hbms import create_app


class HBMSApiTestCase(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp(suffix=".db")
        self.admin_pw = secrets.token_urlsafe(10)
        self.nurse_pw = secrets.token_urlsafe(10)
        self.recep_pw = secrets.token_urlsafe(10)
        os.environ["HBMS_DEMO_ADMIN_PASSWORD"] = self.admin_pw
        os.environ["HBMS_DEMO_NURSE_PASSWORD"] = self.nurse_pw
        os.environ["HBMS_DEMO_RECEPTION_PASSWORD"] = self.recep_pw
        self.app = create_app({
            "TESTING": True,
            "DATABASE_PATH": self.db_path,
            "SECRET_KEY": secrets.token_hex(16),
            "AUTO_SEED_DEMO": True,
        })
        self.client = self.app.test_client()

    def tearDown(self):
        os.close(self.db_fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        for key in ("HBMS_DEMO_ADMIN_PASSWORD", "HBMS_DEMO_NURSE_PASSWORD", "HBMS_DEMO_RECEPTION_PASSWORD"):
            os.environ.pop(key, None)

    def _auth_headers(self, username, password):
        r = self.client.post("/api/auth/login", json={"username": username, "password": password})
        self.assertEqual(r.status_code, 200)
        return {"Authorization": f"Bearer {r.get_json()['token']}"}

    def test_meta_and_cors(self):
        r = self.client.get("/api/meta", headers={"Origin": "http://127.0.0.1:3000"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:3000")
        self.assertFalse(r.get_json()["needs_setup"])

        r_local = self.client.get("/api/meta", headers={"Origin": "http://localhost:3000"})
        self.assertEqual(r_local.status_code, 200)
        self.assertEqual(r_local.headers.get("Access-Control-Allow-Origin"), "http://localhost:3000")

    def test_auth_required_and_rbac(self):
        self.assertEqual(self.client.get("/api/dashboard").status_code, 401)
        self.assertEqual(self.client.get("/api/audit").status_code, 401)
        self.assertEqual(self.client.get("/api/reports/export/audit.csv").status_code, 401)

        recep_hdr = self._auth_headers("reception", self.recep_pw)
        nurse_hdr = self._auth_headers("nurse", self.nurse_pw)
        admin_hdr = self._auth_headers("admin", self.admin_pw)

        self.assertEqual(self.client.get("/api/admin", headers=recep_hdr).status_code, 403)
        self.assertEqual(self.client.get("/api/audit", headers=recep_hdr).status_code, 403)
        self.assertEqual(self.client.get("/api/audit", headers=nurse_hdr).status_code, 403)
        self.assertEqual(self.client.get("/api/reports/export/audit.csv", headers=recep_hdr).status_code, 403)
        self.assertEqual(self.client.get("/api/reports/export/audit.csv", headers=nurse_hdr).status_code, 403)

        self.assertEqual(self.client.get("/api/admin", headers=admin_hdr).status_code, 200)
        self.assertEqual(self.client.get("/api/audit", headers=admin_hdr).status_code, 200)
        self.assertEqual(self.client.get("/api/reports/export/audit.csv", headers=admin_hdr).status_code, 200)

        # Shift handover: admin is read-only (GET 200, POST 403); nurse can post (POST 201)
        self.assertEqual(self.client.get("/api/handover", headers=admin_hdr).status_code, 200)
        self.assertEqual(self.client.post("/api/handover", headers=admin_hdr, json={"shift": "morning", "summary": "Admin note"}).status_code, 403)
        self.assertEqual(self.client.post("/api/handover", headers=nurse_hdr, json={"shift": "morning", "summary": "Nurse handover note"}).status_code, 201)

    def test_dashboard_charts_and_reports(self):
        hdr = self._auth_headers("admin", self.admin_pw)
        d = self.client.get("/api/dashboard", headers=hdr)
        self.assertEqual(d.status_code, 200)
        body = d.get_json()
        self.assertEqual(body["counts"]["total"], 32)
        self.assertGreater(len(body["donut_segments"]), 0)

        rep = self.client.get("/api/reports", headers=hdr)
        self.assertEqual(rep.status_code, 200)
        self.assertEqual(len(rep.get_json()["trend_chart"]["points"]), 7)

        csv_r = self.client.get("/api/reports/export/occupancy.csv", headers=hdr)
        self.assertEqual(csv_r.status_code, 200)
        self.assertIn("text/csv", csv_r.headers["Content-Type"])

    def test_bed_lifecycle_and_setup(self):
        hdr = self._auth_headers("nurse", self.nurse_pw)
        beds = self.client.get("/api/beds?status=available", headers=hdr).get_json()["beds"]
        b1, b2 = beds[0]["id"], beds[1]["id"]

        adm = self.client.post("/api/admissions", headers=hdr, json={
            "bed_id": b1,
            "new_patient_name": "API Test Patient",
            "new_patient_age": 38,
            "new_patient_gender": "Female",
            "diagnosis": "Observation",
            "attending_doctor": "Dr. API",
            "priority": "urgent",
        })
        self.assertEqual(adm.status_code, 201)
        adm_id = adm.get_json()["id"]

        trf = self.client.post(f"/api/admissions/{adm_id}/transfer", headers=hdr, json={"target_bed_id": b2})
        self.assertEqual(trf.status_code, 200)

        # New setup wizard test
        fd, path = tempfile.mkstemp(suffix=".db")
        try:
            fresh = create_app({"TESTING": True, "DATABASE_PATH": path, "SECRET_KEY": secrets.token_hex(16), "AUTO_SEED_DEMO": False})
            c = fresh.test_client()
            self.assertTrue(c.get("/api/meta").get_json()["needs_setup"])
            pw = secrets.token_urlsafe(12)
            res = c.post("/api/setup", json={"full_name": "Root Admin", "username": "root", "password": pw})
            self.assertEqual(res.status_code, 201)
            self.assertIn("token", res.get_json())
        finally:
            os.close(fd)
            if os.path.exists(path):
                os.remove(path)

    def test_case_insensitive_login(self):
        r = self.client.post("/api/auth/login", json={"username": "  ADMIN ", "password": self.admin_pw})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["user"]["username"], "admin")

    def test_null_and_invalid_payload_validation(self):
        hdr = self._auth_headers("admin", self.admin_pw)

        # Non-dict JSON body should not 500
        self.assertEqual(self.client.post("/api/patients", headers=hdr, json=["bad"]).status_code, 400)

        # Null full_name must not become literal "None"
        r = self.client.post("/api/patients", headers=hdr, json={"full_name": None, "age": 25})
        self.assertEqual(r.status_code, 400)

        # Boolean age must be rejected
        r = self.client.post("/api/patients", headers=hdr, json={"full_name": "Bool Test", "age": True})
        self.assertEqual(r.status_code, 400)

        # Invalid blood group defaults safely to Unknown
        r = self.client.post("/api/patients", headers=hdr, json={"full_name": "BG Test", "age": 30, "blood_group": "INVALID"})
        self.assertEqual(r.status_code, 201)
        detail = self.client.get(f"/api/patients/{r.get_json()['id']}", headers=hdr).get_json()
        self.assertEqual(detail["patient"]["blood_group"], "Unknown")

        # Non-integer bed_id on admission returns 400 instead of 500
        r = self.client.post("/api/admissions", headers=hdr, json={"bed_id": "not-an-id", "diagnosis": "Flu", "attending_doctor": "Dr. X"})
        self.assertEqual(r.status_code, 400)

        # Non-existent ward_id on waitlist, handover, and admin bed returns 400/404 instead of 500
        r = self.client.post("/api/waitlist", headers=hdr, json={"new_patient_name": "WL Test", "preferred_ward_id": 99999, "reason": "Triage"})
        self.assertEqual(r.status_code, 400)
        nurse_hdr = self._auth_headers("nurse", self.nurse_pw)
        r = self.client.post("/api/handover", headers=nurse_hdr, json={"ward_id": 99999, "shift": "morning", "summary": "Test note"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/admin/beds", headers=hdr, json={"ward_id": 99999, "bed_code": "BAD-01"})
        self.assertEqual(r.status_code, 404)

    def test_waitlist_assign_prevents_double_admission(self):
        hdr = self._auth_headers("nurse", self.nurse_pw)
        beds = self.client.get("/api/beds?status=available", headers=hdr).get_json()["beds"]
        b1, b2 = beds[0]["id"], beds[1]["id"]

        # Admit new patient to b1
        adm = self.client.post("/api/admissions", headers=hdr, json={
            "bed_id": b1,
            "new_patient_name": "Double Admit Test",
            "new_patient_age": 40,
            "diagnosis": "Checkup",
            "attending_doctor": "Dr. A",
        })
        self.assertEqual(adm.status_code, 201)

        # Find the created patient and add them to waitlist
        pats = self.client.get("/api/patients?q=Double Admit Test", headers=hdr).get_json()["patients"]
        pid = pats[0]["id"]
        wl = self.client.post("/api/waitlist", headers=hdr, json={"patient_id": pid, "reason": "Duplicate test"})
        self.assertEqual(wl.status_code, 201)
        wl_id = wl.get_json()["id"]

        # Attempting to assign another bed via waitlist must return 409
        res = self.client.post(f"/api/waitlist/{wl_id}/assign", headers=hdr, json={"bed_id": b2, "attending_doctor": "Dr. B"})
        self.assertEqual(res.status_code, 409)

    def test_csv_formula_injection_sanitized(self):
        hdr = self._auth_headers("admin", self.admin_pw)
        beds = self.client.get("/api/beds?status=available", headers=hdr).get_json()["beds"]
        self.client.post("/api/admissions", headers=hdr, json={
            "bed_id": beds[0]["id"],
            "new_patient_name": "=HYPERLINK(\"http://evil\")",
            "new_patient_age": 22,
            "diagnosis": "+cmd|' /C calc'!A0",
            "attending_doctor": "Dr. Safe",
        })
        csv_text = self.client.get("/api/reports/export/admissions.csv", headers=hdr).get_data(as_text=True)
        self.assertIn("'=HYPERLINK", csv_text)
        self.assertIn("'+cmd|", csv_text)

    def test_preflight_charts_and_invalid_ward_ids(self):
        # OPTIONS preflight should return 204 with CORS headers even with a bad token
        pre = self.client.options(
            "/api/dashboard",
            headers={"Origin": "http://127.0.0.1:3000", "Authorization": "Bearer invalid"},
        )
        self.assertEqual(pre.status_code, 204)
        self.assertEqual(pre.headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:3000")

        # Non-numeric ward IDs must be rejected with 400, not coerced to NULL
        hdr = self._auth_headers("admin", self.admin_pw)
        r = self.client.post("/api/waitlist", headers=hdr, json={"new_patient_name": "Bad Ward WL", "preferred_ward_id": "abc", "reason": "Triage"})
        self.assertEqual(r.status_code, 400)
        nurse_hdr = self._auth_headers("nurse", self.nurse_pw)
        r = self.client.post("/api/handover", headers=nurse_hdr, json={"ward_id": "abc", "shift": "morning", "summary": "Test"})
        self.assertEqual(r.status_code, 400)

        # Charts helpers handle None values and days <= 0 cleanly
        from hbms.charts import build_donut_segments, build_trend_chart
        segs, _ = build_donut_segments({"occupied": None, "available": 2})
        self.assertEqual(len(segs), 1)
        self.assertEqual(segs[0]["key"], "available")
        trend = build_trend_chart([], days=0)
        self.assertEqual(len(trend["points"]), 1)

    def test_doctor_role_and_legacy_db_migration(self):
        import sqlite3
        from werkzeug.security import generate_password_hash

        # Verify doctor accounts seeded by create_app with HBMS_SEED_DEMO=True
        admin_hdr = self._auth_headers("admin", self.admin_pw)
        docs = self.client.get("/api/doctors", headers=admin_hdr)
        self.assertEqual(docs.status_code, 200)
        doc_names = {d["username"] for d in docs.get_json()["doctors"]}
        self.assertTrue({"dr.patel", "dr.kulkarni", "dr.reddy", "dr.desai"}.issubset(doc_names))

        # Verify dashboard and waitlist include doctors list
        self.assertGreaterEqual(len(self.client.get("/api/dashboard", headers=admin_hdr).get_json()["doctors"]), 4)
        self.assertGreaterEqual(len(self.client.get("/api/waitlist", headers=admin_hdr).get_json()["doctors"]), 4)

        # Create a doctor with a known random password to test RBAC + clinical lifecycle
        doc_pw = secrets.token_urlsafe(10)
        cr = self.client.post("/api/admin/users", headers=admin_hdr, json={
            "username": "dr.test",
            "full_name": "Dr. Test",
            "password": doc_pw,
            "role": "doctor",
        })
        self.assertEqual(cr.status_code, 201)
        doc_hdr = self._auth_headers("dr.test", doc_pw)

        # Doctor gets 403 on admin, audit, and audit.csv
        self.assertEqual(self.client.get("/api/admin", headers=doc_hdr).status_code, 403)
        self.assertEqual(self.client.get("/api/audit", headers=doc_hdr).status_code, 403)
        self.assertEqual(self.client.get("/api/reports/export/audit.csv", headers=doc_hdr).status_code, 403)

        # Doctor can admit, transfer, discharge, and update bed status
        beds = self.client.get("/api/beds?status=available", headers=doc_hdr).get_json()["beds"]
        b1, b2 = beds[0]["id"], beds[1]["id"]
        adm = self.client.post("/api/admissions", headers=doc_hdr, json={
            "bed_id": b1,
            "new_patient_name": "Doc Lifecycle Patient",
            "new_patient_age": 45,
            "diagnosis": "Cardiac eval",
            "attending_doctor": "Dr. Test",
        })
        self.assertEqual(adm.status_code, 201)
        adm_id = adm.get_json()["id"]
        self.assertEqual(self.client.post(f"/api/admissions/{adm_id}/transfer", headers=doc_hdr, json={"target_bed_id": b2}).status_code, 200)
        b2_row = [b for b in self.client.get("/api/beds?status=occupied", headers=doc_hdr).get_json()["beds"] if b["id"] == b2][0]
        new_adm_id = b2_row["admission_id"]
        self.assertEqual(self.client.post(f"/api/admissions/{new_adm_id}/discharge", headers=doc_hdr, json={"discharge_notes": "Stable"}).status_code, 200)
        self.assertEqual(self.client.patch(f"/api/beds/{b2}/status", headers=doc_hdr, json={"status": "available"}).status_code, 200)

        # Legacy DB migration test: old users table missing 'doctor' in CHECK constraint
        fd, legacy_path = tempfile.mkstemp(suffix=".db")
        try:
            conn = sqlite3.connect(legacy_path)
            legacy_pw = secrets.token_urlsafe(10)
            conn.execute(
                """CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    full_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('admin', 'nurse', 'receptionist')),
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                )"""
            )
            conn.execute(
                "INSERT INTO users (id, username, full_name, password_hash, role) VALUES (7, 'legacy_admin', 'Legacy Admin', ?, 'admin')",
                (generate_password_hash(legacy_pw),),
            )
            conn.commit()
            conn.close()

            migrated_app = create_app({
                "TESTING": True,
                "DATABASE_PATH": legacy_path,
                "SECRET_KEY": secrets.token_hex(16),
                "AUTO_SEED_DEMO": False,
            })
            mc = migrated_app.test_client()
            # Existing admin preserved with original id and password
            login_res = mc.post("/api/auth/login", json={"username": "legacy_admin", "password": legacy_pw})
            self.assertEqual(login_res.status_code, 200)
            self.assertEqual(login_res.get_json()["user"]["id"], 7)

            # load_sample_doctors() succeeds on migrated schema without losing legacy_admin
            from hbms.sample_data import load_sample_doctors
            with migrated_app.app_context():
                created = load_sample_doctors()
                self.assertEqual(set(created.keys()), {"dr.patel", "dr.kulkarni", "dr.reddy", "dr.desai"})
                # Idempotent on second call
                self.assertEqual(load_sample_doctors(), {})
        finally:
            os.close(fd)
            if os.path.exists(legacy_path):
                os.remove(legacy_path)

    def test_migration_rolls_back_and_retries_cleanly(self):
        import sqlite3
        from hbms.db import _migrate_users_table_for_doctor_role

        fd, path = tempfile.mkstemp(suffix=".db")
        try:
            conn = sqlite3.connect(path)
            conn.row_factory = sqlite3.Row
            conn.execute(
                """CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    full_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('admin', 'nurse', 'receptionist')),
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                )"""
            )
            conn.execute(
                "INSERT INTO users (id, username, full_name, password_hash, role) VALUES (1, 'keepme', 'Keep Me', 'hash', 'admin')"
            )
            conn.commit()

            # Use a wrapper that injects a failure on INSERT into users_new
            class FailingInsertConn:
                def __init__(self, inner):
                    self._inner = inner

                def execute(self, sql, params=()):
                    if "INSERT INTO users_new" in sql:
                        raise sqlite3.OperationalError("simulated copy failure")
                    return self._inner.execute(sql, params)

                def commit(self):
                    return self._inner.commit()

                def rollback(self):
                    return self._inner.rollback()

            with self.assertRaises(sqlite3.OperationalError):
                _migrate_users_table_for_doctor_role(FailingInsertConn(conn))

            # Explicit transaction rollback must have removed users_new and kept original users intact
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            self.assertNotIn("users_new", tables)
            self.assertIn("users", tables)
            self.assertEqual(conn.execute("SELECT username FROM users WHERE id = 1").fetchone()[0], "keepme")

            # Retry succeeds cleanly
            _migrate_users_table_for_doctor_role(conn)
            sql_after = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()[0]
            self.assertIn("'doctor'", sql_after)
            self.assertEqual(conn.execute("SELECT username FROM users WHERE id = 1").fetchone()[0], "keepme")
            conn.close()
        finally:
            os.close(fd)
            if os.path.exists(path):
                os.remove(path)

    def test_password_change_and_admin_reset(self):
        nurse_hdr = self._auth_headers("nurse", self.nurse_pw)
        admin_hdr = self._auth_headers("admin", self.admin_pw)

        # Wrong current password rejected
        bad = self.client.post("/api/auth/change-password", headers=nurse_hdr, json={
            "current_password": "wrong-current-password",
            "new_password": "NewValidPassword1",
        })
        self.assertEqual(bad.status_code, 401)

        # Short new password rejected
        short = self.client.post("/api/auth/change-password", headers=nurse_hdr, json={
            "current_password": self.nurse_pw,
            "new_password": "short",
        })
        self.assertEqual(short.status_code, 400)

        # Valid self-service change
        new_nurse_pw = secrets.token_urlsafe(12)
        ok = self.client.post("/api/auth/change-password", headers=nurse_hdr, json={
            "current_password": self.nurse_pw,
            "new_password": new_nurse_pw,
        })
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.client.post("/api/auth/login", json={"username": "nurse", "password": self.nurse_pw}).status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={"username": "nurse", "password": new_nurse_pw}).status_code, 200)

        # Non-admin cannot reset another user's password
        users = self.client.get("/api/admin", headers=admin_hdr).get_json()["users"]
        nurse_id = [u["id"] for u in users if u["username"] == "nurse"][0]
        self.assertEqual(
            self.client.post(f"/api/admin/users/{nurse_id}/reset-password", headers=nurse_hdr, json={"new_password": secrets.token_urlsafe(12)}).status_code,
            403,
        )

        # Admin resets nurse password
        admin_set_pw = secrets.token_urlsafe(12)
        reset_res = self.client.post(
            f"/api/admin/users/{nurse_id}/reset-password",
            headers=admin_hdr,
            json={"new_password": admin_set_pw},
        )
        self.assertEqual(reset_res.status_code, 200)
        self.assertEqual(self.client.post("/api/auth/login", json={"username": "nurse", "password": admin_set_pw}).status_code, 200)

    def test_rate_limiting_auth_and_headers(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        try:
            rl_app = create_app({
                "TESTING": True,
                "DATABASE_PATH": path,
                "SECRET_KEY": secrets.token_hex(16),
                "AUTO_SEED_DEMO": False,
                "RATE_LIMIT_ENABLED": True,
                "RATE_LIMIT_WINDOW_SECONDS": 60,
                "RATE_LIMIT_DEFAULT_MAX": 5,
                "RATE_LIMIT_AUTH_MAX": 2,
            })
            c = rl_app.test_client()

            # Auth endpoint limited to 2 requests
            r1 = c.post("/api/auth/login", json={"username": "nope", "password": "wrong"})
            self.assertEqual(r1.status_code, 401)
            self.assertEqual(r1.headers.get("X-RateLimit-Limit"), "2")
            self.assertEqual(r1.headers.get("X-RateLimit-Remaining"), "1")

            r2 = c.post("/api/auth/login", json={"username": "nope", "password": "wrong"})
            self.assertEqual(r2.status_code, 401)
            self.assertEqual(r2.headers.get("X-RateLimit-Remaining"), "0")

            r3 = c.post("/api/auth/login", json={"username": "nope", "password": "wrong"})
            self.assertEqual(r3.status_code, 429)
            self.assertIn("Retry-After", r3.headers)
            self.assertEqual(r3.headers.get("X-RateLimit-Remaining"), "0")

            # OPTIONS preflight is never rate limited
            opt = c.options("/api/auth/login", headers={"Origin": "http://127.0.0.1:3000"})
            self.assertEqual(opt.status_code, 204)

            # Separate global bucket still allows /api/meta
            meta_r = c.get("/api/meta")
            self.assertEqual(meta_r.status_code, 200)
            self.assertEqual(meta_r.headers.get("X-RateLimit-Limit"), "5")
        finally:
            os.close(fd)
            if os.path.exists(path):
                os.remove(path)

    def test_gzip_compression_and_vary_headers(self):
        import gzip
        import json

        admin_hdr = self._auth_headers("admin", self.admin_pw)
        r = self.client.get(
            "/api/dashboard",
            headers={**admin_hdr, "Origin": "http://localhost:3000", "Accept-Encoding": "gzip, deflate"},
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("Content-Encoding"), "gzip")
        vary = [v.strip().lower() for v in r.headers.get("Vary", "").split(",") if v.strip()]
        self.assertIn("origin", vary)
        self.assertIn("accept-encoding", vary)
        payload = json.loads(gzip.decompress(r.data).decode("utf-8"))
        self.assertEqual(payload["counts"]["total"], 32)


if __name__ == "__main__":
    unittest.main()
