# Copyright (c) 2026, AssetCore Team
"""IMM-14 — cổng hồ sơ xử lý + API đọc/danh sách/RBAC (sau P1-E4).

P1-E4 thay luồng duyệt 1 bước (Draft → Approved = Decommissioned) bằng workflow pháp lý;
cổng BR-14-28 nay đòi hồ sơ ``Completed``. Luồng đầy đủ: ``test_disposal_e4.py``.

Run:
  bench --site <site> run-tests --module assetcore.tests.imm14.test_imm14
"""
from __future__ import annotations

import frappe
from frappe.utils import nowdate

from assetcore.services import imm14, imm14_disposal as d
from assetcore.services.shared import AssetStatus, ServiceError
from assetcore.tests._helpers.e4_disposal import DT, DT_ASSET, DisposalTestBase
from assetcore.utils.messages import MSG

S = d.DecomState


class TestGate(DisposalTestBase):
    """BR-14-28: không vào Decommissioned khi chưa có hồ sơ Completed."""

    def test_gate_blocks_decommission_without_record(self):
        from assetcore.services.imm00 import InvalidAssetTransition, transition_asset_status

        a = self.asset()
        with self.assertRaises((InvalidAssetTransition, ServiceError)):
            transition_asset_status(a, AssetStatus.DECOMMISSIONED, actor="Administrator",
                                    reason="Cố thanh lý không qua hồ sơ")
        self.assertEqual(self.asset_status(a), "Active")

    def test_terminal_asset_blocks_new_record(self):
        a = self.asset()
        name = self.record(a)
        self.to_executed(name)
        self.go(name, "write_off", writeoff_date=nowdate())
        self.go(name, "complete")
        self.assertEqual(self.asset_status(a), AssetStatus.DECOMMISSIONED)
        with self.assertRaises(ServiceError) as ctx:
            self.record(a)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_ALREADY_DECOMMISSIONED)


class TestRbac(DisposalTestBase):
    """API gate qua capability (không KeyError → 500); DocPerm Disposal User được tạo."""

    def test_create_without_docperm_denied(self):
        from assetcore.api import imm14 as api14

        a = self.asset()
        user = self.make_user(["PM User"])
        frappe.set_user(user)
        try:
            with self.assertRaises(frappe.PermissionError):
                api14.create_decommission(asset=a, disposal_type=d.TYPE_LIQUIDATION,
                                          decommission_reason="x" * 30, responsible=user)
        finally:
            frappe.set_user("Administrator")

    def test_disposal_user_can_create(self):
        from assetcore.api import imm14 as api14

        a = self.asset()
        user = self.make_user(["Disposal User", "AssetCore System User"])
        frappe.set_user(user)
        try:
            res = api14.create_decommission(asset=a, disposal_type=d.TYPE_LIQUIDATION,
                                            decommission_reason="x" * 30, responsible=user)
        finally:
            frappe.set_user("Administrator")
        data = res.get("data") if isinstance(res, dict) else res
        self.assertTrue(frappe.db.exists(DT, data["name"]), res)

    def test_disposal_user_cannot_record_decision(self):
        name = self.record(self.asset())
        self.to_proposal(name)
        user = self.make_user(["Disposal User", "AssetCore System User"])
        frappe.set_user(user)
        try:
            out = imm14.get_decommission(name)
            self.assertEqual(out["allowed_actions"], [])
            self.assertEqual(out["can_approve"], 0)
        finally:
            frappe.set_user("Administrator")

    def test_list_denied_without_read_cap(self):
        from assetcore.api import imm14 as api14

        user = self.make_user(["PM User"])
        frappe.set_user(user)
        try:
            with self.assertRaises(frappe.PermissionError):
                api14.list_decommissions(filters="{}")
        finally:
            frappe.set_user("Administrator")


class TestList(DisposalTestBase):
    """list_decommissions: envelope, lọc trạng thái/hình thức, tên người phụ trách."""

    def test_envelope_and_filters(self):
        draft = self.record(self.asset())
        sale = self.record(self.asset(), disposal_type=d.TYPE_SALE)
        self.go(sale, "send_assessment")
        res = imm14.list_decommissions({"workflow_state": S.DRAFT})
        names = [r["name"] for r in res["data"]]
        self.assertIn(draft, names)
        self.assertNotIn(sale, names)
        for key in ("page", "page_size", "total"):
            self.assertIn(key, res["pagination"])
        res = imm14.list_decommissions({"disposal_type": d.TYPE_SALE})
        self.assertEqual({r["disposal_type"] for r in res["data"]}, {d.TYPE_SALE})
        row = next(r for r in res["data"] if r["name"] == sale)
        for key in ("asset_name_snapshot", "procedure_type", "overdue", "next_due_date",
                    "responsible_name"):
            self.assertIn(key, row)

    def test_responsible_name_not_email(self):
        user = self.make_user(["Disposal User", "AssetCore System User"])
        frappe.db.set_value("User", user, {"first_name": "Nguyễn Văn", "last_name": "An",
                                           "full_name": "Nguyễn Văn An"})
        name = imm14.create_decommission(asset=self.asset(), disposal_type=d.TYPE_DESTRUCTION,
                                         decommission_reason="x" * 30,
                                         responsible=user)["name"]
        row = next(r for r in imm14.list_decommissions({})["data"] if r["name"] == name)
        self.assertEqual(row["responsible_name"], "Nguyễn Văn An")
        self.assertNotIn("@", row["responsible_name"])


class TestApproveCta(DisposalTestBase):
    """can_approve (giữ một bản phát hành) = có action dẫn tới Decided/Approved."""

    def test_can_approve_only_at_proposal(self):
        name = self.record(self.asset())
        self.assertEqual(imm14.get_decommission(name)["can_approve"], 0)
        self.assertTrue(imm14.get_decommission(name)["approve_blocked_reason"])
        self.to_proposal(name)
        self.assertEqual(imm14.get_decommission(name)["can_approve"], 1)

    def test_approve_outside_step_is_bad_state(self):
        name = self.record(self.asset())
        with self.assertRaises(ServiceError) as ctx:
            imm14.approve_decommission(name)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_INVALID_ACTION)

    def test_approve_compat_records_decision(self):
        a = self.asset()
        name = self.record(a)
        self.to_proposal(name)
        out = imm14.approve_decommission(name, {
            "decision_no": "QĐ-C", "decision_date": nowdate(),
            "decision_file": "/private/files/_e4_test.pdf",
            "decision_outcome": d.OUTCOME_APPROVED})
        self.assertEqual(out["workflow_state"], S.DECIDED)
        self.assertEqual(out["docstatus"], 1)
        self.assertEqual(frappe.db.get_value(DT_ASSET, a, "lifecycle_status"),
                         "Out of Service")
        again = imm14.approve_decommission(name)
        self.assertEqual(again["workflow_state"], S.DECIDED, "idempotent")
