# Copyright (c) 2026, AssetCore Team
"""P1-E5 — sổ chi phí vòng đời (``IMM Asset Cost Entry``) + TCO.

TC-IMM00-E5-01..07, 16 (docs/imm-00/07_Testing_QA.md §P1-E5).
"""
from __future__ import annotations

import frappe

from assetcore.services import cost_ledger
from assetcore.services.cost_ledger import CostBearer, CostType
from assetcore.tests._helpers.e5_finance import THIRD_PARTY, FinanceTestBase
from assetcore.utils.messages import MSG

DT_COST = "IMM Asset Cost Entry"


def _active(asset: str) -> list[dict]:
    return frappe.get_all(DT_COST, filters={"asset": asset, "status": "Active"},
                          fields=["name", "cost_type", "amount", "parts_component",
                                  "source_doctype", "source_name", "department", "is_manual"])


class TestSourceTotals(FinanceTestBase):
    """BR-00-68/69 — tổng chỉ đọc + mặc định bên chịu chi phí."""

    def test_pm_total_is_sum_of_inputs(self) -> None:
        doc = self.source("PM Work Order", self.asset(), labor_cost=300_000,
                          parts_cost=1_200_000, external_service_cost=500_000)
        cost_ledger.compute_source_totals(doc)
        self.assertEqual(doc.total_cost, 2_000_000)
        self.assertEqual(doc.cost_bearer, CostBearer.HOSPITAL)

    def test_repair_total_includes_parts_and_warranty_defaults_vendor(self) -> None:
        doc = self.source("Asset Repair", self.asset(), total_parts_cost=700_000,
                          labor_cost=200_000, external_service_cost=100_000,
                          is_warranty_claim=1)
        cost_ledger.compute_source_totals(doc)
        self.assertEqual(doc.total_repair_cost, 1_000_000)
        self.assertEqual(doc.cost_bearer, CostBearer.VENDOR)


class TestRecordFromSource(FinanceTestBase):
    """TC-01..04 — ghi sổ khi hoàn thành, idempotent, huỷ theo nguồn."""

    def test_submit_records_entry_with_snapshot(self) -> None:
        dept = self.dept()
        asset = self.asset(department=dept)
        doc = self.source("PM Work Order", asset, labor_cost=100_000, parts_cost=400_000,
                          completion_date="2026-03-10")
        cost_ledger.on_source_submit(doc)
        rows = _active(asset)
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r.cost_type, CostType.PREVENTIVE)
        self.assertEqual(float(r.amount), 500_000)
        self.assertEqual(float(r.parts_component), 400_000)
        self.assertEqual((r.source_doctype, r.source_name), ("PM Work Order", doc.name))
        self.assertEqual(r.department, dept)
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "event_type": "cost_entry_recorded", "ref_name": r.name}))

    def test_submit_twice_is_idempotent(self) -> None:
        asset = self.asset()
        doc = self.source("IMM Asset Calibration", asset, calibration_cost=900_000)
        cost_ledger.on_source_submit(doc)
        cost_ledger.on_source_submit(doc)
        self.assertEqual(len(_active(asset)), 1)

    def test_zero_amount_or_vendor_bearer_records_nothing(self) -> None:
        asset = self.asset()
        cost_ledger.on_source_submit(self.source("IMM Asset Inspection", asset, inspection_cost=0))
        cost_ledger.on_source_submit(self.source(
            "Asset Repair", asset, labor_cost=500_000, cost_bearer=CostBearer.VENDOR))
        self.assertEqual(_active(asset), [])

    def test_cancel_source_cancels_entries(self) -> None:
        asset = self.asset()
        doc = self.source("Asset Repair", asset, labor_cost=250_000)
        cost_ledger.on_source_submit(doc)
        cost_ledger.on_source_cancel(doc)
        self.assertEqual(_active(asset), [])
        row = frappe.get_all(DT_COST, filters={"asset": asset},
                             fields=["status", "cancel_reason"])[0]
        self.assertEqual(row.status, "Cancelled")
        self.assertIn(doc.name, row.cancel_reason)

    def test_purchase_skipped_for_third_party_asset(self) -> None:
        asset = self.asset(ownership=THIRD_PARTY, gross_purchase_amount=50_000_000)
        doc = self.source("PM Work Order", asset)
        self.assertIsNone(cost_ledger.record(doc, CostType.PURCHASE, 50_000_000, asset=asset))


class TestManualEntry(FinanceTestBase):
    """TC-05/06 — chỉ nhập tay năng lượng; dòng do chứng từ sinh không sửa được."""

    def test_manual_energy_entry(self) -> None:
        asset = self.asset()
        res = cost_ledger.record_manual(asset, 1_500_000, "2026-01-01", "2026-01-31", "Điện")
        doc = frappe.get_doc(DT_COST, res["name"])
        self.assertEqual(doc.cost_type, CostType.ENERGY)
        self.assertEqual(doc.is_manual, 1)
        self.assertEqual(str(doc.posting_date), "2026-01-31")
        self.assertEqual(frappe.db.get_value(DT_COST, doc.name, "source_name"), doc.name)

    def test_manual_non_energy_rejected(self) -> None:
        doc = frappe.get_doc({"doctype": DT_COST, "asset": self.asset(),
                              "cost_type": CostType.REPAIR, "amount": 100,
                              "period_from": "2026-01-01", "period_to": "2026-01-31"})
        with self.assertRaises(frappe.ValidationError):
            doc.insert()
        self.assertHookMsg(MSG.COST_MANUAL_ONLY_ENERGY)

    def test_manual_period_invalid(self) -> None:
        with self.assertRaises(frappe.ValidationError):
            cost_ledger.record_manual(self.asset(), 100, "2026-02-01", "2026-01-01")
        self.assertHookMsg(MSG.COST_PERIOD_INVALID)

    def test_source_entry_is_immutable(self) -> None:
        asset = self.asset()
        doc = self.source("PM Work Order", asset, labor_cost=100_000)
        cost_ledger.on_source_submit(doc)
        entry = frappe.get_doc(DT_COST, _active(asset)[0].name)
        entry.amount = 1
        with self.assertRaises(frappe.ValidationError):
            entry.save()
        self.assertHookMsg(MSG.COST_SOURCE_IMMUTABLE)


class TestTco(FinanceTestBase):
    """TC-07/16 — TCO theo loại + COSR; báo cáo nhóm theo khoa."""

    def test_tco_by_type_and_cosr(self) -> None:
        dept = self.dept()
        asset = self.asset(gross_purchase_amount=10_000_000, department=dept)
        cost_ledger.on_source_submit(self.source("PM Work Order", asset, labor_cost=1_000_000))
        cost_ledger.on_source_submit(self.source("Asset Repair", asset, labor_cost=500_000))
        cost_ledger.record_manual(asset, 300_000, "2026-01-01", "2026-01-31")
        tco = cost_ledger.get_tco(asset)
        self.assertEqual(tco["by_cost_type"][CostType.PREVENTIVE], 1_000_000)
        self.assertEqual(tco["by_cost_type"][CostType.REPAIR], 500_000)
        self.assertEqual(tco["total"], 1_800_000)
        self.assertEqual(tco["cosr_pct"], 15.0)  # năng lượng không vào COSR
        self.assertTrue(tco["has_entries"])

        report = cost_ledger.get_tco_report("department", department=dept)
        self.assertEqual(len(report["rows"]), 1)
        self.assertEqual(report["rows"][0]["key"], dept)
        self.assertEqual(report["rows"][0]["total"], 1_800_000)

    def test_report_group_invalid(self) -> None:
        from assetcore.services.shared import ServiceError
        with self.assertRaises(ServiceError) as ctx:
            cost_ledger.get_tco_report("vendor")
        self.assertMsg(ctx, MSG.COST_REPORT_GROUP_INVALID)

    def test_tco_unknown_asset(self) -> None:
        from assetcore.services.shared import ServiceError
        with self.assertRaises(ServiceError) as ctx:
            cost_ledger.get_tco("_E5F-NO-ASSET")
        self.assertMsg(ctx, MSG.COST_ASSET_NOT_FOUND)

class TestDonationAsset(FinanceTestBase):
    """Tương thích E7 (BR-04-44, COO §8.4 R7): thiết bị tài trợ — «Mua sắm» = 0, chi phí tự chi."""

    def test_mint_from_donation_skips_gross_purchase_and_sets_origin(self) -> None:
        from assetcore.services import asset_finance
        from assetcore.services.asset_finance import AssetOrigin
        asset = self.asset(gross_purchase_amount=80_000_000)
        commissioning = frappe._dict(doctype="Asset Commissioning", name="_E5F-COMM-DON",
                                     ownership=None, donation_offer="_E5F-DON-1", po_reference=None)
        asset_finance.on_asset_minted(asset, commissioning)
        self.assertEqual(_active(asset), [], "tài trợ ⇒ KHÔNG ghi «Mua sắm» bằng nguyên giá")
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "asset_origin"), AssetOrigin.DONATION)

    def test_asset_cost_shim_records_zero_purchase_and_hospital_costs(self) -> None:
        from assetcore.services import asset_cost
        asset_doc = frappe.get_doc("AC Asset", self.asset(gross_purchase_amount=80_000_000))
        self.assertTrue(asset_cost.record(asset_doc, "Mua sắm", 0, allow_zero=True))
        # idempotent cho «Mua sắm»; 2 khoản tự chi cùng gộp loại sổ vẫn ghi đủ 2 dòng
        asset_cost.record(asset_doc, "Mua sắm", 0, allow_zero=True)
        self.assertTrue(asset_cost.record(asset_doc, "Vận chuyển", 300_000))
        self.assertTrue(asset_cost.record(asset_doc, "Lắp đặt", 200_000))
        self.assertIsNone(asset_cost.record(asset_doc, "Lắp đặt", 0))
        rows = _active(asset_doc.name)
        by_type: dict[str, list[float]] = {}
        for r in rows:
            by_type.setdefault(r.cost_type, []).append(float(r.amount))
        self.assertEqual(by_type[CostType.PURCHASE], [0.0])
        self.assertEqual(sorted(by_type[CostType.INSTALLATION]), [200_000.0, 300_000.0])
