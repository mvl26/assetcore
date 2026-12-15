# Copyright (c) 2026, AssetCore Team
"""IMM-16 — evaluator tỷ lệ có bộ lọc (ADR-IMM11-16, TC-IMM16-26…28) dùng cho INSP-001."""
from __future__ import annotations

import json

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import imm16
from assetcore.tests._helpers import inspection_fixtures as fx


def tearDownModule() -> None:  # noqa: N802
    assets = frappe.get_all("AC Asset", filters={"asset_name": ("like", f"{fx.PREFIX}%")},
                            pluck="name")
    fx.purge_e2(assets)
    frappe.db.commit()


class TestRatioRule(FrappeTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        fx.ensure_fields()

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self.dept = fx.make_department(None)
        reg = fx.make_regulation("Q")
        model = fx.make_model(reg)
        self.a_ok = fx.make_asset(model, commissioning_date="2026-03-01", department=self.dept)
        self.a_bad = fx.make_asset(model, commissioning_date="2026-03-01", department=self.dept)
        frappe.db.set_value("AC Asset", self.a_ok, "inspection_status", "Đạt")
        frappe.db.set_value("AC Asset", self.a_bad, "inspection_status", "Quá hạn")

    def _rule(self, td: dict) -> dict:
        doc = frappe.get_doc({
            "doctype": "IMM Compliance Rule", "rule_code": f"_TST-RATIO-{fx.uid()}",
            "rule_name": "Test ratio", "source_module": "IMM-11", "category": "Safety",
            "severity": "High", "evaluation_frequency": "Daily",
            "data_source_doctype": "AC Asset", "is_active": 1,
            "threshold_definition": json.dumps(td, ensure_ascii=False),
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        return frappe.get_doc("IMM Compliance Rule", doc.name).as_dict()

    def _td(self, **over) -> dict:
        td = {
            "metric": "ratio", "op": "<", "value": 100,
            "numerator_filters": {"department": self.dept, "inspection_status": "Đạt"},
            "denominator_filters": {"department": self.dept},
            "per_record_findings": {"filters": {
                "department": self.dept, "inspection_status": ["in", ["Quá hạn", "Không đạt"]]}},
        }
        td.update(over)
        return td

    def _findings(self, rule: str) -> list[dict]:
        return frappe.get_all("IMM Compliance Finding", filters={"rule": rule},
                              fields=["name", "asset", "current_value"])

    def test_tc26_ratio_below_threshold_creates_per_record_findings(self) -> None:
        rule = self._rule(self._td())
        res = imm16._evaluate_ratio_rule(rule, "AC Asset", json.loads(rule.threshold_definition))
        self.assertEqual(res["pct"], 50.0)
        rows = self._findings(rule.name)
        self.assertEqual([r.asset for r in rows], [self.a_bad])
        self.assertEqual(rows[0].current_value, "50.0")

    def test_tc27_idempotent_while_finding_open(self) -> None:
        rule = self._rule(self._td())
        imm16._evaluate_single_rule(rule)
        imm16._evaluate_single_rule(rule)
        self.assertEqual(len(self._findings(rule.name)), 1)

    def test_tc28_invalid_filter_is_skipped(self) -> None:
        bad = self._td(numerator_filters={"not_a_field; DROP": 1})
        rule = self._rule(bad)
        self.assertIsNone(imm16._evaluate_ratio_rule(rule, "AC Asset", bad))
        self.assertFalse(self._findings(rule.name))
        bad_op = self._td(denominator_filters={"department": ["sleep", 1]})
        self.assertIsNone(imm16._evaluate_ratio_rule(rule, "AC Asset", bad_op))

    def test_full_compliance_no_finding(self) -> None:
        frappe.db.set_value("AC Asset", self.a_bad, "inspection_status", "Đạt")
        rule = self._rule(self._td())
        res = imm16._evaluate_ratio_rule(rule, "AC Asset", json.loads(rule.threshold_definition))
        self.assertEqual(res["pct"], 100.0)
        self.assertFalse(self._findings(rule.name))

    def test_count_rule_still_uses_legacy_branch(self) -> None:
        rule = self._rule({"op": ">", "value": 10 ** 9})
        imm16._evaluate_single_rule(rule)
        self.assertFalse(self._findings(rule.name))

    def test_insp_001_seeded(self) -> None:
        from assetcore.patches.v3_2 import __name__ as _pkg  # noqa: F401

        mod = frappe.get_module("assetcore.patches.v3_2.014_inspection_setup")
        name = mod.ensure_insp_001()
        td = json.loads(frappe.db.get_value("IMM Compliance Rule", name, "threshold_definition"))
        self.assertEqual(td["metric"], "ratio")
        self.assertEqual(frappe.db.get_value("IMM Compliance Rule", name, "category"), "Safety")
