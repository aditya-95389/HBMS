import os
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from hbms import create_app


class HBMSPrdTestCase(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp(suffix=".db")
        self.admin_pw = secrets.token_urlsafe(10)
        self.doctor_pw = secrets.token_urlsafe(10)
        self.nurse_pw = secrets.token_urlsafe(10)
        self.recep_pw = secrets.token_urlsafe(10)
        os.environ["HBMS_DEMO_ADMIN_PASSWORD"] = self.admin_pw
        os.environ["HBMS_DEMO_DOCTOR_PASSWORD"] = self.doctor_pw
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
        for key in ("HBMS_DEMO_ADMIN_PASSWORD", "HBMS_DEMO_DOCTOR_PASSWORD", "HBMS_DEMO_NURSE_PASSWORD", "HBMS_DEMO_RECEPTION_PASSWORD"):
            os.environ.pop(key, None)

    def _hdr(self, username, password):
        r = self.client.post("/api/auth/login", json={"username": username, "password": password})
        self.assertEqual(r.status_code, 200)
        return {"Authorization": f"Bearer {r.get_json()['token']}"}

    def test_vitals_prescriptions_allergy_and_discharge_summary(self):
        nurse_hdr = self._hdr("nurse", self.nurse_pw)
        doc_hdr = self._hdr("dr.patel", self.doctor_pw)
        recep_hdr = self._hdr("reception", self.recep_pw)

        # Patient 1 (Arjun Mehta) is allergic to Penicillin in seed data
        pat_id = 1
        self.assertEqual(self.client.post(f"/api/patients/{pat_id}/vitals", headers=recep_hdr, json={"heart_rate": 80}).status_code, 403)
        v = self.client.post(f"/api/patients/{pat_id}/vitals", headers=nurse_hdr, json={
            "bp_systolic": 128, "bp_diastolic": 82, "heart_rate": 84, "temperature_c": 37.2, "spo2": 97,
        })
        self.assertEqual(v.status_code, 201)

        # Nurse cannot prescribe
        self.assertEqual(self.client.post(f"/api/patients/{pat_id}/prescriptions", headers=nurse_hdr, json={
            "medication_name": "Paracetamol", "dosage": "500mg", "frequency": "TID",
        }).status_code, 403)

        # Doctor prescribing Penicillin triggers allergy alert
        rx = self.client.post(f"/api/patients/{pat_id}/prescriptions", headers=doc_hdr, json={
            "medication_name": "Penicillin G", "dosage": "1MU", "frequency": "Q6H", "route": "IV", "duration_days": 5,
        })
        self.assertEqual(rx.status_code, 201)
        self.assertTrue(rx.get_json()["allergy_alert"])
        rx_id = rx.get_json()["id"]
        self.assertEqual(self.client.patch(f"/api/prescriptions/{rx_id}", headers=doc_hdr, json={"status": "completed"}).status_code, 200)

        # Auto-populated discharge summary
        ds = self.client.get("/api/admissions/1/discharge-summary", headers=doc_hdr)
        self.assertEqual(ds.status_code, 200)
        summary = ds.get_json()["summary"]
        self.assertGreaterEqual(summary["bed_days"], 1)
        self.assertEqual(len(summary["latest_vitals"]), 1)
        self.assertEqual(len(summary["prescriptions"]), 1)

    def test_appointments_double_booking_prevented(self):
        recep_hdr = self._hdr("reception", self.recep_pw)
        docs = self.client.get("/api/doctors", headers=recep_hdr).get_json()["doctors"]
        doc_id = docs[0]["id"]

        r1 = self.client.post("/api/appointments", headers=recep_hdr, json={
            "patient_id": 1, "doctor_id": doc_id, "appointment_date": "2027-02-01",
            "time_slot": "10:00", "visit_type": "teleconsultation", "reason": "Follow-up",
        })
        self.assertEqual(r1.status_code, 201)
        appt_id = r1.get_json()["id"]

        # Same doctor + date + slot rejected (409)
        r2 = self.client.post("/api/appointments", headers=recep_hdr, json={
            "patient_id": 2, "doctor_id": doc_id, "appointment_date": "2027-02-01",
            "time_slot": "10:00", "visit_type": "in_person", "reason": "Clash",
        })
        self.assertEqual(r2.status_code, 409)

        # Cancel frees the slot
        self.assertEqual(self.client.patch(f"/api/appointments/{appt_id}", headers=recep_hdr, json={"status": "cancelled"}).status_code, 200)
        r3 = self.client.post("/api/appointments", headers=recep_hdr, json={
            "patient_id": 2, "doctor_id": doc_id, "appointment_date": "2027-02-01",
            "time_slot": "10:00", "visit_type": "in_person", "reason": "Rebooked",
        })
        self.assertEqual(r3.status_code, 201)

    def test_billing_auto_charges_and_payment(self):
        hdr = self._hdr("admin", self.admin_pw)
        inv = self.client.post("/api/billing/invoices", headers=hdr, json={
            "admission_id": 1, "extra_charges": 500, "discount": 100, "payment_mode": "upi",
        })
        self.assertEqual(inv.status_code, 201)
        inv_id = inv.get_json()["id"]

        listing = self.client.get("/api/billing/invoices", headers=hdr).get_json()
        row = [r for r in listing["invoices"] if r["id"] == inv_id][0]
        total = row["total_amount"]
        self.assertGreater(total, 0)

        # Partial payment then settle
        self.assertEqual(self.client.post(f"/api/billing/invoices/{inv_id}/pay", headers=hdr, json={"amount": 100, "payment_mode": "cash"}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/billing/invoices/{inv_id}/pay", headers=hdr, json={"amount": total, "payment_mode": "card"}).status_code, 200)
        after = [r for r in self.client.get("/api/billing/invoices", headers=hdr).get_json()["invoices"] if r["id"] == inv_id][0]
        self.assertEqual(after["payment_status"], "paid")

        csv_r = self.client.get("/api/billing/export.csv", headers=hdr)
        self.assertEqual(csv_r.status_code, 200)
        self.assertIn("text/csv", csv_r.headers["Content-Type"])

    def test_biomedical_equipment_and_tickets(self):
        nurse_hdr = self._hdr("nurse", self.nurse_pw)
        asset = self.client.post("/api/equipment", headers=nurse_hdr, json={
            "name": "Test Ventilator", "category": "ventilator", "serial_number": "SN-001", "vendor_name": "MedCo",
        })
        self.assertEqual(asset.status_code, 201)
        asset_id = asset.get_json()["id"]

        # Opening a breakdown ticket flips status to under_repair
        tk = self.client.post(f"/api/equipment/{asset_id}/tickets", headers=nurse_hdr, json={
            "issue_description": "Alarm speaker faulty", "priority": "urgent",
        })
        self.assertEqual(tk.status_code, 201)
        tk_id = tk.get_json()["id"]
        eq_row = [a for a in self.client.get("/api/equipment", headers=nurse_hdr).get_json()["assets"] if a["id"] == asset_id][0]
        self.assertEqual(eq_row["status"], "under_repair")

        # Resolving restores operational
        self.assertEqual(self.client.patch(f"/api/tickets/{tk_id}", headers=nurse_hdr, json={"status": "resolved", "resolution_notes": "Speaker replaced"}).status_code, 200)
        eq_after = [a for a in self.client.get("/api/equipment", headers=nurse_hdr).get_json()["assets"] if a["id"] == asset_id][0]
        self.assertEqual(eq_after["status"], "operational")


if __name__ == "__main__":
    unittest.main()
