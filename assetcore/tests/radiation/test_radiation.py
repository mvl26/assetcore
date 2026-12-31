# Copyright (c) 2026, AssetCore Team
"""Nhân viên bức xạ, liều kế — SPEC_nghiep_vu_moi_dot_5.md §3."""
from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, nowdate

from assetcore.services import radiation as svc

LIM = {"year_limit": 20.0, "year_warn": 5.0, "health_months": 12}


class TestRadiation(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        dept = frappe.get_all("AC Department", pluck="name", limit=1)[0]
        p = patch.object(svc, "limits", return_value=LIM)
        p.start()
        self.addCleanup(p.stop)
        self.w = svc.save_worker({"full_name": "TEST Bức xạ", "department": dept,
                                  "dosimeter_no": frappe.generate_hash(length=8), "last_health_check": nowdate(),
                                  "certificate_expiry": add_days(nowdate(), 400)})["name"]

    def test_dose_same_quarter_replaces_and_audits_old_value(self):
        y = getdate(nowdate()).year
        svc.record_dose(self.w, y, 1, 0.5)
        got = svc.record_dose(self.w, y, 1, 0.7)
        self.assertEqual((len(got["doses"]), got["year_dose"]), (1, 0.7))
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "event_type": "radiation_dose_recorded", "ref_name": self.w, "from_status": "0.5"}))

    def test_future_quarter_and_negative_rejected(self):
        y = getdate(nowdate()).year
        for year, dose in ((y + 1, 1), (y, -1)):
            with self.assertRaises(frappe.ValidationError):
                svc.record_dose(self.w, year, 1, dose)

    def test_assess(self):
        ok = {"last_health_check": "2026-06-01", "certificate_expiry": "2028-01-01"}
        self.assertEqual(svc.assess(ok, 5.0, LIM, "2026-12-29"), [])
        self.assertEqual(svc.assess(ok, 5.1, LIM, "2026-12-29")[0]["level"], "warning")
        self.assertEqual(svc.assess(ok, 20.1, LIM, "2026-12-29")[0]["level"], "danger")
        late = {"last_health_check": "2025-12-01", "certificate_expiry": "2026-12-28"}
        self.assertEqual([i["level"] for i in svc.assess(late, 0, LIM, "2026-12-29")], ["danger", "danger"])

    def test_person_needing_action_comes_first(self):
        svc.record_dose(self.w, getdate(nowdate()).year, 1, 25)
        frappe.db.set_value("IMM Radiation Worker", self.w, "certificate_expiry", "2020-01-01")
        first = svc.list_workers()["items"][0]
        self.assertTrue(any(i["level"] == "danger" for i in first["issues"]))

    def test_other_roles_cannot_read(self):
        for role in ("PM User", "Repair Manager", "Corrective User"):
            self.assertFalse(frappe.db.exists("DocPerm", {"parent": "IMM Radiation Worker", "role": role}))
