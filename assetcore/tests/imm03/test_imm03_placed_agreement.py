# Copyright (c) 2026, AssetCore Team
"""IMM-03 §P1-E6b — thiết bị đặt, mượn, thuê (TC-IMM03-E6b-01…22).

Nguồn: docs/imm-03/07_Testing_QA.md §P1-E6b.B; BR-03-10…26; COO §7.6 tiêu chí 3, 4.

Run: bench --site <site> run-tests --app assetcore \
        --module assetcore.tests.imm03.test_imm03_placed_agreement
"""
from __future__ import annotations

import json
import os
import re
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_months, add_years, getdate, nowdate

from assetcore.services import imm03_placed as svc
from assetcore.services.shared import ServiceError
from assetcore.tests._helpers.e5_norm import set_profile
from assetcore.tests._helpers.e6b_placed import DT_PEA, PlacedFixture, uid
from assetcore.tests._helpers.paths import APP_ROOT, DOCTYPE_DIR, FIXTURES_DIR
from assetcore.utils.messages import MSG

THIRD = svc.OWNERSHIP_THIRD_PARTY
HOSPITAL = svc.OWNERSHIP_HOSPITAL


# ═════════════════════════════════════════════════════════════════════════════
# COO §7.6 tiêu chí 3 — máy đặt: có PM, không hao mòn, không thanh lý
# ═════════════════════════════════════════════════════════════════════════════

class TestThirdPartyAsset(PlacedFixture):

    def test_tc01_pm_schedule_still_created(self) -> None:
        """TC-01 / BR-03-19: máy đặt có ``is_pm_required`` ⇒ vẫn có PM Schedule."""
        from assetcore.services.imm08 import create_template

        cat = self.category()
        with self.no_commit():  # create_template commit — giữ savepoint của test
            create_template({"template_name": f"_E6b PM {uid()}", "asset_category": cat,
                             "pm_type": "Quarterly", "checklist_items": [
                                 {"description": "Kiểm tra", "measurement_type": "Pass/Fail"}]})
        pea = self.agreement()
        a = self.asset(asset_category=cat, ownership=THIRD, placed_agreement=pea.name,
                       is_pm_required=1, pm_interval_days=90)
        self.assertTrue(frappe.db.exists("PM Schedule", {"asset_ref": a}))
        self.assertTrue(svc.is_third_party(a))

    def test_tc17_calibration_not_filtered(self) -> None:
        """TC-17 / BR-03-19: hiệu chuẩn không lọc theo chủ sở hữu."""
        pea = self.agreement()
        a = self.asset(ownership=THIRD, placed_agreement=pea.name, is_calibration_required=1,
                       calibration_interval_days=365)
        self.assertTrue(frappe.db.exists("IMM Calibration Schedule", {"asset": a}))

    def test_tc02_no_depreciation(self) -> None:
        """TC-02 / BR-03-15: không sinh lịch, cron không trích kỳ."""
        from assetcore.services import depreciation

        pea = self.agreement()
        a = self.asset(ownership=THIRD, placed_agreement=pea.name,
                       gross_purchase_amount=600_000_000, depreciation_method="Straight Line",
                       total_depreciation_months=60, depreciation_frequency="Monthly",
                       depreciation_start_date=add_months(nowdate(), -6))
        self.assertEqual(frappe.db.count("AC Asset Depreciation Schedule", {"parent": a}), 0)
        res = depreciation.generate_schedule(a, force=True)
        self.assertTrue(res.get("skipped"))
        self.assertEqual(frappe.db.count("AC Asset Depreciation Schedule", {"parent": a}), 0)

    def test_tc02_cron_excludes_third_party_rows(self) -> None:
        from assetcore.services import depreciation

        a = self.asset(gross_purchase_amount=120_000_000, depreciation_method="Straight Line",
                       total_depreciation_months=12, depreciation_frequency="Monthly",
                       depreciation_start_date=add_months(nowdate(), -3))
        depreciation.generate_schedule(a, force=True)
        frappe.db.set_value("AC Asset", a, "ownership", THIRD)  # dữ liệu lệch: còn Pending
        with self.no_commit():
            res = depreciation.run_due_depreciation(asset=a)
        self.assertEqual(res["executed_rows"], 0)

    def test_tc03_public_asset_declaration(self) -> None:
        """TC-03 / BR-03-16 — báo cáo kê khai tài sản công thuộc E5 Đợt 3 (BR-00-85)."""
        if not frappe.db.exists("DocType", "IMM Public Asset Declaration"):
            self.skipTest("Báo cáo kê khai tài sản công (E5 Đợt 3) chưa có — kê khai sẽ hỏi "
                          "imm03_placed.is_third_party")

    def test_tc04_decommission_blocked_service_and_rest(self) -> None:
        """TC-04 / BR-03-17: cả service lẫn insert thẳng đều bị chặn."""
        from assetcore.services import imm14

        pea, assets = self.active_agreement()
        with self.assertRaises(ServiceError) as ctx:
            imm14.create_decommission(assets[0], "Bán đấu giá", "Hỏng", 1)
        self.assertMsg(ctx, MSG.IMM14_THIRD_PARTY_NO_DISPOSAL)
        self.assertIn(pea.contract_no, ctx.exception.message)
        with self.assertRaises(ServiceError) as ctx:
            frappe.get_doc({"doctype": "Asset Decommission", "asset": assets[0],
                            "disposal_method": "Bán đấu giá",
                            "decommission_reason": "Hỏng"}).insert(ignore_permissions=True)
        self.assertMsg(ctx, MSG.IMM14_THIRD_PARTY_NO_DISPOSAL)

    def test_get_asset_payload_flags(self) -> None:
        """05 §P1-E6b: get_asset có chủ sở hữu + can_create_decommission=0, can_create_return=1."""
        pea, assets = self.active_agreement()
        row = frappe.get_doc("AC Asset", assets[0]).as_dict()
        out = svc.asset_ownership_payload(row)
        self.assertEqual(out["ownership"], THIRD)
        self.assertEqual(out["placed_agreement"], pea.name)
        self.assertEqual(out["placed_agreement_contract_no"], pea.contract_no)
        self.assertEqual(out["can_create_decommission"], 0)
        self.assertEqual(out["can_create_return"], 1)
        own = svc.asset_ownership_payload(frappe.get_doc("AC Asset", self.asset()).as_dict())
        self.assertEqual(own["can_create_return"], 0)

    def test_tc18_norm_current_qty_excludes_third_party(self) -> None:
        """TC-18 / BR-03-16: định mức E5 không đếm thiết bị bên thứ ba."""
        from assetcore.services import imm01_norm

        etype = f"_E6B-{uid()}"
        frappe.get_doc({"doctype": "IMM Equipment Type", "type_code": etype,
                        "type_name": f"Máy XN {etype}"}).insert(ignore_permissions=True)
        cat = self.category(default_equipment_type=etype)
        dept = self.dept()
        base = imm01_norm.count_current(etype, dept)
        pea = self.agreement()
        self.asset(asset_category=cat, department=dept, ownership=THIRD, placed_agreement=pea.name)
        self.asset(asset_category=cat, department=dept)
        self.assertEqual(imm01_norm.count_current(etype, dept), base + 1)

    def test_ownership_fields_protected(self) -> None:
        """04 §P1-E6b.8 Never: sửa ownership qua form/REST ⇒ giữ giá trị cũ."""
        a = self.asset()
        doc = frappe.get_doc("AC Asset", a)
        doc.ownership = THIRD
        doc.flags.ignore_validate_update_after_submit = True
        doc.save(ignore_permissions=True)
        self.assertEqual(frappe.db.get_value("AC Asset", a, "ownership"), HOSPITAL)


# ═════════════════════════════════════════════════════════════════════════════
# COO §7.6 tiêu chí 4 — thời hạn hợp đồng dịch vụ (BR-03-10, 11, 22)
# ═════════════════════════════════════════════════════════════════════════════

class TestServiceVolumeTerm(PlacedFixture):

    def _service(self, years: float, start: str = "2027-04-01", **kw):
        return self.agreement(agreement_type=svc.AgreementType.SERVICE_VOLUME,
                              start_date=start, sign_date=kw.pop("sign_date", start),
                              end_date=add_months(start, int(years * 12)),
                              committed_volume=100_000, volume_uom=self.uom(), **kw)

    def uom(self) -> str:
        name = "Xét nghiệm"
        if not frappe.db.exists("AC UOM", name):
            frappe.get_doc({"doctype": "AC UOM", "uom_name": name}).insert(ignore_permissions=True)
        return name

    def test_tc05_six_years_blocked(self) -> None:
        with self.assertRaises(ServiceError) as ctx:
            self._service(6)
        self.assertMsg(ctx, MSG.IMM03_PEA_TERM_EXCEEDED)
        self.assertIn("60/2026", ctx.exception.message)
        self.assertIn("5 năm", ctx.exception.message)

    def test_tc06_five_years_ok(self) -> None:
        doc = self._service(5)
        self.assertEqual(doc.max_term_years, 5)

    def test_max_term_years_above_cap_blocked(self) -> None:
        with self.assertRaises(ServiceError) as ctx:
            self._service(3, max_term_years=6)
        self.assertMsg(ctx, MSG.IMM03_PEA_TERM_EXCEEDED)

    def test_tc07_cap_from_legal_parameter(self) -> None:
        """TC-07: đổi trần thành 4 năm (hiệu lực mới) ⇒ hợp đồng 5 năm bị chặn."""
        old = frappe.get_all("IMM Legal Parameter",
                             filters={"param_code": "SERVICE_VOLUME_CONTRACT_MAX_YEARS"},
                             pluck="name")
        for n in old:
            frappe.db.set_value("IMM Legal Parameter", n, "effective_to", "2030-12-31")
        frappe.get_doc({"doctype": "IMM Legal Parameter",
                        "param_code": "SERVICE_VOLUME_CONTRACT_MAX_YEARS", "value": "4",
                        "value_type": "Số", "legal_reference": "Test E6b",
                        "effective_from": "2031-01-01"}).insert(ignore_permissions=True)
        with self.assertRaises(ServiceError) as ctx:
            self._service(5, start="2031-02-01")
        self.assertMsg(ctx, MSG.IMM03_PEA_TERM_EXCEEDED)
        self.assertIn("4 năm", ctx.exception.message)
        self._service(5, start="2029-02-01")  # luật cũ (5 năm) vẫn áp cho hợp đồng ký trước

    def test_tc08_signed_before_law_warns_and_requires_reason(self) -> None:
        doc = self._service(3, start="2027-02-15")
        self.assertTrue(svc.term_warnings(doc))
        doc.append("assets", {"asset": self.asset()})
        doc.save(ignore_permissions=True)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_placed_agreement(doc.name, svc.PEAAction.SUBMIT)
        self.assertMsg(ctx, MSG.IMM03_PEA_TERM_REASON_REQUIRED)
        doc.reload()
        doc.term_warning_reason = "Gia hạn hợp đồng cũ theo luật hiện hành"
        doc.save(ignore_permissions=True)
        self.activate(doc)
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "event_type": "placed_agreement_term_warning", "ref_name": doc.name}))
        self.assertFalse(svc.term_warnings(self._service(2, start="2027-03-01")))

    def test_renewal_amends_and_caps_total_term(self) -> None:
        """BR-03-22 / OQ-E6b-10: gia hạn = amend; trần tính trên tổng thời hạn."""
        a = self.asset()
        doc = self._service(3, start="2027-04-01")
        doc.append("assets", {"asset": a})
        doc.save(ignore_permissions=True)
        doc = self.activate(doc)
        out = svc.transition_placed_agreement(doc.name, svc.PEAAction.RENEW)
        self.assertEqual(out["workflow_state"], svc.PEAState.RENEWED)
        self.assertEqual(out["docstatus"], 2)
        new = frappe.get_doc(DT_PEA, out["renewed_to"])
        self.assertEqual(new.amended_from, doc.name)
        self.assertEqual(str(new.original_start_date), "2027-04-01")
        self.assertEqual(frappe.db.get_value("AC Asset", a, "placed_agreement"), new.name)
        new.end_date = "2032-06-01"  # tổng > 5 năm kể từ 01/04/2027
        with self.assertRaises(ServiceError) as ctx:
            new.save(ignore_permissions=True)
        self.assertMsg(ctx, MSG.IMM03_PEA_TERM_EXCEEDED)
        new.reload()
        new.end_date = "2032-03-01"
        new.save(ignore_permissions=True)
        self.activate(new)
        self.assertEqual(frappe.db.get_value("AC Asset", a, "placed_agreement"), new.name)


# ═════════════════════════════════════════════════════════════════════════════
# Hợp đồng — validate, gắn thiết bị, trả, chuyển giao, job
# ═════════════════════════════════════════════════════════════════════════════

class TestAgreementLifecycle(PlacedFixture):

    def test_dates_and_uom(self) -> None:
        with self.assertRaises(ServiceError) as ctx:
            self.agreement(start_date="2027-05-01", end_date="2027-04-01")
        self.assertMsg(ctx, MSG.IMM03_PEA_DATES_INVALID)
        with self.assertRaises(ServiceError) as ctx:
            self.agreement(committed_volume=10)
        self.assertMsg(ctx, MSG.IMM03_PEA_UOM_REQUIRED)

    def test_submit_requires_assets_and_contract_file(self) -> None:
        doc = self.agreement(contract_file=None)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_placed_agreement(doc.name, svc.PEAAction.SUBMIT)
        self.assertMsg(ctx, MSG.IMM03_PEA_SUBMIT_INCOMPLETE)
        self.assertIn("thiết bị", ctx.exception.message)
        self.assertIn("tệp hợp đồng", ctx.exception.message)

    def test_tc09_joint_venture_file(self) -> None:
        doc = self.agreement(agreement_type=svc.AgreementType.JOINT_VENTURE,
                             assets=[self.asset()])
        set_profile(public=True)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_placed_agreement(doc.name, svc.PEAAction.SUBMIT)
        self.assertMsg(ctx, MSG.IMM03_PEA_JV_FILE_REQUIRED)
        set_profile(public=False)
        out = svc.transition_placed_agreement(doc.name, svc.PEAAction.SUBMIT)
        self.assertEqual(out["workflow_state"], svc.PEAState.PENDING)

    def test_tc14_bind_on_approve(self) -> None:
        """BR-03-14: duyệt ⇒ tài sản mang ownership + placed_agreement + lifecycle event."""
        pea, assets = self.active_agreement(2)
        self.assertEqual(pea.workflow_state, svc.PEAState.ACTIVE)
        self.assertEqual(pea.status, svc.PEAState.ACTIVE)
        for a in assets:
            row = frappe.db.get_value("AC Asset", a, ["ownership", "placed_agreement"], as_dict=True)
            self.assertEqual((row.ownership, row.placed_agreement), (THIRD, pea.name))
            self.assertTrue(frappe.db.exists("Asset Lifecycle Event", {
                "asset": a, "event_type": "placed_agreement_attached"}))

    def test_tc10_asset_in_other_agreement(self) -> None:
        _pea, assets = self.active_agreement()
        other = self.agreement()
        with self.assertRaises(ServiceError) as ctx:
            svc.attach_asset(other.name, assets[0])
        self.assertMsg(ctx, MSG.IMM03_PEA_ASSET_IN_OTHER_AGREEMENT)
        with self.assertRaises(ServiceError) as ctx:
            self.agreement(assets=[assets[0]])
        self.assertMsg(ctx, MSG.IMM03_PEA_ASSET_IN_OTHER_AGREEMENT)

    def test_tc11_attach_cancels_pending_depreciation(self) -> None:
        """TC-11: 12 kỳ Executed giữ nguyên, 48 kỳ Pending ⇒ Cancelled, báo kế toán."""
        from assetcore.services import depreciation

        a = self.asset(gross_purchase_amount=600_000_000, depreciation_method="Straight Line",
                       total_depreciation_months=60, depreciation_frequency="Monthly",
                       depreciation_start_date=add_months(nowdate(), -12))
        depreciation.generate_schedule(a, force=True)
        rows = frappe.get_all("AC Asset Depreciation Schedule", filters={"parent": a},
                              fields=["name"], order_by="period_number asc")
        self.assertEqual(len(rows), 60)
        for r in rows[:12]:
            frappe.db.set_value("AC Asset Depreciation Schedule", r.name, "status", "Executed")
        pea, _ = self.active_agreement()
        with mock.patch("assetcore.services.shared.ac_users.ac_user_names",
                        return_value={"ketoan@test.local"}):
            out = svc.attach_asset(pea.name, a, "2027-01-10")
        self.assertEqual(out["cancelled_depreciation_periods"], 48)
        self.assertEqual(out["executed_periods_warning"], 1)
        counts = {r.status: r.n for r in frappe.get_all(
            "AC Asset Depreciation Schedule", filters={"parent": a},
            fields=["status", "count(name) as n"], group_by="status")}
        self.assertEqual(counts, {"Executed": 12, "Cancelled": 48})
        self.assertTrue(frappe.db.exists("Asset Lifecycle Event", {
            "asset": a, "event_type": "placed_agreement_attached"}))
        self.assertTrue(self.dispatch.called)
        line = [r for r in frappe.get_doc(DT_PEA, pea.name).assets if r.asset == a][0]
        self.assertEqual(str(line.received_date), "2027-01-10")

    def test_tc12_return_received_decommissions(self) -> None:
        """TC-12 / BR-03-18 / OQ-E6b-03: phiếu Return nhận ⇒ Decommissioned "Trả chủ sở hữu"."""
        from assetcore.services import imm00

        pea, assets = self.active_agreement()
        a = assets[0]
        dept = self.dept()
        t = frappe.get_doc({"doctype": "Asset Transfer", "asset": a, "transfer_type": "Return",
                            "transfer_date": nowdate(), "to_department": dept,
                            "reason": "Hết hợp đồng — trả NCC", "status": "Approved"})
        t.insert(ignore_permissions=True)
        with self.no_commit():
            imm00.confirm_receipt(t.name)
        self.assertEqual(frappe.db.get_value("AC Asset", a, "lifecycle_status"), "Decommissioned")
        self.assertFalse(frappe.db.exists("Asset Decommission", {"asset": a}))
        pea.reload()
        self.assertEqual(pea.assets[0].line_status, svc.LineStatus.RETURNED)
        self.assertEqual(pea.assets[0].return_transfer, t.name)
        self.assertEqual(pea.workflow_state, svc.PEAState.RETURNED)
        ev = frappe.get_all("Asset Lifecycle Event", filters={"asset": a, "event_type": [
            "in", ["decommissioned", "returned_to_owner"]]}, fields=["event_type", "notes"])
        self.assertEqual({e.event_type for e in ev}, {"decommissioned", "returned_to_owner"})
        self.assertTrue(all(svc.RETURN_REASON in (e.notes or "") for e in ev))
        svc.on_return_received(frappe.get_doc("Asset Transfer", t.name))  # idempotent

    def test_gate_without_return_still_blocked(self) -> None:
        """Nhánh cổng chỉ mở với phiếu Return đã nhận — set tay vẫn bị chặn."""
        from assetcore.services.imm00 import transition_asset_status

        _pea, assets = self.active_agreement()
        with self.assertRaises(ServiceError) as ctx:
            transition_asset_status(assets[0], "Decommissioned")
        self.assertMsg(ctx, MSG.IMM14_GATE_NO_CLOSURE)

    def test_tc21_terminate_with_open_assets(self) -> None:
        pea, _ = self.active_agreement()
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_placed_agreement(pea.name, svc.PEAAction.TERMINATE, "Vi phạm")
        self.assertMsg(ctx, MSG.IMM03_PEA_OPEN_ASSETS)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_placed_agreement(pea.name, svc.PEAAction.TERMINATE, "")
        self.assertMsg(ctx, MSG.IMM03_PEA_TERMINATION_REASON_REQUIRED)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_placed_agreement(pea.name, svc.PEAAction.CLOSE_RETURNED)
        self.assertMsg(ctx, MSG.IMM03_PEA_OPEN_ASSETS)

    def test_sec_only_accountant_confirms_handover(self) -> None:
        """SEC — người có quyền mua sắm nhưng KHÔNG phải kế toán không tự xác nhận được."""
        from assetcore.tests._helpers.inspection_fixtures import make_user

        pea, assets = self.active_agreement(end_of_term_action=svc.EndOfTerm.HANDOVER)
        vals = [{"asset": a, "handover_value": 50_000_000} for a in assets]
        pm = make_user("pm", ["Procurement Manager"])
        frappe.set_user(pm)
        try:
            self.assertEqual(svc.get_agreement(pea.name)["can_confirm_handover"], 0)
            with self.assertRaises(ServiceError) as ctx:
                svc.confirm_handover_by_accountant(pea.name, vals)
            self.assertMsg(ctx, MSG.IMM03_PEA_ACCOUNTANT_CONFIRM_REQUIRED)
        finally:
            frappe.set_user("Administrator")
        acc = make_user("acc", ["Asset Accountant", "Procurement Manager"])
        frappe.set_user(acc)
        try:
            out = svc.confirm_handover_by_accountant(pea.name, vals)
            self.assertEqual(out["accountant_confirmation"]["by"], acc)
            # Người xác nhận KHÔNG tự chuyển giao (4 mắt).
            with self.assertRaises(ServiceError) as ctx:
                svc.transfer_to_hospital(pea.name, "2027-06-30", "/files/bb.pdf", vals)
            self.assertMsg(ctx, MSG.IMM03_PEA_HANDOVER_SELF_CONFIRM)
        finally:
            frappe.set_user("Administrator")
        # Giá trị gửi khác giá trị kế toán đã chốt ⇒ từ chối.
        with self.assertRaises(ServiceError) as ctx:
            svc.transfer_to_hospital(pea.name, "2027-06-30", "/files/bb.pdf",
                                     [{"asset": assets[0], "handover_value": 1}])
        self.assertMsg(ctx, MSG.IMM03_PEA_HANDOVER_VALUE_MISMATCH)

    def test_tc14_transfer_to_hospital(self) -> None:
        """TC-14 / BR-03-21: chuyển giao 200.000.000 ⇒ tài sản bệnh viện, hao mòn từ biên bản."""
        from assetcore.services.imm03_placed import assert_disposable

        pea, assets = self.active_agreement(
            end_of_term_action=svc.EndOfTerm.HANDOVER)
        a = assets[0]
        frappe.db.set_value("AC Asset", a, {"depreciation_method": "Straight Line",
                                            "total_depreciation_months": 60})
        # SEC: cờ ``accountant_confirmed`` do client gửi KHÔNG còn đủ — phải có bước kế toán.
        with self.assertRaises(ServiceError) as ctx:
            svc.transfer_to_hospital(pea.name, "2027-06-30", "/files/bb.pdf",
                                     [{"asset": a, "handover_value": 200_000_000}],
                                     accountant_confirmed=1)
        self.assertMsg(ctx, MSG.IMM03_PEA_ACCOUNTANT_CONFIRM_REQUIRED)
        self.assertIsNone(svc.get_agreement(pea.name)["accountant_confirmation"])
        with self.assertRaises(ServiceError) as ctx:
            svc.confirm_handover_by_accountant(pea.name, [])
        self.assertMsg(ctx, MSG.IMM03_PEA_HANDOVER_REQUIRED)
        confirmed = svc.confirm_handover_by_accountant(
            pea.name, [{"asset": a, "handover_value": 200_000_000}])
        self.assertEqual(confirmed["accountant_confirmation"]["by"], "Administrator")
        self.assertEqual(confirmed["accountant_confirmation"]["values"], {a: 200_000_000})
        with self.assertRaises(ServiceError) as ctx:
            svc.transfer_to_hospital(pea.name, "2027-06-30", None, [])
        self.assertMsg(ctx, MSG.IMM03_PEA_HANDOVER_REQUIRED)
        out = svc.transfer_to_hospital(pea.name, "2027-06-30", "/files/bb.pdf",
                                       [{"asset": a, "handover_value": 200_000_000}],
                                       accountant_confirmed=1)
        self.assertEqual(out["assets"][0]["gross_purchase_amount"], 200_000_000)
        row = frappe.db.get_value("AC Asset", a, ["ownership", "placed_agreement",
                                                  "gross_purchase_amount",
                                                  "depreciation_start_date"], as_dict=True)
        self.assertEqual(row.ownership, HOSPITAL)
        self.assertIsNone(row.placed_agreement)
        self.assertEqual(float(row.gross_purchase_amount), 200_000_000)
        self.assertEqual(str(row.depreciation_start_date), "2027-06-30")
        self.assertEqual(out["assets"][0]["depreciation_periods"], 60)
        first = frappe.get_all("AC Asset Depreciation Schedule", filters={"parent": a},
                               fields=["scheduled_date"], order_by="period_number asc", limit=1)
        self.assertGreaterEqual(getdate(first[0].scheduled_date), getdate("2027-06-30"))
        pea.reload()
        self.assertEqual(pea.workflow_state, svc.PEAState.TRANSFERRED)
        self.assertEqual(pea.assets[0].line_status, svc.LineStatus.HANDED_OVER)
        assert_disposable(a)  # sau chuyển giao thanh lý như thiết bị thường (BR-03-17)
        self.assertTrue(frappe.db.exists("Asset Lifecycle Event", {
            "asset": a, "event_type": "ownership_transferred_to_hospital"}))

    def test_tc15_daily_jobs(self) -> None:
        """TC-15 / BR-03-23: Expiring + nhắc đúng 1 lần mỗi mốc; quá hạn ⇒ Expired."""
        near, _ = self.active_agreement(start_date=self.days(-300), end_date=self.days(85))
        past, _ = self.active_agreement(start_date=self.days(-300), end_date=self.days(-1))
        svc.daily_agreement_jobs()
        svc.daily_agreement_jobs()
        self.assertEqual(frappe.db.get_value(DT_PEA, near.name, "workflow_state"),
                         svc.PEAState.EXPIRING)
        self.assertEqual(frappe.db.get_value(DT_PEA, past.name, "workflow_state"),
                         svc.PEAState.EXPIRED)
        self.assertEqual(frappe.db.count("IMM Audit Trail", {
            "event_type": "placed_agreement_reminded", "ref_name": near.name}), 1)
        frappe.db.set_value(DT_PEA, near.name, "end_date", self.days(20))
        svc.daily_agreement_jobs()
        self.assertEqual(frappe.db.count("IMM Audit Trail", {
            "event_type": "placed_agreement_reminded", "ref_name": near.name}), 2)

    def test_volume_record_and_monthly_check(self) -> None:
        """P-06 + BR-03-24: upsert theo kỳ; lệch > ngưỡng ⇒ thông báo 1 lần/kỳ."""
        uom = "Ca chạy thận"
        if not frappe.db.exists("AC UOM", uom):
            frappe.get_doc({"doctype": "AC UOM", "uom_name": uom}).insert(ignore_permissions=True)
        pea, _ = self.active_agreement(start_date=self.days(-365), end_date=self.days(365),
                                       committed_volume=10_000, volume_uom=uom)
        with self.assertRaises(ServiceError) as ctx:
            svc.record_volume(pea.name, "2027-13", 10)
        self.assertMsg(ctx, MSG.IMM03_PEA_PERIOD_INVALID)
        with self.assertRaises(ServiceError) as ctx:
            svc.record_volume(pea.name, "2027-01", -1)
        self.assertMsg(ctx, MSG.IMM03_PEA_VOLUME_INVALID)
        svc.record_volume(pea.name, "2027-01", 500)
        out = svc.record_volume(pea.name, "2027-01", 800, "Sửa số liệu")
        self.assertEqual(out["total_used"], 800)
        self.assertEqual(svc.monthly_volume_check(), 1)  # 800 so với ~5.000 dự kiến
        self.assertEqual(svc.monthly_volume_check(), 0)  # không nhắc lại trong kỳ

    def test_tc22_every_transition_audited(self) -> None:
        pea, _ = self.active_agreement()
        events = set(frappe.get_all("IMM Audit Trail", filters={"ref_name": pea.name},
                                    pluck="event_type"))
        self.assertTrue({"placed_agreement_submitted", "placed_agreement_activated"} <= events)

    def test_get_agreement_flags(self) -> None:
        pea, _ = self.active_agreement()
        data = svc.get_agreement(pea.name)
        self.assertEqual(data["can_attach_asset"], 1)
        self.assertEqual(data["can_transfer_to_hospital"], 1)
        self.assertEqual(data["can_record_volume"], 1)
        self.assertEqual(data["can_edit"], 0)
        actions = {t["action"] for t in data["allowed_transitions"]}
        self.assertIn(svc.PEAAction.RENEW, actions)
        self.assertNotIn(svc.PEAAction.MARK_EXPIRING, actions)
        res = svc.list_agreements({"supplier": pea.supplier})
        self.assertEqual(res["pagination"]["total"], 1)
        self.assertEqual(res["items"][0]["asset_count"], 1)
        rep = svc.placed_equipment_report({"supplier": pea.supplier})
        self.assertEqual(rep["total"], 1)

    def test_commissioning_ownership_rules(self) -> None:
        """OQ-E6b-04: nghiệm thu bên thứ ba bắt buộc hợp đồng; mint mang hợp đồng sang."""
        doc = frappe.new_doc("Asset Commissioning")
        doc.ownership = THIRD
        with self.assertRaises(ServiceError) as ctx:
            svc.validate_commissioning_ownership(doc)
        self.assertMsg(ctx, MSG.IMM03_PEA_COMMISSIONING_AGREEMENT_REQUIRED)
        pea, _ = self.active_agreement()
        doc.ownership, doc.placed_agreement = HOSPITAL, pea.name
        svc.validate_commissioning_ownership(doc)
        self.assertEqual(doc.ownership, THIRD)
        a = self.asset(ownership=THIRD, placed_agreement=pea.name)  # như mint IMM-04
        lines = [r.asset for r in frappe.get_doc(DT_PEA, pea.name).assets]
        self.assertIn(a, lines)

    def test_tc16_vendor_scope(self) -> None:
        """TC-16 / BR-03-25: Vendor Engineer NCC A không thấy hợp đồng NCC B."""
        email = f"e6b.vendor.{uid()}@test.local"
        user = frappe.get_doc({"doctype": "User", "email": email, "first_name": "Vendor E6b",
                               "send_welcome_email": 0, "user_type": "System User"})
        user.append("roles", {"role": "Vendor Engineer"})
        user.append("roles", {"role": "AssetCore System User"})
        user.insert(ignore_permissions=True)
        pea_a = self.agreement(supplier=self.supplier("A", tech_email=email))
        pea_b = self.agreement(supplier=self.supplier("B"))
        frappe.set_user(email)
        try:
            names = {r["name"] for r in svc.list_agreements({})["items"]}
            self.assertIn(pea_a.name, names)
            self.assertNotIn(pea_b.name, names)
            with self.assertRaises(frappe.PermissionError):
                svc.get_agreement(pea_b.name)
            self.assertEqual(svc.get_agreement(pea_a.name)["name"], pea_a.name)
        finally:
            frappe.set_user("Administrator")


# ═════════════════════════════════════════════════════════════════════════════
# Guard (không ghi DB) — TC-19, TC-20
# ═════════════════════════════════════════════════════════════════════════════

_WF_FILE = os.path.join(FIXTURES_DIR, "imm_placed_equipment_agreement_workflow.json")


class TestPlacedWorkflowContract(FrappeTestCase):
    """TC-19 (PLAN D2): workflow fixture ⇄ PEA_TRANSITIONS ⇄ DocPerm."""

    @classmethod
    def _docs(cls) -> list[dict]:
        with open(_WF_FILE, encoding="utf-8") as fh:
            return json.load(fh)

    def _wf(self) -> dict:
        wfs = [d for d in self._docs() if d.get("doctype") == "Workflow"]
        self.assertEqual(len(wfs), 1)
        return wfs[0]

    def test_transitions_match_service_ssot(self) -> None:
        wf = self._wf()
        self.assertEqual(wf["name"], svc.WORKFLOW_NAME)
        self.assertEqual(wf["document_type"], DT_PEA)
        got: dict[tuple, set] = {}
        for tr in wf["transitions"]:
            got.setdefault((tr["state"], tr["action"], tr["next_state"]), set()).add(tr["allowed"])
        want = {(s, a, n): set(r) for s, edges in svc.PEA_TRANSITIONS.items()
                for a, n, r in edges}
        self.assertEqual(got, want)

    def test_states_and_docstatus(self) -> None:
        states = {s["state"]: str(s["doc_status"]) for s in self._wf()["states"]}
        self.assertEqual(set(states), set(svc.PEAState.ALL))
        self.assertEqual(states["Draft"], "0")
        self.assertEqual(states["Pending Approval"], "0")
        self.assertEqual(states["Renewed"], "2")
        for s in ("Active", "Expiring", "Expired", "Returned", "Transferred", "Terminated"):
            self.assertEqual(states[s], "1")

    def test_admin_override_on_every_edge(self) -> None:
        edges: dict[tuple, set] = {}
        for tr in self._wf()["transitions"]:
            edges.setdefault((tr["state"], tr["action"]), set()).add(tr["allowed"])
        for k, roles in edges.items():
            self.assertTrue({"AssetCore Super Admin", "System Manager"} <= roles, k)

    def test_docperm_covers_transition_roles(self) -> None:
        path = os.path.join(DOCTYPE_DIR, "imm_placed_equipment_agreement",
                            "imm_placed_equipment_agreement.json")
        with open(path, encoding="utf-8") as fh:
            perms = {p["role"]: p for p in json.load(fh)["permissions"]}
        states = {s["state"]: str(s["doc_status"]) for s in self._wf()["states"]}
        for tr in self._wf()["transitions"]:
            p = perms.get(tr["allowed"])
            self.assertIsNotNone(p, f"{tr['allowed']} thiếu DocPerm")
            self.assertTrue(p.get("write"), tr)
            if states[tr["state"]] == "0" and states[tr["next_state"]] == "1":
                self.assertTrue(p.get("submit"), f"{tr['allowed']} cần submit: {tr}")
            if states[tr["state"]] == "1" and states[tr["next_state"]] == "2":
                self.assertTrue(p.get("cancel"), f"{tr['allowed']} cần cancel: {tr}")

    def test_states_and_actions_have_master_records(self) -> None:
        docs = self._docs()
        with open(os.path.join(FIXTURES_DIR, "workflow_state.json"), encoding="utf-8") as fh:
            known = {d["name"] for d in json.load(fh)}
        from assetcore import hooks

        for fx in hooks.fixtures:
            if fx.get("dt") == "Workflow State":
                known |= set(fx["filters"][0][2])
        known |= {d["name"] for d in docs if d.get("doctype") == "Workflow State"}
        for s in svc.PEAState.ALL:
            self.assertIn(s, known)
        actions = {d["name"] for d in docs if d.get("doctype") == "Workflow Action Master"}
        for fx in hooks.fixtures:
            if fx.get("dt") == "Workflow Action Master":
                actions |= set(fx["filters"][0][2])
        for tr in self._wf()["transitions"]:
            self.assertIn(tr["action"], actions)

    def test_message_codes_registered(self) -> None:
        from assetcore.utils.messages import MESSAGES

        for code in ("IMM03-PEA-TERM-EXCEEDED", "IMM03-PEA-TERM-REASON-REQUIRED",
                     "IMM03-PEA-JV-FILE-REQUIRED", "IMM03-PEA-ASSET-IN-OTHER-AGREEMENT",
                     "IMM03-PEA-DATES-INVALID", "IMM03-PEA-HANDOVER-REQUIRED",
                     "IMM03-PEA-OPEN-ASSETS", "IMM14-THIRD-PARTY-NO-DISPOSAL"):
            self.assertIn(code, MESSAGES)


class TestFinanceQueriesUseOwnership(FrappeTestCase):
    """TC-20 (ADR-IMM03-E6b-01): truy vấn tài chính phải hỏi chủ sở hữu."""

    SITES = {
        "services/depreciation.py": ("is_third_party", "ownership"),
        "services/imm01_norm.py": ("ownership",),
        "services/imm14.py": ("assert_disposable", "is_owner_return"),
    }

    def test_call_sites(self) -> None:
        for rel, needles in self.SITES.items():
            with open(os.path.join(APP_ROOT, rel), encoding="utf-8") as fh:
                src = fh.read()
            for n in needles:
                self.assertRegex(src, re.escape(n), f"{rel} thiếu {n}")

    def test_cost_ledger_and_adapter_when_present(self) -> None:
        """Sổ chi phí / adapter E5 (Đợt 3) — khi có file thì phải lọc chủ sở hữu."""
        for rel in ("services/cost_ledger.py", "services/erpnext_adapter.py"):
            path = os.path.join(APP_ROOT, rel)
            if os.path.exists(path):
                with open(path, encoding="utf-8") as fh:
                    src = fh.read()
                self.assertTrue("is_third_party" in src or "ownership" in src, rel)
