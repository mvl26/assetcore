# Copyright (c) 2026, AssetCore Team
"""P1-E4 — quy tắc thuần của xử lý tài sản (không chạm DB).

Spec: docs/imm-14/02 §P1-E4.4 (BR-14-12/15/16/17/20/37), 06 §P1-E4 TC-IMM14-E4-*.

Run:
  bench --site <site> run-tests --module assetcore.tests.imm14.test_disposal_rules
"""
from __future__ import annotations

import unittest
from datetime import date

from assetcore.services import imm14_disposal as d

PARAMS = {
    "REPAIR_COST_RATIO_ALERT_PCT": 30,
    "DISPOSAL_DIRECT_SALE_MAX_REVALUED": 10_000_000,
    "DISPOSAL_LISTED_PRICE_MAX_REVALUED": 50_000_000,
    "DISPOSAL_LISTED_PRICE_MAX_ORIGINAL": 500_000_000,
    "DISPOSAL_PARTS_DIRECT_SALE_MAX": 10_000_000,
    "DISPOSAL_PARTS_AUCTION_MIN": 50_000_000,
    "DISPOSAL_DECISION_WORKING_DAYS": 20,
    "DISPOSAL_EXECUTION_DAYS": 30,
    "DISPOSAL_WRITEOFF_DAYS": 30,
    "DISPOSAL_SUGGEST_OOS_DAYS": 90,
}


class TestRepairCostRatio(unittest.TestCase):
    """BR-14-12."""

    def test_ratio_on_original_cost(self):
        self.assertEqual(d.compute_repair_cost_ratio(200_000_000, 0, 70_000_000), 35.0)

    def test_falls_back_to_reference_new_price(self):
        self.assertEqual(d.compute_repair_cost_ratio(0, 100_000_000, 40_000_000), 40.0)

    def test_no_base_returns_none(self):
        self.assertIsNone(d.compute_repair_cost_ratio(0, 0, 10))


class TestSaleMethod(unittest.TestCase):
    """BR-14-15 (NĐ 186/2025 Đ31) — biên nửa mở."""

    def test_direct_below_10m(self):
        self.assertEqual(d.resolve_sale_method(900_000_000, 9_999_999, params=PARAMS),
                         d.SALE_DIRECT)

    def test_listed_between_10m_and_50m_when_original_below_500m(self):
        self.assertEqual(d.resolve_sale_method(499_999_999, 10_000_000, params=PARAMS),
                         d.SALE_LISTED)
        self.assertEqual(d.resolve_sale_method(100_000_000, 49_999_999, params=PARAMS),
                         d.SALE_LISTED)

    def test_auction_when_original_at_or_above_500m(self):
        self.assertEqual(d.resolve_sale_method(500_000_000, 20_000_000, params=PARAMS),
                         d.SALE_AUCTION)

    def test_auction_from_50m(self):
        self.assertEqual(d.resolve_sale_method(100_000_000, 50_000_000, params=PARAMS),
                         d.SALE_AUCTION)


class TestPartsSaleMethod(unittest.TestCase):
    """BR-14-16 (NĐ 186/2025 Đ13)."""

    def test_thresholds(self):
        self.assertEqual(d.resolve_parts_sale_method(9_999_999, params=PARAMS), d.SALE_DIRECT)
        self.assertEqual(d.resolve_parts_sale_method(10_000_000, params=PARAMS), d.SALE_LISTED)
        self.assertEqual(d.resolve_parts_sale_method(50_000_000, params=PARAMS), d.SALE_AUCTION)


class TestAuthority(unittest.TestCase):
    """BR-14-17: dòng hiệu lực + khớp khoảng; nhiều dòng ⇒ cấp cao nhất; không dòng ⇒ None."""

    RULES = [
        {"name": "r1", "disposal_type": "Thanh lý", "max_original_cost": 500_000_000,
         "authority_level": d.AUTH_UNIT_HEAD, "legal_reference": "QĐ 1",
         "effective_from": "2026-01-01"},
        {"name": "r2", "disposal_type": "Thanh lý", "min_original_cost": 500_000_000,
         "authority_level": d.AUTH_SUPERIOR, "legal_reference": "QĐ 2",
         "effective_from": "2026-01-01"},
        {"name": "r3", "disposal_type": "Thanh lý", "min_original_cost": 400_000_000,
         "authority_level": d.AUTH_MINISTER, "legal_reference": "QĐ 3",
         "effective_from": "2026-01-01", "effective_to": "2026-06-30"},
    ]

    def test_half_open_range(self):
        hit = d.resolve_authority("Thanh lý", 499_999_999, 0, "2026-12-15", self.RULES)
        self.assertEqual(hit["authority_level"], d.AUTH_UNIT_HEAD)
        hit = d.resolve_authority("Thanh lý", 500_000_000, 0, "2026-12-15", self.RULES)
        self.assertEqual(hit["authority_level"], d.AUTH_SUPERIOR)

    def test_highest_level_wins_when_several_match(self):
        hit = d.resolve_authority("Thanh lý", 450_000_000, 0, "2026-03-01", self.RULES)
        self.assertEqual(hit["authority_level"], d.AUTH_MINISTER)
        self.assertEqual(hit["rule_name"], "r3")

    def test_expired_rule_ignored(self):
        hit = d.resolve_authority("Thanh lý", 450_000_000, 0, "2026-12-15", self.RULES)
        self.assertEqual(hit["authority_level"], d.AUTH_UNIT_HEAD)

    def test_no_rule_for_type_returns_none(self):
        self.assertIsNone(d.resolve_authority("Bán", 1, 0, "2026-12-15", self.RULES))


class TestDeadlines(unittest.TestCase):
    """BR-14-20: 20 ngày làm việc (lễ của hồ sơ bệnh viện) + 30 + 30 ngày lịch."""

    def test_twenty_working_days_without_holidays(self):
        out = d.compute_deadlines(dossier_complete_date="2027-01-04", params=PARAMS,
                                  holidays=[])
        self.assertEqual(out["decision_due_date"], date(2027, 2, 1))

    def test_holiday_shifts_decision_deadline(self):
        out = d.compute_deadlines(dossier_complete_date="2027-01-04", params=PARAMS,
                                  holidays=["2027-01-05"])
        self.assertEqual(out["decision_due_date"], date(2027, 2, 2))

    def test_calendar_days_for_execution_and_writeoff(self):
        out = d.compute_deadlines(decision_date="2027-02-01", execution_done_date="2027-03-01",
                                  params=PARAMS, holidays=[])
        self.assertEqual(out["execution_due_date"], date(2027, 3, 3))
        self.assertEqual(out["writeoff_due_date"], date(2027, 3, 31))


class TestOverdueFlags(unittest.TestCase):
    """BR-14-37: cờ quá hạn tính server-side theo trạng thái."""

    def test_flags_by_state(self):
        row = {"workflow_state": d.DecomState.PROPOSAL, "decision_due_date": "2027-01-10"}
        self.assertEqual(d.overdue_flags(row, "2027-01-11"), ["decision"])
        self.assertEqual(d.overdue_flags(row, "2027-01-10"), [])
        row = {"workflow_state": d.DecomState.EXECUTED, "writeoff_due_date": "2027-01-10",
               "decision_due_date": "2026-01-01"}
        self.assertEqual(d.overdue_flags(row, "2027-02-01"), ["writeoff"])


class TestActionCodes(unittest.TestCase):
    """05 §P1-E4.2: mã action API ⇄ nhãn workflow (withdraw có 2 nhãn)."""

    def test_round_trip(self):
        for code, labels in d.ACTION_LABELS.items():
            for lb in labels:
                self.assertEqual(d.action_code(lb), code)

    def test_years_in_use(self):
        self.assertEqual(d.years_in_use("2020-01-01", "2025-01-01"), 5.0)
        self.assertEqual(d.years_in_use(None), 0.0)
