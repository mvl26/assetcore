# Copyright (c) 2026, AssetCore Team
"""P1-E5 — adapter kế toán ERPNext (D1, tuỳ chọn) + kê khai tài sản công.

TC-IMM00-E5-17..24: adapter tắt ⇒ hệ thống chạy đủ, hàng đợi ghi ``Skipped``; hàm dựng
bút toán thuần (cân Nợ/Có, gộp theo TK/Cost Center/nguồn vốn); wiring hooks.
Bench test KHÔNG cài ERPNext ⇒ đường tạo Journal Entry thật chưa kiểm ở đây (UNVERIFIED).
"""
from __future__ import annotations

import frappe

from assetcore.services import asset_finance
from assetcore.services.accounting import erpnext_adapter as acc
from assetcore.tests._helpers.e5_finance import THIRD_PARTY, FinanceTestBase

_MAP = {"asset_category": "CAT-A", "funding_source": "", "asset_account": "211",
        "offset_account_on_increase": "366", "donation_offset_account": "3662",
        "wear_expense_account": "614", "accumulated_wear_account": "214"}


class TestPureBuilders(FinanceTestBase):
    """Hàm dựng dòng bút toán — thuần, không DB."""

    def test_increase_lines_balanced(self) -> None:
        lines = acc.build_increase_lines(_MAP, 1_000_000, "CC-1", "NSNN")
        self.assertEqual(sum(x["debit"] for x in lines), sum(x["credit"] for x in lines))
        self.assertEqual(lines[0]["account"], "211")
        self.assertEqual(lines[1]["account"], "366")

    def test_increase_donation_uses_donation_offset(self) -> None:
        lines = acc.build_increase_lines(_MAP, 5, None, "Tài trợ", "Tài trợ, viện trợ, tặng cho")
        self.assertEqual(lines[1]["account"], "3662")

    def test_resolve_mapping_prefers_exact_funding(self) -> None:
        exact = {**_MAP, "funding_source": "NSNN", "asset_account": "211-NSNN"}
        self.assertIs(acc.resolve_mapping([_MAP, exact], "CAT-A", "NSNN"), exact)
        self.assertIs(acc.resolve_mapping([_MAP, exact], "CAT-A", "BHYT"), _MAP)
        self.assertIsNone(acc.resolve_mapping([_MAP], "CAT-B", None))

    def test_wear_lines_grouped_and_unmapped(self) -> None:
        rows = [
            {"asset_category": "CAT-A", "funding_source": "NSNN", "department": "K1", "amount": 100},
            {"asset_category": "CAT-A", "funding_source": "NSNN", "department": "K1", "amount": 50},
            {"asset_category": "CAT-A", "funding_source": "NSNN", "department": "K2", "amount": 30},
            {"asset_category": "CAT-X", "funding_source": "", "department": "K1", "amount": 9},
        ]
        lines, unmapped = acc.build_wear_lines(rows, [_MAP], {"K1": "CC-1", "K2": "CC-2"})
        self.assertEqual(unmapped, {"CAT-X"})
        self.assertEqual(len(lines), 4)  # 2 nhóm Cost Center × (Nợ + Có)
        self.assertEqual(sum(x["debit"] for x in lines), 180)
        self.assertEqual(sum(x["credit"] for x in lines), 180)


class TestAdapterDisabled(FinanceTestBase):
    """TC-17/24 — adapter tắt: không chặn nghiệp vụ, hàng đợi lưu Skipped + audit."""

    def test_disabled_reason(self) -> None:
        enabled, reason = acc.is_enabled()
        self.assertFalse(enabled)
        self.assertTrue(reason)

    def test_enqueue_skipped_and_idempotent(self) -> None:
        asset = self.asset(gross_purchase_amount=10_000_000)
        n1 = acc.enqueue_posting(acc.PostingEvent.INCREASE, "AC Asset", asset, 10_000_000)
        n2 = acc.enqueue_posting(acc.PostingEvent.INCREASE, "AC Asset", asset, 10_000_000)
        self.assertEqual(n1, n2)
        doc = frappe.get_doc("IMM Accounting Posting", n1)
        self.assertEqual(doc.status, acc.PostingStatus.SKIPPED)
        self.assertTrue(doc.message)
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "event_type": "accounting_posting_skipped", "ref_name": n1}))

    def test_third_party_asset_not_posted(self) -> None:
        asset = self.asset(ownership=THIRD_PARTY, gross_purchase_amount=10_000_000)
        self.assertIsNone(acc.enqueue_posting(acc.PostingEvent.INCREASE, "AC Asset", asset, 1))

    def test_zero_amount_not_posted(self) -> None:
        self.assertIsNone(acc.enqueue_posting(acc.PostingEvent.WEAR, "IMM Hospital Profile",
                                              "IMM Hospital Profile", 0, period="2026-01"))

    def test_no_draft_block_when_disabled(self) -> None:
        self.assertEqual(acc.previous_wear_draft_count(), 0)

    def test_process_pending_marks_skipped_when_disabled(self) -> None:
        asset = self.asset(gross_purchase_amount=1_000)
        doc = frappe.get_doc({"doctype": "IMM Accounting Posting", "event_type": "Ghi tăng",
                              "source_doctype": "AC Asset", "source_name": asset,
                              "amount": 1_000, "status": "Pending"}).insert(ignore_permissions=True)
        with self.no_commit():
            stats = acc.process_pending()
        self.assertGreaterEqual(stats["skipped"], 1)
        self.assertEqual(frappe.db.get_value("IMM Accounting Posting", doc.name, "status"),
                         "Skipped")

    def _posting(self, status: str) -> str:
        asset = self.asset(gross_purchase_amount=1_000)
        return frappe.get_doc({"doctype": "IMM Accounting Posting", "event_type": "Ghi tăng",
                               "source_doctype": "AC Asset", "source_name": asset,
                               "amount": 1_000, "status": status}).insert(ignore_permissions=True).name

    def test_claim_skips_posting_no_longer_pending(self) -> None:
        """Worker và «Thử lại» chạy trùng: posting đã đổi trạng thái ⇒ không xử lý lại."""
        name = self._posting("Drafted")
        with self.no_commit():
            stats = acc._process_names([name])
        self.assertEqual(stats, {"drafted": 0, "skipped": 0, "failed": 0})
        self.assertEqual(frappe.db.get_value("IMM Accounting Posting", name, "status"), "Drafted")

    def test_process_names_touches_only_given_posting(self) -> None:
        """«Thử lại» chỉ xử lý đúng posting được chọn, không chạy cả hàng đợi."""
        target, other = self._posting("Pending"), self._posting("Pending")
        with self.no_commit():
            acc._process_names([target])
        self.assertEqual(frappe.db.get_value("IMM Accounting Posting", target, "status"), "Skipped")
        self.assertEqual(frappe.db.get_value("IMM Accounting Posting", other, "status"), "Pending")


class TestHooksWiring(FinanceTestBase):
    """Hook chứng từ nguồn + scheduler đã nối (anti-pattern #7/#14)."""

    def test_doc_events_wired(self) -> None:
        events = frappe.get_hooks("doc_events")
        for dt in ("PM Work Order", "Asset Repair", "IMM Asset Calibration",
                   "IMM Asset Inspection"):
            self.assertIn("assetcore.services.cost_ledger.on_source_submit",
                          events.get(dt, {}).get("on_submit", []), dt)
            self.assertIn("assetcore.services.cost_ledger.on_source_cancel",
                          events.get(dt, {}).get("on_cancel", []), dt)
        self.assertIn("assetcore.services.asset_finance.apply_asset_finance_fields",
                      events.get("AC Asset", {}).get("validate", []))

    def test_scheduler_wired(self) -> None:
        sched = frappe.get_hooks("scheduler_events")
        flat = [fn for k, v in sched.items() if isinstance(v, list) for fn in v]
        flat += [fn for v in (sched.get("cron") or {}).values() for fn in v]
        for fn in ("assetcore.services.cost_ledger.monthly_repair_cost_alert",
                   "assetcore.services.accounting.erpnext_adapter.process_pending",
                   "assetcore.services.accounting.erpnext_adapter.sync_journal_status"):
            self.assertIn(fn, flat)


class TestPublicAssetDeclaration(FinanceTestBase):
    """TC-07/22 — tài sản công: cờ tự tính theo hồ sơ + sở hữu; kê khai chỉ lấy cờ = 1."""

    def test_flag_and_declaration(self) -> None:
        own = self.asset(gross_purchase_amount=2_000_000, funding_source="NSNN")
        third = self.asset(ownership=THIRD_PARTY, gross_purchase_amount=3_000_000)
        self.assertEqual(frappe.db.get_value("AC Asset", own, "is_public_asset"), 1)
        self.assertEqual(frappe.db.get_value("AC Asset", third, "is_public_asset"), 0)
        res = asset_finance.get_public_asset_declaration()
        self.assertTrue(res["applicable"])
        names = {r["name"] for r in res["rows"]}
        self.assertIn(own, names)
        self.assertNotIn(third, names)

    def test_not_applicable_when_profile_not_public(self) -> None:
        self.profile(public=0)
        res = asset_finance.get_public_asset_declaration()
        self.assertFalse(res["applicable"])
        self.assertEqual(res["rows"], [])
