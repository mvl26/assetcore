# Copyright (c) 2026, AssetCore Team
"""Hạn mức duyệt chi sửa chữa — SPEC_nghiep_vu_moi_dot_5.md §6."""
from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import repair_cost as svc
from assetcore.services.shared.errors import ServiceError


def _repair(**kw) -> frappe._dict:
    return frappe._dict({"name": "X", "cost_bearer": "Bệnh viện", "external_service_cost": 10_000_000, **kw})


class TestRepairCost(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.delete("IMM Approval Limit")

    def _limits(self, mine, **limits):
        for p in (patch.object(svc, "_active_limits", return_value=limits),
                  patch.object(svc, "limit_of", return_value=mine)):
            p.start()
            self.addCleanup(p.stop)

    def test_no_limit_configured_changes_nothing(self):
        svc.assert_cost_approved(_repair())

    def test_over_limit_blocked_until_approved(self):
        self._limits(5_000_000, R=5_000_000)
        with self.assertRaises(ServiceError):
            svc.assert_cost_approved(_repair())
        with patch.object(svc, "approved_amount", return_value=10_000_000):
            svc.assert_cost_approved(_repair())
        with patch.object(svc, "approved_amount", return_value=9_000_000), self.assertRaises(ServiceError):
            svc.assert_cost_approved(_repair())

    def test_within_limit_or_paid_by_supplier_passes(self):
        self._limits(10_000_000, R=10_000_000)
        svc.assert_cost_approved(_repair())
        self.assertEqual(svc.hospital_cost(_repair(cost_bearer="Nhà cung cấp")), 0)

    def test_cost_adds_parts_labor_external(self):
        r = _repair(labor_cost=1, external_service_cost=2, spare_parts_used=[{"qty": 2, "unit_cost": 5}])
        self.assertEqual(svc.hospital_cost(r), 13)

    def test_limit_needs_amount_unless_unlimited(self):
        base = {"role": "Repair Manager", "legal_reference": "TEST", "effective_from": "2026-01-01"}
        with self.assertRaises(frappe.ValidationError):
            svc.save_limit({**base, "max_amount": 0})
        svc.save_limit({**base, "unlimited": 1})
        self.assertEqual(svc._active_limits()["Repair Manager"], svc.UNLIMITED)

    def test_request_then_decide(self):
        rows = frappe.get_all("Asset Repair", filters={"status": ["not in", list(svc._CLOSED)]}, pluck="name", limit=1)
        if not rows:
            self.skipTest("site không có phiếu sửa đang mở")
        frappe.db.delete("IMM Repair Cost Approval", {"repair": rows[0]})
        svc.save_limit({"role": "Repair Manager", "legal_reference": "TEST", "effective_from": "2026-01-01",
                        "max_amount": 1_000})
        name = svc.request_approval(rows[0], 500, "Mua bo mạch")["name"]
        with self.assertRaises(ServiceError):
            svc.request_approval(rows[0], 600, "Lần hai")
        with self.assertRaises(ServiceError):
            svc.decide(name, 1)
        frappe.db.set_value("IMM Repair Cost Approval", name, "requested_by", "Guest")
        with patch.object(svc, "limit_of", return_value=100), self.assertRaises(ServiceError):
            svc.decide(name, 1)
        self.assertEqual(svc.decide(name, 1)["status"], "Đã duyệt")
        self.assertEqual(svc.approved_amount(rows[0]), 500)
