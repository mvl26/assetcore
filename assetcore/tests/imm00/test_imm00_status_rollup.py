# Copyright (c) 2026, AssetCore Team
"""IMM-00 — T17 (ADR-CORE-01): ``AC Asset.status`` là rollup CHỈ ĐỌC từ ``lifecycle_status``.

Trục ghi duy nhất là ``lifecycle_status`` (workflow "AC Asset Lifecycle" bind vào field
này). ``status`` (enum registry cũ) trước đây là TRƯỜNG CHẾT: không service nào ghi ⇒ đọng
ở default 'Submitted' trong khi thiết bị đã Active/Out of Service. Giờ ``status`` được tính
lại từ ``ROLLUP_MAP['AC Asset']`` ở MỌI đường ghi (controller validate + service ghi thẳng
DB) và patch v3_2.012 sửa bản ghi cũ.

Run: bench --site <site> run-tests --app assetcore \
        --module assetcore.tests.imm00.test_imm00_status_rollup
"""
from __future__ import annotations

import importlib
import time

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import now

from assetcore.services.imm00 import transition_asset_status
from assetcore.services.shared.state import ROLLUP_MAP, rollup_status
from assetcore.tests._helpers._asset_cleanup import purge_asset

_DT = "AC Asset"


def _make_asset(tag: str, lifecycle: str | None = "Active") -> str:
    prev = frappe.flags.in_install
    frappe.flags.in_install = "frappe"
    try:
        cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatRollup"}, "name")
        if not cat:
            cat = frappe.get_doc({
                "doctype": "AC Asset Category", "category_name": "_TestCatRollup",
            }).insert(ignore_permissions=True).name
        data = {
            "doctype": _DT,
            "asset_name": f"_Test Asset ROLLUP-{tag}",
            "asset_category": cat,
            "manufacturer_sn": f"SN-RU-{tag}-{int(time.time() * 1000) % 10_000_000}",
        }
        if lifecycle:
            data["lifecycle_status"] = lifecycle
        return frappe.get_doc(data).insert(ignore_permissions=True).name
    finally:
        frappe.flags.in_install = prev


def _status(name: str) -> str:
    return frappe.db.get_value(_DT, name, "status")


class TestRollupMapCoversSchema(FrappeTestCase):
    """Bảng ánh xạ phủ 100% giá trị ``lifecycle_status`` và chỉ sinh giá trị hợp lệ."""

    def test_every_lifecycle_value_is_mapped_into_status_options(self) -> None:
        meta = frappe.get_meta(_DT)
        lifecycle = [v for v in (meta.get_field("lifecycle_status").options or "").split("\n") if v]
        status_opts = set(v for v in (meta.get_field("status").options or "").split("\n") if v)
        mapping = ROLLUP_MAP[_DT]
        self.assertEqual(sorted(set(lifecycle) - set(mapping)), [],
                         "lifecycle_status có giá trị chưa ánh xạ rollup")
        self.assertEqual(sorted(set(mapping.values()) - status_opts), [],
                         "rollup sinh giá trị ngoài enum status")

    def test_status_is_read_only_in_schema(self) -> None:
        self.assertTrue(frappe.get_meta(_DT).get_field("status").read_only)


class TestStatusFollowsLifecycle(FrappeTestCase):
    """TC-00-ROLLUP-01..04."""

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self._assets: list[str] = []

    def tearDown(self) -> None:
        for name in self._assets:
            purge_asset(name)
        frappe.db.commit()

    def _new(self, lifecycle: str | None = "Active") -> str:
        name = _make_asset(f"{len(self._assets)}{int(time.time()) % 1000}", lifecycle)
        self._assets.append(name)
        return name

    def test_insert_computes_status(self) -> None:
        self.assertEqual(_status(self._new("Active")), "Active")
        self.assertEqual(_status(self._new(None)), rollup_status(_DT, "Draft"))

    def test_user_cannot_set_status_directly(self) -> None:
        # status là dẫn xuất: giá trị gán tay bị tính lại khi lưu.
        name = self._new("Active")
        doc = frappe.get_doc(_DT, name)
        doc.status = "Decommissioned"
        doc.flags.ignore_mandatory = True
        doc.save(ignore_permissions=True)
        self.assertEqual(_status(name), "Active")

    def test_service_transitions_keep_status_in_sync(self) -> None:
        # RED-prove: transition_asset_status chỉ ghi lifecycle_status ⇒ status đọng.
        name = self._new("Active")
        ir = frappe.get_doc({
            "doctype": "Incident Report", "asset": name,
            "reported_by": "Administrator", "reported_at": now(),
            "incident_type": "Malfunction", "severity": "High",
            "status": "Open", "description": "_Test rollup",
        }).insert(ignore_permissions=True).name
        for target in ("Under Maintenance", "Active", "Calibrating", "Out of Service", "Under Repair"):
            transition_asset_status(name, target, root_doctype="Incident Report", root_record=ir)
            self.assertEqual(_status(name), rollup_status(_DT, target), f"sau khi chuyển sang {target}")


class TestStatusRollupPatch(FrappeTestCase):
    """Patch v3_2.012: sửa ``status`` lệch của bản ghi cũ; chạy lần 2 sửa 0 bản ghi."""

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self.asset = _make_asset(f"patch{int(time.time()) % 1000}", "Active")
        frappe.db.set_value(_DT, self.asset, "status", "Submitted", update_modified=False)

    def tearDown(self) -> None:
        purge_asset(self.asset)
        frappe.db.commit()

    def test_patch_fixes_stale_status_and_is_idempotent(self) -> None:
        patch = importlib.import_module("assetcore.patches.v3_2.012_ac_asset_status_rollup")
        first = patch.backfill()
        self.assertGreaterEqual(first, 1)
        self.assertEqual(_status(self.asset), "Active")
        self.assertEqual(patch.backfill(), 0, "chạy lần 2 phải là no-op")
