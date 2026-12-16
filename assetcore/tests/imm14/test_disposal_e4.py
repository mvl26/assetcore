# Copyright (c) 2026, AssetCore Team
"""P1-E4 — workflow xử lý tài sản theo NĐ 186/2025 + thiết bị bức xạ (IMM-14).

Spec: docs/imm-14/02 §P1-E4 (BR-14-09…40), 04 §P1-E4.2 (T01–T19), 06 §P1-E4.

Run:
  bench --site <site> run-tests --module assetcore.tests.imm14.test_disposal_e4
"""
from __future__ import annotations

import frappe
from frappe.utils import add_days, getdate, nowdate

from assetcore.services import asset_hold, imm14, imm14_disposal as d
from assetcore.services.shared import working_days
from assetcore.tests._helpers.e4_disposal import DT, DT_ASSET, FILE, DisposalTestBase, add_authority_rule  # noqa: E501
from assetcore.tests._helpers.e5_norm import set_profile
from assetcore.utils.errors import ServiceError
from assetcore.utils.messages import MSG

S = d.DecomState


class TestCreate(DisposalTestBase):
    """BR-14-09/10/36 + ADR-IMM14-E4-04."""

    def test_procedure_and_values_snapshot_on_create(self):
        a = self.asset(gross=300_000_000)
        name = self.record(a)
        doc = frappe.get_doc(DT, name)
        self.assertEqual(doc.workflow_state, S.DRAFT)
        self.assertEqual(doc.procedure_type, d.PROC_PUBLIC)
        self.assertEqual(doc.original_cost, 300_000_000)
        self.assertEqual(doc.net_book_value, 30_000_000)
        self.assertEqual(doc.is_radiation_device, 0)

    def test_profile_incomplete_blocks_create(self):
        set_profile(public=True, complete=False)
        with self.assertRaises(ServiceError) as ctx:
            self.record(self.asset())
        self.assertEqual(ctx.exception.message_code, MSG.IMM00_HOSPITAL_PROFILE_INCOMPLETE)

    def test_legacy_disposal_method_maps_to_type(self):
        a = self.asset()
        name = imm14.create_decommission(asset=a, disposal_method="Bán/Trade-in",
                                         decommission_reason="x" * 25)["name"]
        self.assertEqual(frappe.db.get_value(DT, name, "disposal_type"), d.TYPE_SALE)

    def test_invalid_disposal_type_rejected(self):
        with self.assertRaises(ServiceError) as ctx:
            self.record(self.asset(), disposal_type="Lưu trữ")
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_DISPOSAL_TYPE_INVALID)

    def test_one_open_record_per_asset_until_terminal(self):
        a = self.asset()
        first = self.record(a)
        with self.assertRaises(ServiceError) as ctx:
            self.record(a)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_DUPLICATE_ACTIVE)
        self.go(first, "withdraw", cancel_reason="Khoa rút đề nghị do còn dùng được")
        self.assertEqual(self.state(first), S.WITHDRAWN)
        self.assertTrue(self.record(a))


class TestPublicFlow(DisposalTestBase):
    """T01→T19 tài sản công, không bức xạ: khoá ở Decided, Decommissioned ở Completed."""

    def test_full_flow_to_completed(self):
        a = self.asset()
        name = self.record(a)
        self.to_proposal(name, dossier_complete_date="2027-01-04")
        doc = frappe.get_doc(DT, name)
        self.assertEqual(doc.authority_level, d.AUTH_UNIT_HEAD)
        self.assertEqual(doc.repair_cost_ratio, 50.0)
        self.assertEqual(getdate(doc.decision_due_date), working_days.add_working_days(
            getdate("2027-01-04"), 20))
        self.assertEqual(self.asset_status(a), "Active", "chưa quyết định ⇒ giữ nguyên")

        self.go(name, "record_decision", decision_no="QĐ-9", decision_date=nowdate(),
                decision_file=FILE, decision_outcome=d.OUTCOME_APPROVED)
        self.assertEqual(self.state(name), S.DECIDED)
        self.assertEqual(frappe.db.get_value(DT, name, "docstatus"), 1)
        self.assertEqual(self.asset_status(a), "Out of Service")
        self.assertTrue(asset_hold.has_active_hold(a, DT))
        self.assertTrue(frappe.db.exists("Asset Lifecycle Event", {
            "asset": a, "event_type": "disposal_decided", "root_record": name}))

        self.go(name, "start_execution")
        self.assertEqual(getdate(frappe.db.get_value(DT, name, "execution_due_date")),
                         getdate(add_days(nowdate(), 30)))
        self.go(name, "confirm_executed", **self.execution_values())
        self.assertEqual(getdate(frappe.db.get_value(DT, name, "writeoff_due_date")),
                         getdate(add_days(nowdate(), 30)))
        self.go(name, "write_off", writeoff_date=nowdate())
        self.assertEqual(self.asset_status(a), "Out of Service")
        self.go(name, "complete")
        self.assertEqual(self.state(name), S.COMPLETED)
        self.assertEqual(self.asset_status(a), "Decommissioned")
        self.assertFalse(asset_hold.has_active_hold(a))
        self.assertTrue(frappe.db.get_value(DT, name, "decommissioned_on"))
        self.assertTrue(frappe.db.exists("Asset Lifecycle Event", {
            "asset": a, "event_type": "decommissioned", "root_record": name}))
        audits = frappe.get_all("IMM Audit Trail", filters={
            "ref_doctype": DT, "ref_name": name, "event_type": "State Change"}, pluck="name")
        self.assertGreaterEqual(len(audits), 8, "mỗi chuyển trạng thái 1 audit")

    def test_superior_authority_goes_through_awaiting(self):
        a = self.asset(gross=600_000_000)
        name = self.record(a)
        self.to_proposal(name)
        self.assertEqual(frappe.db.get_value(DT, name, "authority_level"), d.AUTH_SUPERIOR)
        actions = [x["action"] for x in imm14.get_decommission(name)["allowed_actions"]]
        self.assertIn("escalate_superior", actions)
        self.assertNotIn("record_decision", actions)
        self.go(name, "escalate_superior")
        self.go(name, "record_superior_decision", decision_no="QĐ-SYT", decision_date=nowdate(),
                decision_file=FILE, decision_outcome=d.OUTCOME_APPROVED)
        self.assertEqual(self.state(name), S.DECIDED)

    def test_rejected_decision_keeps_asset_active(self):
        a = self.asset()
        name = self.record(a)
        self.to_decided(name, outcome=d.OUTCOME_REJECTED)
        self.assertEqual(self.asset_status(a), "Active")
        self.assertFalse(asset_hold.has_active_hold(a, DT))
        actions = [x["action"] for x in imm14.get_decommission(name)["allowed_actions"]]
        self.assertEqual(actions, ["reject_decision"])
        self.go(name, "reject_decision")
        self.assertEqual(self.state(name), S.REJECTED)

    def test_committee_reject_requires_minutes(self):
        name = self.record(self.asset())
        self.to_committee(name)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "reject_committee")
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_STEP_FIELDS_REQUIRED)
        self.go(name, "reject_committee", committee_minutes_file=FILE)
        self.assertEqual(self.state(name), S.REJECTED)


class TestBusinessRules(DisposalTestBase):
    """BR-14-11…25 chặn đúng bước, thông báo nêu văn bản."""

    def test_repair_ratio_not_above_threshold_blocks(self):
        name = self.record(self.asset(gross=200_000_000))
        self.go(name, "send_assessment")
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "submit_committee", liquidation_form=d.FORM_DISMANTLE,
                    liquidation_ground=d.GROUND_REPAIR, estimated_repair_cost=60_000_000)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_REPAIR_RATIO_TOO_LOW)
        self.assertIn("Đ28", ctx.exception.message)
        self.assertEqual(self.state(name), S.ASSESSMENT)

    def test_repair_ratio_needs_base_value(self):
        name = self.record(self.asset(gross=0))
        self.go(name, "send_assessment")
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "submit_committee", liquidation_form=d.FORM_DISMANTLE,
                    liquidation_ground=d.GROUND_REPAIR, estimated_repair_cost=1)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_REPAIR_BASE_MISSING)
        self.go(name, "submit_committee", liquidation_form=d.FORM_DISMANTLE,
                liquidation_ground=d.GROUND_REPAIR, estimated_repair_cost=5_000_000,
                reference_new_price=10_000_000)
        self.assertEqual(self.state(name), S.COMMITTEE)

    def test_useful_life_not_reached_requires_note(self):
        name = self.record(self.asset(useful_life=10, commissioned_years_ago=3))
        self.go(name, "send_assessment")
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "submit_committee", liquidation_form=d.FORM_DISMANTLE,
                    liquidation_ground=d.GROUND_USEFUL_LIFE)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_USEFUL_LIFE_NOT_REACHED)
        self.go(name, "submit_committee", liquidation_form=d.FORM_DISMANTLE,
                liquidation_ground=d.GROUND_USEFUL_LIFE,
                ground_note="Hỏng bo mạch, hãng ngừng hỗ trợ")
        self.assertEqual(self.state(name), S.COMMITTEE)

    def test_liquidation_requires_form_and_ground(self):
        name = self.record(self.asset())
        self.go(name, "send_assessment")
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "submit_committee")
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_STEP_FIELDS_REQUIRED)

    def test_transfer_requires_external_transfer_of_same_asset(self):
        a = self.asset()
        name = self.record(a, disposal_type=d.TYPE_TRANSFER)
        self.go(name, "send_assessment")
        other = frappe.get_doc({"doctype": "Asset Transfer", "asset": self.asset(),
                                "transfer_type": "External", "transfer_date": nowdate()})
        other.flags.ignore_mandatory = True
        other.flags.ignore_links = True
        other.insert(ignore_permissions=True)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "submit_committee", transfer_ref=other.name)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_TRANSFER_REF_INVALID)

    def test_authority_rule_missing_blocks_proposal(self):
        frappe.db.delete(d.DT_RULE, {"parent": d.DT_PROFILE})
        name = self.record(self.asset())
        self.to_committee(name)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "submit_proposal", committee_minutes_file=FILE, proposal_file=FILE,
                    dossier_complete_date=nowdate())
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_AUTHORITY_RULE_MISSING)

    def test_sale_needs_revaluation_and_sets_method(self):
        name = self.record(self.asset(gross=100_000_000))
        self.go(name, "send_assessment")
        self.go(name, "submit_committee", liquidation_form=d.FORM_SALE,
                liquidation_ground=d.GROUND_REPAIR, estimated_repair_cost=40_000_000)
        with self.assertRaises(ServiceError):
            self.go(name, "submit_proposal", committee_minutes_file=FILE, proposal_file=FILE,
                    dossier_complete_date=nowdate())
        self.go(name, "submit_proposal", committee_minutes_file=FILE, proposal_file=FILE,
                dossier_complete_date=nowdate(), revalued_amount=20_000_000,
                valuation_file=FILE)
        self.assertEqual(frappe.db.get_value(DT, name, "sale_method"), d.SALE_LISTED)

    def test_decision_fields_required(self):
        name = self.record(self.asset())
        self.to_proposal(name)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "record_decision", decision_no="QĐ-1")
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_DECISION_FIELDS_REQUIRED)
        self.assertEqual(self.state(name), S.PROPOSAL)

    def test_patient_data_and_decontamination_before_executed(self):
        name = self.record(self.asset(risk="High"))
        self.to_decided(name)
        self.go(name, "start_execution")
        vals = self.execution_values()
        vals.update(patient_data_sanitized=0)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "confirm_executed", **vals)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_PATIENT_DATA_REQUIRED)
        vals.update(patient_data_sanitized=1, decontaminated=0)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "confirm_executed", **vals)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_DECONTAMINATION_REQUIRED)
        vals.update(decontaminated=1)
        self.go(name, "confirm_executed", **vals)
        self.assertEqual(self.state(name), S.EXECUTED)

    def test_model_storing_patient_data_requires_sanitization(self):
        name = self.record(self.asset(risk="Low", stores_patient_data=True))
        self.to_decided(name)
        self.go(name, "start_execution")
        vals = self.execution_values()
        vals.update(patient_data_sanitized=0)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "confirm_executed", **vals)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_PATIENT_DATA_REQUIRED)

    def test_sale_handover_minutes_required(self):
        name = self.record(self.asset(gross=100_000_000), disposal_type=d.TYPE_SALE)
        self.go(name, "send_assessment")
        self.go(name, "submit_committee")
        self.go(name, "submit_proposal", committee_minutes_file=FILE, proposal_file=FILE,
                dossier_complete_date=nowdate(), revalued_amount=5_000_000,
                valuation_file=FILE)
        self.assertEqual(frappe.db.get_value(DT, name, "sale_method"), d.SALE_DIRECT)
        self.go(name, "record_decision", decision_no="QĐ-B", decision_date=nowdate(),
                decision_file=FILE, decision_outcome=d.OUTCOME_APPROVED)
        self.go(name, "start_execution")
        with self.assertRaises(ServiceError):
            self.go(name, "confirm_executed", **self.execution_values())
        self.go(name, "confirm_executed", handover_minutes=FILE, buyer="Công ty X",
                proceeds_amount=5_000_000, **self.execution_values())
        with self.assertRaises(ServiceError):
            self.go(name, "write_off", writeoff_date=nowdate(), proceeds_handling="")
        self.go(name, "write_off", writeoff_date=nowdate(), proceeds_handling="Nộp NSNN")
        self.assertEqual(self.state(name), S.WRITTEN_OFF)

    def test_writeoff_only_by_accountant(self):
        name = self.record(self.asset())
        self.to_executed(name)
        user = self.make_user(["Disposal Manager", "AssetCore System User"])
        frappe.set_user(user)
        try:
            with self.assertRaises(ServiceError) as ctx:
                self.go(name, "write_off", writeoff_date=nowdate())
            self.assertEqual(ctx.exception.message_code, MSG.IMM14_INVALID_ACTION)
        finally:
            frappe.set_user("Administrator")


class TestRadiation(DisposalTestBase):
    """G8-06 — BR-14-21/22/23: nhánh Radiation Clearance, chỉ RSO xác nhận."""

    def test_radiation_flag_and_sale_blocked_until_notified(self):
        a = self.asset(radiation=True)
        name = self.record(a)
        self.assertEqual(frappe.db.get_value(DT, name, "is_radiation_device"), 1)
        self.go(name, "send_assessment")
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "submit_committee", liquidation_form=d.FORM_DISMANTLE,
                    liquidation_ground=d.GROUND_REPAIR, estimated_repair_cost=100_000_000)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_RADIATION_NOT_CLEARED)
        self.go(name, "submit_committee", liquidation_form=d.FORM_DISMANTLE,
                liquidation_ground=d.GROUND_REPAIR, estimated_repair_cost=100_000_000,
                regulator_notification_file=FILE)
        self.assertEqual(self.state(name), S.COMMITTEE)

    def test_get_exposes_radiation_field_meta_and_edit_unblocks_committee(self):
        """Khối nhập bức xạ trên màn chi tiết: meta trả về + lưu qua update_decommission
        TRƯỚC khi gửi hội đồng ⇒ không còn kẹt BR-14-22 (lỗi kiểm thử trình duyệt B3)."""
        a = self.asset(radiation=True)
        name = self.record(a)
        out = imm14.get_decommission(name)
        meta = out["field_meta"]
        for fn in imm14.RADIATION_INFO_FIELDS:
            self.assertIn(fn, meta, f"thiếu meta {fn}")
        self.assertIn("Nguồn phóng xạ kín", meta["radiation_source_type"]["options"])
        self.assertEqual(meta["regulator_notification_file"]["fieldtype"], "Attach")
        self.assertIn("Nhập kho dùng tiếp", out["recovered_part_meta"]["handling"])
        self.go(name, "send_assessment")
        d.update_decommission(name, {"radiation_source_type": "Thiết bị phát tia X",
                                     "regulator_notification_file": FILE})
        self.go(name, "submit_committee", liquidation_form=d.FORM_DISMANTLE,
                liquidation_ground=d.GROUND_REPAIR, estimated_repair_cost=100_000_000)
        self.assertEqual(self.state(name), S.COMMITTEE)

    def test_non_radiation_record_has_no_radiation_meta(self):
        out = imm14.get_decommission(self.record(self.asset()))
        self.assertNotIn("radiation_source_type", out["field_meta"])

    def test_radiation_branch_requires_officer(self):
        a = self.asset(radiation=True)
        name = self.record(a, disposal_type=d.TYPE_RADIATION_TRANSFER)
        self.go(name, "send_assessment")
        self.go(name, "submit_committee")
        self.go(name, "submit_proposal", committee_minutes_file=FILE, proposal_file=FILE,
                dossier_complete_date=nowdate())
        self.go(name, "record_decision", decision_no="QĐ-R", decision_date=nowdate(),
                decision_file=FILE, decision_outcome=d.OUTCOME_APPROVED)
        self.go(name, "start_execution")
        actions = [x["action"] for x in imm14.get_decommission(name)["allowed_actions"]]
        self.assertIn("request_radiation_clearance", actions)
        self.assertNotIn("confirm_executed", actions)
        self.go(name, "request_radiation_clearance", decontaminated=1,
                decontamination_note="Khử khuẩn")
        self.assertEqual(self.state(name), S.RADIATION)

        manager = self.make_user(["Disposal Manager", "AssetCore System User"])
        frappe.set_user(manager)
        try:
            with self.assertRaises(ServiceError) as ctx:
                self.go(name, "confirm_radiation_clearance")
            self.assertEqual(ctx.exception.message_code, MSG.IMM14_INVALID_ACTION)
        finally:
            frappe.set_user("Administrator")

        rso = self.make_user(["Radiation Safety Officer", "AssetCore System User"])
        frappe.set_user(rso)
        try:
            with self.assertRaises(ServiceError) as ctx:
                self.go(name, "confirm_radiation_clearance",
                        radiation_action="Chuyển giao cho tổ chức có giấy phép",
                        regulator_notification_file=FILE, execution_done_date=nowdate())
            self.assertEqual(ctx.exception.message_code, MSG.IMM14_STEP_FIELDS_REQUIRED)
            self.go(name, "confirm_radiation_clearance",
                    radiation_action="Chuyển giao cho tổ chức có giấy phép",
                    regulator_notification_file=FILE, execution_done_date=nowdate(),
                    receiving_org="Trung tâm X", receiving_org_license_no="GP-01",
                    handover_minutes=FILE)
        finally:
            frappe.set_user("Administrator")
        doc = frappe.get_doc(DT, name)
        self.assertEqual(doc.workflow_state, S.EXECUTED)
        self.assertEqual(doc.radiation_officer, rso)
        self.assertEqual(getdate(doc.radiation_cleared_on), getdate(nowdate()))


class TestInternalProcedure(DisposalTestBase):
    """BR-14-35: ngoài công lập ⇒ quy trình rút gọn TA → Approved."""

    PUBLIC = False

    def test_internal_flow(self):
        a = self.asset()
        name = self.record(a)
        self.assertEqual(frappe.db.get_value(DT, name, "procedure_type"), d.PROC_INTERNAL)
        self.go(name, "send_assessment")
        actions = [x["action"] for x in imm14.get_decommission(name)["allowed_actions"]]
        self.assertIn("approve_internal", actions)
        self.assertNotIn("submit_committee", actions)
        with self.assertRaises(ServiceError):
            self.go(name, "approve_internal", liquidation_form=d.FORM_DISMANTLE,
                    liquidation_ground=d.GROUND_REPAIR, estimated_repair_cost=100_000_000)
        self.go(name, "approve_internal", liquidation_form=d.FORM_DISMANTLE,
                liquidation_ground=d.GROUND_REPAIR, estimated_repair_cost=100_000_000,
                decision_file=FILE, decision_date=nowdate())
        self.assertEqual(self.state(name), S.APPROVED)
        self.assertEqual(self.asset_status(a), "Out of Service")
        self.assertIsNone(frappe.db.get_value(DT, name, "decision_due_date"))
        self.go(name, "confirm_executed", **self.execution_values())
        self.assertIsNone(frappe.db.get_value(DT, name, "writeoff_due_date"))
        self.go(name, "write_off", writeoff_date=nowdate())
        self.go(name, "complete")
        self.assertEqual(self.asset_status(a), "Decommissioned")

    def test_approve_decommission_compat_endpoint(self):
        a = self.asset()
        name = self.record(a)
        self.go(name, "send_assessment")
        self.assertEqual(imm14.get_decommission(name)["can_approve"], 1)
        imm14.approve_decommission(name, {
            "liquidation_form": d.FORM_DISMANTLE, "liquidation_ground": d.GROUND_REPAIR,
            "estimated_repair_cost": 100_000_000, "decision_file": FILE,
            "decision_date": nowdate()})
        self.assertEqual(self.state(name), S.APPROVED)


class TestCancelAndGate(DisposalTestBase):
    """BR-14-28/30/31."""

    def test_gate_blocks_decommission_until_completed(self):
        from assetcore.services.imm00 import InvalidAssetTransition, transition_asset_status

        a = self.asset()
        name = self.record(a)
        self.to_decided(name)
        with self.assertRaises((ServiceError, InvalidAssetTransition)):
            transition_asset_status(a, "Decommissioned", actor="Administrator",
                                    reason="Cố thanh lý trước khi hoàn tất")
        self.assertEqual(self.asset_status(a), "Out of Service")

    def test_withdraw_requires_reason(self):
        name = self.record(self.asset())
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "withdraw")
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_CANCEL_REASON_REQUIRED)

    def test_cancel_after_decision_needs_revocation_and_restores_asset(self):
        a = self.asset()
        name = self.record(a)
        self.to_decided(name)
        self.assertEqual(self.asset_status(a), "Out of Service")
        with self.assertRaises(ServiceError) as ctx:
            d.cancel_decommission(name, "Cấp trên thu hồi quyết định thanh lý")
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_REVOCATION_REQUIRED)
        d.cancel_decommission(name, "Cấp trên thu hồi quyết định thanh lý", FILE)
        doc = frappe.get_doc(DT, name)
        self.assertEqual(doc.docstatus, 2)
        self.assertEqual(doc.workflow_state, S.CANCELLED)
        self.assertEqual(self.asset_status(a), "Active")
        self.assertFalse(asset_hold.has_active_hold(a))

    def test_cancel_keeps_oos_when_other_hold_remains(self):
        a = self.asset()
        name = self.record(a)
        self.to_decided(name)
        asset_hold.place_hold(a, DT_ASSET, a, reason="Khoá thủ công test", actor="Administrator")
        d.cancel_decommission(name, "Cấp trên thu hồi quyết định thanh lý", FILE)
        self.assertEqual(self.asset_status(a), "Out of Service")

    def test_cancel_before_decision_withdraws(self):
        name = self.record(self.asset())
        self.go(name, "send_assessment")
        d.cancel_decommission(name, "Khoa đổi ý, thiết bị còn dùng được")
        self.assertEqual(self.state(name), S.WITHDRAWN)

    def test_cancel_not_allowed_after_executed(self):
        name = self.record(self.asset())
        self.to_executed(name)
        with self.assertRaises(ServiceError) as ctx:
            d.cancel_decommission(name, "Muốn huỷ sau khi đã phá dỡ thiết bị", FILE)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_CANCEL_NOT_ALLOWED_AFTER_EXECUTION)

    def test_delete_blocked_after_leaving_draft(self):
        name = self.record(self.asset())
        self.go(name, "send_assessment")
        frappe.flags.e4_enforce_trash_guard = True
        with self.assertRaises(ServiceError) as ctx:
            frappe.delete_doc(DT, name, ignore_permissions=True)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_DELETE_DECIDED)

    def test_neg09_blocks_completion_while_under_repair(self):
        from assetcore.services.imm00 import InvalidAssetTransition

        a = self.asset(lifecycle="Under Repair")
        name = self.record(a)
        self.to_executed(name)
        self.go(name, "write_off", writeoff_date=nowdate())
        sp = "e4_neg09"
        frappe.db.savepoint(sp)
        with self.assertRaises((InvalidAssetTransition, ServiceError)):
            self.go(name, "complete")
        frappe.db.rollback(save_point=sp)
        self.assertEqual(self.asset_status(a), "Under Repair")
        self.assertEqual(self.state(name), S.WRITTEN_OFF)


class TestWriteOffAndCompletionEffects(DisposalTestBase):
    """#10 COO §11.2c + BR-00-65 (bút toán, sổ chi phí) · #13 QT8 (dừng hẳn lịch PM/HC)."""

    def setUp(self) -> None:
        super().setUp()
        # Số hồ sơ lặp lại giữa các lượt chạy (naming series rollback cùng test) ⇒ dòng hàng đợi
        # cũ còn sót trên site sẽ trùng tên. Xoá trong savepoint của test (rollback ở tearDown).
        frappe.db.delete("IMM Accounting Posting", {"source_doctype": DT})

    def _schedules(self, asset: str) -> tuple[str, str]:
        pm = frappe.get_doc({"doctype": "PM Schedule", "asset_ref": asset, "pm_type": "Annual",
                             "status": "Active", "pm_interval_days": 365})
        pm.name = f"_E4-PMS-{frappe.generate_hash(length=8)}"
        pm.db_insert()
        cal = frappe.get_doc({"doctype": "IMM Calibration Schedule", "asset": asset,
                              "calibration_type": "External", "interval_days": 365,
                              "is_active": 1})
        cal.name = f"_E4-CAL-{frappe.generate_hash(length=8)}"
        cal.db_insert()
        return pm.name, cal.name

    def _executed_with_money(self, a: str) -> str:
        name = self.record(a)
        self.to_decided(name)
        self.go(name, "start_execution")
        self.go(name, "confirm_executed", proceeds_amount=5_000_000, disposal_cost=2_000_000,
                **self.execution_values())
        return name

    def test_written_off_enqueues_decrease_and_proceeds(self):
        a = self.asset()
        name = self._executed_with_money(a)
        self.assertFalse(frappe.db.exists("IMM Accounting Posting", {"source_name": name}))
        self.go(name, "write_off", writeoff_date=nowdate(), proceeds_handling="Nộp NSNN")
        rows = {r.event_type: r for r in frappe.get_all(
            "IMM Accounting Posting", filters={"source_doctype": DT, "source_name": name},
            fields=["event_type", "amount", "status"])}
        self.assertEqual(rows["Ghi giảm"].amount, 200_000_000, "ghi giảm theo nguyên giá sổ")
        self.assertEqual(rows["Thu thanh lý"].amount, 5_000_000)
        self.assertEqual(rows["Ghi giảm"].status, "Skipped", "adapter tắt ⇒ giữ lịch sử, có lý do")

    def test_completed_records_costs_and_deactivates_schedules(self):
        a = self.asset()
        pm, cal = self._schedules(a)
        name = self._executed_with_money(a)
        self.go(name, "write_off", writeoff_date=nowdate(), proceeds_handling="Nộp NSNN")
        self.assertEqual(frappe.db.get_value("PM Schedule", pm, "status"), "Active")
        self.go(name, "complete")
        self.assertEqual(frappe.db.get_value("PM Schedule", pm, "status"), "Suspended")
        self.assertEqual(frappe.db.get_value("IMM Calibration Schedule", cal, "is_active"), 0)
        for ref in (pm, cal):
            self.assertTrue(frappe.db.exists("IMM Audit Trail", {"asset": a, "ref_name": ref}),
                            f"thiếu audit dừng lịch {ref}")
        costs = {r.cost_type: r.amount for r in frappe.get_all(
            "IMM Asset Cost Entry", filters={"source_doctype": DT, "source_name": name,
                                             "status": "Active"},
            fields=["cost_type", "amount"])}
        self.assertEqual(costs, {"Xử lý cuối đời": 2_000_000, "Thu từ thanh lý": -5_000_000})


class TestReadAndBulk(DisposalTestBase):
    """get_decommission CTA, list lọc quá hạn, bulk theo dossier_no, preview, nhắc, in."""

    def test_get_exposes_actions_deadlines_and_holds(self):
        a = self.asset()
        name = self.record(a)
        out = imm14.get_decommission(name)
        self.assertEqual([x["action"] for x in out["allowed_actions"]],
                         ["send_assessment", "withdraw"])
        self.assertIn("required_fields", out["allowed_actions"][0])
        meta = out["field_meta"]
        self.assertEqual(meta["disposal_type"]["fieldtype"], "Select")
        self.assertIn(d.TYPE_LIQUIDATION, meta["disposal_type"]["options"])
        self.assertEqual(meta["disposal_type"]["label"], "Hình thức xử lý")
        self.assertIn("deadlines", out)
        self.assertEqual(out["asset_holds"], [])

    def test_list_overdue_filter(self):
        name = self.record(self.asset())
        self.to_proposal(name, dossier_complete_date=add_days(nowdate(), -60))
        res = imm14.list_decommissions({"overdue": 1})
        row = next(r for r in res["data"] if r["name"] == name)
        self.assertEqual(row["overdue"], ["decision"])
        self.assertEqual(row["procedure_type"], d.PROC_PUBLIC)
        sent = d.notify_disposal_deadlines()
        self.assertGreaterEqual(sent["checked"], 1)

    def test_bulk_is_all_or_nothing(self):
        dossier = f"HS-E4-{frappe.generate_hash(length=5)}"
        n1 = self.record(self.asset(), dossier_no=dossier)
        n2 = self.record(self.asset(), dossier_no=dossier)
        res = d.bulk_transition_decommissions(dossier, "send_assessment")
        self.assertEqual(res["count"], 2)
        bad = frappe.get_doc(DT, n2)
        bad.db_set("decommission_reason", "ngắn")
        with self.assertRaises(ServiceError) as ctx:
            d.bulk_transition_decommissions(dossier, "submit_committee", {
                "liquidation_form": d.FORM_DISMANTLE,
                "liquidation_ground": d.GROUND_REPAIR, "estimated_repair_cost": 100_000_000})
        self.assertEqual([x["name"] for x in ctx.exception.context["details"]], [n2])
        self.assertEqual(self.state(n1), S.ASSESSMENT, "lỗi 1 hồ sơ ⇒ không hồ sơ nào đổi")

    def test_preview_rules(self):
        a = self.asset(gross=200_000_000)
        out = d.preview_disposal_rules(a, d.TYPE_LIQUIDATION, liquidation_form=d.FORM_SALE,
                                       estimated_repair_cost=50_000_000,
                                       revalued_amount=15_000_000)
        self.assertEqual(out["repair_cost_ratio"], 25.0)
        self.assertFalse(out["ratio_ok"])
        self.assertEqual(out["sale_method"], d.SALE_LISTED)
        self.assertEqual(out["authority_level"], d.AUTH_UNIT_HEAD)
        self.assertTrue(out["useful_life_reached"])

    def test_print_proposal_for_dossier(self):
        dossier = f"HS-E4-{frappe.generate_hash(length=5)}"
        self.record(self.asset(), dossier_no=dossier)
        out = d.get_dossier_print(template=d.TEMPLATE_PROPOSAL, dossier_no=dossier)
        self.assertIn("01/TSC-XLTS", out["html"])
        self.assertEqual(out["count"], 1)
        with self.assertRaises(ServiceError):
            d.get_dossier_print(template="xx", dossier_no=dossier)

    def test_print_escapes_user_input(self):
        """Mẫu in escape trường người dùng nhập (chống XSS lưu trữ)."""
        name = self.record(self.asset())
        frappe.db.set_value(DT, name, "decommission_reason",
                            '<script>alert("xss")</script> thiết bị hỏng nặng, không sửa được')
        out = d.get_dossier_print(template=d.TEMPLATE_REPORT, name=name)
        self.assertNotIn("<script>", out["html"])
        self.assertIn("&lt;script&gt;", out["html"])

    def test_update_requires_state_editor_role(self):
        """Chỉ vai trò ``allow_edit`` của trạng thái hiện tại mới sửa được hồ sơ."""
        name = self.record(self.asset())
        user = self.make_user(["Disposal User", "AssetCore System User"])
        reason = "Thiết bị hỏng bo mạch chính, hãng ngừng cung cấp linh kiện thay thế."
        frappe.set_user(user)
        d.update_decommission(name, {"decommission_reason": reason})
        frappe.set_user("Administrator")
        self.to_committee(name)   # Committee Review: allow_edit = Disposal Manager
        frappe.set_user(user)
        with self.assertRaises(ServiceError) as ctx:
            d.update_decommission(name, {"decommission_reason": reason + " Bổ sung."})
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_FORBIDDEN)

    def test_preview_requires_asset_read_permission(self):
        """Xem trước đọc giá trị tài sản ⇒ cần quyền đọc chính tài sản đó (IDOR)."""
        from unittest import mock

        a = self.asset()
        real = frappe.has_permission

        def deny_asset(doctype, *args, **kwargs):
            return False if doctype == DT_ASSET else real(doctype, *args, **kwargs)

        with mock.patch.object(d.frappe, "has_permission", side_effect=deny_asset):
            with self.assertRaises(ServiceError) as ctx:
                d.preview_disposal_rules(a, d.TYPE_LIQUIDATION)
        self.assertEqual(ctx.exception.message_code, MSG.IMM14_FORBIDDEN)

    def test_authority_rule_effective_window(self):
        frappe.db.delete(d.DT_RULE, {"parent": d.DT_PROFILE})
        add_authority_rule(d.TYPE_LIQUIDATION, d.AUTH_MINISTER,
                           effective_from="2020-01-01", effective_to="2020-12-31")
        out = d.preview_disposal_rules(self.asset(), d.TYPE_LIQUIDATION)
        self.assertTrue(out["authority_missing"])

    def test_candidates_include_asset_past_useful_life(self):
        a = self.asset(useful_life=5, commissioned_years_ago=8)
        names = [r["asset"] for r in d.list_disposal_candidates()]
        self.assertIn(a, names)
        self.record(a)
        names = [r["asset"] for r in d.list_disposal_candidates()]
        self.assertNotIn(a, names, "đã có hồ sơ mở ⇒ không gợi ý")
