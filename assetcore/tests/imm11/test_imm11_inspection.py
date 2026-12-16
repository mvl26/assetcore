# Copyright (c) 2026, AssetCore Team
"""IMM-11 P1-E2 — Kiểm định thiết bị: TC-IMM11-E2-01…05 + BR/workflow/quyền (07 §P1-E2).

Dữ liệu tạo trong từng test (FrappeTestCase rollback per-test); ``tearDownModule`` dọn
lưới an toàn cho thứ đã lỡ commit (vd hàng đợi thông báo).
"""
from __future__ import annotations

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests.utils import FrappeTestCase

from assetcore.services import asset_hold
from assetcore.services import inspection as svc
from assetcore.services.imm00 import InvalidAssetTransition, transition_asset_status
from assetcore.tests._helpers import inspection_fixtures as fx
from assetcore.utils.errors import ServiceError

TODAY = frappe.utils.nowdate()


def tearDownModule() -> None:  # noqa: N802 — unittest hook
    assets = frappe.get_all("AC Asset", filters={"asset_name": ("like", f"{fx.PREFIX}%")},
                            pluck="name")
    fx.purge_e2(assets)
    frappe.db.commit()


def _insp_holds(asset: str) -> list[dict]:
    return [h for h in asset_hold.active_holds(asset) if h["source_doctype"] == svc.HOLD_SOURCE]


def _status(asset: str) -> str:
    return frappe.db.get_value("AC Asset", asset, "lifecycle_status")


class _Base(FrappeTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        fx.ensure_fields()

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self.reg = fx.make_regulation("R")
        self.model = fx.make_model(self.reg)
        self.org = fx.make_supplier()

    def tearDown(self) -> None:
        frappe.set_user("Administrator")


# ═══════════════════════════════════════════════════════════════════════════
# Hàm thuần
# ═══════════════════════════════════════════════════════════════════════════

class TestInspectionPure(FrappeTestCase):
    RULES = [
        {"purchased_from": "2027-07-01", "deadline_type": svc.DEADLINE_BEFORE_USE},
        {"purchased_to": "2027-06-30", "deadline_type": svc.DEADLINE_FIXED,
         "fixed_deadline": "2028-01-01"},
    ]

    def test_resolve_rule_by_purchase_date(self) -> None:
        self.assertEqual(svc.resolve_deadline_rule(self.RULES, "2027-08-15")["deadline_type"],
                         svc.DEADLINE_BEFORE_USE)
        self.assertEqual(svc.resolve_deadline_rule(self.RULES, "2027-06-30")["deadline_type"],
                         svc.DEADLINE_FIXED)
        self.assertIsNone(svc.resolve_deadline_rule(self.RULES, None))

    def test_compute_status_decision_table(self) -> None:
        fixed, before = self.RULES[1], self.RULES[0]
        cs = svc.compute_status
        self.assertEqual(cs(applicable=False, last_result=None, last_pass_until=None, rule=None,
                            today="2027-01-01"), ("Không áp dụng", None))
        self.assertEqual(cs(applicable=True, last_result="Không đạt", last_pass_until="2030-01-01",
                            rule=fixed, today="2027-01-01"), ("Không đạt", svc.LOCK_FAILED))
        self.assertEqual(cs(applicable=True, last_result="Đạt", last_pass_until="2027-01-01",
                            rule=fixed, today="2027-01-01"), ("Đạt", None))
        self.assertEqual(cs(applicable=True, last_result="Đạt", last_pass_until="2027-01-01",
                            rule=fixed, today="2027-01-02"), ("Quá hạn", svc.LOCK_EXPIRED))
        self.assertEqual(cs(applicable=True, last_result=None, last_pass_until=None, rule=before,
                            today="2027-08-15"), ("Chưa kiểm định", svc.LOCK_FIRST_USE))
        self.assertEqual(cs(applicable=True, last_result=None, last_pass_until=None, rule=before,
                            required_before_first_use=False, today="2027-08-15"),
                         ("Chưa kiểm định", None))
        self.assertEqual(cs(applicable=True, last_result=None, last_pass_until=None, rule=fixed,
                            today="2027-12-31"), ("Chưa kiểm định", None))
        self.assertEqual(cs(applicable=True, last_result=None, last_pass_until=None, rule=fixed,
                            today="2028-01-01"), ("Quá hạn", svc.LOCK_ROADMAP))

    def test_reminder_backs_off_to_previous_working_day(self) -> None:
        # due 2028-01-08 (thứ Bảy) − 7 = 2028-01-01 (thứ Bảy, Tết DL) ⇒ lùi về ngày làm việc trước.
        d = svc.reminder_send_date("2028-01-08", 7, holidays=["2028-01-01"])
        self.assertLess(d, frappe.utils.getdate("2028-01-01"))
        self.assertNotIn(d.weekday(), (5, 6))
        # rơi đúng ngày làm việc ⇒ giữ nguyên (2027-12-15 là thứ Tư).
        self.assertEqual(str(svc.reminder_send_date("2028-01-14", 30, holidays=[])), "2027-12-15")

    def test_parse_reminder_days(self) -> None:
        self.assertEqual(svc.parse_reminder_days("7, 60,30,30"), [60, 30, 7])
        self.assertEqual(svc.parse_reminder_days(None), [60, 30, 7])
        with self.assertRaises(ValueError):
            svc.parse_reminder_days("abc")
        with self.assertRaises(ValueError):
            svc.parse_reminder_days("0")


# ═══════════════════════════════════════════════════════════════════════════
# TC-IMM11-E2-01…05
# ═══════════════════════════════════════════════════════════════════════════

class TestInspectionAcceptance(_Base):
    def test_e2_01_before_use_lock_blocks_activation(self) -> None:
        """TC-IMM11-E2-01 — nghiệm thu 2027-08-15 ⇒ khoá trước khi dùng, kích hoạt bị chặn."""
        asset = fx.make_asset(self.model, commissioning_date="2027-08-15",
                              lifecycle_status="Commissioned")
        holds = _insp_holds(asset)
        self.assertEqual(len(holds), 1)
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "inspection_status"),
                         "Chưa kiểm định")
        with self.assertRaises(InvalidAssetTransition) as ctx:
            transition_asset_status(asset, "Active", actor="Administrator", reason="Đưa vào dùng")
        msg = str(ctx.exception)
        self.assertIn("TT 05/2022", msg)
        self.assertIn("Đ8", msg)
        self.assertEqual(_status(asset), "Commissioned")
        # phiếu Lần đầu tự sinh làm nguồn khoá
        src = holds[0]["source_name"]
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, src, "inspection_type"), "Lần đầu")
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, src, "workflow_state"), "Planned")

    def test_e2_02_roadmap_deadline_locks_on_due_day(self) -> None:
        """TC-IMM11-E2-02 — mua trước 2027-06-30: vàng trước mốc, khoá đúng ngày 2028-01-01."""
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        svc.daily_check(today="2027-12-15")
        self.assertEqual(_status(asset), "Active")
        self.assertFalse(_insp_holds(asset))
        st = svc.get_asset_inspection_status(asset, today="2027-12-15")
        self.assertEqual(st["warning"], "yellow")
        self.assertEqual(str(st["inspection_legal_deadline"]), "2028-01-01")
        self.assertEqual(st["deadline_type"], "Trước ngày cố định")

        stats = svc.daily_check(today="2028-01-01")
        self.assertGreaterEqual(stats["locked"], 1)
        self.assertEqual(_status(asset), "Out of Service")
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "inspection_status"), "Quá hạn")
        ev = frappe.get_all("Asset Lifecycle Event", filters={
            "asset": asset, "event_type": "out_of_service", "root_doctype": fx.DT_INSP},
            pluck="name")
        self.assertTrue(ev)
        self.assertEqual(svc.get_asset_inspection_status(asset, today="2028-01-01")["warning"],
                         "red")

    def test_e2_03_fail_locks_and_creates_repair(self) -> None:
        """TC-IMM11-E2-03 — Không đạt ⇒ OoS + ALE inspection_failed + phiếu sửa Open + 2 khoá."""
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Không đạt", org=self.org,
                            inspection_date=TODAY, cert=False,
                            findings=[{"item": "Áp lực đường thở", "measured_value": "45",
                                       "limit_value": "≤ 40", "unit": "cmH2O", "passed": 0}])
        apply_workflow(frappe.get_doc(fx.DT_INSP, name).as_dict(), "Xác nhận")
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, name, "docstatus"), 1)
        self.assertEqual(_status(asset), "Out of Service")
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "inspection_status"), "Không đạt")
        self.assertTrue(frappe.db.exists("Asset Lifecycle Event", {
            "asset": asset, "event_type": "inspection_failed", "root_record": name}))
        rep = frappe.db.get_value(fx.DT_INSP, name, "suggested_repair")
        self.assertTrue(rep)
        self.assertEqual(frappe.db.get_value("Asset Repair", rep, "status"), "Open")
        self.assertIn("Áp lực đường thở",
                      frappe.db.get_value("Asset Repair", rep, "failure_description"))
        sources = {h["source_doctype"] for h in asset_hold.active_holds(asset)}
        self.assertIn(fx.DT_INSP, sources)
        self.assertIn("Asset Repair", sources)

    def test_e2_04_regulation_expiry_releases_only_inspection_lock(self) -> None:
        """TC-IMM11-E2-04 — văn bản đình chỉ (effective_to = hôm qua) chỉ gỡ khoá pháp lý."""
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Không đạt", org=self.org,
                            inspection_date=TODAY, cert=False)
        apply_workflow(frappe.get_doc(fx.DT_INSP, name).as_dict(), "Xác nhận")
        yesterday = frappe.utils.add_days(TODAY, -1)
        reg = frappe.get_doc(fx.DT_REG, self.reg)
        reg.effective_to = yesterday
        reg.save(ignore_permissions=True)          # on_update ⇒ refresh (enqueue now=in_test)
        self.assertFalse(_insp_holds(asset))
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "inspection_status"),
                         "Không áp dụng")
        sources = {h["source_doctype"] for h in asset_hold.active_holds(asset)}
        self.assertEqual(sources, {"Asset Repair"})
        self.assertEqual(_status(asset), "Out of Service")
        released = frappe.get_all(asset_hold.DOCTYPE, filters={
            "asset": asset, "source_doctype": fx.DT_INSP, "is_active": 0},
            fields=["release_note"])
        self.assertTrue(any("hết hiệu lực" in (r.release_note or "") for r in released))

    def test_e2_05_pass_requires_certificate(self) -> None:
        """TC-IMM11-E2-05 — Đạt thiếu số/file GCN ⇒ IMM11-INSP-CERT-REQUIRED + fields."""
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=TODAY,
                            valid_until=frappe.utils.add_months(TODAY, 12), cert=False)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_inspection(name, "Xác nhận")
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-CERT-REQUIRED")
        self.assertEqual(set(ctx.exception.fields), {"certificate_no", "certificate_file"})
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, name, "docstatus"), 0)
        # chặn cả ở tầng DocType (đường desk)
        with self.assertRaises(frappe.ValidationError):
            apply_workflow(frappe.get_doc(fx.DT_INSP, name).as_dict(), "Xác nhận")


# ═══════════════════════════════════════════════════════════════════════════
# BR khác
# ═══════════════════════════════════════════════════════════════════════════

class TestInspectionRules(_Base):
    def test_pass_releases_lock_and_restores_active(self) -> None:
        """BR-11-26 — Đạt ⇒ gỡ khoá, ALE inspection_passed, hết khoá ⇒ Active."""
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        svc.refresh_asset(asset, today="2028-01-01")      # khoá lộ trình
        self.assertEqual(_status(asset), "Out of Service")
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=TODAY,
                            valid_until=frappe.utils.add_months(TODAY, 12))
        res = svc.transition_inspection(name, "Xác nhận")
        self.assertEqual(res["docstatus"], 1)
        self.assertEqual(_status(asset), "Active")
        self.assertFalse(_insp_holds(asset))
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "inspection_status"), "Đạt")
        self.assertEqual(str(frappe.db.get_value("AC Asset", asset, "next_inspection_due")),
                         str(frappe.utils.getdate(frappe.utils.add_months(TODAY, 12))))
        self.assertTrue(frappe.db.exists("Asset Lifecycle Event", {
            "asset": asset, "event_type": "inspection_passed", "root_record": name}))

    def test_pass_valid_until_mandatory_and_after_inspection_date(self) -> None:
        """BR-11-31 — Đạt thiếu hạn (regulation không chu kỳ) ⇒ chặn; hạn ≤ ngày KĐ ⇒ chặn."""
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=TODAY)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_inspection(name, "Xác nhận")
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-VALID-UNTIL-REQUIRED")
        with self.assertRaises(frappe.ValidationError):
            svc.update_inspection(name, {"valid_until": TODAY})

    def test_cycle_suggests_valid_until(self) -> None:
        """OQ-E2-04 — có cycle_months ⇒ tự gợi ý inspection_date + chu kỳ."""
        reg = fx.make_regulation("C", cycle_months=12)
        model = fx.make_model(reg)
        asset = fx.make_asset(model, commissioning_date="2026-03-01")
        name = fx.performed(asset, reg, result="Đạt", org=self.org, inspection_date=TODAY)
        self.assertEqual(str(frappe.db.get_value(fx.DT_INSP, name, "valid_until")),
                         str(frappe.utils.getdate(frappe.utils.add_months(TODAY, 12))))

    def test_inspection_date_not_in_future(self) -> None:
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        with self.assertRaises(frappe.ValidationError):
            fx.performed(asset, self.reg, result="Đạt", org=self.org,
                         inspection_date=frappe.utils.add_days(TODAY, 3))

    def test_after_repair_requires_linked_repair(self) -> None:
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        with self.assertRaises(ServiceError) as ctx:
            svc.create_inspection(asset=asset, inspection_type="Sau sửa chữa")
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-REPAIR-REQUIRED")

    def test_create_is_idempotent_per_open_type(self) -> None:
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        a = svc.create_inspection(asset=asset, inspection_type="Định kỳ")
        b = svc.create_inspection(asset=asset, inspection_type="Định kỳ")
        self.assertFalse(a["duplicated"])
        self.assertTrue(b["duplicated"])
        self.assertEqual(a["name"], b["name"])

    def test_not_applicable_asset_rejected(self) -> None:
        model = fx.make_model(None)
        asset = fx.make_asset(model, commissioning_date="2026-03-01")
        with self.assertRaises(ServiceError) as ctx:
            svc.create_inspection(asset=asset, inspection_type="Định kỳ")
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-NOT-APPLICABLE")

    def test_cancel_recomputes_from_previous_and_blocks_older(self) -> None:
        """BR-11-30 — huỷ bản mới nhất ⇒ tính lại; bản cũ hơn không huỷ được."""
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        first = fx.performed(asset, self.reg, result="Đạt", org=self.org,
                             inspection_date=frappe.utils.add_days(TODAY, -10),
                             valid_until=frappe.utils.add_months(TODAY, 6))
        svc.transition_inspection(first, "Xác nhận")
        second = fx.performed(asset, self.reg, result="Đạt", org=self.org,
                              inspection_date=TODAY, valid_until=frappe.utils.add_months(TODAY, 12))
        svc.transition_inspection(second, "Xác nhận")
        with self.assertRaises(ServiceError) as ctx:
            svc.cancel_inspection(first, "Nhập nhầm phiếu")
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-CANCEL-NEWER-EXISTS")
        svc.cancel_inspection(second, "Nhập nhầm giấy chứng nhận")
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, second, "docstatus"), 2)
        self.assertEqual(str(frappe.db.get_value("AC Asset", asset, "next_inspection_due")),
                         str(frappe.utils.getdate(frappe.utils.add_months(TODAY, 6))))

    def test_status_change_audited(self) -> None:
        """BR-11-37 — mỗi lần đổi workflow_state 1 dòng audit."""
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=TODAY,
                            valid_until=frappe.utils.add_months(TODAY, 12))
        rows = frappe.get_all("IMM Audit Trail", filters={"ref_doctype": fx.DT_INSP,
                                                          "ref_name": name},
                              fields=["from_status", "to_status"])
        pairs = {(r.from_status, r.to_status) for r in rows}
        self.assertIn(("Planned", "Scheduled"), pairs)
        self.assertIn(("Scheduled", "Performed"), pairs)

    def test_regulation_overlap_and_fixed_date_validation(self) -> None:
        with self.assertRaises(frappe.ValidationError):
            fx.make_regulation("O", rules=[
                {"purchased_to": "2027-06-30", "deadline_type": "Trước ngày cố định",
                 "fixed_deadline": "2028-01-01", "legal_reference": fx.RULE_REF},
                {"purchased_from": "2027-06-01", "deadline_type": "Trước khi đưa vào sử dụng",
                 "legal_reference": fx.RULE_REF}])
        with self.assertRaises(frappe.ValidationError):
            fx.make_regulation("F", rules=[
                {"deadline_type": "Trước ngày cố định", "legal_reference": fx.RULE_REF}])
        with self.assertRaises(frappe.ValidationError):
            fx.make_regulation("Y", cycle_months=-1)

    def test_sec03_computed_fields_not_writable_by_save(self) -> None:
        """SEC-03 — client không ghi được trạng thái kiểm định để tự gỡ khoá."""
        asset = fx.make_asset(self.model, commissioning_date="2027-08-15",
                              lifecycle_status="Commissioned")
        doc = frappe.get_doc("AC Asset", asset)
        doc.inspection_status = "Đạt"
        doc.next_inspection_due = "2099-01-01"
        doc.requires_inspection = 0
        doc.save(ignore_permissions=True)
        row = frappe.db.get_value("AC Asset", asset, ["inspection_status", "next_inspection_due",
                                                      "requires_inspection"], as_dict=True)
        self.assertEqual(row.inspection_status, "Chưa kiểm định")
        self.assertIsNone(row.next_inspection_due)
        self.assertEqual(row.requires_inspection, 1)

    def test_fixture_has_six_tt05_types(self) -> None:
        import json

        path = frappe.get_app_path("assetcore", "fixtures", "imm_inspection_regulation.json")
        with open(path, encoding="utf-8") as fh:
            rows = json.load(fh)
        self.assertEqual(len(rows), 6)
        for r in rows:
            self.assertTrue(r["legal_reference"])
            self.assertEqual(len(r["deadline_rule"]), 2)
            self.assertTrue(all(x["legal_reference"] for x in r["deadline_rule"]))
            self.assertIsNone(r.get("cycle_months"))


# ═══════════════════════════════════════════════════════════════════════════
# Workflow + quyền
# ═══════════════════════════════════════════════════════════════════════════

class TestInspectionWorkflowAndPermission(_Base):
    def setUp(self) -> None:
        super().setUp()
        self.users: list[str] = []

    def tearDown(self) -> None:
        super().tearDown()
        fx.drop_users(self.users)

    def _user(self, tag: str, roles: list[str]) -> str:
        u = fx.make_user(tag, roles)
        self.users.append(u)
        return u

    def test_reject_requires_reason_then_reopen(self) -> None:
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=TODAY,
                            valid_until=frappe.utils.add_months(TODAY, 12))
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_inspection(name, "Trả lại")
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-REASON-REQUIRED")
        svc.transition_inspection(name, "Trả lại", {"rejection_reason": "Sai số GCN"})
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, name, "workflow_state"), "Rejected")
        svc.transition_inspection(name, "Mở lại")
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, name, "workflow_state"), "Planned")

    def test_invalid_action_rejected(self) -> None:
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = svc.create_inspection(asset=asset, inspection_type="Định kỳ")["name"]
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_inspection(name, "Xác nhận")
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-INVALID-ACTION")

    def test_schedule_requires_org_and_date(self) -> None:
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = svc.create_inspection(asset=asset, inspection_type="Định kỳ")["name"]
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_inspection(name, "Đặt lịch")
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-STATE-FIELDS-REQUIRED")
        self.assertIn("inspection_org", ctx.exception.fields)

    def test_cancel_planned_with_reason(self) -> None:
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = svc.create_inspection(asset=asset, inspection_type="Định kỳ")["name"]
        svc.transition_inspection(name, "Huỷ", {"cancel_reason": "Thanh lý trước hạn"})
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, name, "workflow_state"), "Cancelled")

    def test_self_approval_blocked(self) -> None:
        """Người nhập kết quả không tự xác nhận (BR-11-37 / 4-mắt)."""
        mgr = self._user("mgr", ["Inspection Manager"])
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=TODAY,
                            valid_until=frappe.utils.add_months(TODAY, 12))
        frappe.db.set_value(fx.DT_INSP, name, "result_by", mgr)
        frappe.set_user(mgr)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_inspection(name, "Xác nhận")
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-SELF-APPROVAL")

    def test_manager_verifies_other_users_result(self) -> None:
        mgr = self._user("mgr2", ["Inspection Manager"])
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=TODAY,
                            valid_until=frappe.utils.add_months(TODAY, 12))
        frappe.set_user(mgr)
        self.assertIn("Xác nhận", [t["action"] for t in svc.get_inspection(name)
                                   ["allowed_transitions"]])
        svc.transition_inspection(name, "Xác nhận")
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, name, "docstatus"), 1)

    def test_verifier_cannot_change_result_then_self_verify(self) -> None:
        """SEC — gửi kèm ``data`` sửa kết quả lúc «Xác nhận» ⇒ thành người nhập kết quả ⇒ chặn."""
        mgr = self._user("mgr3", ["Inspection Manager"])
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=TODAY,
                            valid_until=frappe.utils.add_months(TODAY, 12))
        frappe.set_user(mgr)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_inspection(name, "Xác nhận", {"certificate_no": "GCN-SUA-TAY"})
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-SELF-APPROVAL")
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, name, "docstatus"), 0)

    def test_verifier_resending_unchanged_result_can_verify(self) -> None:
        """Gửi lại đúng kết quả cũ (FE gửi cả form) KHÔNG coi là sửa ⇒ vẫn xác nhận được."""
        mgr = self._user("mgr4", ["Inspection Manager"])
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=TODAY,
                            valid_until=frappe.utils.add_months(TODAY, 12))
        frappe.set_user(mgr)
        svc.transition_inspection(name, "Xác nhận", {"certificate_no": "GCN-001", "result": "Đạt"})
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, name, "docstatus"), 1)

    def test_department_head_reports_only_own_department(self) -> None:
        """SEC — KPI/kế hoạch/lộ trình của trưởng khoa chỉ gồm tài sản khoa mình."""
        head = self._user("head2", ["Corrective Manager"])
        own = fx.make_department(head)
        other = fx.make_department(None)
        a1 = fx.make_asset(self.model, commissioning_date="2026-03-01", department=own)
        a2 = fx.make_asset(self.model, commissioning_date="2026-03-01", department=other)
        frappe.set_user(head)
        scoped = {r.name for r in svc._assets_in_scope(None, None, today=frappe.utils.getdate())}
        self.assertIn(a1, scoped)
        self.assertNotIn(a2, scoped)
        self.assertEqual(svc._assets_in_scope(other, None, today=frappe.utils.getdate()), [])
        depts = {r["department"] for r in svc.get_roadmap_progress()["by_department"]}
        self.assertNotIn(other, depts)

    def test_rso_only_verifies_radiation(self) -> None:
        """OQ-E2-08 — RSO không thấy/không làm được Xác nhận cho regime TTBYT."""
        rso = self._user("rso", ["Radiation Safety Officer"])
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=TODAY,
                            valid_until=frappe.utils.add_months(TODAY, 12))
        frappe.set_user(rso)
        self.assertNotIn("Xác nhận", [t["action"] for t in svc.get_inspection(name)
                                      ["allowed_transitions"]])
        with self.assertRaises(ServiceError):
            svc.transition_inspection(name, "Xác nhận")

    def test_inspection_user_cannot_verify(self) -> None:
        iu = self._user("iu", ["Inspection User"])
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=TODAY,
                            valid_until=frappe.utils.add_months(TODAY, 12))
        frappe.set_user(iu)
        self.assertNotIn("Xác nhận", [t["action"] for t in svc.get_inspection(name)
                                      ["allowed_transitions"]])

    def test_department_head_reads_only_own_department(self) -> None:
        """OQ-E2-06 — trưởng khoa (Corrective Manager) chỉ đọc phiếu của khoa mình."""
        head = self._user("head", ["Corrective Manager"])
        own = fx.make_department(head)
        other = fx.make_department(None)
        a1 = fx.make_asset(self.model, commissioning_date="2026-03-01", department=own)
        a2 = fx.make_asset(self.model, commissioning_date="2026-03-01", department=other)
        n1 = svc.create_inspection(asset=a1, inspection_type="Định kỳ")["name"]
        n2 = svc.create_inspection(asset=a2, inspection_type="Định kỳ")["name"]
        frappe.set_user(head)
        names = {r.name for r in svc.list_inspections({"regulation": self.reg})["items"]}
        self.assertIn(n1, names)
        self.assertNotIn(n2, names)
        self.assertTrue(svc.get_inspection(n1)["name"])
        with self.assertRaises(ServiceError) as ctx:
            svc.get_inspection(n2)
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-FORBIDDEN")

    def test_save_regulation_requires_config_permission(self) -> None:
        iu = self._user("iu2", ["Inspection User"])
        frappe.set_user(iu)
        with self.assertRaises(ServiceError) as ctx:
            svc.save_regulation({"code": "X"})
        self.assertEqual(ctx.exception.message_code, "IMM11-INSP-REGULATION-FORBIDDEN")

    def test_rbac_inspection_domain_promoted(self) -> None:
        from assetcore.services.shared import rbac

        for cap in ("inspection.read", "inspection.create", "inspection.write",
                    "inspection.cancel"):
            self.assertIn(cap, rbac.CAPABILITY_MAP)
        self.assertNotIn("Inspection", rbac.PLANNED_DOMAIN_PRIMARY)


class TestMajorRepairFlag(_Base):
    """#6 (QT5, BR-11-27): ``Asset Repair.major_repair`` qua bước chẩn đoán IMM-09 ⇒ phiếu
    kiểm định "Sau sửa chữa" + khoá kiểm định; bỏ tích khi phiếu còn mở ⇒ huỷ + gỡ khoá."""

    def _repair(self, asset: str) -> str:
        rep = frappe.get_doc({
            "doctype": "Asset Repair", "asset_ref": asset, "repair_type": "Corrective",
            "priority": "Normal", "status": "Assigned", "failure_description": "_Test E2 #6",
            "requested_by": "Administrator", "risk_class": "Class II", "sla_target_hours": 24,
            "open_datetime": frappe.utils.now_datetime(),
        })
        rep.flags.ignore_links = True
        rep.flags.ignore_mandatory = True
        rep.insert(ignore_permissions=True)
        return rep.name

    def _after_repair(self, asset: str, repair: str) -> str | None:
        return frappe.db.get_value(fx.DT_INSP, {
            "asset": asset, "inspection_type": svc.TYPE_AFTER_REPAIR, "linked_repair": repair,
            "docstatus": ("!=", 2),
            # Huỷ phiếu nháp qua workflow ⇒ workflow_state Cancelled, docstatus vẫn 0.
            "workflow_state": ("!=", svc.InspectionState.CANCELLED)}, "name")

    def test_field_exists_on_asset_repair(self) -> None:
        df = frappe.get_meta("Asset Repair").get_field("major_repair")
        self.assertIsNotNone(df)
        self.assertEqual(df.fieldtype, "Check")

    def test_diagnosis_with_major_repair_plans_inspection_and_locks(self) -> None:
        from assetcore.services import imm09

        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        rep = self._repair(asset)
        out = imm09.submit_diagnosis(rep, diagnosis_notes="Thay bo mạch nguồn chính " * 2,
                                     major_repair=1)
        self.assertEqual(set(out), {"name", "status"})  # hợp đồng mobile EXACT {name,status}
        self.assertEqual(frappe.db.get_value("Asset Repair", rep, "major_repair"), 1)
        name = self._after_repair(asset, rep)
        self.assertTrue(name, "sửa chữa lớn phải lập phiếu kiểm định Sau sửa chữa")
        self.assertIn(name, [h["source_name"] for h in _insp_holds(asset)])

    def test_untick_while_open_cancels_after_repair_inspection(self) -> None:
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        rep = self._repair(asset)
        doc = frappe.get_doc("Asset Repair", rep)
        doc.major_repair = 1
        doc.flags.ignore_links = True
        doc.save(ignore_permissions=True)
        name = self._after_repair(asset, rep)
        self.assertTrue(name)
        doc.reload()
        doc.major_repair = 0
        doc.flags.ignore_links = True
        doc.save(ignore_permissions=True)
        self.assertIsNone(self._after_repair(asset, rep))
        self.assertNotIn(name, [h["source_name"] for h in _insp_holds(asset)])

    def test_major_repair_reuses_open_inspection_instead_of_second_one(self) -> None:
        """C8 — tài sản đã có phiếu kiểm định chưa xong ⇒ sửa chữa lớn dùng lại phiếu đó
        (gắn phiếu sửa + khoá), không mở phiếu thứ hai; bỏ tích ⇒ gỡ gắn, không huỷ phiếu."""
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        existing = svc.ensure_planned(asset, svc.TYPE_PERIODIC)
        rep = self._repair(asset)
        doc = frappe.get_doc("Asset Repair", rep)
        doc.major_repair = 1
        doc.flags.ignore_links = True
        doc.save(ignore_permissions=True)
        open_names = frappe.get_all(fx.DT_INSP, {
            "asset": asset, "docstatus": 0,
            "workflow_state": ("in", list(svc.OPEN_STATES))}, pluck="name")
        self.assertEqual(open_names, [existing])
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, existing, "linked_repair"), rep)
        self.assertIn(existing, [h["source_name"] for h in _insp_holds(asset)])
        doc.reload()
        doc.major_repair = 0
        doc.flags.ignore_links = True
        doc.save(ignore_permissions=True)
        self.assertFalse(frappe.db.get_value(fx.DT_INSP, existing, "linked_repair"))
        self.assertNotEqual(frappe.db.get_value(fx.DT_INSP, existing, "workflow_state"),
                            svc.InspectionState.CANCELLED)

    def test_asset_not_on_inspection_list_is_untouched(self) -> None:
        plain = fx.make_model(None)
        asset = fx.make_asset(plain, commissioning_date="2026-03-01")
        rep = self._repair(asset)
        doc = frappe.get_doc("Asset Repair", rep)
        doc.major_repair = 1
        doc.flags.ignore_links = True
        doc.save(ignore_permissions=True)
        self.assertIsNone(self._after_repair(asset, rep))
        self.assertFalse(_insp_holds(asset))


# ═══════════════════════════════════════════════════════════════════════════
# #19 — Bản in "Sổ theo dõi kiểm định" + cơ chế mẫu in chung (IMM Report Template)
# ═══════════════════════════════════════════════════════════════════════════

class TestInspectionLogPrint(_Base):
    def setUp(self) -> None:
        super().setUp()
        from assetcore.tests._helpers.report_templates import ensure_report_templates

        ensure_report_templates("INSPECTION_LOG")

    def _confirmed(self, asset: str, date: str, valid_until: str) -> str:
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org, inspection_date=date,
                            valid_until=valid_until)
        apply_workflow(frappe.get_doc(fx.DT_INSP, name).as_dict(), "Xác nhận")
        return name

    def test_log_lists_confirmed_inspections_oldest_first_with_template_columns(self) -> None:
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        n2 = self._confirmed(asset, "2026-06-01", "2027-06-01")
        n1 = self._confirmed(asset, "2026-04-01", "2026-06-01")
        out = svc.get_inspection_log_print(asset)
        self.assertEqual(out["template"]["report_code"], "INSPECTION_LOG")
        self.assertTrue(out["template"]["version"])
        keys = [c["key"] for c in out["columns"]]
        self.assertEqual(keys[:2], ["stt", "inspection_date"])
        self.assertEqual([r["name"] for r in out["rows"]], [n1, n2])
        self.assertEqual([r["stt"] for r in out["rows"]], [1, 2])
        self.assertEqual(out["rows"][0]["inspection_date"], "01/04/2026")
        self.assertIn("SỔ THEO DÕI KIỂM ĐỊNH", out["html"])
        self.assertIn(n1, out["html"])
        self.assertTrue(out["filename"].endswith(asset))

    def test_user_text_is_escaped_in_html(self) -> None:
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        frappe.db.set_value("AC Asset", asset, "asset_name", "<script>alert(1)</script>")
        out = svc.get_inspection_log_print(asset)
        self.assertNotIn("<script>alert(1)</script>", out["html"])
        self.assertIn("&lt;script&gt;", out["html"])

    def test_render_refuses_template_outside_reports_dir(self) -> None:
        from assetcore.services.shared import report_print

        self.assertFalse(report_print.is_safe_template_path("assetcore/hooks.py"))
        self.assertFalse(report_print.is_safe_template_path("../templates/reports/x.html"))
        self.assertTrue(report_print.is_safe_template_path(
            "assetcore/templates/reports/inspection_log.html"))

    def test_newer_template_version_wins(self) -> None:
        from assetcore.services.shared import report_print

        old = frappe.get_doc("IMM Report Template", "RPT-INSPECTION_LOG-2026")
        newer = frappe.copy_doc(old)
        newer.version = "2027.1"
        newer.effective_from = "2027-01-01"
        old.effective_to = "2026-12-31"
        old.save(ignore_permissions=True)
        newer.insert(ignore_permissions=True)
        self.assertEqual(report_print.resolve_template("INSPECTION_LOG", "2027-03-01")["version"],
                         "2027.1")
        self.assertEqual(report_print.resolve_template("INSPECTION_LOG", "2026-06-01")["version"],
                         old.version)
