# Copyright (c) 2026, AssetCore Team
"""P1-E4 #29 — phiếu nhập kho phụ tùng thu hồi, phạm vi khoa, ``contract_ref`` Dynamic Link.

Spec: docs/imm-14/02 BR-14-16, BR-14-32 · 04 §G-E4-08 (permission_query theo khoa).

Run:
  bench --site <site> run-tests --module assetcore.tests.imm14.test_disposal_e4_stock_scope
"""
from __future__ import annotations

import importlib

import frappe

from assetcore.services import imm14_disposal as d
from assetcore.tests._helpers.e4_disposal import DT, DT_ASSET, DisposalTestBase, uid
from assetcore.utils.errors import ServiceError

_DT_MOV = "AC Stock Movement"


class _Base(DisposalTestBase):
    def department(self, head: str | None = None) -> str:
        code = f"_E4D-{uid()}"
        return frappe.get_doc({
            "doctype": "AC Department", "department_name": f"Khoa test {code}",
            "department_code": code, "is_active": 1, "dept_head": head,
        }).insert(ignore_permissions=True).name

    def warehouse(self, department: str, *, active: int = 1) -> str:
        doc = frappe.get_doc({"doctype": "AC Warehouse", "warehouse_name": f"_E4 Kho {uid()}",
                              "department": department, "is_active": active})
        doc.flags.ignore_mandatory = True
        return doc.insert(ignore_permissions=True).name

    def part(self) -> str:
        doc = frappe.get_doc({"doctype": "AC Spare Part", "part_name": f"_E4 Bo nguon {uid()}"})
        doc.flags.ignore_mandatory = True
        return doc.insert(ignore_permissions=True).name

    def asset_in(self, department: str) -> str:
        a = self.asset()
        frappe.db.set_value(DT_ASSET, a, "department", department, update_modified=False)
        return a


class TestRecoveredPartsReceipt(_Base):
    """BR-14-16 / TC-IMM14-E4-15: «Nhập kho dùng tiếp» ⇒ phiếu nhập nháp khi Executed."""

    def _execute_with_parts(self, asset: str, parts: list[dict]) -> str:
        name = self.record(asset)
        self.to_decided(name)
        self.go(name, "start_execution")
        self.go(name, "confirm_executed", recovered_parts=parts, **self.execution_values())
        return name

    def test_executed_creates_draft_receipt_for_restock_rows_only(self):
        dept = self.department()
        wh = self.warehouse(dept)
        self.warehouse(dept, active=0)          # kho ngừng hoạt động không tính
        p1, p2 = self.part(), self.part()
        name = self._execute_with_parts(self.asset_in(dept), [
            {"spare_part": p1, "qty": 2, "condition": "Dùng được", "estimated_value": 3_000_000,
             "handling": d.PART_HANDLING_RESTOCK},
            {"spare_part": p2, "qty": 1, "condition": "Chỉ bán phế liệu",
             "estimated_value": 500_000, "handling": "Bán theo Đ13"},
        ])
        rows = {r.spare_part: r for r in frappe.get_doc(DT, name).recovered_parts}
        mv_name = rows[p1].stock_entry_ref
        self.assertTrue(mv_name, "dòng nhập kho phải ghi số phiếu")
        self.assertFalse(rows[p2].stock_entry_ref, "dòng bán theo Đ13 không nhập kho")
        mv = frappe.get_doc(_DT_MOV, mv_name)
        self.assertEqual((mv.docstatus, mv.movement_type, mv.to_warehouse), (0, "Receipt", wh))
        self.assertEqual((mv.reference_type, mv.reference_name), (DT, name))
        self.assertEqual([(i.spare_part, i.qty) for i in mv.items], [(p1, 2)])
        # idempotent: gọi lại không lập phiếu thứ hai
        self.assertIsNone(d.create_recovered_parts_receipt(frappe.get_doc(DT, name),
                                                           actor="Administrator"))
        self.assertEqual(frappe.db.count(_DT_MOV, {"reference_name": name}), 1)

    def test_no_unique_department_warehouse_leaves_note_without_guessing(self):
        dept = self.department()
        self.warehouse(dept)
        self.warehouse(dept)                     # hai kho ⇒ không đoán
        name = self._execute_with_parts(self.asset_in(dept), [
            {"spare_part": self.part(), "qty": 1, "estimated_value": 1_000_000,
             "handling": d.PART_HANDLING_RESTOCK}])
        self.assertEqual(frappe.db.count(_DT_MOV, {"reference_name": name}), 0)
        self.assertTrue(frappe.db.exists("Comment", {
            "reference_doctype": DT, "reference_name": name,
            "content": ["like", "%Chưa lập phiếu nhập kho%"]}))


class TestManualPartsReceipt(_Base):
    """BR-14-16: khoa nhiều kho ⇒ người có quyền kho chọn kho trên hồ sơ để lập phiếu."""

    _execute_with_parts = TestRecoveredPartsReceipt._execute_with_parts

    def _two_warehouse_case(self) -> tuple[str, str, str, str]:
        dept = self.department()
        wh1, wh2 = self.warehouse(dept), self.warehouse(dept)
        self.warehouse(dept, active=0)
        name = self._execute_with_parts(self.asset_in(dept), [
            {"spare_part": self.part(), "qty": 3, "estimated_value": 900_000,
             "handling": d.PART_HANDLING_RESTOCK}])
        return dept, wh1, wh2, name

    def test_choose_warehouse_creates_receipt_once(self):
        from assetcore.services import imm14 as svc  # noqa: PLC0415

        _dept, wh1, wh2, name = self._two_warehouse_case()
        self.assertEqual(svc.get_decommission(name)["parts_receipt"], {"pending": 1, "can_create": 1})
        self.assertEqual({w["name"] for w in d.list_parts_receipt_warehouses(name)}, {wh1, wh2})
        out = d.create_parts_receipt(name, wh2)
        mv = frappe.get_doc(_DT_MOV, out["stock_movement"])
        self.assertEqual((mv.docstatus, mv.to_warehouse, mv.reference_name), (0, wh2, name))
        self.assertEqual([r.stock_entry_ref for r in frappe.get_doc(DT, name).recovered_parts],
                         [mv.name])
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "event_type": "disposal_parts_receipt_created", "ref_name": name}))
        self.assertEqual(svc.get_decommission(name)["parts_receipt"]["can_create"], 0)
        with self.assertRaises(ServiceError):
            d.create_parts_receipt(name, wh1)

    def test_rejects_warehouse_outside_list_and_before_execution(self):
        _dept, _wh1, _wh2, name = self._two_warehouse_case()
        foreign = self.warehouse(self.department())
        with self.assertRaises(ServiceError):
            d.create_parts_receipt(name, foreign)
        self.assertEqual(frappe.db.count(_DT_MOV, {"reference_name": name}), 0)
        draft = self.record(self.asset())
        with self.assertRaises(ServiceError):
            d.create_parts_receipt(draft, _wh1)


class TestDepartmentScope(_Base):
    """04 §G-E4-08: trưởng khoa chỉ thấy hồ sơ của khoa mình; quản lý xử lý thấy hết."""

    def test_dept_head_sees_only_own_department(self):
        head = self.make_user(["Disposal User"])
        mine, other = self.department(head), self.department()
        own = self.record(self.asset_in(mine))
        foreign = self.record(self.asset_in(other))
        manager = self.make_user(["Disposal Manager"])
        frappe.set_user(head)
        seen = set(frappe.get_list(DT, filters={"name": ["in", [own, foreign]]}, pluck="name"))
        self.assertEqual(seen, {own})
        self.assertFalse(frappe.has_permission(DT, "read", doc=frappe.get_doc(DT, foreign)))
        frappe.set_user(manager)
        seen = set(frappe.get_list(DT, filters={"name": ["in", [own, foreign]]}, pluck="name"))
        self.assertEqual(seen, {own, foreign})

    def test_non_head_engineer_keeps_full_scope(self):
        self.assertIsNone(d.department_scope(self.make_user(["Disposal User"])))


class TestContractRef(_Base):
    """BR-14-32: ``contract_ref`` trỏ đúng chứng từ AC Purchase / IMM Procurement Decision."""

    def test_dynamic_link_rejects_missing_document(self):
        name = self.record(self.asset())
        with self.assertRaises(frappe.LinkValidationError):
            d.update_decommission(name, {"contract_ref_doctype": "AC Purchase",
                                         "contract_ref": f"_E4-PO-{uid()}"})

    def _po(self) -> tuple[str, str]:
        code = f"PO-E4C-{uid()}"
        po = frappe.get_doc({"doctype": "AC Purchase", "po_code": code})
        po.name = f"_E4-PO-{uid()}"
        po.db_insert()
        return po.name, code

    def test_search_returns_only_allowed_doctypes(self):
        po, code = self._po()
        hits = d.search_contract_refs("AC Purchase", code)
        self.assertEqual([(h["value"], h["label"]) for h in hits], [(po, code)])
        with self.assertRaises(ServiceError):
            d.search_contract_refs("AC Asset", "")

    def test_edit_flag_follows_state_and_update_saves_link(self):
        from assetcore.services import imm14 as svc  # noqa: PLC0415

        name = self.record(self.asset())
        self.assertEqual(svc.get_decommission(name)["can_edit"], 1)
        po, _code = self._po()
        d.update_decommission(name, {"contract_ref_doctype": "AC Purchase", "contract_ref": po})
        self.assertEqual(frappe.db.get_value(DT, name, ["contract_ref_doctype", "contract_ref"]),
                         ("AC Purchase", po))
        frappe.db.set_value(DT, name, "workflow_state", d.DecomState.COMPLETED,
                            update_modified=False)
        self.assertEqual(svc.get_decommission(name)["can_edit"], 0)

    def test_patch_converts_known_and_clears_unknown_values(self):
        po = frappe.get_doc({"doctype": "AC Purchase"})
        po.name = f"_E4-PO-{uid()}"
        po.db_insert()
        known, unknown = self.record(self.asset()), self.record(self.asset())
        frappe.db.set_value(DT, known, "contract_ref", po.name, update_modified=False)
        frappe.db.set_value(DT, unknown, "contract_ref", "Gói thầu 05/2026",
                            update_modified=False)
        importlib.import_module("assetcore.patches.v3_3.005_e4_contract_ref_dynamic_link").execute()
        self.assertEqual(frappe.db.get_value(DT, known, ["contract_ref_doctype", "contract_ref"]),
                         ("AC Purchase", po.name))
        cleared = frappe.db.get_value(DT, unknown, ["contract_ref_doctype", "contract_ref"])
        self.assertEqual([v or None for v in cleared], [None, None])
        self.assertTrue(frappe.db.exists("Comment", {
            "reference_doctype": DT, "reference_name": unknown,
            "content": ["like", "%Gói thầu 05/2026%"]}))
