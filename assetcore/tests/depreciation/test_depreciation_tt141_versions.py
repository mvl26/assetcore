# Copyright (c) 2026, AssetCore Team
"""P1 #11 — bảng tỷ lệ TT 141 Phụ lục 1: phiên bản theo hiệu lực, nhập Excel, báo thiếu tỷ lệ.

``FinanceTestBase`` kế thừa ``FrappeTestCase`` ⇒ mỗi test rollback về savepoint riêng.
Không test nào dựa vào tỷ lệ có sẵn: số liệu đều do test tự nhập.
"""
from __future__ import annotations

import base64
import io

import frappe
from frappe.utils import getdate

from assetcore.services import depreciation, depreciation_tt141 as tt141, wear_rate_import as wi
from assetcore.services.shared import ServiceError
from assetcore.tests._helpers.e5_finance import TT24, FinanceTestBase, uid
from assetcore.utils.messages import MSG

DT = "IMM Wear Rate Rule"


def _xlsx(rows: list[list]) -> str:
    """File theo bố cục mẫu (5 hàng khung) + ``rows`` từ dòng 6, trả base64."""
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(wi.template_bytes()))
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


def _row(code: str, cls: str, years, rate=None, start="01/01/2026", end=None) -> list:
    return [code, cls, TT24, years, rate, "TT 141/2025/TT-BTC, Phụ lục 1 (test)", start, end, ""]


class TestWearRateVersions(FinanceTestBase):

    def test_new_version_closes_previous_and_numbers_versions(self) -> None:
        cls = f"Loại test {uid()}"
        v1 = tt141.save_wear_rate_rule({"rule_code": f"_V1-{uid()}", "asset_class_name": cls,
                                        "applies_to_regime": TT24, "useful_life_years": 10,
                                        "legal_reference": "test", "effective_from": "2020-01-01"})
        v2 = tt141.save_wear_rate_rule({"rule_code": f"_V2-{uid()}", "asset_class_name": cls,
                                        "applies_to_regime": TT24, "useful_life_years": 8,
                                        "legal_reference": "test", "effective_from": "2026-01-01"})
        self.assertEqual(getdate(frappe.db.get_value(DT, v1["name"], "effective_to")),
                         getdate("2025-12-31"))
        rows = {r["name"]: r for r in tt141.list_wear_rate_rules(include_expired=True)["rows"]}
        self.assertEqual((rows[v1["name"]]["version_no"], rows[v2["name"]]["version_no"]), (1, 2))
        self.assertEqual(rows[v2["name"]]["version_count"], 2)

    def test_overlapping_version_rejected(self) -> None:
        cls = f"Loại test {uid()}"
        self.rule(years=10, asset_class_name=cls, effective_to="2030-12-31")
        with self.assertRaises(frappe.ValidationError):
            self.rule(years=8, asset_class_name=cls, effective_from="2026-01-01")
        self.assertHookMsg(MSG.IMM00_LEGAL_CONFIG_OVERLAP)

    def test_pinned_rule_resolves_version_effective_on_start_date(self) -> None:
        cls = f"Loại test {uid()}"
        old = self.rule(years=10, asset_class_name=cls, effective_to="2024-12-31")
        new = self.rule(years=5, asset_class_name=cls, effective_from="2025-01-01")
        cat = self.category(wear_rate_rule=old)
        asset = self.asset(asset_category=cat, gross_purchase_amount=120_000_000,
                           commissioning_date="2025-03-10")
        depreciation.generate_schedule(asset, force=True)
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "wear_rate_rule"), new)

    def test_missing_rate_reported_not_defaulted(self) -> None:
        cat = self.category()
        asset = self.asset(asset_category=cat, gross_purchase_amount=120_000_000,
                           commissioning_date="2025-03-10")
        res = depreciation.generate_schedule(asset, force=True)
        self.assertEqual(res["code"], "DEP-WEAR-RULE-MISSING")
        self.assertIn("không áp tỷ lệ mặc định", res["reason"])
        meta = tt141.list_wear_rate_rules()
        name = frappe.db.get_value("AC Asset Category", cat, "category_name")
        self.assertGreaterEqual(meta["unconfigured_category_count"], 1)
        self.assertIn(name, meta["unconfigured_categories"] if meta["unconfigured_category_count"]
                      <= 50 else [name])


class TestWearRateImport(FinanceTestBase):

    def test_template_has_no_numbers(self) -> None:
        from openpyxl import load_workbook

        ws = load_workbook(io.BytesIO(wi.template_bytes())).active
        values = [c for row in ws.iter_rows(values_only=True) for c in row if c is not None]
        self.assertFalse([v for v in values if isinstance(v, (int, float))])
        self.assertEqual([c.value for c in ws[2]][:2], ["rule_code", "asset_class_name"])

    def test_dry_run_writes_nothing_then_commit_creates(self) -> None:
        code, cls = f"_IMP-{uid()}", f"Loại nhập {uid()}"
        content = _xlsx([_row(code, cls, 8, 12.5)])
        res = wi.import_wear_rate_rules("phu_luc.xlsx", content, dry_run=True)
        self.assertEqual((res["total"], res["error_count"], res["committed"]), (1, 0, False))
        self.assertEqual(res["rows"][0]["action"], "created")
        self.assertFalse(frappe.db.exists(DT, code))
        res = wi.import_wear_rate_rules("phu_luc.xlsx", content, dry_run=False)
        self.assertTrue(res["committed"])
        self.assertEqual(frappe.db.get_value(DT, code, "annual_wear_rate"), 12.5)
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {"ref_name": code,
                                                              "event_type": "legal_parameter_changed"}))

    def test_any_bad_row_rolls_back_whole_file(self) -> None:
        good, cls = f"_IMP-{uid()}", f"Loại nhập {uid()}"
        content = _xlsx([_row(good, cls, 8), _row(f"_IMP-{uid()}", f"Khác {uid()}", None),
                         _row(f"_IMP-{uid()}", f"Khác {uid()}", 5, start="31/02/2026")])
        res = wi.import_wear_rate_rules("phu_luc.xlsx", content, dry_run=False)
        self.assertFalse(res["committed"])
        self.assertEqual(res["error_count"], 2)
        self.assertIn("Thời gian sử dụng", res["rows"][1]["errors"][0])
        self.assertIn("Hiệu lực từ", res["rows"][2]["errors"][0])
        self.assertFalse(frappe.db.exists(DT, good))

    def test_new_code_same_class_supersedes(self) -> None:
        cls = f"Loại nhập {uid()}"
        v1 = self.rule(years=10, asset_class_name=cls)
        code = f"_IMP-{uid()}"
        res = wi.import_wear_rate_rules("pl.xlsx", _xlsx([_row(code, cls, 8)]), dry_run=False)
        self.assertEqual(res["rows"][0]["superseded"], v1)
        self.assertEqual(getdate(frappe.db.get_value(DT, v1, "effective_to")), getdate("2025-12-31"))

    def test_bad_file_rejected(self) -> None:
        with self.assertRaises(ServiceError) as ctx:
            wi.import_wear_rate_rules("x.pdf", base64.b64encode(b"abc").decode(), dry_run=True)
        self.assertMsg(ctx, MSG.DEP_WEAR_IMPORT_FILE_INVALID)
