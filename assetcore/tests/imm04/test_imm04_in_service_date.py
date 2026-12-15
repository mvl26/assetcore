# Copyright (c) 2026, AssetCore Team
"""IMM-04 — BR-04-11b: ngày đưa vào sử dụng của AC Asset = ngày nghiệm thu trên biên bản.

Lỗi gốc: ``create_ac_asset`` (mint AC Asset khi phiếu vào Clinical Release) gán
``in_service_date`` / ``commissioning_date`` / ``depreciation_start_date`` = ``nowdate()``
— tức ngày HỆ THỐNG chạy lệnh mint, không phải ngày ghi trên biên bản nghiệm thu
(``Asset Commissioning.commissioning_date``, BR-04-11). Khi biên bản nhập lùi ngày, mọi hạn
tính từ ngày nghiệm thu (PM, hiệu chuẩn, kiểm định, khấu hao — Q2 tài liệu COO) bị lệch.

Run: bench --site <site> run-tests --app assetcore \
        --module assetcore.tests.imm04.test_imm04_in_service_date
"""
from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, nowdate

from assetcore.services import imm04 as svc
from assetcore.tests._helpers._asset_cleanup import purge_asset

_DT = "Asset Commissioning"


def _mk_released(commissioning_date: str | None) -> str:
    """Phiếu ở Clinical Release (đường db_set như test KPI BR-04-11), chưa mint asset."""
    d = frappe.get_doc({
        "doctype": _DT,
        "workflow_state": "Draft",
        "asset_description": "_Test S1 In-Service Date",
    }).insert(ignore_permissions=True, ignore_mandatory=True, ignore_links=True)
    d.db_set("workflow_state", svc._STATE_CLINICAL_RELEASE, update_modified=False)
    if commissioning_date is not None:
        d.db_set("commissioning_date", commissioning_date, update_modified=False)
    return d.name


class TestMintUsesAcceptanceDate(FrappeTestCase):
    """TC-04-INSVC-01..03."""

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self._assets: list[str] = []
        self._comms: list[str] = []

    def tearDown(self) -> None:
        frappe.set_user("Administrator")
        for name in self._assets:
            purge_asset(name)
        for name in self._comms:
            frappe.delete_doc(_DT, name, force=True, ignore_permissions=True)
        frappe.db.commit()

    def _mint(self, comm_name: str) -> str:
        self._comms.append(comm_name)
        asset = svc.create_ac_asset(frappe.get_doc(_DT, comm_name))
        self._assets.append(asset)
        return asset

    def test_backdated_acceptance_date_drives_in_service_date(self) -> None:
        # RED-prove: code cũ gán nowdate() ⇒ in_service_date == hôm nay ≠ ngày biên bản.
        accepted = add_days(nowdate(), -45)
        asset = self._mint(_mk_released(accepted))
        row = frappe.db.get_value(
            "AC Asset", asset,
            ["in_service_date", "commissioning_date", "depreciation_start_date"],
            as_dict=True,
        )
        self.assertEqual(getdate(row.in_service_date), getdate(accepted),
                         "in_service_date phải = ngày nghiệm thu trên biên bản")
        self.assertEqual(getdate(row.commissioning_date), getdate(accepted),
                         "commissioning_date của tài sản phải = ngày trên biên bản")
        self.assertEqual(getdate(row.depreciation_start_date), getdate(accepted),
                         "khấu hao bắt đầu từ ngày đưa vào sử dụng")

    def test_missing_acceptance_date_falls_back_to_today(self) -> None:
        # Phiếu cũ chưa được stamp (trước fix BR-04-11) ⇒ giữ hành vi cũ, không vỡ mint.
        asset = self._mint(_mk_released(None))
        self.assertEqual(
            getdate(frappe.db.get_value("AC Asset", asset, "in_service_date")),
            getdate(nowdate()),
        )

    def test_next_pm_date_anchors_on_acceptance_date(self) -> None:
        # Hệ quả mong muốn: hạn PM đầu tiên tính từ ngày nghiệm thu (RC-11 anchor chain).
        accepted = add_days(nowdate(), -30)
        asset = self._mint(_mk_released(accepted))
        doc = frappe.get_doc("AC Asset", asset)
        doc.is_pm_required = 1
        doc.pm_interval_days = 90
        doc.flags.ignore_mandatory = True
        doc.save(ignore_permissions=True)
        self.assertEqual(getdate(doc.next_pm_date), getdate(add_days(accepted, 90)))
