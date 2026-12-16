# Copyright (c) 2026, AssetCore Team
"""P1 #17 — công khai tài sản công NĐ 186/2025 Đ104–Đ105 (hình thành · sử dụng · xử lý).

``StocktakeFixture`` kế thừa ``FrappeTestCase`` ⇒ mỗi test rollback về savepoint riêng.
"""
from __future__ import annotations

import io

import frappe
from frappe.utils import getdate, nowdate

from assetcore.services import imm05_public_disclosure as disc
from assetcore.services.shared import ServiceError
from assetcore.tests._helpers.e3_stocktake import StocktakeFixture, uid
from assetcore.utils.messages import MSG


def _raw_insert(doctype: str, **fields) -> str:
    """Bản ghi đã duyệt tối thiểu (bỏ validate/workflow) — rollback theo savepoint của test."""
    doc = frappe.get_doc({"doctype": doctype, **fields})
    doc.name = f"_P17-{doctype[:5]}-{uid()}"
    doc.docstatus = 1
    doc.db_insert()
    return doc.name


class TestPublicDisclosure(StocktakeFixture):

    def setUp(self) -> None:
        super().setUp()
        self.year = getdate(nowdate()).year
        self.period = (f"{self.year}-01-01", f"{self.year}-12-31")

    def test_three_sections_with_pending_form_no(self) -> None:
        rep = disc.build_disclosure(*self.period)
        self.assertEqual(set(rep["sections"]), {"formation", "usage", "disposal"})
        for key, code in disc.SECTIONS:
            tpl = rep["sections"][key]["template"]
            self.assertEqual(tpl["name"], f"RPT-{code}-2026")
            self.assertEqual(tpl["form_no"], disc.FORM_PENDING)
            self.assertFalse(tpl["form_confirmed"])
            self.assertEqual(tpl["columns"][0]["key"], "stt")

    def test_formation_from_asset_register_and_donation(self) -> None:
        cat = self.category()
        bought = self.asset(asset_category=cat, in_service_date=f"{self.year}-02-01")
        donated = self.asset(asset_category=cat, in_service_date=f"{self.year}-03-01")
        old = self.asset(asset_category=cat, in_service_date=f"{self.year - 2}-03-01")
        frappe.db.set_value("AC Asset", bought, {"asset_origin": "Mua sắm", "funding_source": "NSNN"})
        frappe.db.set_value("AC Asset", donated, "asset_origin", "Tài trợ, viện trợ, tặng cho")
        if frappe.get_meta("AC Asset").has_field("donation_offer"):
            offer = _raw_insert("IMM Donation Offer", donor_name="Quỹ ABC", decision_no="12/QĐ-BV")
            frappe.db.set_value("AC Asset", donated, "donation_offer", offer)
        rows = {r["asset"]: r for r in disc.build_disclosure(*self.period)["sections"]["formation"]["rows"]}
        self.assertIn(bought, rows)
        self.assertNotIn(old, rows)
        self.assertEqual((rows[bought]["asset_origin"], rows[bought]["funding_source"]), ("Mua sắm", "NSNN"))
        self.assertEqual(rows[donated]["asset_origin"], "Tài trợ, viện trợ, tặng cho")
        if frappe.get_meta("AC Asset").has_field("donation_offer"):
            self.assertEqual(rows[donated]["source_ref"], "Quỹ ABC — QĐ 12/QĐ-BV")

    def test_usage_totals_by_category_and_condition(self) -> None:
        cat = self.category()
        self.asset(asset_category=cat, in_service_date=f"{self.year - 1}-01-01")
        self.asset(asset_category=cat, in_service_date=f"{self.year - 1}-01-01",
                   lifecycle_status="Under Repair")
        name = frappe.db.get_value("AC Asset Category", cat, "category_name")
        usage = disc.build_disclosure(*self.period)["sections"]["usage"]["rows"]
        g = next(r for r in usage if r["asset_category"] == name)
        self.assertEqual((g["qty"], g["in_use_qty"], g["broken_qty"]), (2, 1, 1))
        self.assertEqual(g["original_cost"], 200_000_000)

    def test_disposal_from_decommission_and_loss(self) -> None:
        asset = self.asset(in_service_date=f"{self.year - 3}-01-01")
        lost = self.asset(in_service_date=f"{self.year - 3}-01-01")
        _raw_insert("Asset Decommission", asset=asset, disposal_type="Thanh lý",
                    decision_no="05/QĐ-BV", decision_date=f"{self.year}-04-01",
                    execution_done_date=f"{self.year}-05-01", original_cost=100_000_000,
                    net_book_value=10_000_000, proceeds_amount=8_000_000,
                    proceeds_handling="Nộp NSNN")
        _raw_insert("IMM Asset Loss Case", asset=lost, discovered_date=f"{self.year}-01-10",
                    book_writeoff_date=f"{self.year}-06-01", book_value=100_000_000,
                    book_residual_value=5_000_000, compensation_amount=1_000_000)
        rows = {r["asset"]: r for r in disc.build_disclosure(*self.period)["sections"]["disposal"]["rows"]}
        self.assertEqual((rows[asset]["disposal_form"], rows[asset]["proceeds_amount"]),
                         ("Thanh lý", 8_000_000))
        self.assertEqual(rows[asset]["disposed_on"], f"{self.year}-05-01")
        self.assertEqual(rows[lost]["disposal_form"], "Tài sản bị mất")

    def test_export_one_sheet_per_section_with_template_columns(self) -> None:
        from openpyxl import load_workbook

        rep = disc.build_disclosure(*self.period)
        fname, content = disc.export_disclosure(*self.period)
        wb = load_workbook(io.BytesIO(content))
        self.assertEqual(wb.sheetnames, ["Hinh thanh", "Su dung", "Xu ly"])
        self.assertIn("Chờ xác nhận", wb["Su dung"]["A1"].value)
        header = [c.value for c in wb["Xu ly"][3]]
        self.assertEqual(header, [c["label"] for c in rep["sections"]["disposal"]["template"]["columns"]])
        self.assertTrue(fname.endswith(".xlsx"))

    def test_not_public_blocked(self) -> None:
        from assetcore.tests._helpers.e5_norm import set_profile

        set_profile(public=False)
        with self.assertRaises(ServiceError) as ctx:
            disc.build_disclosure(*self.period)
        self.assertMsg(ctx, MSG.IMM05_BC15_NOT_PUBLIC)

    def test_template_regime_comes_from_hospital_profile(self) -> None:
        """BC-15/công khai gọi resolve_template(regime=None) ⇒ dùng chế độ kế toán của hồ sơ
        bệnh viện; thiếu biểu mẫu ⇒ thông báo nêu đúng chế độ + TÊN báo cáo, không lộ mã."""
        from unittest.mock import patch

        from assetcore.services import imm05_public_asset as bc15
        from assetcore.services import imm05_stocktake as stk
        from assetcore.tests._helpers.e5_norm import set_profile

        set_profile(public=True)
        regime = "TT 24/2024/TT-BTC (hành chính, sự nghiệp)"
        seen: list[str] = []

        def _none(_dt, _on, filters=None, fields=None):
            seen.append(filters["applies_to_regime"])

        with patch.object(stk.legal_config, "get_effective_record", side_effect=_none):
            with self.assertRaises(ServiceError) as ctx:
                stk.resolve_template(bc15.REPORT_CODE, None, getdate(nowdate()))
        self.assertEqual(seen, [regime, stk.REGIME_ALL])
        self.assertMsg(ctx, MSG.IMM05_RPT_TEMPLATE_MISSING)
        msg = ctx.exception.message
        self.assertIn(regime, msg)
        self.assertNotIn("—", msg)
        self.assertNotIn(bc15.REPORT_CODE, msg)
        self.assertIn(stk._report_label(bc15.REPORT_CODE), msg)
        self.assertEqual(stk._report_label("NO_SUCH_CODE"), "báo cáo này")
