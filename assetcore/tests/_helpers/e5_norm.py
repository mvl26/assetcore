# Copyright (c) 2026, AssetCore Team
"""Fixture dùng chung cho test P1-E5 (định mức TT 10/2026) — IMM-01 và IMM-02.

Mỗi test chạy trong savepoint riêng (``FrappeTestCase`` chỉ rollback cuối class).
"""
from __future__ import annotations

import json
import os
import time

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, nowdate

from assetcore.services import imm01_norm as svc
from assetcore.tests._helpers.paths import FIXTURES_DIR

DT_NORM = "IMM Equipment Norm"
DT_NR = "IMM Needs Request"
_PROFILE = "IMM Hospital Profile"
_HP_CACHE = "ac_hospital_profile"


def _uid() -> str:
    return f"{int(time.time() * 1000) % 10_000_000}{frappe.generate_hash(length=4)}"


def set_profile(*, public: bool = True, complete: bool = True,
                enabled: bool | None = None) -> None:
    """Hồ sơ bệnh viện cho test (ghi thẳng Singles trong savepoint)."""
    vals = {
        "ownership_type": "Công lập" if public else "Ngoài công lập",
        "public_asset_rules_apply": 1 if public else 0,
        "accounting_regime": "TT 24/2024/TT-BTC (hành chính, sự nghiệp)" if complete else "",
        "governing_body": "Sở Y tế (test E5)" if complete else "",
        "norm_check_enabled": int(public if enabled is None else enabled),
    }
    for k, v in vals.items():
        frappe.db.set_single_value(_PROFILE, k, v)
    frappe.cache.delete_value(_HP_CACHE)


def ensure_legal_params() -> None:
    """Fixture ``IMM Legal Parameter`` có thể chưa import trên site test."""
    path = os.path.join(FIXTURES_DIR, "imm_legal_parameter.json")
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh)
    for r in rows:
        if not frappe.db.exists("IMM Legal Parameter", r["name"]):
            doc = frappe.get_doc({k: v for k, v in r.items() if k not in ("modified",)})
            doc.insert(ignore_permissions=True, set_name=r["name"])


class NormFixture(FrappeTestCase):
    """Dựng dữ liệu (khoa, category, chủng loại, tài sản, NR, định mức)."""

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self._sp = f"e5n_{frappe.generate_hash(length=8)}"
        frappe.db.savepoint(self._sp)
        ensure_legal_params()
        set_profile(public=True)

    def tearDown(self) -> None:
        frappe.set_user("Administrator")
        frappe.db.rollback(save_point=self._sp)
        frappe.cache.delete_value(_HP_CACHE)

    # ── master ──────────────────────────────────────────────────────────────
    def dept(self, label: str = "Hồi sức") -> str:
        return frappe.get_doc({"doctype": "AC Department",
                               "department_name": f"_E5 {label} {_uid()}"}).insert(
            ignore_permissions=True).name

    def etype(self, label: str = "Máy thở") -> str:
        code = f"_E5-{_uid()}"
        frappe.get_doc({"doctype": "IMM Equipment Type", "type_code": code,
                        "type_name": f"{label} {code}"}).insert(ignore_permissions=True)
        return code

    def category(self, etype: str | None) -> str:
        return frappe.get_doc({"doctype": "AC Asset Category",
                               "category_name": f"_E5 Cat {_uid()}",
                               "default_equipment_type": etype}).insert(
            ignore_permissions=True).name

    def assets(self, cat: str, dept: str, n: int, **extra) -> list[str]:
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        out = []
        try:
            for _i in range(n):
                out.append(frappe.get_doc({
                    "doctype": "AC Asset", "asset_name": f"_E5 Asset {_uid()}",
                    "asset_category": cat, "department": dept, "lifecycle_status": "Active",
                    "manufacturer_sn": f"SN-E5-{_uid()}", **extra,
                }).insert(ignore_permissions=True).name)
        finally:
            frappe.flags.in_install = prev
        return out

    def nr(self, cat: str, dept: str, qty: int, *, approved: bool = False,
           request_type: str = "New", insert: bool = True):
        doc = frappe.new_doc(DT_NR)
        doc.update({
            "request_date": nowdate(), "request_type": request_type,
            "requesting_department": dept, "device_category": cat, "quantity": qty,
            "target_year": getdate(nowdate()).year + 1,
            "clinical_justification": "Đề xuất thử nghiệm định mức E5 — đủ ký tự mô tả.",
        })
        if not insert:
            return doc
        doc.insert(ignore_permissions=True)
        if approved:
            frappe.db.set_value(DT_NR, doc.name, {"docstatus": 1, "workflow_state": "Approved"})
        return doc

    def norm(self, lines: list[dict], *, state: str = "Issued", valid_from=None,
             valid_to=None, decision_file: str | None = "/files/qd-dinh-muc.pdf"):
        doc = frappe.get_doc({
            "doctype": DT_NORM, "decision_no": f"QĐ-{_uid()}/BV",
            "decision_date": nowdate(), "issued_by": "Giám đốc",
            "decision_file": decision_file,
            "valid_from": valid_from or add_days(nowdate(), -30), "valid_to": valid_to,
            "lines": lines,
        }).insert(ignore_permissions=True)
        if state in ("Pending Approval", "Issued", "Published"):
            doc = apply_workflow(doc, svc.NormAction.SUBMIT)
        if state in ("Issued", "Published"):
            doc = apply_workflow(doc, svc.NormAction.ISSUE)
        if state == "Published":
            doc.published_on = nowdate()
            doc.publication_url = "https://bv.example.vn/cong-khai/dinh-muc"
            doc.save(ignore_permissions=True)
            doc = apply_workflow(doc, svc.NormAction.PUBLISH)
        return doc

    def scenario_ventilator(self, *, max_qty: int = 20, current: int = 18,
                            pending_nr: int = 1):
        """Định mức máy thở khoa Hồi sức = 20; hiện có 18; đang mua 1 (NR đã duyệt)."""
        dept, t = self.dept(), self.etype()
        cat = self.category(t)
        self.assets(cat, dept, current)
        norm = self.norm([{"equipment_type": t, "department": dept, "max_quantity": max_qty}])
        if pending_nr:
            self.nr(cat, dept, pending_nr, approved=True)
        return dept, t, cat, norm

    def assertMsg(self, ctx, code: str) -> None:  # noqa: N802
        self.assertEqual(getattr(ctx.exception, "message_code", None), code,
                         f"Kỳ vọng {code}, nhận {ctx.exception!r}")
