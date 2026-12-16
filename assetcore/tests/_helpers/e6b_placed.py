# Copyright (c) 2026, AssetCore Team
"""Fixture dùng chung cho test P1-E6b (thiết bị đặt, mượn — IMM-03).

Mỗi test chạy trong savepoint riêng (``FrappeTestCase`` chỉ rollback cuối class). Các đường
có ``frappe.db.commit()`` (``confirm_receipt``, ``run_due_depreciation``) phải được gọi
trong ``self.no_commit()`` để không thoát savepoint.
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Iterator
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_months, nowdate

from assetcore.services import imm03_placed as svc
from assetcore.tests._helpers.e5_norm import ensure_legal_params, set_profile

DT_PEA = "IMM Placed Equipment Agreement"
_HP_CACHE = "ac_hospital_profile"


def uid() -> str:
    return f"{int(time.time() * 1000) % 10_000_000}{frappe.generate_hash(length=4)}"


class PlacedFixture(FrappeTestCase):
    """Dựng NCC, khoa, tài sản, hợp đồng đặt/mượn."""

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self._sp = f"e6b_{frappe.generate_hash(length=8)}"
        frappe.db.savepoint(self._sp)
        ensure_legal_params()
        set_profile(public=True)
        # P1-E5: chế độ TT 24/2024 ⇒ hao mòn theo luật TT 141 (cần IMM Wear Rate Rule). Test E6b
        # kiểm lịch khấu hao theo luật Category ⇒ dùng chế độ doanh nghiệp (TT 99/2025).
        frappe.db.set_single_value("IMM Hospital Profile", "accounting_regime",
                                   "TT 99/2025/TT-BTC (doanh nghiệp)")
        frappe.cache.delete_value(_HP_CACHE)
        self._dispatch = mock.patch("assetcore.services.notifications._dispatch")
        self.dispatch = self._dispatch.start()

    def tearDown(self) -> None:
        self._dispatch.stop()
        frappe.set_user("Administrator")
        frappe.db.rollback(save_point=self._sp)
        frappe.cache.delete_value(_HP_CACHE)

    @contextmanager
    def no_commit(self) -> Iterator[None]:
        with mock.patch.object(frappe.db, "commit"):
            yield

    # ── master ──────────────────────────────────────────────────────────────
    def supplier(self, label: str = "NCC hoá chất", tech_email: str | None = None) -> str:
        doc = frappe.get_doc({"doctype": "AC Supplier", "supplier_name": f"_E6b {label} {uid()}"})
        if tech_email:
            doc.append("authorized_technicians", {"tech_name": "KTV NCC", "email": tech_email})
        return doc.insert(ignore_permissions=True).name

    def dept(self) -> str:
        return frappe.get_doc({"doctype": "AC Department",
                               "department_name": f"_E6b Xét nghiệm {uid()}"}).insert(
            ignore_permissions=True).name

    def category(self, **extra) -> str:
        return frappe.get_doc({"doctype": "AC Asset Category",
                               "category_name": f"_E6b Cat {uid()}", **extra}).insert(
            ignore_permissions=True).name

    def asset(self, **extra) -> str:
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        try:
            data = {"doctype": "AC Asset", "asset_name": f"_E6b Máy xét nghiệm {uid()}",
                    "asset_category": extra.pop("asset_category", None) or self.category(),
                    "lifecycle_status": "Active", "manufacturer_sn": f"SN-E6B-{uid()}"}
            data.update(extra)
            return frappe.get_doc(data).insert(ignore_permissions=True).name
        finally:
            frappe.flags.in_install = prev

    # ── hợp đồng ────────────────────────────────────────────────────────────
    def agreement(self, *, assets: list[str] | None = None, insert: bool = True, **extra):
        start = extra.pop("start_date", nowdate())
        doc = frappe.new_doc(DT_PEA)
        doc.update({
            "agreement_type": svc.AgreementType.PLACEMENT,
            "supplier": extra.pop("supplier", None) or self.supplier(),
            "contract_no": f"HĐ-E6b-{uid()}",
            "start_date": start,
            "end_date": extra.pop("end_date", None) or add_months(start, 24),
            "maintenance_responsibility": svc.Responsibility.SUPPLIER,
            "calibration_inspection_responsibility": svc.Responsibility.SUPPLIER,
            "end_of_term_action": svc.EndOfTerm.RETURN,
            "contract_file": "/files/_e6b_hop_dong.pdf",
            **extra,
        })
        for a in assets or []:
            doc.append("assets", {"asset": a, "received_date": start})
        if insert:
            doc.insert(ignore_permissions=True)
        return doc

    def activate(self, doc):
        """Draft → Gửi duyệt → Duyệt (Administrator đủ quyền admin override)."""
        svc.transition_placed_agreement(doc.name, svc.PEAAction.SUBMIT)
        svc.transition_placed_agreement(doc.name, svc.PEAAction.APPROVE)
        return frappe.get_doc(DT_PEA, doc.name)

    def active_agreement(self, n_assets: int = 1, **extra):
        assets = [self.asset() for _ in range(n_assets)]
        return self.activate(self.agreement(assets=assets, **extra)), assets

    def assertMsg(self, ctx, code: str) -> None:
        self.assertEqual(getattr(ctx.exception, "message_code", None), code,
                         getattr(ctx.exception, "message", ctx.exception))

    @staticmethod
    def days(n: int) -> str:
        return add_days(nowdate(), n)
