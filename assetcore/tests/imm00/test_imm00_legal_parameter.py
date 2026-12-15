# Copyright (c) 2026, AssetCore Team
"""IMM-00 §P1-E5 — ``IMM Legal Parameter`` (ADR-IMM00-E5-04).

Tham số pháp lý có hiệu lực theo ngày: đọc qua ``legal_config.get_parameter``, không
chồng khoảng hiệu lực cho cùng mã, ép kiểu theo ``value_type``, có audit khi đổi.

Run: bench --site <site> run-tests --app assetcore \
        --module assetcore.tests.imm00.test_imm00_legal_parameter
"""
from __future__ import annotations

import json
import os
from datetime import date

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services.shared import ServiceError, legal_config
from assetcore.tests._helpers.e5_norm import ensure_legal_params
from assetcore.tests._helpers.paths import FIXTURES_DIR
from assetcore.utils.messages import MSG

DT = "IMM Legal Parameter"
E6B_PARAMS = {"SERVICE_VOLUME_CONTRACT_MAX_YEARS", "BIDDING_LAW_60_2026_EFFECTIVE",
              "PLACED_AGREEMENT_REMINDER_DAYS", "PLACED_VOLUME_DEVIATION_PCT"}


class TestLegalParameterFixture(FrappeTestCase):

    def test_fixture_has_spec_params(self) -> None:
        with open(os.path.join(FIXTURES_DIR, "imm_legal_parameter.json"),
                  encoding="utf-8") as fh:
            rows = json.load(fh)
        codes = {r["param_code"] for r in rows}
        self.assertTrue(E6B_PARAMS <= codes)
        self.assertTrue({"NORM_DEFAULT_VALIDITY_YEARS", "NORM_EXPIRY_REMINDER_DAYS"} <= codes)
        dev = [r for r in rows if r["param_code"] == "PLACED_VOLUME_DEVIATION_PCT"][0]
        self.assertEqual(str(dev["value"]), "20")
        for r in rows:
            self.assertTrue(r.get("legal_reference") or r.get("description"), r["param_code"])


class TestLegalParameterRead(FrappeTestCase):

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self._sp = "e5lp"
        frappe.db.savepoint(self._sp)
        ensure_legal_params()

    def tearDown(self) -> None:
        frappe.db.rollback(save_point=self._sp)

    def test_cast_by_type(self) -> None:
        self.assertEqual(legal_config.get_parameter("NORM_DEFAULT_VALIDITY_YEARS"), 3)
        self.assertEqual(legal_config.get_parameter("PLACED_AGREEMENT_REMINDER_DAYS"), [90, 30])
        self.assertEqual(legal_config.get_parameter("BIDDING_LAW_60_2026_EFFECTIVE"),
                         date(2027, 3, 1))
        self.assertEqual(legal_config.get_parameter("PLACED_VOLUME_DEVIATION_PCT", cast=float),
                         20.0)

    def test_missing_raises(self) -> None:
        with self.assertRaises(ServiceError) as ctx:
            legal_config.get_parameter("_E5_KHONG_TON_TAI")
        self.assertEqual(ctx.exception.message_code, MSG.CFG_LEGAL_PARAM_MISSING)

    def test_effective_by_date_and_no_overlap(self) -> None:
        frappe.get_doc({"doctype": DT, "param_code": "_E5_TEST", "value": "5",
                        "value_type": "Số", "legal_reference": "Test E5 — Đ1",
                        "effective_from": "2026-01-01",
                        "effective_to": "2026-12-31"}).insert(ignore_permissions=True)
        frappe.get_doc({"doctype": DT, "param_code": "_E5_TEST", "value": "7",
                        "value_type": "Số", "legal_reference": "Test E5 — Đ1",
                        "effective_from": "2027-01-01"}).insert(
            ignore_permissions=True)
        self.assertEqual(legal_config.get_parameter("_E5_TEST", "2026-06-01"), 5)
        self.assertEqual(legal_config.get_parameter("_E5_TEST", "2027-06-01"), 7)
        with self.assertRaises(Exception):
            frappe.get_doc({"doctype": DT, "param_code": "_E5_TEST", "value": "9",
                            "value_type": "Số", "legal_reference": "Test E5 — Đ1",
                        "effective_from": "2026-06-01",
                            "effective_to": "2026-07-01"}).insert(ignore_permissions=True)

    def test_invalid_value_rejected(self) -> None:
        with self.assertRaises(Exception):
            frappe.get_doc({"doctype": DT, "param_code": "_E5_BAD", "value": "abc",
                            "value_type": "Số", "legal_reference": "Test E5 — Đ1",
                        "effective_from": "2026-01-01"}).insert(
                ignore_permissions=True)

    def test_change_is_audited(self) -> None:
        doc = frappe.get_doc({"doctype": DT, "param_code": "_E5_AUD", "value": "1",
                              "value_type": "Số", "legal_reference": "Test E5 — Đ1",
                        "effective_from": "2026-01-01"}).insert(
            ignore_permissions=True)
        doc.value = "2"
        doc.save(ignore_permissions=True)
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "event_type": "legal_parameter_changed", "ref_name": doc.name}))
