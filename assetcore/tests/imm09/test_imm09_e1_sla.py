# Copyright (c) 2026, AssetCore Team
"""P1-E1 / ADR-IMM05-08 — ma trận SLA IMM-09 khoá theo ``risk_classification``.

TC-IMM05-E1-08: tài sản loại D (→ Critical) ưu tiên Emergency = 4 giờ (giá trị cũ của
Class III). Bảng giờ giữ nguyên: High/Critical ↔ Class III, Medium ↔ II, Low ↔ I.

Run: bench --site <site> run-tests --module assetcore.tests.imm09.test_imm09_e1_sla
"""
from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services.imm09 import get_sla_target
from assetcore.tests._helpers._asset_cleanup import purge_asset
from assetcore.tests._helpers.device_model import ensure_category, make_asset_of_model, make_device_model

_PREFIX = "_Test E1 SLA Model"


def tearDownModule():  # noqa: N802
    frappe.set_user("Administrator")
    for name in frappe.get_all("IMM Device Model", {"model_name": ["like", f"{_PREFIX}%"]}, pluck="name"):
        for a in frappe.get_all("AC Asset", {"device_model": name}, pluck="name"):
            purge_asset(a)
        frappe.delete_doc("IMM Device Model", name, force=True, ignore_permissions=True)
    frappe.db.commit()


class TestSlaMatrixByRiskClassification(FrappeTestCase):

    def test_matrix_keyed_by_risk_classification(self):
        expected = {
            ("Critical", "Emergency"): 4.0, ("High", "Emergency"): 4.0,
            ("High", "Urgent"): 24.0, ("Critical", "Normal"): 120.0,
            ("Medium", "Emergency"): 8.0, ("Medium", "Urgent"): 48.0, ("Medium", "Normal"): 72.0,
            ("Low", "Emergency"): 24.0, ("Low", "Urgent"): 72.0, ("Low", "Normal"): 480.0,
        }
        for (risk, prio), hours in expected.items():
            with self.subTest(risk=risk, prio=prio):
                self.assertEqual(get_sla_target(risk, prio), hours)

    def test_legacy_class_label_still_resolves(self):
        """Phiếu sửa chữa cũ lưu ``risk_class`` Class I–III vẫn ra đúng giờ."""
        self.assertEqual(get_sla_target("Class III", "Emergency"), 4.0)
        self.assertEqual(get_sla_target("Class I", "Normal"), 480.0)
        self.assertEqual(get_sla_target("", "Unknown"), 480.0)

    def test_tc08_class_d_asset_emergency_is_4h(self):
        frappe.set_user("Administrator")
        cat = ensure_category("_TestCatE1SLA")
        model = make_device_model(f"{_PREFIX} D {frappe.generate_hash(length=6)}", cat, byt_class="D")
        asset = make_asset_of_model(model, cat, "_Test E1 SLA Asset D")
        risk = frappe.db.get_value("AC Asset", asset, "risk_classification")
        self.assertEqual(risk, "Critical")
        self.assertEqual(get_sla_target(risk, "Emergency"), 4.0)
