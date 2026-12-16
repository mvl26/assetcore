# Copyright (c) 2026, AssetCore Team
"""C4 — phiếu sửa chữa hiện đúng số serial của tài sản.

``Asset Repair.serial_no`` lấy từ ``AC Asset.manufacturer_sn`` (fetch_from) khi tạo phiếu;
patch ``v3_3.007_cm_serial_no_backfill`` điền cho phiếu cũ còn trống.

Run: bench --site <site> run-tests --module assetcore.tests.imm09.test_imm09_serial_no
"""
from __future__ import annotations

import importlib

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services.imm09 import create_work_order, get_work_order
from assetcore.tests._helpers._asset_cleanup import purge_asset
from assetcore.tests._helpers.device_model import ensure_category, make_asset_of_model, make_device_model

_PREFIX = "_Test C4 Serial Model"


def tearDownModule():  # noqa: N802
    frappe.set_user("Administrator")
    for name in frappe.get_all("IMM Device Model", {"model_name": ["like", f"{_PREFIX}%"]}, pluck="name"):
        for a in frappe.get_all("AC Asset", {"device_model": name}, pluck="name"):
            for wo in frappe.get_all("Asset Repair", {"asset_ref": a}, pluck="name"):
                frappe.delete_doc("Asset Repair", wo, force=True, ignore_permissions=True)
            purge_asset(a)
        frappe.delete_doc("IMM Device Model", name, force=True, ignore_permissions=True)
    frappe.db.commit()


class TestRepairSerialNo(FrappeTestCase):

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        cat = ensure_category("_TestCatC4Serial")
        model = make_device_model(f"{_PREFIX} {frappe.generate_hash(length=6)}", cat)
        self.asset = make_asset_of_model(model, cat, "_Test C4 Serial Asset")
        frappe.db.set_value("AC Asset", self.asset, "lifecycle_status", "Active")
        self.sn = frappe.db.get_value("AC Asset", self.asset, "manufacturer_sn")

    def _wo(self) -> str:
        res = create_work_order(asset_ref=self.asset, repair_type="Corrective", priority="Normal",
                                failure_description="_Test C4 serial")
        return res.get("name") or res.get("data", {}).get("name")

    def test_new_work_order_carries_asset_serial(self) -> None:
        self.assertTrue(self.sn)
        wo = self._wo()
        self.assertEqual(frappe.db.get_value("Asset Repair", wo, "serial_no"), self.sn)
        self.assertEqual(get_work_order(wo)["serial_no"], self.sn)

    def test_backfill_patch_fills_legacy_blank_serial(self) -> None:
        wo = self._wo()
        frappe.db.set_value("Asset Repair", wo, "serial_no", "", update_modified=False)
        patch = importlib.import_module("assetcore.patches.v3_3.007_cm_serial_no_backfill")
        patch.execute()
        patch.execute()  # idempotent
        self.assertEqual(frappe.db.get_value("Asset Repair", wo, "serial_no"), self.sn)
