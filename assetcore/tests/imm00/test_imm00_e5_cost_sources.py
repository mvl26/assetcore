# Copyright (c) 2026, AssetCore Team
"""P1 #26 — nguồn chi phí bổ sung của sổ chi phí vòng đời + so ``tco_5y`` theo nhóm.

* Nghiệm thu (``Asset Commissioning``): ``installation_cost`` / ``training_cost`` ⇒ dòng
  «Lắp đặt, vận chuyển» / «Đào tạo»; huỷ nghiệm thu ⇒ huỷ dòng.
* Hợp đồng dịch vụ: ``contract_value`` chia đều cho ``covered_assets``; đổi phân bổ ⇒ huỷ
  dòng cũ, ghi lại.
* BC-09 (``get_tco_report``): mỗi nhóm có ``tco_5y_estimate`` / ``tco_5y_actual`` / ``tco_5y_gap``.
"""
from __future__ import annotations

from unittest import mock

import frappe

from assetcore.services import asset_finance, cost_ledger
from assetcore.services.cost_ledger import CostType
from assetcore.tests._helpers.e5_finance import FinanceTestBase, uid

DT_COST = "IMM Asset Cost Entry"


def _rows(source_doctype: str, source_name: str, status: str = "Active") -> list[dict]:
    return frappe.get_all(DT_COST, filters={"source_doctype": source_doctype,
                                            "source_name": source_name, "status": status},
                          fields=["asset", "cost_type", "amount"], order_by="asset asc")


class CostSourceBase(FinanceTestBase):
    def commissioning(self, **fields):
        """Nghiệm thu tối thiểu ghi thẳng DB (bỏ workflow) — Dynamic Link có bản ghi thật."""
        doc = frappe.get_doc({"doctype": "Asset Commissioning", "ownership": None,
                              "po_reference": None, **fields})
        doc.name = f"_E5F-ACC-{uid()}"
        doc.db_insert()
        return doc

    def contract(self, value: float, assets: list[str]):
        doc = frappe.get_doc({
            "doctype": "Service Contract", "contract_code": f"_E5F-SC-{uid()}",
            "contract_title": "Bảo trì trọn gói (test)", "supplier": "_E5F-SUP",
            "contract_type": "Full Service", "contract_start": "2026-01-01",
            "contract_end": "2026-12-31", "contract_value": value,
            "covered_assets": [{"asset": a} for a in assets],
        })
        doc.flags.ignore_links = True
        doc.flags.ignore_mandatory = True
        return doc.insert(ignore_permissions=True)


class TestCommissioningExtras(CostSourceBase):
    def test_mint_records_installation_and_skips_zero_training(self) -> None:
        asset = self.asset(gross_purchase_amount=50_000_000)
        comm = self.commissioning(installation_cost=2_000_000, training_cost=0)
        asset_finance.on_asset_minted(asset, comm)
        got = {r.cost_type: float(r.amount) for r in _rows(comm.doctype, comm.name)}
        self.assertEqual(got, {CostType.PURCHASE: 50_000_000.0,
                               CostType.INSTALLATION: 2_000_000.0})

    def test_training_cost_recorded(self) -> None:
        asset = self.asset(gross_purchase_amount=10_000_000)
        comm = self.commissioning(installation_cost=0, training_cost=750_000)
        names = cost_ledger.record_commissioning_extras(asset, comm)
        self.assertEqual(len(names), 1)
        self.assertEqual(frappe.db.get_value(DT_COST, names[0], "cost_type"), CostType.TRAINING)

    def test_third_party_asset_gets_no_extras(self) -> None:
        asset = self.asset(gross_purchase_amount=10_000_000)
        comm = self.commissioning(installation_cost=1_000_000, ownership="Nhà cung cấp")
        asset_finance.on_asset_minted(asset, comm)
        self.assertEqual(_rows(comm.doctype, comm.name), [])

    def test_cancel_commissioning_cancels_entries(self) -> None:
        asset = self.asset(gross_purchase_amount=10_000_000)
        comm = self.commissioning(installation_cost=1_000_000, training_cost=500_000)
        asset_finance.on_asset_minted(asset, comm)
        self.assertEqual(len(_rows(comm.doctype, comm.name)), 3)
        cost_ledger.on_commissioning_cancel(comm)
        self.assertEqual(_rows(comm.doctype, comm.name), [])
        self.assertEqual(len(_rows(comm.doctype, comm.name, "Cancelled")), 3)

    def test_hooks_registered(self) -> None:
        hooks = frappe.get_hooks("doc_events")
        self.assertIn("assetcore.services.cost_ledger.on_commissioning_cancel",
                      hooks["Asset Commissioning"]["on_cancel"])
        self.assertIn("assetcore.services.cost_ledger.sync_service_contract_costs",
                      hooks["Service Contract"]["on_update"])


class TestServiceContract(CostSourceBase):
    def test_allocation_even_with_rounding_remainder(self) -> None:
        doc = frappe._dict(contract_value=1_000_000,
                           covered_assets=[{"asset": "A"}, {"asset": "B"}, {"asset": "C"},
                                           {"asset": "A"}])
        alloc = cost_ledger.service_contract_allocation(doc)
        self.assertEqual(alloc, {"A": 333_333.33, "B": 333_333.33, "C": 333_333.34})
        self.assertEqual(cost_ledger.service_contract_allocation(
            frappe._dict(contract_value=0, covered_assets=[{"asset": "A"}])), {})

    def test_save_records_then_resync_on_change(self) -> None:
        a1, a2 = self.asset(), self.asset()
        sc = self.contract(9_000_000, [a1, a2])
        rows = _rows(sc.doctype, sc.name)
        self.assertEqual({r.asset: float(r.amount) for r in rows}, {a1: 4_500_000.0, a2: 4_500_000.0})
        self.assertTrue(all(r.cost_type == CostType.SERVICE_CONTRACT for r in rows))

        sc.save(ignore_permissions=True)  # không đổi phân bổ ⇒ không ghi thêm
        self.assertEqual(len(_rows(sc.doctype, sc.name)), 2)
        self.assertEqual(_rows(sc.doctype, sc.name, "Cancelled"), [])

        a3 = self.asset()
        sc.contract_value = 6_000_000
        sc.append("covered_assets", {"asset": a3})
        sc.save(ignore_permissions=True)
        self.assertEqual({r.asset: float(r.amount) for r in _rows(sc.doctype, sc.name)},
                         {a1: 2_000_000.0, a2: 2_000_000.0, a3: 2_000_000.0})
        self.assertEqual(len(_rows(sc.doctype, sc.name, "Cancelled")), 2)
        posting = frappe.db.get_value(DT_COST, {"source_name": sc.name, "status": "Active"},
                                      "posting_date")
        self.assertEqual(str(posting), "2026-01-01")


class TestTcoReportEstimate(CostSourceBase):
    def test_group_compares_tco_5y_only_for_assets_with_estimate(self) -> None:
        dept = self.dept()
        a1 = self.asset(gross_purchase_amount=10_000_000, department=dept)
        a2 = self.asset(gross_purchase_amount=20_000_000, department=dept)
        cost_ledger.on_source_submit(self.source("PM Work Order", a1, labor_cost=1_000_000))
        cost_ledger.on_source_submit(self.source("Asset Repair", a2, labor_cost=3_000_000))
        with mock.patch.object(cost_ledger, "_tco_estimates", return_value={a1: 800_000.0}):
            report = cost_ledger.get_tco_report("department", department=dept)
        row = report["rows"][0]
        self.assertEqual(row["asset_count"], 2)
        self.assertEqual(row["tco_5y_asset_count"], 1)
        self.assertEqual(row["tco_5y_estimate"], 800_000)
        self.assertEqual(row["tco_5y_actual"], 1_000_000)
        self.assertEqual(row["tco_5y_gap"], 200_000)
        self.assertEqual(report["totals"]["tco_5y_estimate"], 800_000)

    def test_group_without_estimate_has_none(self) -> None:
        dept = self.dept()
        a1 = self.asset(gross_purchase_amount=10_000_000, department=dept)
        cost_ledger.on_source_submit(self.source("PM Work Order", a1, labor_cost=1_000_000))
        report = cost_ledger.get_tco_report("department", department=dept)
        row = report["rows"][0]
        self.assertIsNone(row["tco_5y_estimate"])
        self.assertIsNone(row["tco_5y_gap"])

    def test_tco_estimates_follow_procurement_chain(self) -> None:
        def ins(doctype: str, **fields) -> str:
            doc = frappe.get_doc({"doctype": doctype, **fields})
            doc.name = f"_E5F-{doctype[:6]}-{uid()}"
            doc.db_insert()
            return doc.name

        nr = ins("IMM Needs Request", tco_5y=120_000_000)
        spec = ins("IMM Tech Spec", source_needs_request=nr)
        dec = ins("IMM Procurement Decision", spec_ref=spec)
        po = ins("AC Purchase", procurement_decision_ref=dec)
        comm = self.commissioning(po_reference=po)
        a1 = self.asset(commissioning_ref=comm.name)
        a2 = self.asset()
        self.assertEqual(cost_ledger._tco_estimates([a1, a2]), {a1: 120_000_000.0})
        self.assertEqual(cost_ledger._tco_estimates([]), {})
