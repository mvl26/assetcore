# Copyright (c) 2026, AssetCore Team
"""IMM-10 P1-E8 — Thu hồi đến từng thiết bị: AC-E8-01…05 + TC-IMM10-E8-01…28 (07 §P1-E8).

Dữ liệu tạo trong từng test (FrappeTestCase rollback per-test); user tạo 1 lần/lớp và
``tearDownModule`` dọn lưới an toàn. Thông báo ra ngoài (``_dispatch``) được patch để
đếm người nhận thay vì gửi thật.
"""
from __future__ import annotations

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import asset_hold, imm10, recall as svc
from assetcore.services.recall import ActionStatus as S
from assetcore.services.recall import MatchBasis as B
from assetcore.tests._helpers import recall_fixtures as fx
from assetcore.utils.errors import ServiceError

TODAY = frappe.utils.nowdate()
_DISPATCH = "assetcore.services.notifications._dispatch"
_USERS: list[str] = []


def tearDownModule() -> None:  # noqa: N802 — unittest hook
    frappe.set_user("Administrator")
    fx.purge_e8()
    fx.drop_users(_USERS)
    frappe.db.commit()


def _status(asset: str) -> str:
    return frappe.db.get_value("AC Asset", asset, "lifecycle_status")


def _flags(asset: str) -> dict:
    return frappe.db.get_value("AC Asset", asset, ["open_recall", "recall_block_use"],
                               as_dict=True)


def _events(asset: str, event_type: str) -> int:
    return frappe.db.count("Asset Lifecycle Event", {"asset": asset, "event_type": event_type})


def _rows(notice: str) -> dict[str, dict]:
    return {r.asset: r for r in frappe.get_all(
        fx.DT_ACTION, filters={"recall_notice": notice},
        fields=["name", "asset", "match_basis", "action_status", "is_blocked"])}


# ═══════════════════════════════════════════════════════════════════════════
# Hàm thuần
# ═══════════════════════════════════════════════════════════════════════════

class TestRecallPure(FrappeTestCase):
    def test_parse_list_trim_dedupe_case_insensitive(self):
        self.assertEqual(svc.parse_list(" sn1\nSN1, sn2;\n\n sn3 ", upper=True),
                         ["SN1", "SN2", "SN3"])
        self.assertEqual(svc.parse_list(""), [])

    def test_match_basis_order_and_model_fallback(self):
        crit = svc.criteria_of({"serial_list": "A1\nA2", "lot_list": "L9",
                                "mfg_date_from": "2025-01-01", "mfg_date_to": "2025-06-30",
                                "software_versions": "v1.2"})
        self.assertEqual(svc.match_basis_for({"manufacturer_sn": "a1"}, crit), B.SERIAL)
        self.assertEqual(svc.match_basis_for({"manufacturer_sn": "ZZ", "lot_no": "l9"}, crit),
                         B.LOT)
        self.assertEqual(svc.match_basis_for({"manufacturing_date": "2025-06-30"}, crit),
                         B.MFG_DATE)
        self.assertEqual(svc.match_basis_for({"software_version": "V1.2"}, crit), B.SOFTWARE)
        # có dữ liệu nhưng không khớp ⇒ không tạo dòng
        self.assertIsNone(svc.match_basis_for({"manufacturer_sn": "ZZ"}, crit))
        # thiếu dữ liệu ở mọi tiêu chí đã nhập ⇒ Model (BR-10-10)
        self.assertEqual(svc.match_basis_for({}, crit), B.MODEL)
        # không nhập tiêu chí ⇒ cả model
        self.assertEqual(svc.match_basis_for({"manufacturer_sn": "X"}, svc.criteria_of({})),
                         B.MODEL)

    def test_mfg_range_one_open_end(self):
        crit = svc.criteria_of({"mfg_date_from": "2025-03-01"})
        self.assertEqual(svc.match_basis_for({"manufacturing_date": "2025-03-01"}, crit),
                         B.MFG_DATE)
        self.assertIsNone(svc.match_basis_for({"manufacturing_date": "2025-02-28"}, crit))
        crit = svc.criteria_of({"mfg_date_to": "2025-03-01"})
        self.assertEqual(svc.match_basis_for({"manufacturing_date": "2020-01-01"}, crit),
                         B.MFG_DATE)

    def test_deadline_status_and_rollup(self):
        self.assertEqual(svc.deadline_status_for("2026-01-01", "2026-01-01"), "Đúng hạn")
        self.assertEqual(svc.deadline_status_for("2026-01-02", "2026-01-01"), "Trễ hạn")
        self.assertEqual(svc.deadline_status_for("2026-01-02", None), "Đúng hạn")
        self.assertEqual(svc.rollup_status("Under Review"), "Draft")
        self.assertEqual(svc.rollup_status("Reporting"), "Active")
        self.assertEqual(svc.rollup_status("Not Applicable"), "Closed")

    def test_parse_serial_csv_skips_header(self):
        self.assertEqual(svc.parse_serial_csv("Serial,Ghi chú\nab1,x\nAB1,y\nab2\n"),
                         ["AB1", "AB2"])


# ═══════════════════════════════════════════════════════════════════════════
# Nền tích hợp
# ═══════════════════════════════════════════════════════════════════════════

class _Base(FrappeTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        fx.ensure_fields()
        frappe.set_user("Administrator")
        cls.engineer = fx.make_user("eng", ["Recall User"])
        cls.manager = fx.make_user("mgr", ["Recall Manager"])
        cls.head = fx.make_user("head", ["Recall User", "Corrective User"])
        _USERS.extend([cls.engineer, cls.manager, cls.head])
        frappe.db.commit()

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self.model = fx.make_model()
        self.dept = fx.make_department(head=self.head)
        self.dept2 = fx.make_department()

    def tearDown(self) -> None:
        frappe.set_user("Administrator")

    def notice(self, **kw) -> str:
        data = {"title": f"{fx.PREFIX} Thu hồi {fx.uid()}", "source": "Manufacturer",
                "published_date": TODAY, "notice_type": "Thu hồi",
                "required_action": "Cách ly chờ khắc phục",
                "affected_models": [{"device_model": self.model}]}
        data.update(kw)
        return svc.create_notice(data)["name"]

    def asset(self, **kw) -> str:
        kw.setdefault("department", self.dept)
        return fx.make_asset(self.model, **kw)

    def activate(self, notice: str) -> None:
        """Draft → (đối chiếu) → Under Review → Active qua endpoint service."""
        if not frappe.db.get_value(fx.DT_NOTICE, notice, "match_run_on"):
            svc.match_assets(notice)
        svc.transition_notice(notice, "submit")
        svc.transition_notice(notice, "activate")

    def set_row(self, row: str, status: str, **data) -> dict:
        return svc.update_action(row, {"action_status": status, **data})


# ═══════════════════════════════════════════════════════════════════════════
# Đối chiếu (AC-E8-01/02, TC-01…05, 20, 26)
# ═══════════════════════════════════════════════════════════════════════════

class TestRecallMatch(_Base):
    def test_ac_e8_01_two_serials_of_five(self):
        """TC-IMM10-E8-01: 5 máy có serial, 2 thuộc danh sách ⇒ đúng 2 dòng Serial."""
        assets = [self.asset(serial=f"E8S-{i}-{fx.uid()}") for i in range(5)]
        sns = [frappe.db.get_value("AC Asset", a, "manufacturer_sn") for a in assets[:2]]
        n = self.notice(serial_list="\n".join(sns))
        res = svc.match_assets(n)
        rows = _rows(n)
        self.assertEqual(res["created"], 2)
        self.assertEqual(set(rows), set(assets[:2]))
        self.assertTrue(all(r.match_basis == B.SERIAL for r in rows.values()))

    def test_ac_e8_02_no_serial_model_basis(self):
        """TC-IMM10-E8-02: 3 máy không có serial ⇒ 3 dòng Model (chưa đủ dữ liệu xác định)."""
        assets = [self.asset() for _ in range(3)]
        n = self.notice(serial_list="KHONG-CO-1\nKHONG-CO-2")
        svc.match_assets(n)
        rows = _rows(n)
        self.assertEqual(set(rows), set(assets))
        self.assertTrue(all(r.match_basis == B.MODEL for r in rows.values()))

    def test_tc_03_lot_mfg_software(self):
        a_lot = self.asset(lot="LOT-7")
        a_mfg = self.asset(mfg="2025-05-01")
        a_sw = self.asset(software="2.1.0")
        a_out = self.asset(lot="LOT-1", mfg="2024-01-01", software="1.0")
        n = self.notice(lot_list="lot-7", mfg_date_from="2025-05-01", mfg_date_to="2025-12-31",
                        software_versions="2.1.0")
        svc.match_assets(n)
        rows = _rows(n)
        self.assertEqual(rows[a_lot].match_basis, B.LOT)
        self.assertEqual(rows[a_mfg].match_basis, B.MFG_DATE)
        self.assertEqual(rows[a_sw].match_basis, B.SOFTWARE)
        self.assertNotIn(a_out, rows)

    def test_tc_04_rerun_no_duplicate_closed_row_untouched(self):
        a1, a2 = self.asset(), self.asset()
        n = self.notice(required_action="Kiểm tra và báo cáo")
        svc.match_assets(n)
        self.activate(n)
        row = _rows(n)[a1].name
        self.set_row(row, S.NOT_AFFECTED, evidence="/files/bb.pdf")
        res = svc.match_assets(n)
        self.assertEqual(res["created"], 0)
        self.assertEqual(res["skipped"], 2)
        self.assertEqual(len(_rows(n)), 2)
        self.assertEqual(_rows(n)[a1].action_status, S.NOT_AFFECTED)
        self.assertIn(a2, _rows(n))

    def test_tc_05_includes_repair_oos_excludes_decommissioned(self):
        a_rep = self.asset(lifecycle_status="Under Repair")
        a_oos = self.asset(lifecycle_status="Out of Service")
        a_dec = self.asset(lifecycle_status="Decommissioned")
        n = self.notice()
        svc.match_assets(n)
        rows = _rows(n)
        self.assertIn(a_rep, rows)
        self.assertIn(a_oos, rows)
        self.assertNotIn(a_dec, rows)

    def test_tc_20_audit_per_row(self):
        assets = [self.asset() for _ in range(5)]
        n = self.notice()
        svc.match_assets(n)
        for a in assets:
            self.assertTrue(frappe.db.exists("IMM Audit Trail", {
                "asset": a, "ref_doctype": fx.DT_ACTION}), a)

    def test_tc_26_unmatched_serial_reported(self):
        a = self.asset(serial=f"E8IN-{fx.uid()}")
        sn = frappe.db.get_value("AC Asset", a, "manufacturer_sn")
        ghost = f"E8GHOST-{fx.uid()}".upper()
        n = self.notice(serial_list=f"{sn}\n{ghost}")
        res = svc.match_assets(n)
        self.assertEqual(res["unmatched_serials"], [ghost])
        self.assertEqual(len(_rows(n)), 1)
        report = svc.get_result_report(n)
        self.assertIn(ghost, report["unmatched_serials"])
        self.assertEqual(report["summary"]["affected"], 1)

    def test_draft_rerun_removes_rows_out_of_scope(self):
        a1 = self.asset(serial=f"E8R-{fx.uid()}")
        a2 = self.asset(serial=f"E8R-{fx.uid()}")
        sn1, sn2 = (frappe.db.get_value("AC Asset", a, "manufacturer_sn") for a in (a1, a2))
        n = self.notice(serial_list=f"{sn1}\n{sn2}")
        svc.match_assets(n)
        svc.update_notice(n, {"serial_list": sn1})
        res = svc.match_assets(n)
        self.assertEqual(res["removed"], 1)
        self.assertEqual(set(_rows(n)), {a1})


# ═══════════════════════════════════════════════════════════════════════════
# Kích hoạt, khoá / mở khoá (AC-E8-03, TC-06…10, 24)
# ═══════════════════════════════════════════════════════════════════════════

class TestRecallBlocking(_Base):
    def test_ac_e8_03_quarantine_blocks_and_notifies_head(self):
        """TC-IMM10-E8-06: Cách ly → Active ⇒ OoS, recall_block_use, Recall Blocked, trưởng khoa."""
        a = self.asset()
        n = self.notice(required_action="Cách ly chờ khắc phục", action_deadline=TODAY)
        with patch(_DISPATCH) as disp:
            self.activate(n)
        self.assertEqual(_status(a), "Out of Service")
        self.assertEqual(_flags(a), {"open_recall": 1, "recall_block_use": 1})
        self.assertEqual(_events(a, "recall_blocked"), 1)
        self.assertTrue(asset_hold.has_active_hold(a, svc.HOLD_SOURCE))
        recipients = [u for call in disp.call_args_list for u in call.args[0]]
        self.assertIn(self.head, recipients)
        self.assertEqual(frappe.db.get_value(fx.DT_NOTICE, n, "status"), "Active")

    def test_tc_07_use_with_caution_no_block(self):
        a = self.asset()
        n = self.notice(required_action="Tiếp tục sử dụng có lưu ý")
        self.activate(n)
        self.assertEqual(_status(a), "Active")
        self.assertEqual(_flags(a), {"open_recall": 1, "recall_block_use": 0})

    def test_tc_08_fixed_requires_evidence_then_clears(self):
        a = self.asset()
        n = self.notice()
        self.activate(n)
        row = _rows(n)[a].name
        with self.assertRaises(ServiceError):
            self.set_row(row, S.FIXED)
        self.set_row(row, S.FIXED, evidence="/files/phieu-dich-vu.pdf", action_taken="Thay bo mạch")
        self.assertEqual(_status(a), "Active")
        self.assertEqual(_flags(a), {"open_recall": 0, "recall_block_use": 0})
        self.assertEqual(_events(a, "recall_cleared"), 1)

    def test_tc_09_other_source_keeps_oos(self):
        a = self.asset()
        n = self.notice()
        self.activate(n)
        asset_hold.place_hold(a, "AC Asset", a, reason="Giả lập kiểm định quá hạn")
        self.set_row(_rows(n)[a].name, S.NOT_AFFECTED, evidence="/files/kq.pdf")
        self.assertEqual(_status(a), "Out of Service")
        self.assertEqual(_flags(a)["recall_block_use"], 0)
        self.assertTrue(asset_hold.has_active_hold(a, "AC Asset"))

    def test_tc_10_returned_creates_return_transfer_asset_kept(self):
        a = self.asset()
        n = self.notice(required_action="Ngừng sử dụng và trả lại")
        self.activate(n)
        row = _rows(n)[a].name
        self.set_row(row, S.RETURNED, action_taken="Bàn giao hãng")
        transfer = frappe.db.get_value(fx.DT_ACTION, row, "linked_transfer")
        self.assertTrue(transfer)
        self.assertEqual(frappe.db.get_value("Asset Transfer", transfer, "transfer_type"), "Return")
        self.assertTrue(frappe.db.exists("AC Asset", a))
        self.assertNotEqual(_status(a), "Decommissioned")

    def test_tc_24_suspend_manual_block(self):
        a = self.asset()
        n = self.notice(required_action="Kiểm tra và báo cáo", notice_type="Tạm ngừng sử dụng")
        self.activate(n)
        self.assertEqual(_status(a), "Active")
        row = _rows(n)[a].name
        frappe.set_user(self.engineer)
        with self.assertRaises(ServiceError):
            svc.block_action(row, "Theo chỉ đạo")
        frappe.set_user(self.manager)
        with self.assertRaises(ServiceError):
            svc.block_action(row, "")
        svc.block_action(row, "Theo chỉ đạo Trưởng phòng")
        frappe.set_user("Administrator")
        self.assertEqual(_status(a), "Out of Service")
        self.assertEqual(_events(a, "recall_blocked"), 1)

    def test_tc_23_fix_on_site_requires_repair_and_excluded_from_failures(self):
        a = self.asset()
        n = self.notice(required_action="Khắc phục tại chỗ")
        self.activate(n)
        row = _rows(n)[a].name
        with self.assertRaises(ServiceError):
            self.set_row(row, S.FIXING)
        self.set_row(row, S.FIXING, create_repair=1)
        repair = frappe.db.get_value(fx.DT_ACTION, row, "linked_repair")
        self.assertTrue(repair)
        from assetcore.services.em_scoring import _non_failure_repair_names

        self.assertIn(repair, _non_failure_repair_names())

    def test_status_cannot_go_back_or_reopen(self):
        a = self.asset()
        n = self.notice(required_action="Kiểm tra và báo cáo")
        self.activate(n)
        row = _rows(n)[a].name
        self.set_row(row, S.ISOLATED)
        with self.assertRaises(ServiceError):
            self.set_row(row, S.PENDING)
        self.set_row(row, S.NOT_AFFECTED, evidence="/files/a.pdf")
        with self.assertRaises(ServiceError):
            self.set_row(row, S.FIXING)


# ═══════════════════════════════════════════════════════════════════════════
# Workflow (AC-E8-04, TC-11, 17, 18, 19, 25, 28)
# ═══════════════════════════════════════════════════════════════════════════

class TestRecallSecurity(_Base):
    def test_sec_import_rejects_file_of_other_record(self):
        """SEC — không nạp serial từ tệp gắn với bản ghi khác (đọc tệp riêng tư qua file_url)."""
        n = self.notice()
        other = self.notice()
        f = frappe.get_doc({"doctype": "File", "file_name": f"sn-{fx.uid()}.csv", "is_private": 1,
                            "content": "serial\nSN-X1\n", "attached_to_doctype": fx.DT_NOTICE,
                            "attached_to_name": other}).insert(ignore_permissions=True)
        with self.assertRaises(ServiceError) as ctx:
            svc.import_serials(n, f.file_url)
        self.assertEqual(ctx.exception.message_code, "IMM10-RECALL-FORBIDDEN")
        own = frappe.get_doc({"doctype": "File", "file_name": f"sn-{fx.uid()}.csv", "is_private": 1,
                              "content": "serial\nSN-X2\n", "attached_to_doctype": fx.DT_NOTICE,
                              "attached_to_name": n}).insert(ignore_permissions=True)
        svc.import_serials(n, own.file_url)

    def test_sec_report_rows_scoped_for_department_head(self):
        """SEC — trưởng khoa chỉ thấy dòng khoa mình trong báo cáo kết quả."""
        n = self.notice()
        self.asset()
        self.asset(department=self.dept2)
        svc.match_assets(n)
        frappe.set_user(self.head)
        rows = svc.get_result_report(n)
        depts = {r.get("department") for r in rows.get("rows", [])}
        self.assertTrue(depts <= {self.dept}, depts)


    def test_sec_head_cannot_add_asset_of_other_department(self):
        """SEC — trưởng khoa không thêm tay (rồi khoá) thiết bị của khoa khác."""
        n = self.notice()
        other = self.asset(department=self.dept2)
        frappe.set_user(self.head)
        with self.assertRaises(ServiceError) as ctx:
            svc.add_action(n, other)
        self.assertEqual(ctx.exception.message_code, "IMM10-RECALL-FORBIDDEN")

    def test_sec_action_scope_fields_locked_after_create(self):
        """SEC — không đổi khoa/thiết bị của dòng để lách phạm vi has_permission."""
        n = self.notice()
        self.asset()
        svc.match_assets(n)
        row = frappe.get_all("IMM Recall Asset Action", filters={"recall_notice": n},
                             pluck="name")[0]
        doc = frappe.get_doc("IMM Recall Asset Action", row)
        doc.department = self.dept2
        with self.assertRaises(frappe.ValidationError):
            doc.save(ignore_permissions=True)


class TestRecallWorkflow(_Base):
    def test_ac_e8_04_open_row_blocks_reporting_and_close(self):
        a = self.asset()
        n = self.notice(required_action="Khắc phục tại chỗ")
        self.activate(n)
        self.set_row(_rows(n)[a].name, S.FIXING, create_repair=1)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_notice(n, "start_reporting")
        self.assertIn(a, ctx.exception.message)
        self.assertEqual(frappe.db.get_value(fx.DT_NOTICE, n, "workflow_state"), "Active")

    def test_tc_17_roles_per_transition(self):
        self.asset()
        frappe.set_user(self.engineer)
        n = self.notice()
        svc.run_match(n)
        svc.transition_notice(n, "submit")
        with self.assertRaises(ServiceError):
            svc.transition_notice(n, "activate")
        frappe.set_user(self.manager)
        svc.transition_notice(n, "return")
        frappe.set_user(self.engineer)
        svc.transition_notice(n, "submit")
        frappe.set_user(self.manager)
        detail = svc.transition_notice(n, "activate")
        self.assertEqual(detail["workflow_state"], "Active")
        self.assertEqual({a["action"] for a in detail["allowed_actions"]}, {"start_reporting"})

    def test_submit_requires_match(self):
        n = self.notice()
        with self.assertRaises(ServiceError):
            svc.transition_notice(n, "submit")

    def test_tc_18_not_applicable_with_evidence(self):
        n = self.notice()  # model chưa có tài sản nào
        svc.match_assets(n)
        svc.transition_notice(n, "submit")
        with self.assertRaises(ServiceError):
            svc.transition_notice(n, "activate")
        with self.assertRaises(ServiceError):
            svc.transition_notice(n, "not_applicable")
        d = svc.transition_notice(n, "not_applicable",
                                  {"not_applicable_evidence": "Đã rà sổ: 0 thiết bị"})
        self.assertEqual(d["workflow_state"], "Not Applicable")
        self.assertEqual(d["status"], "Closed")
        self.assertTrue(frappe.db.get_value(fx.DT_NOTICE, n, "match_run_on"))

    def test_tc_19_patient_impact_requires_incident(self):
        a = self.asset()
        n = self.notice()
        self.activate(n)
        with self.assertRaises(ServiceError):
            self.set_row(_rows(n)[a].name, S.ISOLATED, patient_impact_reported=1)

    def test_tc_25_report_file_required_when_due(self):
        a = self.asset()
        n = self.notice(required_action="Kiểm tra và báo cáo",
                        report_due_date=frappe.utils.add_days(TODAY, 10))
        self.activate(n)
        self.set_row(_rows(n)[a].name, S.NOT_AFFECTED, evidence="/files/a.pdf")
        svc.transition_notice(n, "start_reporting")
        with self.assertRaises(ServiceError):
            svc.transition_notice(n, "close")
        d = svc.transition_notice(n, "close", {"report_file": "/files/bao-cao.pdf"})
        self.assertEqual(d["workflow_state"], "Closed")
        self.assertEqual(_flags(a)["open_recall"], 0)

    def test_close_without_due_date_ok(self):
        a = self.asset()
        n = self.notice(required_action="Kiểm tra và báo cáo")
        self.activate(n)
        self.set_row(_rows(n)[a].name, S.NOT_AFFECTED, evidence="/files/a.pdf")
        svc.transition_notice(n, "start_reporting")
        self.assertEqual(svc.transition_notice(n, "close")["workflow_state"], "Closed")

    def test_tc_28_action_required_optional(self):
        n = self.notice(action_required="")
        self.assertTrue(frappe.db.exists(fx.DT_NOTICE, n))

    def test_scope_locked_after_active(self):
        self.asset()
        n = self.notice()
        self.activate(n)
        with self.assertRaises(ServiceError):
            svc.update_notice(n, {"serial_list": "X1"})
        svc.update_notice(n, {"report_due_date": frappe.utils.add_days(TODAY, 5)})


# ═══════════════════════════════════════════════════════════════════════════
# Tài sản mới / nghiệm thu (AC-E8-05, TC-12…14, 27)
# ═══════════════════════════════════════════════════════════════════════════

class TestRecallIntake(_Base):
    def _commissioning(self, **kw):
        data = {"doctype": "Asset Commissioning", "master_item": self.model,
                "asset_description": f"{fx.PREFIX} Máy nghiệm thu {fx.uid()}",
                "internal_tag_qr": f"BV-E8-{fx.uid()}"}
        data.update(kw)
        return frappe.get_doc(data)

    def test_ac_e8_05_commissioning_warns_and_adds_row(self):
        """TC-IMM10-E8-12: thông báo Active model X; nghiệm thu máy X có serial trong danh sách."""
        self.asset()  # để có thiết bị khớp khi kích hoạt
        sn = f"E8NEW-{fx.uid()}".upper()
        n = self.notice(serial_list=sn, required_action="Tiếp tục sử dụng có lưu ý")
        svc.match_assets(n)
        self.activate(n)
        comm = self._commissioning(vendor_serial_no=sn)
        warnings = svc.commissioning_recall_warnings(comm)
        self.assertEqual([w["notice"] for w in warnings], [n])
        from assetcore.services.imm04 import create_ac_asset

        asset = create_ac_asset(comm)
        rows = _rows(n)
        self.assertIn(asset, rows)
        self.assertEqual(rows[asset].match_basis, B.SERIAL)
        self.assertEqual(_flags(asset)["open_recall"], 1)

    def test_tc_13_direct_asset_insert_adds_row_and_blocks(self):
        self.asset()
        n = self.notice(required_action="Cách ly chờ khắc phục")
        self.activate(n)
        new = self.asset()
        row = _rows(n).get(new)
        self.assertTrue(row)
        self.assertEqual(row.is_blocked, 1)
        self.assertTrue(asset_hold.has_active_hold(new, svc.HOLD_SOURCE))

    def test_tc_14_class_cd_identity_required_on_release(self):
        comm = self._commissioning(workflow_state="Clinical Release", risk_class="C",
                                   vendor_serial_no="SN-1", manufacturing_date="2025-01-01",
                                   software_version="1.0")
        with self.assertRaises(frappe.ValidationError):
            svc.validate_commissioning_identity(comm)
        comm.lot_no = "LOT-1"
        svc.validate_commissioning_identity(comm)
        svc.validate_commissioning_identity(self._commissioning(
            workflow_state="Clinical Release", risk_class="A"))

    def test_tc_27_udi_and_firmware(self):
        from assetcore.services.imm04 import create_ac_asset

        comm = self._commissioning(udi_di="04054566000123", udi_pi="(21)ABC",
                                   lot_no="L1", software_version="1.0")
        asset = create_ac_asset(comm)
        row = frappe.db.get_value("AC Asset", asset, ["udi_code", "internal_tag_qr",
                                                      "software_version", "lot_no"], as_dict=True)
        self.assertEqual(row.udi_code, "(01)04054566000123(21)ABC")
        self.assertEqual(row.internal_tag_qr, comm.internal_tag_qr)
        self.assertNotIn(comm.internal_tag_qr, row.udi_code)
        self.assertEqual(row.lot_no, "L1")
        fcr = frappe.get_doc({"doctype": "Firmware Change Request", "asset_ref": asset,
                              "version_before": "1.0", "version_after": "2.5",
                              "change_notes": "Cập nhật theo FSN"})
        fcr.flags.ignore_mandatory = True
        fcr.insert(ignore_permissions=True)
        svc.on_firmware_deployed(fcr.name)
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "software_version"), "2.5")
        n = self.notice(software_versions="2.5")
        svc.match_assets(n)
        self.assertEqual(_rows(n)[asset].match_basis, B.SOFTWARE)


# ═══════════════════════════════════════════════════════════════════════════
# Nhắc hạn, KPI, API mobile, quyền (TC-15, 16, 21, 22)
# ═══════════════════════════════════════════════════════════════════════════

class TestRecallOps(_Base):
    def test_tc_15_daily_reminders(self):
        a = self.asset()
        n = self.notice(required_action="Kiểm tra và báo cáo",
                        action_deadline=frappe.utils.add_days(TODAY, -1),
                        report_due_date=frappe.utils.add_days(TODAY, 3))
        self.activate(n)
        with patch(_DISPATCH) as disp:
            res = svc.daily_reminders(TODAY)
        self.assertGreaterEqual(res["overdue_notified"], 1)
        self.assertGreaterEqual(res["report_due"], 1)
        recipients = {u for call in disp.call_args_list for u in call.args[0]}
        self.assertIn(self.head, recipients)
        self.assertIn(self.manager, recipients)
        self.assertEqual(frappe.db.get_value(fx.DT_ACTION, _rows(n)[a].name, "deadline_status"),
                         "Quá hạn")

    def test_tc_16_recall_001_ratio(self):
        from assetcore.services.imm16 import _evaluate_ratio_rule

        mod = frappe.get_module("assetcore.patches.v3_3.001_e8_recall_setup")
        td = json.loads(mod.RECALL_001["threshold_definition"])
        rule = {"name": "RECALL-001", "rule_code": "RECALL-001", "severity": "High"}
        before = _evaluate_ratio_rule(rule, fx.DT_ACTION, td)
        a1, a2 = self.asset(), self.asset()
        n = self.notice(required_action="Kiểm tra và báo cáo")
        self.activate(n)
        self.set_row(_rows(n)[a1].name, S.NOT_AFFECTED, evidence="/files/a.pdf")
        late = _rows(n)[a2].name
        frappe.db.set_value(fx.DT_ACTION, late, "action_deadline",
                            frappe.utils.add_days(TODAY, -2))
        self.set_row(late, S.NOT_AFFECTED, evidence="/files/b.pdf")
        after = _evaluate_ratio_rule(rule, fx.DT_ACTION, td)
        self.assertEqual(after["numerator"] - before["numerator"], 1)
        self.assertEqual(after["denominator"] - before["denominator"], 2)

    def test_tc_21_mobile_check_asset_recall(self):
        a_hit = self.asset(serial=f"E8M-{fx.uid()}")
        a_miss = self.asset(serial=f"E8M-{fx.uid()}")
        sn = frappe.db.get_value("AC Asset", a_hit, "manufacturer_sn")
        n = self.notice(serial_list=sn)
        self.activate(n)
        hit = imm10.check_asset_recall(a_hit)
        self.assertEqual(set(hit), {"asset", "has_recall", "recalls"})
        self.assertIs(hit["has_recall"], True)
        self.assertEqual(set(hit["recalls"][0]), set(imm10._RECALL_ROW_FIELDS))
        self.assertEqual(hit["recalls"][0]["action_required"], "Cách ly chờ khắc phục")
        self.assertIs(imm10.check_asset_recall(a_miss)["has_recall"], False)
        # Thông báo Active chưa đối chiếu (dữ liệu trước E8) ⇒ cảnh báo theo model.
        legacy = frappe.get_doc({"doctype": fx.DT_NOTICE, "title": f"{fx.PREFIX} cũ",
                                 "source": "MOH", "device_model": self.model,
                                 "published_date": TODAY}).insert(ignore_permissions=True)
        self.assertEqual(legacy.affected_models[0].device_model, self.model)
        # = trạng thái sau patch 001_e8_recall_setup cho thông báo Active cũ.
        frappe.db.set_value(fx.DT_NOTICE, legacy.name, {"workflow_state": "Active",
                                                        "status": "Active"})
        self.assertIn(legacy.name, [r["name"] for r in
                                    imm10.check_asset_recall(a_miss)["recalls"]])

    def test_tc_22_department_head_scope(self):
        a_own = self.asset()
        a_other = self.asset(department=self.dept2)
        n = self.notice(required_action="Kiểm tra và báo cáo")
        self.activate(n)
        rows = _rows(n)
        frappe.set_user(self.head)
        listed = {r["asset"] for r in svc.list_actions({"recall_notice": n})["items"]}
        self.assertEqual(listed, {a_own})
        with self.assertRaises(ServiceError):
            self.set_row(rows[a_other].name, S.ISOLATED)
        self.set_row(rows[a_own].name, S.ISOLATED, action_taken="Đã cách ly tại khoa")
        frappe.set_user(self.engineer)
        listed = {r["asset"] for r in svc.list_actions({"recall_notice": n})["items"]}
        self.assertEqual(listed, {a_own, a_other})

    def test_vendor_scope_is_assigned_assets(self):
        vendor = fx.make_user("vendor", ["Vendor Engineer"])
        _USERS.append(vendor)
        field, values = svc.action_scope(vendor)
        self.assertEqual(field, "asset")
        self.assertIsInstance(values, list)

    def test_widget_and_detail_payload(self):
        self.asset()
        n = self.notice()
        self.activate(n)
        w = svc.get_open_recalls_widget()
        self.assertIn(n, [i["name"] for i in w["items"]])
        d = svc.get_notice(n)
        self.assertEqual(d["matched_count"], 1)
        self.assertTrue(d["auto_block"])
        self.assertEqual(len(d["actions"]), 1)


# ═══════════════════════════════════════════════════════════════════════════
# #23 — recall_level Data → Select + patch chuẩn hoá dữ liệu cũ
# ═══════════════════════════════════════════════════════════════════════════

class TestRecallLevelSelect(_Base):
    def test_field_is_select_with_standard_levels(self):
        from assetcore.services.shared.constants import RecallLevel

        df = frappe.get_meta(fx.DT_NOTICE).get_field("recall_level")
        self.assertEqual(df.fieldtype, "Select")
        self.assertEqual([o for o in (df.options or "").split("\n") if o], list(RecallLevel.ALL))

    def test_create_with_standard_level_and_reject_free_text(self):
        from assetcore.services.shared.constants import RecallLevel

        n = self.notice(recall_level=RecallLevel.LEVEL_2)
        self.assertEqual(frappe.db.get_value(fx.DT_NOTICE, n, "recall_level"), RecallLevel.LEVEL_2)
        with self.assertRaises((frappe.ValidationError, ServiceError)):
            self.notice(recall_level="mức tự gõ")

    def test_normalize_legacy_text(self):
        from assetcore.services.shared.constants import RecallLevel as L

        cases = {"1": L.LEVEL_1, "Cấp I": L.LEVEL_1, "Class II": L.LEVEL_2, "mức 3": L.LEVEL_3,
                 "cấp III (FDA)": L.LEVEL_3, L.OTHER: L.OTHER, "": None, "Ngày 1/3": None,
                 "nghiêm trọng": None}
        for raw, want in cases.items():
            self.assertEqual(L.normalize(raw), want, raw)

    def test_patch_maps_legacy_and_keeps_unrecognised_text(self):
        import importlib

        from assetcore.services.shared.constants import RecallLevel as L

        patch_mod = importlib.import_module("assetcore.patches.v3_3.006_e8_recall_level_select")
        known, odd, std = self.notice(), self.notice(scope_note="Lô A"), self.notice()
        # Mô phỏng dữ liệu trước #23 (Data tự do) — ghi thẳng DB, bỏ qua validate Select.
        frappe.db.set_value(fx.DT_NOTICE, known, "recall_level", "Cấp II")
        frappe.db.set_value(fx.DT_NOTICE, odd, "recall_level", "Theo công văn 123")
        frappe.db.set_value(fx.DT_NOTICE, std, "recall_level", L.LEVEL_3)
        patch_mod.execute()
        patch_mod.execute()  # idempotent
        self.assertEqual(frappe.db.get_value(fx.DT_NOTICE, known, "recall_level"), L.LEVEL_2)
        self.assertEqual(frappe.db.get_value(fx.DT_NOTICE, std, "recall_level"), L.LEVEL_3)
        level, note = frappe.db.get_value(fx.DT_NOTICE, odd, ["recall_level", "scope_note"])
        self.assertEqual(level, L.OTHER)
        self.assertIn("Lô A", note)
        self.assertEqual(note.count("Theo công văn 123"), 1)


# ═══════════════════════════════════════════════════════════════════════════
# #19 — Bản in E8 qua mẫu chung: DS thiết bị theo khoa + Báo cáo kết quả
# ═══════════════════════════════════════════════════════════════════════════

class TestRecallPrint(_Base):
    def setUp(self) -> None:
        super().setUp()
        from assetcore.tests._helpers.report_templates import ensure_report_templates

        ensure_report_templates("RECALL_AFFECTED_BY_DEPT", "RECALL_RESULT")

    def test_affected_by_department_groups_and_filters(self):
        a1, a2 = self.asset(), self.asset(department=self.dept2)
        n = self.notice()
        svc.match_assets(n)
        out = svc.get_recall_print(n, "RECALL_AFFECTED_BY_DEPT")
        self.assertEqual({r["asset"] for r in out["rows"]}, {a1, a2})
        self.assertIn("DANH SÁCH THIẾT BỊ BỊ ẢNH HƯỞNG", out["html"])
        one = svc.get_recall_print(n, "RECALL_AFFECTED_BY_DEPT", department=self.dept)
        self.assertEqual([r["asset"] for r in one["rows"]], [a1])
        self.assertNotIn(a2, one["html"])

    def test_result_report_has_summary_and_escapes_title(self):
        self.asset()
        n = self.notice(title=f"{fx.PREFIX} <img src=x onerror=alert(1)>")
        svc.match_assets(n)
        out = svc.get_recall_print(n, "RECALL_RESULT")
        self.assertEqual(out["template"]["report_code"], "RECALL_RESULT")
        self.assertIn("BÁO CÁO KẾT QUẢ THỰC HIỆN THU HỒI", out["html"])
        self.assertNotIn("<img src=x", out["html"])
        self.assertEqual(len(out["rows"]), 1)
        self.assertIn("action_status", [c["key"] for c in out["columns"]])

    def test_unknown_report_code_rejected(self):
        n = self.notice()
        with self.assertRaises(ServiceError):
            svc.get_recall_print(n, "INSPECTION_LOG")

    def test_out_of_scope_user_cannot_print(self):
        self.asset()
        n = self.notice()
        svc.match_assets(n)
        outsider = fx.make_user("nobody", ["Corrective User"])
        _USERS.append(outsider)
        frappe.set_user(outsider)
        with self.assertRaises((ServiceError, frappe.PermissionError)):
            svc.get_recall_print(n, "RECALL_RESULT")
