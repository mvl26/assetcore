# Copyright (c) 2026, AssetCore Team
"""Fixture dùng chung cho test P1-E5 phần tài chính (sổ chi phí, hao mòn TT 141, kế toán).

Mỗi test chạy trong savepoint riêng; đường có ``frappe.db.commit()`` (``run_due_depreciation``,
``process_pending``) gọi trong ``self.no_commit()``.
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Iterator
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.tests._helpers.e5_norm import ensure_legal_params, set_profile

_PROFILE = "IMM Hospital Profile"
_HP_CACHE = "ac_hospital_profile"
TT24 = "TT 24/2024/TT-BTC (hành chính, sự nghiệp)"
TT99 = "TT 99/2025/TT-BTC (doanh nghiệp)"
HOSPITAL = "Sở hữu của bệnh viện"
THIRD_PARTY = "Đặt, mượn, thuê của bên thứ ba"


def uid() -> str:
    return f"{int(time.time() * 1000) % 10_000_000}{frappe.generate_hash(length=4)}"


class FinanceTestBase(FrappeTestCase):
    """Dựng hồ sơ bệnh viện, nhóm tài sản, luật hao mòn, tài sản, phiếu nguồn (bộ nhớ)."""

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self._sp = f"e5f_{frappe.generate_hash(length=8)}"
        frappe.db.savepoint(self._sp)
        ensure_legal_params()
        set_profile(public=True)
        self.profile(regime=TT24, frequency="Tháng", pause=0, erpnext=0)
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

    # ── cấu hình ────────────────────────────────────────────────────────────
    def profile(self, *, regime: str | None = None, frequency: str | None = None,
                pause: int | None = None, erpnext: int | None = None,
                public: int | None = None, company: str | None = None) -> None:
        vals = {"accounting_regime": regime, "wear_posting_frequency": frequency,
                "pause_wear_when_out_of_service": pause, "erpnext_posting_enabled": erpnext,
                "public_asset_rules_apply": public, "company": company}
        for k, v in vals.items():
            if v is not None:
                frappe.db.set_single_value(_PROFILE, k, v)
        frappe.cache.delete_value(_HP_CACHE)

    def rule(self, years: int = 8, rate: float | None = None, **extra) -> str:
        code = f"_E5-TT141-{uid()}"
        return frappe.get_doc({
            "doctype": "IMM Wear Rate Rule", "rule_code": code,
            "asset_class_name": f"Thiết bị y tế {code}", "applies_to_regime": TT24,
            "useful_life_years": years, "annual_wear_rate": rate,
            "legal_reference": "TT 141/2025/TT-BTC, Phụ lục 1 (test)",
            "effective_from": "2020-01-01", **extra,
        }).insert(ignore_permissions=True).name

    def category(self, **extra) -> str:
        return frappe.get_doc({"doctype": "AC Asset Category",
                               "category_name": f"_E5F Cat {uid()}", **extra}).insert(
            ignore_permissions=True).name

    def dept(self) -> str:
        return frappe.get_doc({"doctype": "AC Department",
                               "department_name": f"_E5F Khoa {uid()}"}).insert(
            ignore_permissions=True).name

    def asset(self, **extra) -> str:
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        try:
            data = {"doctype": "AC Asset", "asset_name": f"_E5F Máy {uid()}",
                    "asset_category": extra.pop("asset_category", None) or self.category(),
                    "lifecycle_status": extra.pop("lifecycle_status", "Active"),
                    "manufacturer_sn": f"SN-E5F-{uid()}"}
            data.update(extra)
            doc = frappe.get_doc(data)
            doc.flags.ignore_mandatory = True
            doc.flags.ignore_links = True
            return doc.insert(ignore_permissions=True).name
        finally:
            frappe.flags.in_install = prev

    @staticmethod
    def source(doctype: str, asset: str, **fields):
        """Phiếu nguồn tối thiểu, ghi thẳng 1 dòng DB (``db_insert`` — bỏ validate/workflow)
        để Dynamic Link ``source_name`` của dòng chi phí trỏ tới bản ghi có thật; rollback theo savepoint."""
        doc = frappe.get_doc({"doctype": doctype, **fields})
        doc.name = f"_E5F-{doctype[:4]}-{uid()}"
        key = "asset" if doctype in ("IMM Asset Calibration", "IMM Asset Inspection") else "asset_ref"
        doc.set(key, asset)
        doc.db_insert()
        return doc

    def assertMsg(self, ctx, code: str) -> None:  # noqa: N802
        """Lỗi service (``nthrow`` ⇒ ``ServiceError.message_code``)."""
        self.assertEqual(getattr(ctx.exception, "message_code", None), code,
                         getattr(ctx.exception, "message", ctx.exception))

    def assertHookMsg(self, code: str) -> None:  # noqa: N802
        """Lỗi hook (``nthrow_in_hook`` ⇒ ``frappe.local.response['message_code']``)."""
        self.assertEqual((frappe.local.response or {}).get("message_code"), code)
