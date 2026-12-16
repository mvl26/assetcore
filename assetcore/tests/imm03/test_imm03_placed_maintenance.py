# Copyright (c) 2026, AssetCore Team
"""P1-E6b QT6 (#24) — PM / hiệu chuẩn / kiểm định thiết bị đặt giao Vendor Engineer của NCC,
``cost_bearer`` mặc định «Nhà cung cấp» (COO §7.4 quy tắc 6).

``PlacedFixture`` kế thừa ``FrappeTestCase`` ⇒ mỗi test rollback (User, hợp đồng, phiếu tạo ra)."""
from __future__ import annotations

import frappe

from assetcore.services import cost_ledger
from assetcore.services import imm03_placed as svc
from assetcore.services import imm03_placed_maintenance as pm
from assetcore.tests._helpers.e6b_placed import PlacedFixture, uid

THIRD = svc.OWNERSHIP_THIRD_PARTY


class TestPlacedVendorAssignment(PlacedFixture):

    def engineer(self) -> str:
        email = f"e6b-ve-{uid()}@example.com"
        user = frappe.get_doc({"doctype": "User", "email": email, "first_name": "KTV NCC",
                               "send_welcome_email": 0, "enabled": 1})
        user.append("roles", {"role": "Vendor Engineer"})
        user.flags.ignore_permissions = True
        user.insert(ignore_permissions=True)
        return email

    def placed_asset(self, **pea_extra) -> tuple[str, str, str]:
        email = self.engineer()
        supplier = self.supplier(tech_email=email)
        pea = self.agreement(supplier=supplier, **pea_extra)
        asset = self.asset(ownership=THIRD, placed_agreement=pea.name)
        return asset, supplier, email

    @staticmethod
    def new(doctype: str, asset: str):
        doc = frappe.new_doc(doctype)
        doc.set("asset_ref" if doctype == "PM Work Order" else "asset", asset)
        return doc

    def test_pm_assigned_to_vendor_engineer_and_vendor_bears_cost(self) -> None:
        asset, _, email = self.placed_asset()
        wo = self.new("PM Work Order", asset)
        pm.apply_vendor_defaults(wo)
        self.assertEqual(wo.assigned_to, email)
        self.assertEqual(wo.cost_bearer, "Nhà cung cấp")
        self.assertEqual(cost_ledger.default_cost_bearer(wo), "Nhà cung cấp")

    def test_calibration_gets_engineer_and_lab_supplier(self) -> None:
        asset, supplier, email = self.placed_asset()
        cal = self.new("IMM Asset Calibration", asset)
        pm.apply_vendor_defaults(cal)
        self.assertEqual(cal.technician, email)
        self.assertEqual(cal.lab_supplier, supplier)
        self.assertEqual(cal.cost_bearer, "Nhà cung cấp")

    def test_inspection_only_cost_bearer(self) -> None:
        asset, _, _ = self.placed_asset()
        ins = self.new("IMM Asset Inspection", asset)
        pm.apply_vendor_defaults(ins)
        self.assertEqual(ins.cost_bearer, "Nhà cung cấp")

    def test_existing_assignee_kept(self) -> None:
        asset, _, _ = self.placed_asset()
        wo = self.new("PM Work Order", asset)
        wo.assigned_to = "Administrator"
        pm.apply_vendor_defaults(wo)
        self.assertEqual(wo.assigned_to, "Administrator")

    def test_hospital_responsibility_untouched(self) -> None:
        asset, _, _ = self.placed_asset(
            maintenance_responsibility=svc.Responsibility.HOSPITAL,
            calibration_inspection_responsibility=svc.Responsibility.SHARED)
        wo = self.new("PM Work Order", asset)
        pm.apply_vendor_defaults(wo)
        self.assertFalse(wo.assigned_to)
        self.assertEqual(wo.cost_bearer, "Bệnh viện")
        cal = self.new("IMM Asset Calibration", asset)
        pm.apply_vendor_defaults(cal)
        self.assertFalse(cal.technician)

    def test_hospital_asset_untouched(self) -> None:
        wo = self.new("PM Work Order", self.asset())
        pm.apply_vendor_defaults(wo)
        self.assertFalse(wo.assigned_to)
        self.assertEqual(cost_ledger.default_cost_bearer(wo), "Bệnh viện")

    def test_supplier_without_vendor_user_still_vendor_bears_cost(self) -> None:
        supplier = self.supplier(tech_email=f"khong-co-user-{uid()}@example.com")
        pea = self.agreement(supplier=supplier)
        asset = self.asset(ownership=THIRD, placed_agreement=pea.name)
        wo = self.new("PM Work Order", asset)
        pm.apply_vendor_defaults(wo)
        self.assertFalse(wo.assigned_to)
        self.assertEqual(wo.cost_bearer, "Nhà cung cấp")

    def test_validate_hook_registered_first(self) -> None:
        hooks = frappe.get_hooks("doc_events")
        fn = "assetcore.services.imm03_placed_maintenance.apply_vendor_defaults"
        for dt in pm.WORK_DOCTYPES:
            self.assertIn(fn, hooks[dt]["validate"], dt)
