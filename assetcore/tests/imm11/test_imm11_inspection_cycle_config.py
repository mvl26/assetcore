# Copyright (c) 2026, AssetCore Team
"""P1 #9 — chu kỳ kiểm định 6 loại TT05 Đ5 là CẤU HÌNH của site (Q3 chờ Bộ Y tế).

* Nạp lại fixture (migrate) không xoá chu kỳ đã nhập trên SPA.
* Mỗi lần đổi chu kỳ có vết (``Version``) và hiện ra ở danh mục.
* Chưa có chu kỳ ⇒ không gợi ý hạn (không tự tính), cờ ``cycle_configured`` = False.
"""
from __future__ import annotations

import frappe
from frappe.modules.import_file import import_doc
from frappe.tests.utils import FrappeTestCase

from assetcore.services import inspection as svc
from assetcore.tests._helpers import inspection_fixtures as fx


def _fixture_dict(name: str, **over) -> dict:
    """Bản ghi như trong ``fixtures/imm_inspection_regulation.json`` (chu kỳ để trống)."""
    d = frappe.get_doc(svc.DT_REGULATION, name).as_dict()
    out = {k: d.get(k) for k in ("code", "device_type_name", "regime", "legal_reference",
                                 "effective_from", "effective_to", "reminder_days",
                                 "plan_lead_days", "required_before_first_use",
                                 "required_after_major_repair")}
    out.update({"doctype": svc.DT_REGULATION, "name": name, "cycle_months": None,
                "cycle_source": None,
                "deadline_rule": [{k: r.get(k) for k in ("purchased_from", "purchased_to",
                                                         "deadline_type", "fixed_deadline",
                                                         "legal_reference")}
                                  for r in d.get("deadline_rule") or []]})
    out.update(over)
    return out


class TestInspectionCycleConfig(FrappeTestCase):
    def setUp(self) -> None:
        frappe.set_user("Administrator")

    def test_fixture_reimport_keeps_site_cycle(self) -> None:
        reg = fx.make_regulation("K", cycle_months=12)
        import_doc(_fixture_dict(reg), data_import=True)
        row = frappe.db.get_value(svc.DT_REGULATION, reg, ["cycle_months", "cycle_source"],
                                  as_dict=True)
        self.assertEqual(row.cycle_months, 12)
        self.assertEqual(row.cycle_source, "QĐ test")

    def test_fixture_fills_only_when_site_empty(self) -> None:
        reg = fx.make_regulation("E")
        import_doc(_fixture_dict(reg, cycle_months=24, cycle_source="QĐ BYT"), data_import=True)
        self.assertEqual(frappe.db.get_value(svc.DT_REGULATION, reg, "cycle_months"), 24)

    def test_keep_site_cycle_is_noop_for_new_rows(self) -> None:
        doc = frappe.get_doc({"doctype": svc.DT_REGULATION, "code": "P1-9-NEW-ROW",
                              "cycle_months": None, "cycle_source": None})
        svc.keep_site_cycle_on_import(doc)
        self.assertIsNone(doc.cycle_months)

    def test_cycle_change_is_audited_and_listed(self) -> None:
        reg = fx.make_regulation("H")
        svc.save_regulation({"name": reg, "cycle_months": 24, "cycle_source": "QĐ 123/QĐ-BYT"})
        row = next(r for r in svc.list_regulations() if r["name"] == reg)
        self.assertTrue(row["cycle_configured"])
        fields = {h["field"]: h for h in row["cycle_history"]}
        self.assertEqual(fields["cycle_months"]["new"], 24)
        self.assertEqual(fields["cycle_source"]["new"], "QĐ 123/QĐ-BYT")
        self.assertEqual(fields["cycle_months"]["by"], "Administrator")
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "ref_name": reg, "event_type": "legal_parameter_changed"}))

    def test_unconfigured_cycle_never_suggests_due_date(self) -> None:
        reg = fx.make_regulation("N")
        row = next(r for r in svc.list_regulations() if r["name"] == reg)
        self.assertFalse(row["cycle_configured"])
        self.assertEqual(row["cycle_history"], [])
        doc = frappe._dict(regulation=reg, inspection_date="2026-12-01")
        self.assertIsNone(svc.suggested_valid_until(doc))

    def test_cycle_without_source_rejected(self) -> None:
        reg = fx.make_regulation("S")
        with self.assertRaises(Exception):
            svc.save_regulation({"name": reg, "cycle_months": 12, "cycle_source": ""})
