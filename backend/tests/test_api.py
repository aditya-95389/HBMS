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
        r = self.client.post("/api/handover", headers=hdr, json={"ward_id": 99999, "shift": "morning", "summary": "Test note"})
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
        r = self.client.post("/api/handover", headers=hdr, json={"ward_id": "abc", "shift": "morning", "summary": "Test"})
        self.assertEqual(r.status_code, 400)

        # Charts helpers handle None values and days <= 0 cleanly
        from hbms.charts import build_donut_segments, build_trend_chart
        segs, _ = build_donut_segments({"occupied": None, "available": 2})
        self.assertEqual(len(segs), 1)
        self.assertEqual(segs[0]["key"], "available")
        trend = build_trend_chart([], days=0)
        self.assertEqual(len(trend["points"]), 1)


if __name__ == "__main__":
    unittest.main()
