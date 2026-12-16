# Copyright (c) 2026, AssetCore Team
"""Fixture dùng chung cho test P1-E3 (kiểm kê thiết bị — IMM-05).

Mỗi test chạy trong savepoint riêng (``FrappeTestCase`` chỉ rollback cuối class).
"""
from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from typing import Iterator
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from assetcore.services import imm05_stocktake as svc
from assetcore.tests._helpers.e5_norm import ensure_legal_params, set_profile
from assetcore.tests._helpers.paths import FIXTURES_DIR

DT_STK = "IMM Asset Stocktake"
DT_LINE = "IMM Asset Stocktake Line"
DT_LOSS = "IMM Asset Loss Case"
DT_TPL = "IMM Report Template"
_HP_CACHE = "ac_hospital_profile"
PHOTO = "/files/_e3_thiet_bi_thua.jpg"


def uid() -> str:
    return f"{int(time.time() * 1000) % 10_000_000}{frappe.generate_hash(length=4)}"


def ensure_report_templates() -> None:
    """Fixture ``IMM Report Template`` có thể chưa import trên site test."""
    with open(os.path.join(FIXTURES_DIR, "imm_report_template.json"), encoding="utf-8") as fh:
        rows = json.load(fh)
    for r in rows:
        if not frappe.db.exists(DT_TPL, r["name"]):
            frappe.get_doc(dict(r)).insert(ignore_permissions=True, set_name=r["name"])


class StocktakeFixture(FrappeTestCase):
    """Dựng khoa, nhóm, tài sản, phiên kiểm kê."""

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self._sp = f"e3_{frappe.generate_hash(length=8)}"
        frappe.db.savepoint(self._sp)
        ensure_legal_params()
        ensure_report_templates()
        set_profile(public=True)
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

    @contextmanager
    def ignore_site_open_stocktakes(self) -> Iterator[None]:
        """Cô lập phiên TOÀN VIỆN khỏi phiên đang mở có sẵn trên site (UAT/trình duyệt).

        Phạm vi toàn viện quét MỌI tài sản của site ⇒ chỉ cần một phiên mở bất kỳ ngoài
        test (vd QTV đang kiểm thử trên UI) là BR-05-E3-03 chặn "đang thuộc phiên khác".
        Bỏ khỏi phép kiểm chồng phiên ĐÚNG các tài sản đã nằm trong phiên mở có từ trước
        khi vào khối này; phiên do chính test tạo vẫn được kiểm như thật.
        """
        foreign = frappe.get_all(DT_STK, filters={"workflow_state": ["in", list(svc.OPEN_STATES)]},
                                 pluck="name")
        busy = set(frappe.get_all(DT_LINE, filters={"stocktake": ["in", foreign]},
                                  pluck="asset")) if foreign else set()
        real = svc.Repo.overlapping_open_assets

        def _own_only(assets: list[str], exclude: str) -> list[str]:
            return real([a for a in assets if a not in busy], exclude)

        with mock.patch.object(svc.Repo, "overlapping_open_assets", _own_only):
            yield

    # ── master ──────────────────────────────────────────────────────────────
    def dept(self, label: str = "Hồi sức") -> str:
        return frappe.get_doc({"doctype": "AC Department",
                               "department_name": f"_E3 {label} {uid()}"}).insert(
            ignore_permissions=True).name

    def category(self) -> str:
        return frappe.get_doc({"doctype": "AC Asset Category",
                               "category_name": f"_E3 Cat {uid()}"}).insert(
            ignore_permissions=True).name

    def asset(self, department: str | None = None, **extra) -> str:
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        try:
            data = {"doctype": "AC Asset", "asset_name": f"_E3 Máy thở {uid()}",
                    "asset_category": extra.pop("asset_category", None) or self.category(),
                    "lifecycle_status": "Active", "manufacturer_sn": f"SN-E3-{uid()}",
                    "department": department, "gross_purchase_amount": 100_000_000}
            data.update(extra)
            return frappe.get_doc(data).insert(ignore_permissions=True).name
        finally:
            frappe.flags.in_install = prev

    def assets(self, n: int, department: str, **extra) -> list[str]:
        return [self.asset(department, **extra) for _ in range(n)]

    # ── phiên ───────────────────────────────────────────────────────────────
    def stocktake(self, departments: list[str] | None = None, **extra) -> str:
        payload = {"title": f"_E3 Kiểm kê {uid()}", "stocktake_type": "Đột xuất",
                   "reference_date": nowdate(), "start_date": nowdate(),
                   "end_date": add_days(nowdate(), 10),
                   "scope_departments": departments or [],
                   "committee": [{"user": "Administrator", "committee_role": "Chủ tịch hội đồng"}]}
        payload.update(extra)
        return svc.create_stocktake(payload)["name"]

    def open_stocktake(self, departments: list[str] | None = None, **extra) -> str:
        name = self.stocktake(departments, **extra)
        svc.transition_stocktake(name, svc.STKAction.APPROVE)
        svc.transition_stocktake(name, svc.STKAction.START)
        return name

    def line(self, stocktake: str, asset: str):
        name = frappe.db.get_value(DT_LINE, {"stocktake": stocktake, "asset": asset}, "name")
        return frappe.get_doc(DT_LINE, name) if name else None

    def token(self, asset: str) -> str:
        tok = frappe.db.get_value("AC Asset", asset, "qr_token")
        if not tok:
            tok = f"e3tok{uid()}"
            frappe.db.set_value("AC Asset", asset, "qr_token", tok)
        return tok

    def assertMsg(self, ctx, code: str) -> None:
        self.assertEqual(getattr(ctx.exception, "message_code", None), code,
                         getattr(ctx.exception, "message", ctx.exception))
