# Copyright (c) 2026, AssetCore Team
"""IMM-05 §P1-E3 — số tổng hợp phiên kiểm kê (tab Tổng quan) luôn lấy từ dòng kiểm kê.

Lỗi kiểm thử trình duyệt: ``get_stocktake`` trả ``book_count = checked_count = 0`` cho phiên
«Đang kiểm kê» đã có dòng đã kiểm vì phiên thiếu ``opened_at`` (mở dở: lỗi xảy ra sau khi
chèn dòng, envelope lỗi nghiệp vụ vẫn được commit).

Run: bench --site <site> run-tests --module assetcore.tests.imm05.test_imm05_stocktake_counts
"""
from __future__ import annotations

from unittest import mock

import frappe

from assetcore.services import imm05_stocktake as svc
from assetcore.services.shared import ServiceError
from assetcore.tests._helpers.e3_stocktake import DT_LINE, DT_STK, StocktakeFixture
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow


# StocktakeFixture kế thừa FrappeTestCase ⇒ mỗi test rollback (K7).
class TestStocktakeCounts(StocktakeFixture):

    def test_counts_from_lines_even_without_opened_at(self) -> None:
        dep = self.dept("Đếm")
        assets = self.assets(3, dep)
        stk = self.open_stocktake([dep])
        svc.scan_asset(stk, self.token(assets[0]), department=dep, condition="Tốt")
        frappe.db.set_value(DT_STK, stk, {"opened_at": None, "book_count": 0,
                                          "checked_count": 0}, update_modified=False)
        data = svc.get_stocktake(stk)
        self.assertEqual((data["book_count"], data["checked_count"], data["found_count"]),
                         (3, 1, 1))
        self.assertTrue(data["progress_by_department"])
        minutes = svc.minutes_rows(stk)
        self.assertEqual(sum(r["book_qty"] for r in minutes), data["book_count"])
        self.assertEqual(sum(r["actual_qty"] for r in minutes), data["found_count"])

    def test_start_without_profile_leaves_no_partial_open(self) -> None:
        dep = self.dept("Hồ sơ")
        self.assets(2, dep)
        stk = self.stocktake([dep])
        svc.transition_stocktake(stk, svc.STKAction.APPROVE)

        def _incomplete() -> dict:
            nthrow(MSG.IMM00_HOSPITAL_PROFILE_INCOMPLETE)
            return {}

        with mock.patch.object(svc, "_require_profile", _incomplete), \
                self.assertRaises(ServiceError):
            svc.transition_stocktake(stk, svc.STKAction.START)
        self.assertEqual(frappe.db.count(DT_LINE, {"stocktake": stk}), 0)
        self.assertEqual(frappe.db.get_value(DT_STK, stk, "workflow_state"), svc.STKState.APPROVED)

    def test_open_scan_stamps_legacy_session_without_duplicating_lines(self) -> None:
        dep = self.dept("Mở dở")
        self.assets(2, dep)
        stk = self.open_stocktake([dep])
        frappe.db.set_value(DT_STK, stk, {"opened_at": None, "accounting_regime": None},
                            update_modified=False)
        svc._open_scan(frappe.get_doc(DT_STK, stk))
        self.assertEqual(frappe.db.count(DT_LINE, {"stocktake": stk}), 2)
        row = frappe.db.get_value(DT_STK, stk, ["opened_at", "accounting_regime"], as_dict=True)
        self.assertTrue(row.opened_at)
        self.assertTrue(row.accounting_regime)

    def test_scan_result_carries_department_names(self) -> None:
        """C1 — màn quét hiện TÊN khoa theo sổ, không hiện mã «AC-DEPT-…»."""
        dep = self.dept("Tên khoa")
        assets = self.assets(1, dep)
        stk = self.open_stocktake([dep])
        out = svc.scan_asset(stk, self.token(assets[0]), department=dep, condition="Tốt")
        name = frappe.db.get_value("AC Department", dep, "department_name")
        self.assertEqual(out["line"]["book_department_name"], name)
        self.assertEqual(out["line"]["actual_department_name"], name)
