# Copyright (c) 2026, AssetCore Team
"""Kế hoạch thay máy và ngân sách năm — SPEC_nghiep_vu_moi_dot_5.md §4, §5."""
from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import annual_budget, replacement
from assetcore.services.shared.errors import ServiceError

YEAR = 2099


class TestReplacementScore(FrappeTestCase):
    def test_reasons_and_score(self):
        row = {"used_from": "2010-01-01", "useful_life_years": 10, "gross_purchase_amount": 100,
               "repair_cost": 80, "repairs": 7}
        s = replacement.score_asset(row, 60, "2026-12-29")
        self.assertEqual(len(s["reasons"]), 3)
        self.assertGreater(s["score"], 80)

    def test_new_machine_not_suggested(self):
        row = {"used_from": "2025-01-01", "useful_life_years": 10, "gross_purchase_amount": 100,
               "repair_cost": 10, "repairs": 1}
        self.assertEqual(replacement.score_asset(row, 60, "2026-12-29")["reasons"], [])

    def test_missing_data_never_counts_as_reason(self):
        self.assertEqual(replacement.score_asset({}, 60)["reasons"], [])


class TestReplacementPlan(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.delete("IMM Replacement Plan", {"plan_year": YEAR})
        frappe.db.delete("IMM Replacement Plan Item", {"parent": str(YEAR)})
        self.asset = frappe.get_all("AC Asset", filters={"department": ["is", "set"]}, pluck="name", limit=1)[0]

    def test_draft_then_approve_then_locked(self):
        replacement.save_plan(YEAR, [{"asset": self.asset, "reasons": "Cũ", "estimated_cost": 0}])
        with self.assertRaises(ServiceError):
            replacement.approve_plan(YEAR)
        replacement.save_plan(YEAR, [{"asset": self.asset, "reasons": "Cũ", "estimated_cost": 5e6}])
        self.assertEqual(replacement.approve_plan(YEAR)["status"], "Đã duyệt")
        with self.assertRaises(ServiceError):
            replacement.save_plan(YEAR, [])

    def test_duplicate_asset_rejected(self):
        with self.assertRaises(frappe.ValidationError):
            replacement.save_plan(YEAR, [{"asset": self.asset}, {"asset": self.asset}])

    def test_no_request_before_approval(self):
        replacement.save_plan(YEAR, [{"asset": self.asset, "estimated_cost": 1}])
        with self.assertRaises(ServiceError):
            replacement.create_needs_request(YEAR, self.asset)

    def test_candidates_sorted(self):
        got = replacement.list_candidates()
        scores = [i["score"] for i in got["items"]]
        self.assertEqual(scores, sorted(scores, reverse=True))


class TestAnnualBudget(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.delete("IMM Annual Budget", {"budget_year": YEAR})
        frappe.db.delete("IMM Annual Budget Line", {"parent": str(YEAR)})

    def _save(self):
        return annual_budget.save_budget(YEAR, [{"category": "Sửa chữa", "planned": 10}, {"category": "Dự phòng", "planned": 5}])

    def test_categories_match_cost_ledger(self):
        ledger = set(frappe.get_meta("IMM Asset Cost Entry").get_field("cost_type").options.split("\n"))
        self.assertEqual(set(annual_budget.categories()) - {"Dự phòng"}, ledger - {"", "Thu từ thanh lý"})

    def test_save_total_and_lines(self):
        got = self._save()
        self.assertEqual((got["total"], got["status"]), (15, "Nháp"))

    def test_invalid_line_rejected(self):
        for bad in ({"category": "Không có", "planned": 1}, {"category": "Sửa chữa", "planned": -1}):
            with self.assertRaises(ServiceError):
                annual_budget.save_budget(YEAR, [bad])

    def test_sender_cannot_approve_and_return_needs_reason(self):
        self._save()
        annual_budget.submit_budget(YEAR)
        with self.assertRaises(ServiceError):
            annual_budget.decide_budget(YEAR, 1)
        frappe.db.set_value("IMM Annual Budget", str(YEAR), "submitted_by", "Guest")
        with self.assertRaises(ServiceError):
            annual_budget.decide_budget(YEAR, 0, "")
        got = annual_budget.decide_budget(YEAR, 0, "Giảm khoản sửa")
        self.assertEqual((got["status"], got["return_reason"]), ("Nháp", "Giảm khoản sửa"))

    def test_approve_locks(self):
        self._save()
        annual_budget.submit_budget(YEAR)
        frappe.db.set_value("IMM Annual Budget", str(YEAR), "submitted_by", "Guest")
        self.assertEqual(annual_budget.decide_budget(YEAR, 1)["status"], "Đã duyệt")
        with self.assertRaises(ServiceError):
            self._save()
