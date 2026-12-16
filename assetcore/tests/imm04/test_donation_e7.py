# Copyright (c) 2026, AssetCore Team
"""P1-E7 — tiếp nhận thiết bị tài trợ (docs/imm-04/07 §P1-E7, TC-IMM04-E7-01…25, WF, SEC).

Chạy qua service thật (``services/donation.py``) với workflow fixture thật. Thông báo bị mock.
Mọi lớp kế thừa ``DonationFixture`` (``FrappeTestCase`` + savepoint mỗi test) ⇒ dữ liệu rollback.
"""
from __future__ import annotations

import json
import os

import frappe
from frappe.utils import add_days, nowdate

from assetcore.assetcore.doctype.asset_commissioning.asset_commissioning import AssetCommissioning
from assetcore.services import donation as svc
from assetcore.services import imm04 as imm04_svc
from assetcore.services.shared import ServiceError
from assetcore.tests._helpers.e5_norm import set_profile
from assetcore.tests._helpers.e7_donation import (
    DT_COMM, DT_OFFER, DT_TEMPLATE, FILE, DonationFixture, ensure_default_template, uid,
)
from assetcore.tests._helpers.paths import FIXTURES_DIR
from assetcore.utils.messages import MSG

S = svc.DonState


class TestDonationIntake(DonationFixture):
    """Ghi nhận + đánh giá (BR-04-30…36, 51)."""

    def test_04_incomplete_profile_blocks_create(self) -> None:
        set_profile(public=True, complete=False)
        with self.assertRaises(ServiceError):
            self.offer()

    def test_05_snapshot_from_default_template(self) -> None:
        name = self.offer()
        doc = self.doc(name)
        tpl = frappe.get_doc(DT_TEMPLATE, ensure_default_template())
        general = [i for i in tpl.items if i.applies_to != svc.APPLIES_USED]
        self.assertEqual(doc.checklist_template, tpl.name)
        self.assertEqual(len(doc.assessment), len(general))
        self.assertEqual(self.audits(name), ["donation_offer_created"])
        # Thêm dòng đã qua sử dụng ⇒ có thêm câu riêng, câu cũ giữ nguyên.
        items = [{"name": r.name} for r in doc.items] + [self.item(condition=svc.CONDITION_USED)]
        svc.update_donation_offer(name, {"items": items})
        doc = self.doc(name)
        self.assertEqual(doc.has_used_equipment, 1)
        self.assertEqual(len(doc.assessment), len(tpl.items))

    def test_23_contractor_needs_contract_ref(self) -> None:
        with self.assertRaises(ServiceError) as ctx:
            self.offer(donor_type=svc.DONOR_CONTRACTOR)
        self.assertMsg(ctx, MSG.DON_CONTRACT_REF_REQUIRED)
        purchase = frappe.db.get_value("AC Purchase", {}, "name")
        if not purchase:
            self.skipTest("Site test chưa có AC Purchase để gắn contract_ref")
        self.assertTrue(self.offer(donor_type=svc.DONOR_CONTRACTOR, contract_ref=purchase))

    def test_07_cannot_leave_assessment_with_open_questions(self) -> None:
        name = self.offer()
        self.go(name, "send_assessment")
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "submit_committee")
        self.assertMsg(ctx, MSG.DON_UNANSWERED_CRITERIA)
        blocked = {a["action"]: a["blocked_reason"]
                   for a in svc.get_donation_offer(name)["allowed_actions"]}
        self.assertTrue(blocked["submit_committee"])
        res = self.answer_all(name)
        self.assertEqual(res["assessment_score"], 100)
        self.go(name, "submit_committee")
        self.assertEqual(self.doc(name).workflow_state, S.COMMITTEE)

    def test_01_missing_registration_forces_critical_fail(self) -> None:
        name = self.offer([self.item(registration_no="")])
        self.go(name, "send_assessment")
        self.answer_all(name)
        doc = self.doc(name)
        reg = [r for r in doc.assessment if r.template_item == svc.REGISTRATION_ITEM_KEY][0]
        self.assertEqual(reg.answer, svc.ANSWER_FAIL)
        self.assertEqual(doc.critical_fail, 1)
        self.go(name, "submit_committee")
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "submit_decision", committee_conclusion=svc.CONCLUSION_ACCEPT,
                    committee_minutes_file=FILE)
        self.assertMsg(ctx, MSG.DON_CRITICAL_FAIL_ACCEPT)

    def test_06_conditional_needs_remediation_plan(self) -> None:
        name = self.offer([self.item(registration_no="")])
        self.to_committee(name)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "submit_decision", committee_conclusion=svc.CONCLUSION_CONDITIONAL,
                    committee_minutes_file=FILE)
        self.assertMsg(ctx, MSG.DON_REMEDIATION_REQUIRED)
        self.go(name, "submit_decision", committee_conclusion=svc.CONCLUSION_CONDITIONAL,
                committee_minutes_file=FILE, remediation_plan="Bên tặng bổ sung số lưu hành")
        doc = self.doc(name)
        self.assertEqual(doc.workflow_state, S.PENDING)
        self.assertEqual(doc.authority_level, "Thủ trưởng đơn vị")

    def test_08_used_equipment_needs_report_and_permit(self) -> None:
        name = self.offer([self.item(condition=svc.CONDITION_USED, remaining_life_years=8)])
        self.go(name, "send_assessment")
        self.answer_all(name)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "submit_committee")
        self.assertMsg(ctx, MSG.DON_USED_EQUIPMENT_REPORT_REQUIRED)
        doc = self.doc(name)
        svc.update_donation_offer(name, {"items": [{"name": doc.items[0].name,
                                                    "condition_report_file": FILE,
                                                    "decontamination_confirmed": 1}]})
        self.go(name, "submit_committee")
        self.go(name, "submit_decision", committee_conclusion=svc.CONCLUSION_ACCEPT,
                committee_minutes_file=FILE)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "accept", **self.decision_values())
        self.assertMsg(ctx, MSG.DON_USED_EQUIPMENT_PERMIT_REQUIRED)

    def test_09_norm_exceed_requires_reason(self) -> None:
        name = self.offer()
        self.go(name, "send_assessment")
        self.answer_all(name)
        doc = self.doc(name)
        frappe.db.set_value("IMM Donation Item", doc.items[0].name, "norm_status",
                            "Vượt định mức (1+0+1 > 1)", update_modified=False)
        doc.reload()
        with self.assertRaises(ServiceError) as ctx:
            svc.check_leave_assessment(doc)
        self.assertMsg(ctx, MSG.DON_NORM_REASON_REQUIRED)
        doc.norm_exceed_reason = "Khoa mở rộng giường"
        svc.check_leave_assessment(doc)


class TestDonationDecision(DonationFixture):
    """Quyết định, sinh phiếu nghiệm thu, bàn giao, đóng (BR-04-37…49)."""

    def test_11_accept_requires_decision_fields(self) -> None:
        name = self.to_pending()
        for bad, code in (({"decision_file": ""}, MSG.DON_DECISION_FIELDS_REQUIRED),
                          ({"recognized_value": 0}, MSG.DON_DECISION_FIELDS_REQUIRED),
                          ({"valuation_method": "Thẩm định giá"}, MSG.DON_DECISION_FIELDS_REQUIRED)):
            with self.assertRaises(ServiceError) as ctx:
                self.go(name, "accept", **self.decision_values(**bad))
            self.assertMsg(ctx, code)
        self.assertEqual(self.doc(name).docstatus, 0)

    def test_11_serial_count_must_match_qty(self) -> None:
        name = self.to_pending(items=[self.item(qty=2, serial_nos="SN-1")])
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "accept", **self.decision_values())
        self.assertMsg(ctx, MSG.DON_SERIAL_COUNT_MISMATCH)

    def test_02_accept_creates_one_commissioning_per_unit(self) -> None:
        name = self.to_accepted(items=[self.item(qty=2, serial_nos="M-1\nM-2",
                                                 declared_unit_value=0)], value=120_000_000)
        doc = self.doc(name)
        self.assertEqual((doc.docstatus, doc.workflow_state), (1, S.ACCEPTED))
        comms = self.comms(name)
        self.assertEqual(len(comms), 2)
        self.assertEqual([c.purchase_price for c in comms], [60_000_000, 60_000_000])
        self.assertEqual([c.vendor_serial_no for c in comms], ["M-1", "M-2"])
        self.assertTrue(all(c.source_type == svc.SOURCE_DONATION and c.docstatus == 0
                            and (c.workflow_state or "Draft") == "Draft" for c in comms))
        self.assertEqual(doc.commissioning_count, 2)
        self.assertIn("donation_commissioning_created", self.audits(name))

    def test_13_commissioning_creation_is_idempotent(self) -> None:
        name = self.to_accepted(items=[self.item(qty=3, declared_unit_value=0)])
        self.assertEqual(svc.create_commissionings(self.doc(name)), [])
        self.assertEqual(len(self.comms(name)), 3)

    def test_14_donation_commissioning_needs_no_po(self) -> None:
        self.assertNotIn("po_reference", imm04_svc.required_fields({"source_type": svc.SOURCE_DONATION}))
        self.assertIn("po_reference", imm04_svc.required_fields({}))
        with self.assertRaises(ServiceError) as ctx:
            imm04_svc.create_commissioning({"source_type": svc.SOURCE_DONATION})
        self.assertMsg(ctx, MSG.DON_MANUAL_COMMISSIONING_FORBIDDEN)

    def test_15_commissioning_waits_for_handover(self) -> None:
        name = self.to_accepted()
        comm = frappe.get_doc(DT_COMM, self.comms(name)[0].name)
        comm.workflow_state = "Pending Doc Verify"
        with self.assertRaises(ServiceError) as ctx:
            svc.validate_commissioning_source(comm)
        self.assertMsg(ctx, MSG.DON_NOT_RECEIVED_YET)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "confirm_received")
        self.assertMsg(ctx, MSG.DON_HANDOVER_REQUIRED)
        self.go(name, "confirm_received", received_date=nowdate(), handover_minutes=FILE)
        self.assertEqual(self.doc(name).workflow_state, S.IN_HOSPITAL)
        svc.validate_commissioning_source(comm)  # không còn chặn

    def test_19_release_and_return_close_offer(self) -> None:
        name = self.to_in_hospital(items=[self.item(qty=2, declared_unit_value=0)])
        c1, c2 = (c.name for c in self.comms(name))
        self.finish_comm(c1, "Clinical Release")
        doc = self.doc(name)
        self.assertEqual((doc.workflow_state, doc.commissioning_closed_count), (S.IN_HOSPITAL, 1))
        self.finish_comm(c2, "Return To Vendor")
        doc = self.doc(name)
        self.assertEqual(doc.workflow_state, S.CLOSED)
        self.assertEqual(doc.commissioning_closed_count, 2)
        self.assertIn("donation_offer_closed", self.audits(name))

    def test_19_return_to_vendor_submit_does_not_throw(self) -> None:
        """Sửa lỗi controller: Return To Vendor (docstatus 1) không mint, không chặn submit."""
        name = self.to_in_hospital()
        comm = frappe.get_doc(DT_COMM, self.comms(name)[0].name)
        comm.workflow_state = "Return To Vendor"
        AssetCommissioning.on_submit(comm)
        self.assertFalse(comm.get("final_asset"))

    def test_20_decline_requires_reason_and_letter_lists_critical_first(self) -> None:
        name = self.offer([self.item(registration_no="")])
        self.to_committee(name)
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "decline", committee_minutes_file=FILE)
        self.assertMsg(ctx, MSG.DON_DECLINE_REASON_REQUIRED)
        self.go(name, "decline", decline_reason="Thiếu số lưu hành", committee_minutes_file=FILE,
                committee_conclusion=svc.CONCLUSION_DECLINE)
        self.assertEqual(self.doc(name).workflow_state, S.DECLINED)
        html = svc.get_donation_print(name, "decline_letter")["html"]
        self.assertIn("★", html)
        self.assertIn("donation_offer_declined", self.audits(name))

    def test_21_cancel_deletes_draft_commissionings(self) -> None:
        name = self.to_accepted(items=[self.item(qty=2, declared_unit_value=0)])
        with self.assertRaises(ServiceError) as ctx:
            svc.cancel_donation_offer(name, "")
        self.assertMsg(ctx, MSG.DON_CANCEL_REASON_REQUIRED)
        svc.cancel_donation_offer(name, "Bên tặng không giao được hàng")
        doc = self.doc(name)
        self.assertEqual((doc.docstatus, doc.workflow_state), (2, S.CANCELLED))
        self.assertEqual(self.comms(name), [])
        events = self.audits(name)
        self.assertEqual(events.count("donation_commissioning_cancelled"), 2)
        self.assertIn("donation_offer_cancelled", events)

    def test_21_cancel_blocked_when_commissioning_started(self) -> None:
        name = self.to_accepted()
        frappe.db.set_value(DT_COMM, self.comms(name)[0].name, "workflow_state",
                            "Pending Doc Verify", update_modified=False)
        with self.assertRaises(ServiceError) as ctx:
            svc.cancel_donation_offer(name, "lý do")
        self.assertMsg(ctx, MSG.DON_CANCEL_COMMISSIONING_STARTED)
        cancel = [a for a in svc.get_donation_offer(name)["allowed_actions"] if a["action"] == "cancel"]
        self.assertTrue(cancel and cancel[0]["blocked_reason"])

    def test_withdraw_requires_reason(self) -> None:
        name = self.offer()
        with self.assertRaises(ServiceError) as ctx:
            self.go(name, "withdraw")
        self.assertMsg(ctx, MSG.DON_CANCEL_REASON_REQUIRED)
        self.go(name, "withdraw", cancel_reason="Bên tặng đổi ý")
        self.assertEqual(self.doc(name).workflow_state, S.WITHDRAWN)

    def test_field_locked_outside_step(self) -> None:
        name = self.to_committee()
        with self.assertRaises(ServiceError) as ctx:
            svc.update_donation_offer(name, {"donor_name": "Đổi tên"})
        self.assertMsg(ctx, MSG.DON_FIELD_LOCKED)


class TestDonationAsset(DonationFixture):
    """Mint tài sản (BR-04-41/42/52)."""

    def _mint(self, comm: str, *, commissioning_date: str | None = None,
              lifecycle_status: str = "Active") -> str:
        """Mint như ``imm04.create_ac_asset`` (chạy đủ hook ``AC Asset`` before/after_insert)."""
        c = frappe.get_doc(DT_COMM, comm)
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        try:
            asset = frappe.get_doc({
                "doctype": "AC Asset", "asset_name": f"_E7 tài sản {uid()}",
                "asset_category": frappe.db.get_value("IMM Device Model", c.master_item,
                                                      "asset_category"),
                "device_model": c.master_item, "commissioning_ref": comm,
                "lifecycle_status": lifecycle_status, "manufacturer_sn": f"SN-E7-{uid()}",
                "gross_purchase_amount": c.purchase_price,
                "commissioning_date": commissioning_date,
            }).insert(ignore_permissions=True)
        finally:
            frappe.flags.in_install = prev
        return asset.name

    def test_24_mint_links_offer_and_logs_events(self) -> None:
        name = self.to_in_hospital()
        asset = self._mint(self.comms(name)[0].name)
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "donation_offer"), name)
        self.assertEqual(str(frappe.db.get_value("AC Asset", asset, "purchase_date")), nowdate())
        self.assertTrue(frappe.db.exists("Asset Lifecycle Event",
                                         {"asset": asset, "event_type": "donation_received"}))
        self.assertTrue(frappe.db.exists("IMM Audit Trail",
                                         {"asset": asset, "event_type": "donation_asset_minted"}))

    def test_03_asset_cannot_claim_offer_that_is_not_submitted(self) -> None:
        name = self.offer()
        asset = frappe.new_doc("AC Asset")
        asset.donation_offer = name
        with self.assertRaises(ServiceError) as ctx:
            svc.assert_donation_origin(asset)
        self.assertMsg(ctx, MSG.DON_ASSET_ORIGIN_REQUIRES_OFFER)
        if asset.meta.has_field("asset_origin"):  # E5 đã gộp
            asset.donation_offer = None
            asset.asset_origin = svc.ORIGIN_DONATION
            with self.assertRaises(ServiceError):
                svc.assert_donation_origin(asset)


    def test_16_private_hospital_asset_not_public(self) -> None:
        """TC-16 (BR-04-41, OQ-E7-03): bệnh viện ngoài công lập ⇒ ``is_public_asset = 0``;
        công lập ⇒ 1. Nguồn gốc + nguồn vốn tài trợ gán ở cả hai trường hợp."""
        if not frappe.get_meta("AC Asset").has_field("is_public_asset"):
            self.fail("AC Asset thiếu is_public_asset — chưa bench migrate sau E5")
        set_profile(public=False)
        private = self._mint(self.comms(self.to_in_hospital())[0].name)
        set_profile(public=True)
        public = self._mint(self.comms(self.to_in_hospital())[0].name)
        for asset, expected in ((private, 0), (public, 1)):
            row = frappe.db.get_value("AC Asset", asset,
                                      ["is_public_asset", "asset_origin", "funding_source"],
                                      as_dict=True)
            self.assertEqual(int(row.is_public_asset or 0), expected, asset)
            self.assertEqual(row.asset_origin, svc.ORIGIN_DONATION)
            self.assertEqual(row.funding_source, svc.FUNDING_DONATION)

    def test_17_inspection_lock_anchored_on_commissioning_date(self) -> None:
        """TC-17 (BR-04-43): máy thở tài trợ thuộc danh mục kiểm định ⇒ khoá kiểm định đặt ngay
        khi mint; mốc tính hạn = ``commissioning_date`` (không phải ``received_date``)."""
        from assetcore.services import asset_hold
        from assetcore.services import inspection as insp
        from assetcore.tests._helpers import inspection_fixtures as e2

        name = self.to_in_hospital()
        comm = self.comms(name)[0]
        # Quy tắc mặc định: mua từ 2027-07-01 ⇒ «Trước khi đưa vào sử dụng»; trước đó ⇒ hạn cố định.
        frappe.db.set_value("IMM Device Model", comm.master_item, "inspection_regulation",
                            e2.make_regulation("E7"), update_modified=False)
        asset = self._mint(comm.name, commissioning_date="2027-08-15",
                           lifecycle_status="Commissioned")
        row = frappe.db.get_value("AC Asset", asset,
                                  ["purchase_date", "purchase_date_basis", "requires_inspection",
                                   "inspection_status"], as_dict=True)
        self.assertEqual(str(row.purchase_date), nowdate())  # = received_date của offer
        self.assertEqual(str(row.purchase_date_basis), "2027-08-15")
        self.assertEqual(int(row.requires_inspection), 1)
        self.assertEqual(row.inspection_status, insp.InspectionStatus.NOT_INSPECTED)
        holds = [h for h in asset_hold.active_holds(asset)
                 if h["source_doctype"] == insp.HOLD_SOURCE]
        self.assertEqual(len(holds), 1, "phải có đúng một khoá kiểm định trước khi dùng")

    def test_18_cost_entries_zero_purchase_and_split_hospital_costs(self) -> None:
        """TC-18 (BR-04-44): mint ⇒ ``Mua sắm`` = 0 + chi phí bệnh viện tự chi chia theo chiếc."""
        from assetcore.services.cost_ledger import CostType

        name = self.to_in_hospital(items=[self.item(qty=2)])
        svc.update_donation_offer(name, {"hospital_costs": [
            {"cost_type": "Vận chuyển", "amount": 2_000_000},
            {"cost_type": "Đào tạo", "amount": 1_000_000},
        ]})
        comms = self.comms(name)
        self.assertEqual(len(comms), 2)
        asset = self._mint(comms[0].name, commissioning_date=nowdate())
        rows = frappe.get_all("IMM Asset Cost Entry",
                              filters={"asset": asset, "status": "Active"},
                              fields=["cost_type", "amount", "source_doctype"])
        by_type: dict[str, float] = {}
        for r in rows:
            by_type[r.cost_type] = by_type.get(r.cost_type, 0) + float(r.amount)
        self.assertEqual(by_type, {CostType.PURCHASE: 0.0, CostType.INSTALLATION: 1_000_000.0,
                                   CostType.TRAINING: 500_000.0})
        self.assertTrue(all(r.source_doctype == "AC Asset" for r in rows))
        # Tài sản tài trợ: không có dòng «Mua sắm» theo nguyên giá.
        self.assertFalse(frappe.db.exists("IMM Asset Cost Entry", {
            "asset": asset, "cost_type": CostType.PURCHASE, "amount": [">", 0]}))


class TestDonationScheduler(DonationFixture):
    """BR-04-53 — nhắc bước dừng quá hạn."""

    def test_25_stale_offer_reminded_once_per_day(self) -> None:
        name = self.to_committee()
        frappe.db.set_value(DT_OFFER, name, "state_changed_on", add_days(nowdate(), -16),
                            update_modified=False)
        frappe.db.set_value(DT_OFFER, {"name": ("!=", name), "docstatus": ("<", 2)},
                            "last_reminded_on", nowdate(), update_modified=False)
        self.assertEqual(svc.remind_stale_offers(), 1)
        self.assertEqual(svc.remind_stale_offers(), 0)
        self.assertEqual(self.audits(name).count("donation_offer_reminded"), 1)


class TestDonationWorkflow(DonationFixture):
    """TC-IMM04-E7-WF-01/03 + SEC-01."""

    def _fixture(self) -> dict:
        with open(os.path.join(FIXTURES_DIR, "imm_donation_offer_workflow.json"), encoding="utf-8") as fh:
            rows = json.load(fh)
        return [r for r in rows if r.get("doctype") == "Workflow"][0]

    def test_wf01_fixture_matches_state_machine(self) -> None:
        wf = self._fixture()
        self.assertEqual(wf["name"], svc.WORKFLOW_NAME)
        self.assertEqual({s["state"] for s in wf["states"]}, set(S.ALL))
        fixture = {}
        for t in wf["transitions"]:
            fixture.setdefault((t["state"], t["action"], t["next_state"]), set()).add(t["allowed"])
        machine = {(st, a, nxt): roles for st, rows in svc.DON_TRANSITIONS.items()
                   for a, nxt, roles in rows}
        self.assertEqual(set(fixture), set(machine))
        for key, roles in fixture.items():
            self.assertIn("AssetCore Super Admin", roles, key)
            self.assertEqual(roles - {"System Manager"}, set(machine[key]) - {"System Manager"}, key)

    def test_wf01_docperm_covers_every_transition_role(self) -> None:
        """Role được bấm transition phải có DocPerm write (và submit/cancel khi đổi docstatus)."""
        meta = frappe.get_meta(DT_OFFER)
        perms: dict[str, set] = {}
        for p in meta.permissions:
            if p.permlevel:
                continue
            perms.setdefault(p.role, set()).update(
                k for k in ("write", "submit", "cancel") if p.get(k))
        docstatus = {s["state"]: int(s["doc_status"]) for s in self._fixture()["states"]}
        for st, rows in svc.DON_TRANSITIONS.items():
            for _a, nxt, roles in rows:
                need = {0: "write", 1: "submit" if docstatus[st] == 0 else "write", 2: "cancel"}[
                    docstatus[nxt]]
                for role in roles - {"System Manager"}:
                    self.assertIn(need, perms.get(role, set()), (role, st, nxt))

    def test_wf03_full_path_three_units(self) -> None:
        name = self.to_in_hospital(items=[self.item(qty=3, declared_unit_value=0)])
        for c in self.comms(name):
            self.finish_comm(c.name)
        self.assertEqual(self.doc(name).workflow_state, S.CLOSED)
        events = self.audits(name)
        for suffix in ("created", "assessment", "committee_review", "pending_decision", "accepted",
                       "received_in_hospital", "closed"):
            self.assertIn(f"donation_offer_{suffix}", events)

    def test_wf03_decline_from_pending(self) -> None:
        name = self.to_pending()
        self.go(name, "decline_decision", decline_reason="Không đồng ý")
        self.assertEqual(self.doc(name).workflow_state, S.DECLINED)

    def test_sec01_commissioning_user_reads_but_cannot_edit(self) -> None:
        """SEC-01 + TC-22: đọc được, không sửa, không thấy ``donor_contact`` (permlevel 1)."""
        name = self.offer(donor_contact="0900 000 000")
        self.assertEqual(svc.get_donation_offer(name)["donor_contact"], "0900 000 000")
        email = f"_e7_comm_{uid()}@example.com"
        user = frappe.get_doc({"doctype": "User", "email": email, "first_name": "E7",
                               "send_welcome_email": 0, "user_type": "System User",
                               "roles": [{"role": "Commissioning User"}]})
        user.insert(ignore_permissions=True)
        frappe.set_user(email)
        try:
            data = svc.get_donation_offer(name)
            self.assertEqual(data["name"], name)
            self.assertEqual(data["allowed_actions"], [])
            self.assertIsNone(data.get("donor_contact"))
            with self.assertRaises(frappe.PermissionError):
                svc.update_donation_offer(name, {"donor_name": "x"})
        finally:
            frappe.set_user("Administrator")

    def _user(self, *roles: str) -> str:
        email = f"_e7_sec_{uid()}@example.com"
        frappe.get_doc({"doctype": "User", "email": email, "first_name": "E7",
                        "send_welcome_email": 0, "user_type": "System User",
                        "roles": [{"role": r} for r in ("AssetCore System User", *roles)]}
                       ).insert(ignore_permissions=True)
        return email

    def test_sec02_generic_doctype_write_bypasses_blocked(self) -> None:
        """SEC-02: ghi offer qua API DocType chung (không qua service) bị chặn — khoá trường theo
        trạng thái + giới hạn kế toán không lách được."""
        name = self.offer()
        frappe.set_user(self._user("Donation User"))
        try:
            doc = frappe.get_doc(DT_OFFER, name)
            doc.donor_name = "Sửa lén"
            with self.assertRaises(ServiceError) as ctx:
                doc.save()
            self.assertMsg(ctx, MSG.AUTH_FORBIDDEN)
        finally:
            frappe.set_user("Administrator")

    def test_sec03_accountant_cannot_answer_criteria(self) -> None:
        """SEC-03: kế toán có donation.write nhưng không chấm tiêu chí (parity với update)."""
        name = self.offer()
        frappe.set_user(self._user("Asset Accountant"))
        try:
            self.assertEqual(svc.get_donation_offer(name)["can_answer"], 0)
            with self.assertRaises(ServiceError) as ctx:
                svc.answer_donation_criteria(name, [{"idx": 1, "answer": "Đạt"}])
            self.assertMsg(ctx, MSG.AUTH_FORBIDDEN)
        finally:
            frappe.set_user("Administrator")

    def test_sec04_commissioning_cannot_be_forged_or_repointed(self) -> None:
        """SEC-04 (BR-04-40): phiếu nguồn tài trợ chỉ sinh từ create_commissionings; nguồn bất biến."""
        name = self.to_accepted()
        row = self.doc(name).items[0].name
        forged = frappe.get_doc({"doctype": DT_COMM, "source_type": svc.SOURCE_DONATION,
                                 "donation_offer": name, "donation_item_row": row,
                                 "donation_unit_index": 99, "master_item": self.doc(name).items[0].device_model})
        with self.assertRaises(ServiceError) as ctx:
            forged.insert(ignore_permissions=True)
        self.assertMsg(ctx, MSG.DON_MANUAL_COMMISSIONING_FORBIDDEN)
        comm = frappe.get_doc(DT_COMM, self.comms(name)[0].name)
        comm.donation_unit_index = 99
        with self.assertRaises(ServiceError) as ctx:
            comm.save(ignore_permissions=True)
        self.assertMsg(ctx, MSG.DON_MANUAL_COMMISSIONING_FORBIDDEN)

    def test_sec05_needs_request_prefill_requires_read(self) -> None:
        """SEC-05: không điền sẵn / liên kết phiếu nhu cầu mà người dùng không đọc được (IDOR)."""
        dept = self.dept()
        model = self.model()
        set_profile(public=True, enabled=False)  # phiếu nhu cầu không cần chủng loại định mức
        nr = frappe.get_doc({
            "doctype": "IMM Needs Request", "request_date": nowdate(), "request_type": "New",
            "requesting_department": dept,
            "device_category": frappe.db.get_value("IMM Device Model", model, "asset_category"),
            "device_model_ref": model, "quantity": 2, "target_year": int(nowdate()[:4]) + 1,
            "clinical_justification": "Phiếu nhu cầu kiểm thử SEC-05 — đủ độ dài mô tả lâm sàng.",
        }).insert(ignore_permissions=True).name
        # Người không có quyền đọc phiếu nhu cầu (kế toán) ⇒ chặn cả điền sẵn lẫn liên kết.
        frappe.set_user(self._user("Asset Accountant", "Donation User"))
        try:
            self.assertFalse(frappe.has_permission("IMM Needs Request", "read", doc=nr))
            with self.assertRaises(ServiceError) as ctx:
                svc.prefill_from_needs_request(nr)
            self.assertMsg(ctx, MSG.AUTH_FORBIDDEN)
            with self.assertRaises(ServiceError) as ctx:
                svc.create_donation_offer(self.payload(), from_needs_request=nr)
            self.assertMsg(ctx, MSG.AUTH_FORBIDDEN)
        finally:
            frappe.set_user("Administrator")
        # Người đọc được ⇒ điền sẵn khoa + model + số lượng.
        frappe.set_user(self._user("Needs User", "Donation User"))
        try:
            pre = svc.prefill_from_needs_request(nr)
        finally:
            frappe.set_user("Administrator")
        self.assertEqual(pre["linked_needs_request"], nr)
        self.assertEqual(pre["receiving_department"], dept)
        self.assertEqual(pre["items"][0]["device_model"], model)
        self.assertEqual(pre["items"][0]["qty"], 2)

    def test_sec06_submitted_offer_generic_write_blocked(self) -> None:
        """SEC-06: offer đã submit — sửa sau submit / huỷ qua API chung cũng bị chặn."""
        name = self.to_accepted()
        frappe.set_user(self._user("Donation Manager"))
        try:
            doc = frappe.get_doc(DT_OFFER, name)
            doc.received_date = nowdate()
            with self.assertRaises(ServiceError) as ctx:
                doc.save()
            self.assertMsg(ctx, MSG.AUTH_FORBIDDEN)
            doc = frappe.get_doc(DT_OFFER, name)
            doc.cancel_reason = "lén huỷ"
            with self.assertRaises(ServiceError) as ctx:
                doc.cancel()
            self.assertMsg(ctx, MSG.AUTH_FORBIDDEN)
        finally:
            frappe.set_user("Administrator")
