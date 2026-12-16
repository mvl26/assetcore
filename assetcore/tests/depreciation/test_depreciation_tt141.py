# Copyright (c) 2026, AssetCore Team
"""P1-E5 — hao mòn theo TT 141/2025 khi chế độ kế toán TT 24/2024.

TC-IMM00-E5-09..15 (docs/imm-00/07_Testing_QA.md §P1-E5): luật hao mòn, lịch tháng,
thiếu luật/ngày bắt đầu không bịa số (L-06), kỳ ghi sổ Năm, đổi luật giữ kỳ đã ghi.
"""
from __future__ import annotations

import frappe
from frappe.utils import flt, getdate

from assetcore.services import depreciation, depreciation_tt141 as tt141
from assetcore.services.shared import ServiceError
from assetcore.tests._helpers.e5_finance import TT99, FinanceTestBase
from assetcore.utils.messages import MSG

_GROSS = 120_000_000


def _schedule(asset: str) -> list[dict]:
    return frappe.get_all("AC Asset Depreciation Schedule",
                          filters={"parent": asset, "parenttype": "AC Asset"},
                          fields=["name", "period_number", "scheduled_date",
                                  "depreciation_amount", "status"],
                          order_by="period_number asc")


class TestPureHelpers(FinanceTestBase):
    """Hàm thuần: cutoff theo kỳ, chia tháng."""

    def test_effective_cutoff_yearly(self) -> None:
        self.assertEqual(tt141.effective_cutoff("2026-06-15", "Năm"), getdate("2025-12-31"))
        self.assertEqual(tt141.effective_cutoff("2026-12-31", "Năm"), getdate("2026-12-31"))
        self.assertEqual(tt141.effective_cutoff("2026-06-15", "Tháng"), getdate("2026-06-15"))
        self.assertEqual(tt141.period_label(getdate("2025-12-31"), "Năm"), "2025")
        self.assertEqual(tt141.period_label(getdate("2026-06-15"), "Tháng"), "2026-06")

    def test_monthly_amounts_sum_to_base(self) -> None:
        amounts = tt141.monthly_amounts(_GROSS, _GROSS, 12.5, 96)
        self.assertEqual(len(amounts), 96)
        self.assertEqual(amounts[0], 1_250_000)
        self.assertEqual(round(sum(amounts), 2), _GROSS)

    def test_monthly_amounts_zero_base(self) -> None:
        self.assertEqual(tt141.monthly_amounts(0, _GROSS, 10, 12), [])


class TestWearRateRule(FinanceTestBase):
    """TC-09 — luật hao mòn: tỷ lệ mặc định 100/năm; tỷ lệ ngoài (0;100] bị chặn."""

    def test_default_rate_from_years(self) -> None:
        name = self.rule(years=8)
        self.assertEqual(flt(frappe.db.get_value("IMM Wear Rate Rule", name, "annual_wear_rate")),
                         12.5)

    def test_invalid_rate_rejected(self) -> None:
        with self.assertRaises(frappe.ValidationError):
            self.rule(years=5, rate=150)
        self.assertHookMsg(MSG.DEP_WEAR_RULE_INVALID)


class TestScheduleTT141(FinanceTestBase):
    """TC-10..12 — lịch hao mòn tháng theo luật nhóm tài sản."""

    def _asset_with_rule(self, years: int = 8, **extra) -> str:
        cat = self.category(wear_rate_rule=self.rule(years=years))
        return self.asset(asset_category=cat, gross_purchase_amount=_GROSS,
                          commissioning_date="2025-01-15", **extra)

    def test_schedule_follows_rule(self) -> None:
        asset = self._asset_with_rule(years=8)
        res = depreciation.generate_schedule(asset, force=True)
        self.assertEqual(res["periods"], 96)
        doc = frappe.get_doc("AC Asset", asset)
        self.assertEqual(flt(doc.annual_wear_rate), 12.5)
        self.assertEqual(flt(doc.residual_value), 0)
        self.assertEqual(getdate(doc.depreciation_start_date), getdate("2025-01-01"))
        rows = _schedule(asset)
        self.assertEqual(flt(rows[0].depreciation_amount), 1_250_000)
        self.assertEqual(getdate(rows[0].scheduled_date), getdate("2025-01-31"))

    def test_missing_rule_skips_without_numbers(self) -> None:
        asset = self.asset(gross_purchase_amount=_GROSS, commissioning_date="2025-01-15")
        res = depreciation.generate_schedule(asset, force=True)
        self.assertTrue(res["skipped"])
        self.assertEqual(res["code"], "DEP-WEAR-RULE-MISSING")
        self.assertEqual(_schedule(asset), [])

    def test_missing_start_date_no_today_fallback(self) -> None:
        """L-06 / BR-00-73 — chế độ khác TT24, thiếu mốc ⇒ không sinh lịch từ hôm nay."""
        self.profile(regime=TT99)
        asset = self.asset(gross_purchase_amount=_GROSS, depreciation_method="Straight Line",
                           total_depreciation_months=12, depreciation_frequency="Monthly")
        frappe.db.set_value("AC Asset", asset, {"depreciation_start_date": None,
                                                "in_service_date": None,
                                                "commissioning_date": None})
        res = depreciation.generate_schedule(asset, force=True)
        self.assertEqual(res.get("code"), "DEP-START-DATE-MISSING")

    def test_yearly_posting_runs_until_last_dec31(self) -> None:
        """TC-13 — kỳ ghi sổ Năm: chạy giữa năm 2026 chỉ thực thi tới 31/12/2025."""
        self.profile(frequency="Năm")
        asset = self._asset_with_rule(years=8)
        depreciation.generate_schedule(asset, force=True)
        with self.no_commit():
            res = depreciation.run_due_depreciation(as_of="2026-06-15")
        self.assertFalse(res.get("blocked"))
        executed = [r for r in _schedule(asset) if r.status == "Executed"]
        self.assertEqual(len(executed), 12)
        self.assertTrue(all(getdate(r.scheduled_date) <= getdate("2025-12-31") for r in executed))
        # Adapter tắt ⇒ bút toán kỳ vẫn được ghi hàng đợi ở trạng thái Skipped (BR-00-78).
        self.assertTrue(frappe.db.exists("IMM Accounting Posting", {
            "event_type": "Hao mòn", "period": "2025", "status": "Skipped"}))


class TestChangeWearRule(FinanceTestBase):
    """TC-14/15 — đổi luật: giữ kỳ Executed, sinh lại Pending, bắt buộc lý do."""

    def test_change_rule_keeps_executed(self) -> None:
        cat = self.category(wear_rate_rule=self.rule(years=10))
        asset = self.asset(asset_category=cat, gross_purchase_amount=_GROSS,
                           commissioning_date="2025-01-15")
        depreciation.generate_schedule(asset, force=True)
        for r in _schedule(asset)[:3]:
            frappe.db.set_value("AC Asset Depreciation Schedule", r.name, "status", "Executed")
        new_rule = self.rule(years=5)

        with self.assertRaises(ServiceError) as ctx:
            tt141.change_asset_wear_rule(asset, new_rule, "")
        self.assertMsg(ctx, MSG.DEP_WEAR_REASON_REQUIRED)

        res = tt141.change_asset_wear_rule(asset, new_rule, "Hội đồng đánh giá lại")
        self.assertEqual(res["kept_executed"], 3)
        rows = _schedule(asset)
        self.assertEqual(sum(1 for r in rows if r.status == "Executed"), 3)
        pending = [r for r in rows if r.status == "Pending"]
        self.assertEqual(flt(pending[0].depreciation_amount), 2_000_000)  # 20%/năm
        total = sum(flt(r.depreciation_amount) for r in rows)
        self.assertAlmostEqual(total, _GROSS, places=2)
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "event_type": "wear_rule_changed", "asset": asset}))

    def test_change_rule_unknown(self) -> None:
        with self.assertRaises(ServiceError) as ctx:
            tt141.change_asset_wear_rule(self.asset(), "_E5F-NO-RULE", "x")
        self.assertMsg(ctx, MSG.DEP_WEAR_RULE_NOT_FOUND)
