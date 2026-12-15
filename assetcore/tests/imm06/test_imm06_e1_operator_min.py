# Copyright (c) 2026, AssetCore Team
"""P1-E1 / G-E1-08 — IMM-06 số người vận hành tối thiểu theo ``risk_classification``.

Lỗi sẵn có (OQ-E1-08): ``services/imm06.py`` so ``risk_classification == "Class III"``
nhưng trường chỉ có Low/Medium/High/Critical ⇒ điều kiện không bao giờ đúng. Sửa:
High/Critical (tương đương Class III cũ) cần tối thiểu 2 người; còn lại 1.

TC-IMM05-E1-15. Run: bench --site <site> run-tests --module assetcore.tests.imm06.test_imm06_e1_operator_min
"""
from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services.imm06 import get_asset_operator_coverage, required_operator_min
from assetcore.tests._helpers._asset_cleanup import purge_asset
from assetcore.tests._helpers.device_model import ensure_category, make_asset_of_model, make_device_model

_PREFIX = "_Test E1 Op Model"


def tearDownModule():  # noqa: N802
    frappe.set_user("Administrator")
    for name in frappe.get_all("IMM Device Model", {"model_name": ["like", f"{_PREFIX}%"]}, pluck="name"):
        for a in frappe.get_all("AC Asset", {"device_model": name}, pluck="name"):
            purge_asset(a)
        frappe.delete_doc("IMM Device Model", name, force=True, ignore_permissions=True)
    frappe.db.commit()


class TestOperatorMinimumByRisk(FrappeTestCase):

    def test_required_min_predicate(self):
        for risk, n in (("Critical", 2), ("High", 2), ("Medium", 1), ("Low", 1), ("", 1),
                        ("Class III", 1)):
            with self.subTest(risk=risk):
                self.assertEqual(required_operator_min(risk), n)

    def test_tc15_high_needs_two_low_needs_one(self):
        frappe.set_user("Administrator")
        cat = ensure_category("_TestCatE1Op")
        m_c = make_device_model(f"{_PREFIX} C {frappe.generate_hash(length=6)}", cat, byt_class="C")
        m_a = make_device_model(f"{_PREFIX} A {frappe.generate_hash(length=6)}", cat, byt_class="A")
        high = make_asset_of_model(m_c, cat, "_Test E1 Op High")
        low = make_asset_of_model(m_a, cat, "_Test E1 Op Low")
        self.assertEqual(get_asset_operator_coverage(high)["required_min"], 2)
        self.assertEqual(get_asset_operator_coverage(low)["required_min"], 1)
