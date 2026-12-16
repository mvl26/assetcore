# Copyright (c) 2026, AssetCore Team
"""P1-E7 — hàm thuần của ``services/donation.py`` (điểm đánh giá, phân bổ giá trị, thẩm quyền).

TC-IMM04-E7-07 / 10 / 12 (docs/imm-04/07 §P1-E7). Không ghi DB.
"""
from __future__ import annotations

import unittest

from assetcore.services import donation as svc
from assetcore.services.shared import ServiceError
from assetcore.utils.messages import MSG

P, F, NA = svc.ANSWER_PASS, svc.ANSWER_FAIL, svc.ANSWER_NA


def _row(answer: str, critical: int = 0, note: str = "ghi chú") -> dict:
    return {"answer": answer, "is_critical": critical, "note": note, "question": f"Q {answer}"}


class TestComputeAssessment(unittest.TestCase):
    """TC-IMM04-E7-07 — điểm = Đạt / (Đạt + Không đạt) × 100."""

    def test_score_ignores_not_applicable(self) -> None:
        rows = [_row(P)] * 8 + [_row(F)] * 2 + [_row(NA)] * 3
        res = svc.compute_assessment(rows)
        self.assertEqual(res["score"], 80.0)
        self.assertEqual(res["critical_fail"], 0)
        self.assertEqual(res["problems"], [])

    def test_problems_block_leaving_assessment(self) -> None:
        rows = [_row(""), _row(NA, critical=1), _row(F, note="")]
        res = svc.compute_assessment(rows)
        self.assertEqual(res["unanswered"], [1])
        self.assertEqual(len(res["problems"]), 3)

    def test_critical_fail_listed_first(self) -> None:
        rows = [_row(F), _row(F, critical=1)]
        res = svc.compute_assessment(rows)
        self.assertEqual(res["critical_fail"], 1)
        self.assertEqual(res["failed"][0]["idx"], 2)


class TestAllocateRecognizedValue(unittest.TestCase):
    """TC-IMM04-E7-12 — phân bổ giá trị ghi sổ theo chiếc."""

    def test_proportional_to_declared_values(self) -> None:
        items = [{"qty": 1, "declared_unit_value": v} for v in (10, 20, 30)]
        out = svc.allocate_recognized_value(items, 100_000_000)
        self.assertEqual(out, [16_666_667.0, 33_333_333.0, 50_000_000.0])
        self.assertEqual(sum(out), 100_000_000)

    def test_equal_split_when_declared_zero(self) -> None:
        out = svc.allocate_recognized_value([{"qty": 3, "declared_unit_value": 0}], 100)
        self.assertEqual(out, [33.0, 33.0, 34.0])

    def test_manual_unit_values_must_match_total(self) -> None:
        items = [{"qty": 2, "recognized_unit_value": 60}]
        self.assertEqual(svc.allocate_recognized_value(items, 120), [60.0, 60.0])
        with self.assertRaises(ServiceError) as ctx:
            svc.allocate_recognized_value(items, 100)
        self.assertEqual(ctx.exception.message_code, MSG.DON_ALLOCATION_MISMATCH)


class TestResolveAuthority(unittest.TestCase):
    """TC-IMM04-E7-10 — bảng phân cấp thẩm quyền nhận tài trợ."""

    RULES = [
        {"donation_form": "Tặng cho", "min_value": 0, "max_value": 500,
         "authority_level": "Thủ trưởng đơn vị", "effective_from": "2026-01-01"},
        {"donation_form": "Tặng cho", "min_value": 100, "max_value": 0,
         "authority_level": "Cơ quan quản lý cấp trên", "effective_from": "2026-01-01",
         "legal_reference": "QĐ phân cấp"},
    ]

    def test_single_match(self) -> None:
        res = svc.resolve_donation_authority("Tặng cho", 50, "2026-06-01", self.RULES, public=True)
        self.assertEqual(res["authority_level"], "Thủ trưởng đơn vị")

    def test_overlap_takes_highest_level(self) -> None:
        res = svc.resolve_donation_authority("Tặng cho", 200, "2026-06-01", self.RULES, public=True)
        self.assertEqual(res["authority_level"], "Cơ quan quản lý cấp trên")
        self.assertEqual(res["legal_reference"], "QĐ phân cấp")

    def test_no_rule_blocks(self) -> None:
        with self.assertRaises(ServiceError) as ctx:
            svc.resolve_donation_authority("Viện trợ không hoàn lại", 50, "2026-06-01",
                                           self.RULES, public=True)
        self.assertEqual(ctx.exception.message_code, MSG.DON_AUTHORITY_RULE_MISSING)

    def test_private_hospital_needs_no_table(self) -> None:
        res = svc.resolve_donation_authority("Viện trợ không hoàn lại", 10**12, "2026-06-01", [],
                                             public=False)
        self.assertEqual(res["authority_level"], svc.AUTHORITY_LEVELS[0])


class TestSmallHelpers(unittest.TestCase):
    def test_split_serials(self) -> None:
        self.assertEqual(svc.split_serials("A1, A2;A3\n\nA4"), ["A1", "A2", "A3", "A4"])

    def test_registration_missing_rows(self) -> None:
        items = [{"registration_no": "SLH"}, {"import_permit_no": "GP"}, {}]
        self.assertEqual(svc.registration_missing_rows(items), [3])

    def test_action_keys_cover_user_transitions(self) -> None:
        """Mọi transition người dùng (trừ D10 hệ thống, D11 qua cancel API) có khoá API."""
        labels = {a for rows in svc.DON_TRANSITIONS.values() for a, _n, _r in rows}
        self.assertEqual(labels - set(svc.ACTION_KEYS.values()),
                         {svc.DonAction.CLOSE, svc.DonAction.CANCEL})
