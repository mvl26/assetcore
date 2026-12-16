# Copyright (c) 2026, AssetCore Team
"""Fixture dùng chung cho test P1-E7 (tiếp nhận thiết bị tài trợ — IMM-04).

Mỗi test chạy trong savepoint riêng (``FrappeTestCase`` chỉ rollback cuối class).
Thông báo (``notifications._dispatch``) được mock để không gửi thật.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import nowdate

from assetcore.services import donation as svc
from assetcore.tests._helpers.device_model import ensure_category, make_device_model
from assetcore.tests._helpers.e5_norm import ensure_legal_params, set_profile
from assetcore.tests._helpers.paths import FIXTURES_DIR

DT_OFFER = "IMM Donation Offer"
DT_TEMPLATE = "IMM Donation Checklist Template"
DT_COMM = "Asset Commissioning"
_PROFILE = "IMM Hospital Profile"
_HP_CACHE = "ac_hospital_profile"
FILE = "/files/_e7_test.pdf"


def uid() -> str:
    """Hậu tố duy nhất cho tên bản ghi test."""
    return f"{int(time.time() * 1000) % 10_000_000}{frappe.generate_hash(length=4)}"


def ensure_default_template() -> str:
    """Template mặc định ``WHO-DONATIONS-2011-PL1`` (fixture có thể chưa nạp trên site test)."""
    path = os.path.join(FIXTURES_DIR, "imm_donation_checklist_template.json")
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh)
    for r in rows:
        if not frappe.db.exists(DT_TEMPLATE, r["name"]):
            doc = frappe.get_doc({k: v for k, v in r.items() if k not in ("modified",)})
            doc.insert(ignore_permissions=True, set_name=r["name"])
    return rows[0]["name"]


def set_authority_rules(rules: list[dict]) -> None:
    """Thay bảng phân cấp thẩm quyền nhận tài trợ trên hồ sơ bệnh viện."""
    prof = frappe.get_single(_PROFILE)
    prof.set("donation_authority_rules", [])
    for r in rules:
        prof.append("donation_authority_rules", {"effective_from": "2026-01-01", **r})
    prof.flags.ignore_mandatory = True
    prof.flags.ignore_validate = True
    prof.save(ignore_permissions=True)
    frappe.cache.delete_value(_HP_CACHE)


DEFAULT_RULES = [
    {"donation_form": f, "min_value": 0, "max_value": 0,
     "authority_level": "Thủ trưởng đơn vị", "legal_reference": "Quy chế test E7"}
    for f in ("Tặng cho", "Viện trợ không hoàn lại", "Tài trợ theo chương trình, dự án")
]


class DonationFixture(FrappeTestCase):
    """Dựng khoa, model, đề nghị tài trợ và đi qua các bước workflow."""

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self._sp = f"e7_{frappe.generate_hash(length=8)}"
        frappe.db.savepoint(self._sp)
        ensure_legal_params()
        set_profile(public=True)
        ensure_default_template()
        set_authority_rules(DEFAULT_RULES)
        self._dispatch = mock.patch("assetcore.services.notifications._dispatch")
        self.dispatch = self._dispatch.start()

    def tearDown(self) -> None:
        self._dispatch.stop()
        frappe.set_user("Administrator")
        frappe.db.rollback(save_point=self._sp)
        frappe.cache.delete_value(_HP_CACHE)

    # ── master ──────────────────────────────────────────────────────────────
    def dept(self) -> str:
        return frappe.get_doc({"doctype": "AC Department",
                               "department_name": f"_E7 Khoa {uid()}"}).insert(
            ignore_permissions=True).name

    def model(self) -> str:
        cat = ensure_category("_E7 Thiết bị tài trợ")
        return make_device_model(f"_E7 Máy siêu âm {uid()}", cat, "B")

    # ── đề nghị ─────────────────────────────────────────────────────────────
    def item(self, **extra) -> dict:
        row = {"device_model": self.model(), "qty": 1, "condition": "Mới",
               "registration_no": f"SLH-{uid()}", "declared_unit_value": 100_000_000}
        row.update(extra)
        return row

    def payload(self, items: list[dict] | None = None, **extra) -> dict:
        data = {"donor_name": f"_E7 Quỹ thiện nguyện {uid()}", "donor_type": "Tổ chức trong nước",
                "donation_form": "Tặng cho", "receiving_department": self.dept(),
                "items": items if items is not None else [self.item()]}
        data.update(extra)
        return data

    def offer(self, items: list[dict] | None = None, **extra) -> str:
        return svc.create_donation_offer(self.payload(items, **extra))["name"]

    def doc(self, name: str):
        return frappe.get_doc(DT_OFFER, name)

    def answer_all(self, name: str, answer: str = svc.ANSWER_PASS) -> dict:
        doc = self.doc(name)
        answers = []
        for r in doc.assessment:
            a = answer
            if r.template_item == svc.REGISTRATION_ITEM_KEY and svc.registration_missing_rows(doc.items):
                a = svc.ANSWER_FAIL
            ans: dict[str, Any] = {"row": r.name, "answer": a}
            if a == svc.ANSWER_FAIL:
                ans["note"] = "Không đạt (test)"
            answers.append(ans)
        return svc.answer_donation_criteria(name, answers)

    def go(self, name: str, action: str, **values) -> dict:
        return svc.transition_donation_offer(name, action, values or None)

    def to_committee(self, name: str | None = None, **extra) -> str:
        name = name or self.offer(**extra)
        self.go(name, "send_assessment")
        self.answer_all(name)
        self.go(name, "submit_committee")
        return name

    def to_pending(self, name: str | None = None, **extra) -> str:
        name = self.to_committee(name, **extra)
        self.go(name, "submit_decision", committee_conclusion=svc.CONCLUSION_ACCEPT,
                committee_minutes_file=FILE)
        return name

    def decision_values(self, value: float = 100_000_000, **extra) -> dict:
        vals = {"decision_no": f"QĐ-{uid()}", "decision_date": nowdate(), "decision_file": FILE,
                "valuation_method": "Giá trị ghi trên hồ sơ tặng", "recognized_value": value}
        vals.update(extra)
        return vals

    def to_accepted(self, name: str | None = None, value: float = 100_000_000, **extra) -> str:
        name = self.to_pending(name, **extra)
        self.go(name, "accept", **self.decision_values(value))
        return name

    def to_in_hospital(self, name: str | None = None, **extra) -> str:
        name = self.to_accepted(name, **extra)
        self.go(name, "confirm_received", received_date=nowdate(), handover_minutes=FILE)
        return name

    def comms(self, name: str) -> list:
        return frappe.get_all(DT_COMM, filters={"donation_offer": name},
                              fields=["name", "docstatus", "workflow_state", "purchase_price",
                                      "vendor_serial_no", "source_type", "master_item"],
                              order_by="donation_item_row asc, donation_unit_index asc")

    def finish_comm(self, comm: str, state: str = "Clinical Release") -> None:
        """Mô phỏng phiếu nghiệm thu đi tới trạng thái cuối (docstatus 1) rồi gọi hook."""
        frappe.db.set_value(DT_COMM, comm, {"docstatus": 1, "workflow_state": state},
                            update_modified=False)
        svc.on_commissioning_finished(frappe.get_doc(DT_COMM, comm))

    def audits(self, name: str) -> list[str]:
        return frappe.get_all("IMM Audit Trail", filters={"ref_name": name}, pluck="event_type",
                              order_by="creation asc")

    def assertMsg(self, ctx, code: str) -> None:
        self.assertEqual(getattr(ctx.exception, "message_code", None), code,
                         getattr(ctx.exception, "message", ctx.exception))
