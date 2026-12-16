# Copyright (c) 2026, AssetCore Team
"""P1-E6 #14 + #25 — hàng trúng thầu theo TT 57/2025 và báo cáo phân nhóm theo gói thầu.

* #14: giấy phép lưu hành trên ``AC Purchase``, ``meets_group`` (khung — điều kiện cặp nhóm
  chờ pháp chế), chặn nghiệm thu khi gói thuộc diện TT 57 mà chưa có giấy phép.
* #25: ``byt_device_class`` fetch vào dòng hàng; báo cáo ``tt57_grouping_report``.
"""
from __future__ import annotations

import json
import os
import time
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import imm03 as svc
from assetcore.services import imm03_tt57_award as award
from assetcore.tests._helpers.paths import DOCTYPE_DIR
from assetcore.utils.messages import MSG


def _uid() -> str:
    return f"{int(time.time() * 1000) % 10_000_000}{frappe.generate_hash(length=4)}"


def _fields(name: str) -> dict:
    with open(os.path.join(DOCTYPE_DIR, name, f"{name}.json"), encoding="utf-8") as fh:
        return {f["fieldname"]: f for f in json.load(fh)["fields"]}


class _DbBase(FrappeTestCase):
    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self._sp = f"tt57a_{frappe.generate_hash(length=8)}"
        frappe.db.savepoint(self._sp)

    def tearDown(self) -> None:
        frappe.db.rollback(save_point=self._sp)

    @staticmethod
    def ins(doctype: str, **fields) -> str:
        doc = frappe.get_doc({"doctype": doctype, **fields})
        doc.name = fields.get("name") or f"_TT57A-{doctype[:6]}-{_uid()}"
        doc.db_insert()
        return doc.name

    def decision(self, plan_approved: str | None, groups: list[str | None]) -> str:
        plan = self.ins("IMM Procurement Plan", approved_date=plan_approved) if plan_approved else None
        name = self.ins("IMM Procurement Decision", plan_ref=plan, workflow_state="Draft", docstatus=0)
        for i, g in enumerate(groups, start=1):
            self.ins("IMM Procurement Item", parent=name, parenttype="IMM Procurement Decision",
                     parentfield="items", idx=i, item_description=f"Hàng {i}", tt57_group=g,
                     grouping_doc="/private/files/pn.pdf" if g == "Nhóm 1" else None)
        return name


class TestMeetsGroup(FrappeTestCase):
    def test_odd_group_needs_appendix_authority(self) -> None:
        self.assertFalse(award.compute_meets_group("Nhóm 1", [{"licence_no": "X", "in_appendix": 0}]))
        self.assertTrue(award.compute_meets_group("Nhóm 3", [{"licence_no": "X", "in_appendix": 1}]))

    def test_even_group_needs_any_licence(self) -> None:
        self.assertTrue(award.compute_meets_group("Nhóm 2", [{"licence_no": "X", "in_appendix": 0}]))
        self.assertFalse(award.compute_meets_group("Nhóm 6", [{"licence_no": " ", "in_appendix": 1}]))

    def test_ungrouped_or_empty_is_met(self) -> None:
        self.assertTrue(award.compute_meets_group("Không phân nhóm", []))
        self.assertTrue(award.compute_meets_group(None, []))

    def test_enforcement_off_by_default(self) -> None:
        with patch.dict(frappe.conf, {award.ENFORCE_FLAG: 0}):
            self.assertFalse(award.enforce_meets_group())


class TestSchema(FrappeTestCase):
    def test_purchase_award_fields(self) -> None:
        f = _fields("ac_purchase")
        self.assertEqual(f["marketing_authorisations"]["options"], "IMM Marketing Authorisation")
        for fn in ("awarded_group", "appraisal_confirmed", "appraisal_file", "marketing_authorisations"):
            self.assertEqual(f[fn].get("allow_on_submit"), 1, fn)
        self.assertEqual(f["meets_group"].get("read_only"), 1)
        self.assertEqual(f["awarded_group"]["options"], _fields("imm_procurement_item")["tt57_group"]["options"])

    def test_item_fetches_device_class(self) -> None:
        f = _fields("imm_procurement_item")["byt_device_class"]
        self.assertEqual(f["fetch_from"], "device_model.byt_device_class")
        self.assertEqual(f.get("read_only"), 1)

    def test_hooks_registered(self) -> None:
        h = frappe.get_hooks("doc_events")
        self.assertIn(f"{award.__name__}.apply_award_fields", h["AC Purchase"]["validate"])
        self.assertIn(f"{award.__name__}.apply_award_fields", h["AC Purchase"]["before_update_after_submit"])
        self.assertIn(f"{award.__name__}.gate_commissioning", h["Asset Commissioning"]["before_submit"])


class TestAwardFields(_DbBase):
    def test_default_group_from_single_group_decision(self) -> None:
        self.assertEqual(award.default_awarded_group(self.decision(None, ["Nhóm 2", "Nhóm 2"])), "Nhóm 2")
        self.assertIsNone(award.default_awarded_group(self.decision(None, ["Nhóm 1", "Nhóm 2"])))

    def test_apply_sets_group_and_meets_flag(self) -> None:
        dec = self.decision(None, ["Nhóm 2"])
        doc = frappe._dict(procurement_decision_ref=dec, awarded_group=None,
                           marketing_authorisations=[frappe._dict(licence_no="GP-1", authority=None)])
        award.apply_award_fields(doc)
        self.assertEqual(doc.awarded_group, "Nhóm 2")
        self.assertEqual(doc.meets_group, 1)
        doc.awarded_group = "Nhóm 1"  # lẻ ⇒ cần cơ quan thuộc Phụ lục
        award.apply_award_fields(doc)
        self.assertEqual(doc.meets_group, 0)


class TestCommissioningGate(_DbBase):
    def purchase(self, **fields) -> str:
        return self.ins("AC Purchase", supplier="_TT57A-SUP", docstatus=1, **fields)

    def licence(self, purchase: str, **fields) -> None:
        self.ins("IMM Marketing Authorisation", parent=purchase, parenttype="AC Purchase",
                 parentfield="marketing_authorisations", idx=1, **fields)

    def gate(self, po: str, *, applies: bool = True, enforce: int = 0) -> str:
        frappe.local.response = frappe._dict()
        with patch.object(award, "tt57_applies_to_purchase", return_value=applies), \
             patch.dict(frappe.conf, {award.ENFORCE_FLAG: enforce}):
            try:
                award.gate_commissioning(frappe._dict(po_reference=po))
            except frappe.ValidationError:
                return frappe.local.response.get("message_code", "")
        return ""

    def test_missing_licence_blocks(self) -> None:
        po = self.purchase(awarded_group="Nhóm 1")
        self.assertEqual(self.gate(po), MSG.IMM03_TT57_LICENCE_MISSING)

    def test_not_applicable_or_ungrouped_passes(self) -> None:
        self.assertEqual(self.gate(self.purchase(awarded_group="Nhóm 1"), applies=False), "")
        self.assertEqual(self.gate(self.purchase(awarded_group="Không phân nhóm")), "")

    def test_meets_group_enforced_only_when_configured(self) -> None:
        po = self.purchase(awarded_group="Nhóm 1", meets_group=0)
        self.licence(po, licence_no="GP-9", in_appendix=0)
        self.assertEqual(self.gate(po), "")
        self.assertEqual(self.gate(po, enforce=1), MSG.IMM03_TT57_GROUP_NOT_MET)
        frappe.db.set_value("AC Purchase", po, "appraisal_confirmed", 1)
        self.assertEqual(self.gate(po, enforce=1), "")


class TestGroupingReport(_DbBase):
    def test_counts_by_group_missing_group_and_doc(self) -> None:
        applied = self.decision("2027-02-01", ["Nhóm 1", "Nhóm 4", None])
        before = self.decision("2026-06-01", [None])
        with patch.object(svc, "_tt57_effective_from", return_value=frappe.utils.getdate("2027-01-01")):
            out = svc.tt57_grouping_report()
        pk = {p["decision"]: p for p in out["packages"]}
        a = pk[applied]
        self.assertTrue(a["applies"])
        self.assertEqual(a["items_count"], 3)
        self.assertEqual(a["by_group"]["Nhóm 1"], 1)
        self.assertEqual(a["by_group"]["Nhóm 4"], 1)
        self.assertEqual(a["missing_group"], 1)
        self.assertEqual(a["missing_doc"], 1)  # Nhóm 4 chưa có văn bản
        b = pk[before]
        self.assertFalse(b["applies"])
        self.assertEqual(b["missing_group"], 0)
        self.assertEqual(out["groups"][-1], "Không phân nhóm")
        self.assertGreaterEqual(out["totals"]["items"], 4)

    def test_filter_by_plan(self) -> None:
        dec = self.decision("2027-02-01", ["Nhóm 2"])
        plan = frappe.db.get_value("IMM Procurement Decision", dec, "plan_ref")
        out = svc.tt57_grouping_report(plan_ref=plan)
        self.assertEqual([p["decision"] for p in out["packages"]], [dec])
