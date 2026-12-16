# Copyright (c) 2026, AssetCore Team
"""P1-E5 §11.2c — bút toán ghi giảm, thu thanh lý (E4) và điều chỉnh sau kiểm kê (E3).

Hàm dựng dòng JE thuần (cân Nợ/Có, TK theo ánh xạ, thiếu TK ⇒ báo thiếu), hàng đợi
idempotent theo chứng từ nguồn, worker xử lý ``Ghi giảm`` / ``Thu thanh lý`` /
``Điều chỉnh kiểm kê``. Bench không cài ERPNext ⇒ ``_make_je`` được mock: kiểm dòng JE
gửi đi, không kiểm Journal Entry thật (UNVERIFIED trên ERPNext).

Run:
  bench --site <site> run-tests --module assetcore.tests.finance.test_finance_disposal_posting
"""
from __future__ import annotations

from unittest import mock

import frappe

from assetcore.services.accounting import erpnext_adapter as acc
from assetcore.tests._helpers.e5_finance import THIRD_PARTY, FinanceTestBase, uid

_MAP = {"asset_account": "211", "accumulated_wear_account": "214",
        "disposal_loss_account": "811", "disposal_income_account": "711",
        "proceeds_payable_account": "3378", "proceeds_receivable_account": "111"}
_COMPANY = "_E5F Company"
_NSNN = "Nộp NSNN"
_FUND = "Bổ sung quỹ phát triển hoạt động sự nghiệp"
_OTHER = "Khác theo quyết định"


def _balanced(test, lines: list[dict]) -> None:
    test.assertEqual(round(sum(x["debit"] for x in lines), 2),
                     round(sum(x["credit"] for x in lines), 2))


class TestDecreaseBuilders(FinanceTestBase):
    """Ghi giảm: Nợ hao mòn luỹ kế + Nợ chi phí thanh lý (còn lại) / Có nguyên giá."""

    def test_partial_wear_three_lines(self) -> None:
        lines, missing = acc.build_decrease_lines(_MAP, 100, 70, "CC", "NSNN")
        self.assertEqual(missing, [])
        self.assertEqual([(x["account"], x["debit"], x["credit"]) for x in lines],
                         [("214", 70, 0), ("811", 30, 0), ("211", 0, 100)])
        _balanced(self, lines)
        self.assertTrue(all(x["cost_center"] == "CC" and x["funding_source"] == "NSNN"
                            for x in lines))

    def test_fully_worn_skips_loss_line_and_account(self) -> None:
        lines, missing = acc.build_decrease_lines({**_MAP, "disposal_loss_account": None},
                                                  100, 120, None, None)
        self.assertEqual(missing, [], "hết giá trị còn lại ⇒ không cần TK chi phí thanh lý")
        self.assertEqual([x["account"] for x in lines], ["214", "211"])
        _balanced(self, lines)

    def test_missing_accounts_reported_not_guessed(self) -> None:
        lines, missing = acc.build_decrease_lines({"asset_account": "211"}, 100, 40, None, None)
        self.assertEqual(lines, [])
        self.assertEqual(missing, ["accumulated_wear_account", "disposal_loss_account"])


class TestProceedsBuilders(FinanceTestBase):
    """Thu thanh lý: Nợ TK tiền/phải thu / Có TK theo cách xử lý tiền thu."""

    def test_remit_to_budget_credits_payable(self) -> None:
        lines, missing = acc.build_proceeds_lines(_MAP, 5_000_000, _NSNN, None, None)
        self.assertEqual(missing, [])
        self.assertEqual([(x["account"], x["debit"], x["credit"]) for x in lines],
                         [("111", 5_000_000, 0), ("3378", 0, 5_000_000)])

    def test_fund_credits_income(self) -> None:
        lines, _ = acc.build_proceeds_lines(_MAP, 10, _FUND, None, None)
        self.assertEqual(lines[1]["account"], "711")

    def test_other_handling_is_not_guessed(self) -> None:
        lines, missing = acc.build_proceeds_lines(_MAP, 10, _OTHER, None, None)
        self.assertEqual(lines, [])
        self.assertEqual(missing, ["proceeds_handling"])

    def test_receivable_account_required(self) -> None:
        _, missing = acc.build_proceeds_lines({**_MAP, "proceeds_receivable_account": None},
                                              10, _NSNN, None, None)
        self.assertEqual(missing, ["proceeds_receivable_account"])


class _PostingBase(FinanceTestBase):
    """Tài sản + chứng từ nguồn tối thiểu (ghi thẳng DB, rollback theo savepoint)."""

    def make_asset(self, **extra) -> str:
        self.cat = self.category()
        return self.asset(asset_category=self.cat, gross_purchase_amount=100_000_000,
                          accumulated_depreciation=70_000_000, current_book_value=30_000_000,
                          **extra)

    def decommission(self, asset: str, **fields) -> str:
        doc = frappe.get_doc({"doctype": "Asset Decommission", "asset": asset,
                              "writeoff_date": "2026-12-10", **fields})
        doc.name = f"_E5F-DECOM-{uid()}"
        doc.db_insert()
        return doc.name

    def loss_case(self, asset: str) -> str:
        doc = frappe.get_doc({"doctype": "IMM Asset Loss Case", "asset": asset,
                              "book_writeoff_date": "2026-12-11"})
        doc.name = f"_E5F-ALC-{uid()}"
        doc.db_insert()
        return doc.name

    def mapping(self, **accounts) -> str:
        return frappe.get_doc({"doctype": "IMM Accounting Mapping", "company": _COMPANY,
                               "asset_category": self.cat, "is_active": 1,
                               **{**_MAP, **accounts}}).insert(ignore_permissions=True).name

    def run_worker(self, names: list[str]) -> tuple[dict, mock.MagicMock]:
        """Worker với adapter "bật" (ERPNext giả lập): trả thống kê + mock ``_make_je``."""
        with mock.patch.object(acc, "is_enabled", return_value=(True, "")), \
                mock.patch.object(acc, "_make_je", return_value="JE-E5F-TEST") as make_je, \
                self.no_commit():
            stats = acc._process_names(names)
        return stats, make_je

    @staticmethod
    def pending(names: list[str]) -> None:
        """Adapter tắt lúc enqueue ⇒ dòng ``Skipped``; đưa về ``Pending`` để worker chạy."""
        for n in names:
            frappe.db.set_value("IMM Accounting Posting", n, "status", "Pending")

    def posting(self, name: str) -> dict:
        return frappe.db.get_value("IMM Accounting Posting", name,
                                   ["status", "message", "journal_entry", "amount",
                                    "event_type", "company"], as_dict=True)


class TestPostDisposal(_PostingBase):
    """E4 Written Off ⇒ hàng đợi ghi giảm + thu thanh lý; worker lập JE theo ánh xạ."""

    def test_enqueue_is_idempotent_and_skipped_when_disabled(self) -> None:
        name = self.decommission(self.make_asset(), proceeds_amount=5_000_000,
                                 proceeds_handling=_NSNN)
        first = acc.post_disposal(name)
        self.assertEqual(acc.post_disposal(name), first)
        self.assertEqual(len(first), 2)
        dec, proc = (self.posting(n) for n in first)
        self.assertEqual((dec.event_type, dec.amount), (acc.PostingEvent.DECREASE, 100_000_000))
        self.assertEqual((proc.event_type, proc.amount), (acc.PostingEvent.PROCEEDS, 5_000_000))
        self.assertEqual(dec.status, acc.PostingStatus.SKIPPED)
        a = frappe.db.get_value("Asset Decommission", name, "asset")
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "event_type": "accounting_posting_skipped", "ref_name": first[0], "asset": a}))

    def test_no_proceeds_only_decrease(self) -> None:
        self.assertEqual(len(acc.post_disposal(self.decommission(self.make_asset()))), 1)

    def test_third_party_asset_not_posted(self) -> None:
        name = self.decommission(self.make_asset(ownership=THIRD_PARTY))
        self.assertEqual(acc.post_disposal(name), [])

    def test_worker_drafts_decrease_and_proceeds(self) -> None:
        self.profile(company=_COMPANY)
        name = self.decommission(self.make_asset(), proceeds_amount=5_000_000,
                                 proceeds_handling=_FUND)
        self.mapping()
        postings = acc.post_disposal(name)
        self.pending(postings)
        stats, make_je = self.run_worker(postings)
        self.assertEqual(stats["drafted"], 2, [self.posting(n) for n in postings])
        dec_lines = make_je.call_args_list[0].args[2]
        self.assertEqual([(x["account"], x["debit"], x["credit"]) for x in dec_lines],
                         [("214", 70_000_000, 0), ("811", 30_000_000, 0), ("211", 0, 100_000_000)])
        self.assertEqual(str(make_je.call_args_list[0].args[1]), "2026-12-10")
        proc_lines = make_je.call_args_list[1].args[2]
        self.assertEqual([x["account"] for x in proc_lines], ["111", "711"])
        self.assertEqual(self.posting(postings[0]).journal_entry, "JE-E5F-TEST")

    def test_worker_skips_when_account_missing(self) -> None:
        self.profile(company=_COMPANY)
        name = self.decommission(self.make_asset(), proceeds_amount=1_000,
                                 proceeds_handling=_OTHER)
        self.mapping(disposal_loss_account="")
        postings = acc.post_disposal(name)
        self.pending(postings)
        stats, make_je = self.run_worker(postings)
        self.assertEqual(stats["skipped"], 2)
        make_je.assert_not_called()
        self.assertIn("TK chi phí thanh lý", self.posting(postings[0]).message)
        self.assertIn("Khác theo quyết định", self.posting(postings[1]).message)

    def test_worker_fails_on_gross_mismatch(self) -> None:
        self.profile(company=_COMPANY)
        asset = self.make_asset()
        name = self.decommission(asset)
        self.mapping()
        postings = acc.post_disposal(name)
        self.pending(postings)
        frappe.db.set_value("AC Asset", asset, "gross_purchase_amount", 99_000_000)
        stats, make_je = self.run_worker(postings)
        self.assertEqual(stats["failed"], 1)
        make_je.assert_not_called()
        self.assertIn("Lệch số", self.posting(postings[0]).message)


class TestPostStocktakeAdjustment(_PostingBase):
    """E3 hồ sơ mất Written Off ⇒ «Điều chỉnh kiểm kê» = ghi giảm theo ánh xạ."""

    def test_enqueue_and_draft(self) -> None:
        self.profile(company=_COMPANY)
        name = self.loss_case(self.make_asset())
        self.mapping()
        posting = acc.post_stocktake_adjustment(name)
        self.assertEqual(acc.post_stocktake_adjustment(name), posting)
        row = self.posting(posting)
        self.assertEqual((row.event_type, row.amount), (acc.PostingEvent.STOCKTAKE, 100_000_000))
        self.pending([posting])
        stats, make_je = self.run_worker([posting])
        self.assertEqual(stats["drafted"], 1)
        self.assertEqual([x["account"] for x in make_je.call_args.args[2]], ["214", "811", "211"])
        self.assertEqual(str(make_je.call_args.args[1]), "2026-12-11")


class TestPostStocktakeSurplus(_PostingBase):
    """E3 tài sản thừa được kế toán duyệt ⇒ ghi tăng: Nợ nguyên giá / Có TK đối ứng tài sản thừa."""

    def test_builder_uses_surplus_offset_only(self) -> None:
        lines, missing = acc.build_surplus_lines({**_MAP, "surplus_offset_account": "3388"},
                                                 40_000_000, "CC", "NSNN")
        self.assertEqual(missing, [])
        self.assertEqual([(x["account"], x["debit"], x["credit"]) for x in lines],
                         [("211", 40_000_000, 0), ("3388", 0, 40_000_000)])
        _balanced(self, lines)

    def test_builder_missing_offset_not_guessed(self) -> None:
        lines, missing = acc.build_surplus_lines({**_MAP, "offset_account_on_increase": "366"},
                                                 10, None, None)
        self.assertEqual((lines, missing), ([], ["surplus_offset_account"]))

    def test_enqueue_idempotent_and_skips_zero_or_already_increased(self) -> None:
        asset = self.make_asset()
        first = acc.post_stocktake_surplus(asset)
        self.assertTrue(first)
        self.assertEqual(acc.post_stocktake_surplus(asset), first)
        p = self.posting(first)
        self.assertEqual((p.event_type, p.amount), (acc.PostingEvent.STOCKTAKE, 100_000_000))
        zero = self.make_asset()
        frappe.db.set_value("AC Asset", zero, "gross_purchase_amount", 0)
        self.assertIsNone(acc.post_stocktake_surplus(zero), "chưa có nguyên giá ⇒ không ghi")
        minted = self.make_asset()
        acc.enqueue_posting(acc.PostingEvent.INCREASE, "AC Asset", minted, 100_000_000)
        self.assertIsNone(acc.post_stocktake_surplus(minted), "đã ghi tăng qua IMM-04")

    def test_worker_drafts_with_surplus_offset(self) -> None:
        self.profile(company=_COMPANY)
        asset = self.make_asset()
        self.mapping(surplus_offset_account="3388")
        posting = acc.post_stocktake_surplus(asset)
        self.pending([posting])
        stats, make_je = self.run_worker([posting])
        self.assertEqual(stats["drafted"], 1, self.posting(posting))
        self.assertEqual([(x["account"], x["debit"], x["credit"])
                          for x in make_je.call_args.args[2]],
                         [("211", 100_000_000, 0), ("3388", 0, 100_000_000)])
        self.assertEqual(self.posting(posting).journal_entry, "JE-E5F-TEST")

    def test_worker_skips_and_notifies_when_offset_missing(self) -> None:
        self.profile(company=_COMPANY)
        asset = self.make_asset()
        self.mapping()
        posting = acc.post_stocktake_surplus(asset)
        self.pending([posting])
        with mock.patch.object(acc, "_notify_accountant") as notify:
            stats, make_je = self.run_worker([posting])
        self.assertEqual(stats["skipped"], 1)
        make_je.assert_not_called()
        notify.assert_called_once()
        self.assertIn("TK đối ứng tài sản thừa khi kiểm kê", self.posting(posting).message)
