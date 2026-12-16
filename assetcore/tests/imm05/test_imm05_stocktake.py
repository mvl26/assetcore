# Copyright (c) 2026, AssetCore Team
"""IMM-05 §P1-E3 — kiểm kê thiết bị, hồ sơ tài sản bị mất, BC-15 (TC-IMM05-E3-01…26).

Nguồn: docs/imm-05/07_Testing_QA.md §P1-E3; BR-05-E3-01…25, BR-05-BC15-01…08;
COO §4.8 (5 tiêu chí nghiệm thu) và §6.8 dòng 4–5 (BC-15).

Run: bench --site <site> run-tests --app assetcore \
        --module assetcore.tests.imm05.test_imm05_stocktake
"""
from __future__ import annotations

import io
import json
import os
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, nowdate

from assetcore.services import imm05_public_asset as bc15
from assetcore.services import imm05_stocktake as svc
from assetcore.services.shared import ServiceError
from assetcore.tests._helpers.e3_stocktake import (
    DT_LINE,
    DT_LOSS,
    DT_STK,
    PHOTO,
    StocktakeFixture,
    uid,
)
from assetcore.tests._helpers.paths import DOCTYPE_DIR, FIXTURES_DIR
from assetcore.utils.messages import MSG

A = svc.STKAction
L = svc.ALCAction


# ═════════════════════════════════════════════════════════════════════════════
# COO §4.8 — 5 tiêu chí nghiệm thu
# ═════════════════════════════════════════════════════════════════════════════

class TestAcceptance(StocktakeFixture):

    def test_tc01_open_snapshots_book_lines(self) -> None:
        """AC-1: khoa Hồi sức 40 thiết bị trên sổ ⇒ mở phiên toàn viện có 40 dòng + giá trị sổ."""
        icu = self.dept("Hồi sức")
        assets = self.assets(40, icu, accumulated_depreciation=20_000_000,
                             current_book_value=80_000_000)
        frappe.db.set_value("AC Asset", assets[0], "lifecycle_status", "Decommissioned")
        with self.ignore_site_open_stocktakes():
            stk = self.open_stocktake()  # toàn viện
        lines = frappe.get_all(DT_LINE, filters={"stocktake": stk, "book_department": icu},
                               fields=["asset", "book_value", "book_accumulated_wear",
                                       "book_residual_value", "scan_status"])
        self.assertEqual(len(lines), 39)  # thiết bị Decommissioned không vào sổ kiểm kê
        self.assertNotIn(assets[0], {r.asset for r in lines})
        r = lines[0]
        self.assertEqual((r.book_value, r.book_accumulated_wear, r.book_residual_value),
                         (100_000_000, 20_000_000, 80_000_000))
        self.assertEqual(r.scan_status, "Chưa kiểm")
        doc = frappe.get_doc(DT_STK, stk)
        self.assertGreaterEqual(doc.book_count, 39)
        self.assertEqual(doc.accounting_regime, "TT 24/2024/TT-BTC (hành chính, sự nghiệp)")
        self.assertTrue(doc.report_template)

    def test_tc01b_scope_by_department(self) -> None:
        icu, er = self.dept("Hồi sức"), self.dept("Cấp cứu")
        self.assets(3, icu)
        self.assets(2, er)
        stk = self.open_stocktake([icu])
        self.assertEqual(frappe.db.count(DT_LINE, {"stocktake": stk}), 3)

    def test_tc02_mislocated_creates_internal_transfer(self) -> None:
        """AC-2: thiết bị khoa A quét ở khoa B ⇒ Sai vị trí; «Cập nhật vị trí» ⇒ Asset Transfer."""
        a_dep, b_dep = self.dept("A"), self.dept("B")
        asset = self.asset(a_dep)
        stk = self.open_stocktake([a_dep])
        res = svc.scan_asset(stk, self.token(asset), department=b_dep, condition="Tốt")
        self.assertEqual(res["line"]["discrepancy_type"], "Sai vị trí")
        out = svc.resolve_line(res["line"]["name"], svc.Resolution.UPDATE_LOCATION)
        self.assertEqual(out["ref_doctype"], "Asset Transfer")
        tr = frappe.get_doc("Asset Transfer", out["ref"])
        self.assertEqual((tr.transfer_type, tr.from_department, tr.to_department, tr.asset),
                         ("Internal", a_dep, b_dep, asset))

    def test_tc03_close_blocked_lists_unchecked(self) -> None:
        """AC-3: còn 3 dòng Chưa kiểm ⇒ đóng phiên bị chặn và liệt kê 3 thiết bị."""
        dep = self.dept()
        assets = self.assets(3, dep)
        stk = self.open_stocktake([dep])
        svc.transition_stocktake(stk, A.END_SCAN)
        frappe.db.set_value(DT_STK, stk, "minutes_file", "/files/_e3_bb.pdf")
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_stocktake(stk, A.CLOSE)
        self.assertMsg(ctx, MSG.IMM05_STK_UNCHECKED_LINES)
        for a in assets:
            self.assertIn(a, ctx.exception.message)
        self.assertEqual(frappe.db.get_value(DT_STK, stk, "workflow_state"), "Reconciling")

    def test_tc04_missing_creates_loss_case_without_writeoff(self) -> None:
        """AC-4: dòng Thiếu chọn «Lập hồ sơ thiếu mất» ⇒ Loss Case hạn 30 ngày, chưa ghi giảm."""
        dep = self.dept()
        asset = self.asset(dep)
        stk = self.open_stocktake([dep])
        svc.transition_stocktake(stk, A.END_SCAN)
        svc.mark_unchecked_missing(stk)
        ln = self.line(stk, asset)
        self.assertEqual((ln.scan_status, ln.discrepancy_type), ("Không tìm thấy", "Thiếu"))
        out = svc.resolve_line(ln.name, svc.Resolution.LOSS_CASE)
        case = frappe.get_doc(DT_LOSS, out["ref"])
        self.assertEqual(getdate(case.investigation_deadline),
                         getdate(add_days(case.discovered_date, 30)))
        self.assertEqual(case.workflow_state or "Draft", "Draft")
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "lifecycle_status"), "Active")

    def test_tc05_unknown_qr_requires_surplus_photo(self) -> None:
        """AC-5: mã QR không thuộc tài sản nào ⇒ nhập dòng Thừa, ảnh bắt buộc."""
        dep = self.dept()
        self.asset(dep)
        stk = self.open_stocktake([dep])
        res = svc.scan_asset(stk, f"https://bv.vn/assetcore/a/khongco{uid()}", department=dep)
        self.assertEqual((res["result"], res["can_record_surplus"]), ("not_found", 1))
        with self.assertRaises(ServiceError) as ctx:
            svc.record_surplus(stk, {"surplus_description": "Monitor lạ", "department": dep})
        self.assertMsg(ctx, MSG.IMM05_STK_SURPLUS_PHOTO_REQUIRED)
        line = svc.record_surplus(stk, {"surplus_description": "Monitor Philips MX450",
                                        "serial": "PH-1", "photo": PHOTO, "department": dep})
        self.assertEqual((line["line"]["scan_status"], line["line"]["discrepancy_type"]),
                         ("Thừa", "Thừa"))


# ═════════════════════════════════════════════════════════════════════════════
# Quét song song, chênh lệch, phạm vi
# ═════════════════════════════════════════════════════════════════════════════

class TestScan(StocktakeFixture):

    def test_tc06_duplicate_scan_updates_same_line(self) -> None:
        dep = self.dept()
        asset = self.asset(dep)
        stk = self.open_stocktake([dep])
        svc.scan_asset(stk, self.token(asset), department=dep)
        res = svc.scan_asset(stk, asset, department=dep, method="Nhập tay")
        self.assertEqual(res["duplicate"], 1)
        self.assertEqual(frappe.db.count(DT_LINE, {"stocktake": stk}), 1)
        ln = self.line(stk, asset)
        self.assertEqual((ln.scan_count, ln.scan_method), (2, "Nhập tay"))
        self.assertEqual(frappe.db.count("Asset Lifecycle Event", {
            "asset": asset, "event_type": "stocktake_found", "root_record": stk}), 1)

    def test_tc07_wrong_condition(self) -> None:
        """BR-05-E3-09: thiết bị Active nhưng thực tế Hỏng ⇒ Sai tình trạng."""
        dep = self.dept()
        asset = self.asset(dep)
        stk = self.open_stocktake([dep])
        res = svc.scan_asset(stk, asset, department=dep, condition="Hỏng")
        self.assertEqual(res["line"]["discrepancy_type"], "Sai tình trạng")
        with self.assertRaises(ServiceError) as ctx:
            svc.resolve_line(res["line"]["name"], svc.Resolution.UPDATE_CONDITION)
        self.assertMsg(ctx, MSG.IMM05_STK_RESOLUTION_NOTE_REQUIRED)
        with self.assertRaises(ServiceError) as ctx:
            svc.resolve_line(res["line"]["name"], svc.Resolution.LOSS_CASE)
        self.assertMsg(ctx, MSG.IMM05_STK_RESOLUTION_INVALID)
        out = svc.resolve_line(res["line"]["name"], svc.Resolution.UPDATE_CONDITION,
                               note="Đã báo hỏng qua IMM-12")
        self.assertEqual(out["line"]["resolution"], "Cập nhật tình trạng")
        # #27: «Cập nhật tình trạng» đổi trạng thái tài sản qua transition_asset_status (có vết).
        self.assertEqual((out["ref_doctype"], out["ref"]), ("AC Asset", asset))
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
                         "Out of Service")
        self.assertTrue(frappe.db.exists("Asset Lifecycle Event", {
            "asset": asset, "from_status": "Active", "to_status": "Out of Service"}))
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "ref_name": stk, "event_type": "stocktake_line_resolved"}))

    def test_tc07b_condition_good_reactivates_asset(self) -> None:
        """#27: thiết bị sổ ghi Ngừng sử dụng nhưng thực tế Tốt ⇒ về Đang hoạt động."""
        dep = self.dept()
        asset = self.asset(dep, lifecycle_status="Out of Service")
        stk = self.open_stocktake([dep])
        res = svc.scan_asset(stk, asset, department=dep, condition="Tốt")
        self.assertEqual(res["line"]["discrepancy_type"], "Sai tình trạng")
        svc.resolve_line(res["line"]["name"], svc.Resolution.UPDATE_CONDITION,
                         note="Đã sửa xong, đang dùng tại khoa")
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "lifecycle_status"), "Active")

    def test_tc07c_condition_transition_not_allowed(self) -> None:
        """#27: bước chuyển vòng đời không hợp lệ ⇒ báo lỗi nghiệp vụ, dòng chưa được xử lý."""
        dep = self.dept()
        asset = self.asset(dep, lifecycle_status="Draft")
        stk = self.open_stocktake([dep])
        res = svc.scan_asset(stk, asset, department=dep, condition="Tốt")
        self.assertEqual(res["line"]["discrepancy_type"], "Sai tình trạng")
        with self.assertRaises(ServiceError) as ctx:
            svc.resolve_line(res["line"]["name"], svc.Resolution.UPDATE_CONDITION,
                             note="Thiết bị đang chạy tốt")
        self.assertMsg(ctx, MSG.IMM05_STK_CONDITION_STATUS_INVALID)
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "lifecycle_status"), "Draft")
        self.assertFalse(frappe.db.get_value(DT_LINE, res["line"]["name"], "resolution"))

    def test_tc07d_condition_target_status_pure(self) -> None:
        f = svc.condition_target_status
        self.assertEqual(f("Hỏng"), "Out of Service")
        self.assertEqual(f("Tốt"), "Active")
        self.assertEqual(f("Hoạt động nhưng cần sửa"), "Active")
        self.assertEqual(f("Chờ thanh lý"), "Out of Service")
        self.assertIsNone(f("Hỏng", "Active"))          # không thuộc tập chấp nhận được
        self.assertIsNone(f("Hỏng", "Under Repair"))    # chỉ vào qua phiếu sửa chữa
        self.assertIsNone(f("Không rõ"))

    def test_tc08_scope_overlap_blocked(self) -> None:
        dep = self.dept()
        self.asset(dep)
        self.open_stocktake([dep])
        other = self.stocktake([dep])
        svc.transition_stocktake(other, A.APPROVE)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_stocktake(other, A.START)
        self.assertMsg(ctx, MSG.IMM05_STK_SCOPE_OVERLAP)

    def test_tc09_out_of_scope_and_not_open(self) -> None:
        a_dep, b_dep = self.dept("A"), self.dept("B")
        self.asset(a_dep)
        outsider = self.asset(b_dep)
        stk = self.open_stocktake([a_dep])
        with self.assertRaises(ServiceError) as ctx:
            svc.scan_asset(stk, outsider, department=a_dep)
        self.assertMsg(ctx, MSG.IMM05_STK_ASSET_OUT_OF_SCOPE)
        draft = self.stocktake([b_dep])
        with self.assertRaises(ServiceError) as ctx:
            svc.scan_asset(draft, outsider)
        self.assertMsg(ctx, MSG.IMM05_STK_NOT_OPEN)

    def test_tc10_mark_missing_only_when_reconciling(self) -> None:
        dep = self.dept()
        asset = self.asset(dep)
        stk = self.open_stocktake([dep])
        with self.assertRaises(ServiceError) as ctx:
            svc.mark_unchecked_missing(stk)
        self.assertMsg(ctx, MSG.IMM05_STK_ACTION_INVALID)
        svc.transition_stocktake(stk, A.END_SCAN)
        self.assertEqual(svc.mark_unchecked_missing(stk)["marked"], 1)
        self.assertTrue(frappe.db.exists("Asset Lifecycle Event", {
            "asset": asset, "event_type": "stocktake_missing", "root_record": stk}))

    def test_tc11_found_later_by_rescan_in_reconciling(self) -> None:
        dep = self.dept()
        asset = self.asset(dep)
        stk = self.open_stocktake([dep])
        svc.transition_stocktake(stk, A.END_SCAN)
        svc.mark_unchecked_missing(stk)
        res = svc.scan_asset(stk, asset, department=dep, condition="Tốt")
        self.assertEqual((res["line"]["scan_status"], res["line"]["discrepancy_type"]),
                         ("Có", "Không"))

    def test_tc12_normalize_code(self) -> None:
        self.assertEqual(svc.normalize_code(" https://x.vn/assetcore/a/AbC_-9?x=1 "), "AbC_-9")
        self.assertEqual(svc.normalize_code("/a/tok123/"), "tok123")
        self.assertEqual(svc.normalize_code("TS-0001"), "TS-0001")

    def test_tc13_compute_discrepancy_pure(self) -> None:
        f = svc.compute_discrepancy
        self.assertEqual(f({"scan_status": "Chưa kiểm"}), ("Không", 0))
        self.assertEqual(f({"scan_status": "Có", "book_department": "A", "actual_department": "A",
                            "actual_condition": "Tốt", "book_lifecycle_status": "Active"}),
                         ("Không", 0))
        self.assertEqual(f({"scan_status": "Có", "book_department": "A", "actual_department": "B",
                            "actual_condition": "Hỏng", "book_lifecycle_status": "Active"}),
                         ("Sai vị trí", 1))

    def test_tc14_transfer_warning_during_open_stocktake(self) -> None:
        """BR-05-E3-05: điều chuyển thiết bị đang kiểm kê ⇒ cảnh báo, không chặn."""
        a_dep, b_dep = self.dept("A"), self.dept("B")
        asset = self.asset(a_dep)
        stk = self.open_stocktake([a_dep])
        frappe.message_log = []
        tr = frappe.get_doc({"doctype": "Asset Transfer", "asset": asset,
                             "transfer_date": nowdate(), "transfer_type": "Internal",
                             "to_department": b_dep, "reason": "test E3"})
        tr.insert(ignore_permissions=True)
        msgs = " ".join(json.loads(m).get("message", "") if isinstance(m, str) else
                        str(m.get("message", "")) for m in frappe.message_log)
        self.assertIn(stk, msgs)
        self.assertTrue(frappe.db.exists("Asset Transfer", tr.name))


# ═════════════════════════════════════════════════════════════════════════════
# Đóng phiên, xử lý thừa, kế toán, biên bản
# ═════════════════════════════════════════════════════════════════════════════

class TestCloseAndMinutes(StocktakeFixture):

    def _ready(self):
        dep, dep2 = self.dept("A"), self.dept("B")
        found, missing, moved = self.asset(dep), self.asset(dep), self.asset(dep)
        stk = self.open_stocktake([dep])
        svc.scan_asset(stk, found, department=dep, condition="Tốt")
        mv = svc.scan_asset(stk, moved, department=dep2, condition="Tốt")
        sur = svc.record_surplus(stk, {"surplus_description": "Bơm tiêm điện lạ",
                                       "photo": PHOTO, "department": dep})
        svc.transition_stocktake(stk, A.END_SCAN)
        svc.mark_unchecked_missing(stk)
        return stk, dep, found, missing, moved, mv["line"]["name"], sur["line"]["name"]

    def test_tc15_close_requires_resolutions_and_minutes(self) -> None:
        stk, dep, _f, missing, _m, mv_line, sur_line = self._ready()
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_stocktake(stk, A.CLOSE)
        self.assertMsg(ctx, MSG.IMM05_STK_UNRESOLVED_LINES)
        svc.resolve_line(mv_line, svc.Resolution.UPDATE_LOCATION)
        svc.resolve_line(self.line(stk, missing).name, svc.Resolution.FOUND_LATER,
                         note="Tìm thấy ở kho")
        res = svc.resolve_line(sur_line, svc.Resolution.RECORD_ASSET,
                               payload={"asset_category": self.category(),
                                        "asset_name": "Bơm tiêm điện ghi tăng"})
        new_asset = frappe.get_doc("AC Asset", res["ref"])
        self.assertEqual((new_asset.lifecycle_status, new_asset.department), ("Draft", dep))
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_stocktake(stk, A.CLOSE)
        self.assertMsg(ctx, MSG.IMM05_STK_MINUTES_REQUIRED)
        svc.update_stocktake(stk, {"minutes_file": "/files/_e3_bien_ban.pdf"})
        out = svc.transition_stocktake(stk, A.CLOSE)
        self.assertEqual((out["workflow_state"], out["docstatus"]), ("Closed", 1))
        doc = frappe.get_doc(DT_STK, stk)
        self.assertEqual((doc.book_count, doc.found_count, doc.surplus_count), (3, 3, 1))
        self.assertEqual(doc.location_rate, 100)
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "ref_name": stk, "event_type": "stocktake_closed"}))

    def test_tc16_accountant_approval(self) -> None:
        stk, _dep, _f, missing, _m, _mv, sur_line = self._ready()
        svc.resolve_line(sur_line, svc.Resolution.RECORD_ASSET,
                         payload={"asset_category": self.category(), "asset_name": "Máy lạ"})
        user = self._user("Stocktake Manager")
        frappe.set_user(user)
        try:
            with self.assertRaises(ServiceError) as ctx:
                svc.approve_line_adjustment(sur_line)
            self.assertMsg(ctx, MSG.IMM05_STK_ACCOUNTANT_ONLY)
        finally:
            frappe.set_user("Administrator")
        out = svc.approve_line_adjustment(sur_line)
        self.assertEqual(out["line"]["accounting_approved"], 1)
        self.assertIsNone(out["posting"], "chưa có nguyên giá ⇒ không ghi hàng đợi bút toán")
        with self.assertRaises(ServiceError) as ctx:
            svc.approve_line_adjustment(self.line(stk, missing).name)
        self.assertMsg(ctx, MSG.IMM05_STK_ADJUSTMENT_NOT_APPLICABLE)

    def test_tc16b_approved_surplus_enqueues_increase_posting(self) -> None:
        """P1-E5: dòng thừa «Ghi tăng tài sản» có nguyên giá ⇒ duyệt xong có hàng đợi bút toán."""
        _stk, _dep, _f, _missing, _m, _mv, sur_line = self._ready()
        res = svc.resolve_line(sur_line, svc.Resolution.RECORD_ASSET,
                               payload={"asset_category": self.category(), "asset_name": "Máy lạ",
                                        "gross_purchase_amount": 25_000_000})
        out = svc.approve_line_adjustment(sur_line)
        row = frappe.db.get_value("IMM Accounting Posting", out["posting"],
                                  ["event_type", "source_doctype", "source_name", "amount"],
                                  as_dict=True)
        self.assertEqual((row.event_type, row.source_doctype, row.source_name, row.amount),
                         ("Điều chỉnh kiểm kê", "AC Asset", res["ref"], 25_000_000))

    def test_tc17_minutes_template_by_regime(self) -> None:
        """COO §11.5 / Q7: mẫu biên bản theo chế độ kế toán của hồ sơ bệnh viện."""
        dep = self.dept()
        self.asset(dep)
        stk = self.open_stocktake([dep])
        out = svc.get_minutes(stk)
        self.assertEqual(out["template"]["form_no"], "C53-HD")
        self.assertIn("BIÊN BẢN KIỂM KÊ", out["html"])
        self.assertEqual(out["totals"]["book_qty"], 1)
        frappe.db.set_single_value("IMM Hospital Profile", "accounting_regime",
                                   "TT 99/2025/TT-BTC (doanh nghiệp)")
        frappe.cache.delete_value("ac_hospital_profile")
        dep2 = self.dept()
        self.asset(dep2)
        stk2 = self.open_stocktake([dep2])
        self.assertEqual(svc.get_minutes(stk2)["template"]["form_no"], "05-TSCĐ")

    def test_tc18_export_discrepancies_xlsx(self) -> None:
        from openpyxl import load_workbook

        stk, *_ = self._ready()
        name, content = svc.export_discrepancies(stk)
        self.assertTrue(name.endswith(".xlsx"))
        ws = load_workbook(io.BytesIO(content)).active
        self.assertEqual(ws.cell(1, 1).value, "Mã tài sản")
        self.assertGreaterEqual(ws.max_row, 4)  # tiêu đề + thiếu + sai vị trí + thừa

    def _user(self, *roles: str) -> str:
        email = f"e3.{uid()}@test.local"
        user = frappe.get_doc({"doctype": "User", "email": email, "first_name": "E3",
                               "send_welcome_email": 0, "user_type": "System User"})
        for r in roles + ("AssetCore System User",):
            user.append("roles", {"role": r})
        user.insert(ignore_permissions=True)
        return email

    def test_tc19_stocktake_user_scans_but_cannot_transition(self) -> None:
        dep = self.dept()
        asset = self.asset(dep)
        stk = self.open_stocktake([dep])
        frappe.set_user(self._user("Stocktake User"))
        try:
            res = svc.scan_asset(stk, asset, department=dep)
            self.assertEqual(res["result"], "found")
            with self.assertRaises(frappe.PermissionError):
                svc.transition_stocktake(stk, A.END_SCAN)
            data = svc.get_stocktake(stk)
            self.assertEqual((data["can_scan"], data["allowed_transitions"]), (1, []))
        finally:
            frappe.set_user("Administrator")

    def test_tc20_profile_incomplete_blocks(self) -> None:
        from assetcore.tests._helpers.e5_norm import set_profile

        set_profile(public=True, complete=False)
        with self.assertRaises(ServiceError) as ctx:
            self.stocktake()
        self.assertMsg(ctx, MSG.IMM00_HOSPITAL_PROFILE_INCOMPLETE)


# ═════════════════════════════════════════════════════════════════════════════
# Hồ sơ tài sản bị mất (BR-05-E3-22/23)
# ═════════════════════════════════════════════════════════════════════════════

class TestLossCase(StocktakeFixture):

    def _case(self):
        dep = self.dept()
        asset = self.asset(dep)
        stk = self.open_stocktake([dep])
        svc.transition_stocktake(stk, A.END_SCAN)
        svc.mark_unchecked_missing(stk)
        ln = self.line(stk, asset)
        return stk, asset, ln.name, svc.resolve_line(ln.name, svc.Resolution.LOSS_CASE)["ref"]

    def test_tc21_full_workflow_writes_off_asset(self) -> None:
        _stk, asset, _ln, case = self._case()
        svc.transition_loss_case(case, L.INVESTIGATE)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_loss_case(case, L.SUBMIT)
        self.assertMsg(ctx, MSG.IMM05_ALC_SUBMIT_INCOMPLETE)
        svc.update_loss_case(case, {"cause": "Không xác định được", "authority_level":
                                    "Đơn vị tự quyết", "proposal_form_file": "/files/_e3_dn.pdf",
                                    "responsible_persons": [{"person_name": "Nguyễn Văn A",
                                                             "liability_amount": 5_000_000}]})
        svc.transition_loss_case(case, L.SUBMIT)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_loss_case(case, L.DECIDE)
        self.assertMsg(ctx, MSG.IMM05_ALC_DECISION_REQUIRED)
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "lifecycle_status"), "Active")
        svc.update_loss_case(case, {"decision_no": "QĐ-01", "decision_date": nowdate(),
                                    "decision_file": "/files/_e3_qd.pdf"})
        out = svc.transition_loss_case(case, L.DECIDE)
        self.assertEqual((out["workflow_state"], out["docstatus"]), ("Decided", 1))
        doc = frappe.get_doc(DT_LOSS, case)
        self.assertEqual(getdate(doc.writeoff_deadline), getdate(add_days(nowdate(), 30)))
        self.assertEqual(doc.compensation_amount, 5_000_000)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_loss_case(case, L.WRITE_OFF)
        self.assertMsg(ctx, MSG.IMM05_ALC_WRITEOFF_DATE_INVALID)
        svc.update_loss_case(case, {"book_writeoff_date": nowdate()})
        frappe.db.set_value("AC Asset", asset, "gross_purchase_amount", 50_000_000)
        svc.transition_loss_case(case, L.WRITE_OFF)
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
                         "Decommissioned")
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "out_of_service_reason"), "Mất")
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "ref_name": case, "event_type": "loss_case_written_off"}))
        # COO §11.2c: ghi giảm ⇒ hàng đợi bút toán «Điều chỉnh kiểm kê» theo nguyên giá sổ.
        posting = frappe.db.get_value("IMM Accounting Posting", {
            "source_doctype": DT_LOSS, "source_name": case}, ["event_type", "amount"], as_dict=True)
        self.assertEqual((posting.event_type, posting.amount), ("Điều chỉnh kiểm kê", 50_000_000))

    def test_tc22_found_marks_source_line(self) -> None:
        stk, _asset, ln, case = self._case()
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_loss_case(case, L.FOUND)
        self.assertMsg(ctx, MSG.IMM05_ALC_FOUND_NOTE_REQUIRED)
        svc.update_loss_case(case, {"found_note": "Thiết bị ở kho tầng hầm"})
        svc.transition_loss_case(case, L.FOUND)
        line = frappe.get_doc(DT_LINE, ln)
        self.assertEqual((line.scan_status, line.resolution), ("Có", "Tìm thấy sau"))
        self.assertIsNone(svc.unresolved_lines(stk) or None)

    def test_tc23_duplicate_open_case_blocked(self) -> None:
        _stk, asset, _ln, case = self._case()
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({"doctype": DT_LOSS, "asset": asset,
                            "discovered_date": nowdate()}).insert(ignore_permissions=True)

    def test_tc24_daily_reminders_marks(self) -> None:
        _stk, _asset, _ln, case = self._case()
        frappe.db.set_value(DT_LOSS, case, "discovered_date", add_days(nowdate(), -21))
        r1 = svc.daily_stocktake_jobs()
        self.assertGreaterEqual(r1["loss_reminders"], 1)
        self.assertEqual(frappe.db.get_value(DT_LOSS, case, "last_reminder_mark"), 20)
        svc.daily_stocktake_jobs()
        self.assertEqual(frappe.db.get_value(DT_LOSS, case, "last_reminder_mark"), 20)
        frappe.db.set_value(DT_LOSS, case, "discovered_date", add_days(nowdate(), -31))
        svc.daily_stocktake_jobs()
        self.assertEqual(frappe.db.get_value(DT_LOSS, case, "last_reminder_mark"), 30)
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "ref_name": case, "event_type": "loss_case_overdue"}))

    def _decided_case(self) -> str:
        _stk, _asset, _ln, case = self._case()
        svc.transition_loss_case(case, L.INVESTIGATE)
        svc.update_loss_case(case, {"cause": "Không xác định được", "authority_level":
                                    "Đơn vị tự quyết", "proposal_form_file": "/files/_e3_dn.pdf",
                                    "responsible_persons": [{"person_name": "Nguyễn Văn B",
                                                             "liability_amount": 1_000_000}]})
        svc.transition_loss_case(case, L.SUBMIT)
        svc.update_loss_case(case, {"decision_no": "QĐ-02", "decision_date": nowdate(),
                                    "decision_file": "/files/_e3_qd.pdf"})
        svc.transition_loss_case(case, L.DECIDE)
        return case

    def test_tc24b_writeoff_reminders_before_deadline(self) -> None:
        """#27: nhắc TRƯỚC hạn ghi giảm sổ (mốc tính từ ngày quyết định), mỗi mốc một lần."""
        case = self._decided_case()
        self.assertEqual(svc.remind_writeoff_deadlines(), 0)  # ngày 0: chưa tới mốc nào
        frappe.db.set_value(DT_LOSS, case, {"decision_date": add_days(nowdate(), -21),
                                            "writeoff_deadline": add_days(nowdate(), 9)})
        self.dispatch.reset_mock()
        with mock.patch.object(svc, "_role_users", return_value=["Administrator"]):
            out = svc.daily_stocktake_jobs()
        self.assertGreaterEqual(out["writeoff_reminders"], 1)
        self.assertEqual(frappe.db.get_value(DT_LOSS, case, "writeoff_reminder_mark"), 20)
        subjects = [c.args[1] for c in self.dispatch.call_args_list]
        self.assertTrue(any(s.startswith("Nhắc hạn ghi giảm") for s in subjects), subjects)
        self.assertFalse(frappe.db.exists("IMM Audit Trail", {
            "ref_name": case, "event_type": "loss_case_overdue"}))
        svc.remind_writeoff_deadlines()  # chạy lại cùng ngày ⇒ không nhắc lặp
        self.assertEqual(frappe.db.get_value(DT_LOSS, case, "writeoff_reminder_mark"), 20)
        frappe.db.set_value(DT_LOSS, case, {"decision_date": add_days(nowdate(), -32),
                                            "writeoff_deadline": add_days(nowdate(), -2)})
        svc.remind_writeoff_deadlines()
        self.assertEqual(frappe.db.get_value(DT_LOSS, case, "writeoff_reminder_mark"), 31)
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "ref_name": case, "event_type": "loss_case_overdue"}))

    def test_tc24c_written_off_case_not_reminded(self) -> None:
        case = self._decided_case()
        svc.update_loss_case(case, {"book_writeoff_date": nowdate()})
        svc.transition_loss_case(case, L.WRITE_OFF)
        frappe.db.set_value(DT_LOSS, case, "decision_date", add_days(nowdate(), -25))
        svc.remind_writeoff_deadlines()
        self.assertEqual(frappe.db.get_value(DT_LOSS, case, "writeoff_reminder_mark"), 0)


class TestLocationRateKpi(StocktakeFixture):
    """#27 / BR-05-E3-25 — tỷ lệ định vị lên dashboard KPI chung."""

    def _closed_annual(self, year: int, book: int, found: int) -> str:
        name = self.stocktake(stocktake_type="Định kỳ năm", reference_date=f"{year}-12-31",
                              start_date=f"{year}-12-01", end_date=f"{year}-12-31")
        frappe.db.set_value(DT_STK, name, {
            "workflow_state": "Closed", "docstatus": 1, "book_count": book,
            "found_count": found, "missing_count": book - found,
            "location_rate": round(found * 100.0 / book, 2)}, update_modified=False)
        return name

    def test_kpi_uses_latest_closed_annual_stocktake(self) -> None:
        self._closed_annual(2097, 100, 90)
        latest = self._closed_annual(2098, 200, 195)
        k = svc.location_rate_kpi()
        self.assertEqual((k["stocktake"], k["year"], k["book_count"], k["found_count"]),
                         (latest, 2098, 200, 195))
        self.assertAlmostEqual(k["location_rate"], 97.5)

    def test_opsmgr_dashboard_has_location_card(self) -> None:
        from assetcore.api.dashboard import _stocktake_location_kpi

        latest = self._closed_annual(2098, 200, 195)
        card = _stocktake_location_kpi()
        self.assertEqual(card["key"], "stocktake_location_rate")
        self.assertEqual(card["value"], "97,5%")
        self.assertIn("195/200", card["foot_vi"])
        self.assertEqual(card["drill"], {"route": f"/stocktakes/{latest}", "query": {}})

    def test_no_closed_annual_stocktake_shows_dash(self) -> None:
        from assetcore.api.dashboard import _stocktake_location_kpi

        with mock.patch.object(svc.Repo, "closed_annual_stocktakes", return_value=[]):
            self.assertIsNone(svc.location_rate_kpi())
            card = _stocktake_location_kpi()
        self.assertIsNone(card["value"])
        self.assertIsNone(card["drill"])


# ═════════════════════════════════════════════════════════════════════════════
# BC-15 (COO §6.8 dòng 4–5)
# ═════════════════════════════════════════════════════════════════════════════

class TestPublicAssetReport(StocktakeFixture):

    def test_tc25_excludes_third_party_and_exports(self) -> None:
        """§6.8: 1 máy mua NSNN + 1 máy đặt nhà thầu ⇒ báo cáo chỉ có máy mua; Excel đủ cột."""
        from openpyxl import load_workbook

        from assetcore.services.imm03_placed import OWNERSHIP_THIRD_PARTY

        dep = self.dept()
        year = getdate(nowdate()).year
        bought = self.asset(dep, in_service_date=f"{year}-02-01")
        placed = self.asset(dep, in_service_date=f"{year}-02-01")
        if frappe.get_meta("AC Asset").has_field("ownership"):
            frappe.db.set_value("AC Asset", placed, "ownership", OWNERSHIP_THIRD_PARTY)
        rep = bc15.build_report(f"{year}-01-01", f"{year}-12-31", department=dep)
        names = {r["asset"] for r in rep["rows"]}
        self.assertIn(bought, names)
        if frappe.get_meta("AC Asset").has_field("ownership"):
            self.assertNotIn(placed, names)
        self.assertEqual(rep["template"]["form_no"], "BC-15")
        self.assertTrue(any(g["reason"] == "Mua sắm" for g in rep["increases"]))
        fname, content = bc15.export_report(f"{year}-01-01", f"{year}-12-31", department=dep)
        wb = load_workbook(io.BytesIO(content))
        header = [c.value for c in wb.worksheets[0][1]]
        self.assertEqual(header, [c["label"] for c in rep["columns"]])
        self.assertEqual(len(header), 14)
        self.assertIn("Bien dong", wb.sheetnames)
        self.assertTrue(fname.endswith(".xlsx"))

    def test_tc25b_e5_columns_funding_filter_and_summary(self) -> None:
        """Việc #4/#12: một bản BC-15 — cột nguồn vốn, nguồn hình thành, mã CSDL quốc gia lấy
        từ trường E5; lọc theo nguồn vốn; tổng theo nguồn vốn (cả sheet Excel)."""
        from openpyxl import load_workbook

        dep = self.dept()
        year = getdate(nowdate()).year
        a1 = self.asset(dep, in_service_date=f"{year}-02-01")
        a2 = self.asset(dep, in_service_date=f"{year}-03-01")
        frappe.db.set_value("AC Asset", a1, {"funding_source": "NSNN",
                                             "asset_origin": "Mua sắm",
                                             "national_db_code": "CSDL-TEST-001"})
        frappe.db.set_value("AC Asset", a2, {"funding_source": "Xã hội hóa",
                                             "asset_origin": "Tài trợ, viện trợ, tặng cho"})
        rep = bc15.build_report(f"{year}-01-01", f"{year}-12-31", department=dep)
        row1 = next(r for r in rep["rows"] if r["asset"] == a1)
        self.assertEqual((row1["funding_source"], row1["asset_origin"], row1["national_db_code"]),
                         ("NSNN", "Mua sắm", "CSDL-TEST-001"))
        labels = {c["key"]: c["label"] for c in rep["columns"]}
        self.assertEqual(labels["funding_source"], "Nguồn vốn")
        self.assertEqual(labels["asset_origin"], "Nguồn hình thành")
        self.assertIn("national_db_code", labels)
        by_fs = {g["funding_source"]: g["count"] for g in rep["by_funding_source"]}
        self.assertEqual(by_fs, {"NSNN": 1, "Xã hội hóa": 1})
        only = bc15.build_report(f"{year}-01-01", f"{year}-12-31", department=dep,
                                 funding_source="NSNN")
        self.assertEqual([r["asset"] for r in only["rows"]], [a1])
        _f, content = bc15.export_report(f"{year}-01-01", f"{year}-12-31", department=dep)
        self.assertIn("Theo nguon von", load_workbook(io.BytesIO(content)).sheetnames)

    def test_tc25c_deadline_from_profile(self) -> None:
        """Hạn nộp lấy từ ``report_deadlines`` (Q6); chưa khai ⇒ None."""
        year = getdate(nowdate()).year
        rep = bc15.build_report(f"{year}-01-01", f"{year}-12-31", department=self.dept())
        self.assertIsNone(rep["deadline"])
        doc = frappe.get_single("IMM Hospital Profile")
        doc.append("report_deadlines", {"report_code": "BC15_PUBLIC_ASSET",
                                        "report_name": "Kê khai tài sản công", "frequency": "Năm",
                                        "due_month": 1, "due_day": 31, "is_active": 1})
        doc.save(ignore_permissions=True)
        rep = bc15.build_report(f"{year}-01-01", f"{year}-12-31", department=self.dept())
        self.assertEqual(rep["deadline"], f"{year + 1}-01-31")

    def test_tc26_not_public_blocked(self) -> None:
        from assetcore.tests._helpers.e5_norm import set_profile

        set_profile(public=False)
        with self.assertRaises(ServiceError) as ctx:
            bc15.build_report()
        self.assertMsg(ctx, MSG.IMM05_BC15_NOT_PUBLIC)


# ═════════════════════════════════════════════════════════════════════════════
# Guard (không ghi DB) — workflow ⇄ service ⇄ DocPerm (PLAN D2)
# ═════════════════════════════════════════════════════════════════════════════

_WF_FILE = os.path.join(FIXTURES_DIR, "imm_asset_stocktake_workflow.json")
_SPECS = (
    ("IMM-05 Stocktake Workflow", "IMM Asset Stocktake", "imm_asset_stocktake",
     svc.STK_TRANSITIONS, svc.STKState.ALL),
    ("IMM-05 Asset Loss Case Workflow", "IMM Asset Loss Case", "imm_asset_loss_case",
     svc.ALC_TRANSITIONS, svc.ALCState.ALL),
)


class TestStocktakeWorkflowContract(FrappeTestCase):

    @classmethod
    def _docs(cls) -> list[dict]:
        with open(_WF_FILE, encoding="utf-8") as fh:
            return json.load(fh)

    def _wf(self, name: str) -> dict:
        wfs = [d for d in self._docs() if d.get("doctype") == "Workflow" and d["name"] == name]
        self.assertEqual(len(wfs), 1, name)
        return wfs[0]

    def test_transitions_match_service_ssot(self) -> None:
        self.assertEqual(svc.STK_WORKFLOW, _SPECS[0][0])
        self.assertEqual(svc.ALC_WORKFLOW, _SPECS[1][0])
        for name, dt, _folder, ssot, states in _SPECS:
            wf = self._wf(name)
            self.assertEqual(wf["document_type"], dt)
            got: dict[tuple, set] = {}
            for tr in wf["transitions"]:
                got.setdefault((tr["state"], tr["action"], tr["next_state"]), set()).add(
                    tr["allowed"])
            want = {(s, a, n): set(r) for s, edges in ssot.items() for a, n, r in edges}
            self.assertEqual(got, want, name)
            self.assertEqual({s["state"] for s in wf["states"]}, set(states))

    def test_admin_override_on_every_edge(self) -> None:
        for name, *_ in _SPECS:
            edges: dict[tuple, set] = {}
            for tr in self._wf(name)["transitions"]:
                edges.setdefault((tr["state"], tr["action"]), set()).add(tr["allowed"])
            for k, roles in edges.items():
                self.assertTrue({"AssetCore Super Admin", "System Manager"} <= roles, k)

    def test_docperm_covers_transition_roles(self) -> None:
        for name, _dt, folder, *_ in _SPECS:
            with open(os.path.join(DOCTYPE_DIR, folder, f"{folder}.json"), encoding="utf-8") as fh:
                perms = {p["role"]: p for p in json.load(fh)["permissions"]}
            wf = self._wf(name)
            states = {s["state"]: str(s["doc_status"]) for s in wf["states"]}
            for tr in wf["transitions"]:
                p = perms.get(tr["allowed"])
                self.assertIsNotNone(p, f"{tr['allowed']} thiếu DocPerm ({name})")
                self.assertTrue(p.get("write"), tr)
                if states[tr["state"]] == "0" and states[tr["next_state"]] == "1":
                    self.assertTrue(p.get("submit"), f"{tr['allowed']} cần submit: {tr}")
            for s in wf["states"]:
                self.assertIn(s["allow_edit"], perms, s)

    def test_states_and_actions_have_master_records(self) -> None:
        from assetcore import hooks

        docs = self._docs()
        known = {d["name"] for d in docs if d.get("doctype") == "Workflow State"}
        with open(os.path.join(FIXTURES_DIR, "workflow_state.json"), encoding="utf-8") as fh:
            known |= {d["name"] for d in json.load(fh)}
        for fx in hooks.fixtures:
            if fx.get("dt") == "Workflow State":
                known |= set(fx["filters"][0][2])
        actions = {d["name"] for d in docs if d.get("doctype") == "Workflow Action Master"}
        for name, *_ in _SPECS:
            wf = self._wf(name)
            for s in wf["states"]:
                self.assertIn(s["state"], known)
            for tr in wf["transitions"]:
                self.assertIn(tr["action"], actions)

    def test_messages_and_legal_params_registered(self) -> None:
        from assetcore.utils.messages import MESSAGES

        for attr in dir(MSG):
            if attr.startswith(("IMM05_STK_", "IMM05_ALC_", "IMM05_BC15_", "IMM05_RPT_")):
                self.assertIn(getattr(MSG, attr), MESSAGES)
        with open(os.path.join(FIXTURES_DIR, "imm_legal_parameter.json"), encoding="utf-8") as fh:
            codes = {r["param_code"] for r in json.load(fh)}
        for c in ("STOCKTAKE_LOSS_INVESTIGATION_DAYS", "STOCKTAKE_LOSS_WRITEOFF_DAYS",
                  "STOCKTAKE_LOSS_REMINDER_DAYS", "STOCKTAKE_ANNUAL_REMINDER_DATE",
                  "STOCKTAKE_LOSS_WRITEOFF_REMINDER_DAYS"):
            self.assertIn(c, codes)

    def test_report_templates_cover_regimes(self) -> None:
        with open(os.path.join(FIXTURES_DIR, "imm_report_template.json"), encoding="utf-8") as fh:
            rows = json.load(fh)
        regimes = {r["applies_to_regime"] for r in rows if r["report_code"] == "STOCKTAKE_MINUTES"}
        self.assertTrue({"TT 24/2024/TT-BTC (hành chính, sự nghiệp)",
                         "TT 99/2025/TT-BTC (doanh nghiệp)", "Tất cả"} <= regimes)
        for r in rows:
            self.assertTrue(r["legal_reference"] and r["effective_from"] and r["columns"], r)

    def test_security_template_path_and_xlsx_formula(self) -> None:
        """Chặn SSTI qua template_path và chèn công thức Excel trong file xuất."""
        ok = "assetcore/templates/reports/stocktake_minutes_dn.html"
        self.assertEqual(svc.safe_template_path(ok), ok)
        for bad in ("{{ frappe.db.sql('x') }}", "../../etc/passwd.html",
                    "frappe/templates/x.html", "assetcore/templates/reports/../x.html"):
            self.assertEqual(svc.safe_template_path(bad), svc.DEFAULT_MINUTES_TEMPLATE, bad)
        rows = svc.xlsx_safe([["=HYPERLINK(1)", "+1", "-x", "@a", "bình thường", 5, -3]])
        self.assertEqual(rows[0], ["'=HYPERLINK(1)", "'+1", "'-x", "'@a", "bình thường", 5, -3])
