# Copyright (c) 2026, AssetCore Team
"""Kiểm tra máy đầu ca — SPEC_nghiep_vu_moi_dot_5.md §1."""
from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from assetcore.services import daily_check as svc
from assetcore.services.shared.errors import ServiceError


def _asset() -> frappe._dict:
    return frappe.get_all("AC Asset", filters={"lifecycle_status": "Active", "asset_category": ["is", "set"],
                                               "department": ["is", "set"]},
                          fields=["name", "asset_category", "department"], limit=1)[0]


class TestDailyCheck(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.a = _asset()
        frappe.db.delete("IMM Daily Check Template", {"asset_category": self.a.asset_category})
        frappe.db.delete("IMM Daily Check", {"asset": self.a.name})
        self.tpl = svc.save_template({"template_name": "TEST bảng kiểm", "asset_category": self.a.asset_category,
                                      "checks": ["Dây nguồn", "Báo động"]})["name"]

    def _record(self, ok=True, **kw):
        items = [{"label": "Dây nguồn", "passed": 1},
                 {"label": "Báo động", "passed": int(ok), "note": "" if ok else "Không kêu"}]
        return svc.record_check(self.a.name, items, shift="Sáng", **kw)

    def test_board_lists_asset_then_shows_result(self):
        row = next(i for i in svc.get_shift_board(shift="Sáng")["items"] if i["asset"] == self.a.name)
        self.assertEqual((row["checks"], row["result"]), (["Dây nguồn", "Báo động"], ""))
        self._record()
        row = next(i for i in svc.get_shift_board(shift="Sáng")["items"] if i["asset"] == self.a.name)
        self.assertEqual(row["result"], "Đạt")

    def test_failed_item_makes_check_fail(self):
        self.assertEqual(self._record(ok=False)["result"], "Không đạt")

    def test_failed_item_needs_note(self):
        with self.assertRaises(frappe.ValidationError):
            svc.record_check(self.a.name, [{"label": "Dây nguồn", "passed": 0}], shift="Sáng")

    def test_one_check_per_shift(self):
        self._record()
        with self.assertRaises(frappe.ValidationError):
            self._record()

    def test_future_date_and_bad_hours_rejected(self):
        for kw in ({"check_date": add_days(nowdate(), 1)}, {"run_hours": 30}):
            with self.assertRaises(frappe.ValidationError):
                self._record(**kw)

    def test_second_active_template_rejected(self):
        with self.assertRaises(frappe.ValidationError):
            svc.save_template({"template_name": "Trùng", "asset_category": self.a.asset_category, "checks": ["A"]})

    def test_clinical_user_limited_to_own_department(self):
        with patch.object(svc, "department_scope", return_value=(True, None)):
            self.assertEqual(svc.get_shift_board()["items"], [])
            with self.assertRaises(ServiceError):
                self._record()
        with patch.object(svc, "department_scope", return_value=(True, "khoa-khac")):
            with self.assertRaises(ServiceError):
                self._record()

    def test_check_writes_audit(self):
        name = self._record()["name"]
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {"event_type": "daily_check_recorded", "ref_name": name}))
