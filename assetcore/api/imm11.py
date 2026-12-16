# Copyright (c) 2026, AssetCore Team
# REST API cho Module IMM-11 — Calibration.
#
# Tier 1 — Presentation only.
# Parse HTTP input → gọi service → format _ok / _err envelope.
# KHÔNG gọi frappe.db.* hay frappe.get_doc trực tiếp.

from __future__ import annotations

import datetime

import frappe

from assetcore.services import imm11 as svc
from assetcore.services.shared import ServiceError
from assetcore.services.shared import rbac
from assetcore.services.shared.scope import apply_vendor_scope, assert_vendor_can_access
from assetcore.utils.api_handler import handle, parse_json
from assetcore.utils.response import _err


# ─── 1. Calibration Schedules ────────────────────────────────────────────────

@frappe.whitelist()
def list_calibration_schedules(filters: str = "{}", page: int = 1, page_size: int = 20) -> dict:
    try:
        f = parse_json(filters, default={}, field_name="filters")
    except ServiceError as e:
        return _err(e.message, e.code, http_status=e.http_status)
    f = apply_vendor_scope(f, "Calibration Schedule")
    return handle(svc.list_schedules, f, page=int(page), page_size=int(page_size))


@frappe.whitelist()
def get_calibration_schedule(name: str) -> dict:
    try:
        assert_vendor_can_access("Calibration Schedule", name)
    except ServiceError as e:
        return _err(e.message, e.code, http_status=e.http_status)
    return handle(svc.get_schedule, name)


@frappe.whitelist()
def create_calibration_schedule(asset: str, calibration_type: str, interval_days: int,
                                 preferred_lab: str = None, next_due_date: str = None) -> dict:
    # AUTH-02 — server-side gate; FE button hiding is not a security control.
    rbac.require("calibration.create")
    return handle(
        svc.create_schedule,
        asset=asset, calibration_type=calibration_type,
        interval_days=int(interval_days),
        preferred_lab=preferred_lab, next_due_date=next_due_date,
    )


@frappe.whitelist()
def update_calibration_schedule(name: str, **kwargs) -> dict:
    rbac.require("calibration.write")
    return handle(svc.update_schedule, name, kwargs)


@frappe.whitelist()
def delete_calibration_schedule(name: str) -> dict:
    rbac.require("calibration.delete")
    return handle(svc.delete_schedule, name)


# ─── 2. Calibration Work Orders ───────────────────────────────────────────────

@frappe.whitelist()
def list_calibrations(filters: str = "{}", mine: int = 0,
                      page: int = 1, page_size: int = 20) -> dict:
    # C-LISTREAD-MINE-CAL (quartet "phiếu-của-tôi" ĐÓNG NỐT sau PM/CM/Incident): tab "Phiếu hiệu
    #   chuẩn của tôi" (MVP-5d) truyền mine=1 → scope technician == session.user (calibration
    #   assignee — KHÔNG assigned_to; mirror IncidentMine dùng reported_by, mỗi domain field RIÊNG).
    #   Inject SAU apply_vendor_scope (vendor-scope vẫn áp trước). mine=0/absent ⇒ filters
    #   byte-identical baseline (web-FE list_calibrations KHÔNG đổi). count==rows giữ: count_with_or
    #   + get_all dùng CÙNG filters dict (đã có technician). Mirror imm08.py:28 / imm09.py:22.
    try:
        f = parse_json(filters, default={}, field_name="filters")
    except ServiceError as e:
        return _err(e.message, e.code, http_status=e.http_status)
    f = apply_vendor_scope(f, "Calibration Record")
    if int(mine or 0):
        f["technician"] = frappe.session.user
    return handle(svc.list_calibrations, f, page=int(page), page_size=int(page_size))


@frappe.whitelist()
def get_calibration(name: str) -> dict:
    try:
        assert_vendor_can_access("Calibration Record", name)
    except ServiceError as e:
        return _err(e.message, e.code, http_status=e.http_status)
    return handle(svc.get_calibration, name)


@frappe.whitelist(methods=["POST"])
def create_calibration(asset: str, calibration_type: str, scheduled_date: str,
                        technician: str, calibration_schedule: str = None,
                        lab_supplier: str = None, is_recalibration: int = 0,
                        reference_standard_serial: str = None,
                        traceability_reference: str = None) -> dict:
    rbac.require("calibration.create")
    return handle(
        svc.create_calibration,
        asset=asset, calibration_type=calibration_type,
        scheduled_date=scheduled_date, technician=technician,
        calibration_schedule=calibration_schedule,
        lab_supplier=lab_supplier,
        is_recalibration=int(is_recalibration),
        reference_standard_serial=reference_standard_serial,
        traceability_reference=traceability_reference,
    )


@frappe.whitelist()
def update_calibration(name: str, **kwargs) -> dict:
    rbac.require("calibration.write")
    # CR-24-WEB: `measurements` (child-diff nhập-đo web) đến dạng list (JSON body) HOẶC
    # JSON-string (form-encoded — mobile_be form_dict oneOf json+form). parse_json idempotent
    # cho list ⇒ chuẩn hoá về list-of-dict trước khi xuống service. parse_json malformed →
    # ServiceError(INVALID_PARAMS) envelope (KHÔNG traceback 500).
    if "measurements" in kwargs:
        kwargs["measurements"] = parse_json(
            kwargs["measurements"], default=[], field_name="measurements")
    return handle(svc.update_calibration, name, kwargs)


@frappe.whitelist(methods=["POST"])
def reschedule_calibration(name: str, new_date: str, reason: str) -> dict:
    """POST /api/method/assetcore.api.imm11.reschedule_calibration — BR-11-19.

    Dời ngày hẹn của phiếu hiệu chuẩn (`Scheduled`/`In Progress`, `docstatus=0`) —
    GIỮ NGUYÊN trạng thái, lý do bắt buộc (≥5 ký tự), sinh ĐÚNG 1 vết audit. Đây là
    đường HỢP LỆ DUY NHẤT để đổi `scheduled_date`: `update_calibration` từ chối tường
    minh khoá đó (BR-11-20).

    KHÔNG `rbac.require`: cap-gate `calibration.write` nằm ở SERVICE
    (`_require_cal_reschedule_cap`) để 403 đi TRONG envelope (HTTP-200) — client hiển
    thị thông báo, KHÔNG bị đá ra đăng nhập; và để đường gọi thẳng service (test/script)
    cũng bị chặn (một đường gate DUY NHẤT — ADR-IMM11-12).

    Args:
        name: mã phiếu `IMM Asset Calibration`.
        new_date: ngày hẹn mới `YYYY-MM-DD` (≥ hôm nay).
        reason: lý do dời lịch (≥ 5 ký tự sau strip).

    Returns:
        Envelope `{success, data{name, old_date, new_date, status}}`; lỗi nghiệp vụ
        (403/404/409/422) đến TRÊN HTTP-200 trong Error envelope.
    """
    return handle(svc.reschedule_calibration, name,
                  new_date=str(new_date or ""), reason=str(reason or ""))


@frappe.whitelist(methods=["POST"])
def submit_calibration(name: str, client_request_id: str = "") -> dict:
    # CR-24-CAL-SUBMIT (op#6): client_request_id optional (mobile write-outbox idempotency;
    # body THẮNG header). Default str="" (KHÔNG None → tránh 417). rbac.require GIỮ.
    rbac.require("calibration.submit")
    return handle(svc.submit_calibration, name,
                  client_request_id=str(client_request_id or ""))


@frappe.whitelist(methods=["POST"])
def add_measurement(name: str, parameter_name: str, unit: str, nominal_value: float,
                     tolerance_positive: float, tolerance_negative: float,
                     measured_value: float = None, client_request_id: str = "") -> dict:
    rbac.require("calibration.write")
    return handle(
        svc.add_measurement, name,
        parameter_name=parameter_name, unit=unit,
        nominal_value=float(nominal_value),
        tolerance_positive=float(tolerance_positive),
        tolerance_negative=float(tolerance_negative),
        measured_value=float(measured_value) if measured_value is not None else None,
        client_request_id=str(client_request_id or ""),
    )


# ─── 3. KPIs ─────────────────────────────────────────────────────────────────

@frappe.whitelist()
def get_calibration_kpis(year: int = None, month: int = None) -> dict:
    now = datetime.date.today()
    return handle(
        svc.get_kpis,
        int(year) if year else now.year,
        int(month) if month else now.month,
    )


@frappe.whitelist()
def get_calibration_dashboard() -> dict:
    return handle(svc.get_dashboard)


@frappe.whitelist()
def get_asset_calibration_history(asset: str, limit: int = 10) -> dict:
    return handle(svc.get_asset_history, asset, int(limit))


# ─── 4. Workflow actions ─────────────────────────────────────────────────────

@frappe.whitelist(methods=["POST"])
def send_to_lab(name: str, sent_date: str = None, lab_supplier: str = None,
                lab_contract_ref: str = None) -> dict:
    rbac.require("cal.send_lab")
    return handle(
        svc.send_to_lab, name,
        sent_date=sent_date, lab_supplier=lab_supplier,
        lab_contract_ref=lab_contract_ref,
    )


@frappe.whitelist(methods=["POST"])
def receive_certificate(name: str, certificate_file: str,
                        certificate_number: str, certificate_date: str,
                        traceability_reference: str = None,
                        reference_standard_serial: str = None) -> dict:
    rbac.require("calibration.write")
    return handle(
        svc.receive_certificate, name,
        certificate_file=certificate_file,
        certificate_number=certificate_number,
        certificate_date=certificate_date,
        traceability_reference=traceability_reference,
        reference_standard_serial=reference_standard_serial,
    )


@frappe.whitelist(methods=["POST"])
def cancel_calibration(name: str, reason: str) -> dict:
    rbac.require("calibration.cancel")
    return handle(svc.cancel_calibration, name, reason)


@frappe.whitelist()
def get_due_calibrations(days: int = 30, limit: int = 50) -> dict:
    return handle(svc.get_due_calibrations, int(days), int(limit))


# ─── 3. Kiểm định (pháp lý) — P1-E2, docs/imm-11/05 §P1-E2 (I-01…I-12) ─────────
# Phân hệ riêng cạnh Hiệu chuẩn (ADR-IMM11-15): chỉ validate + uỷ quyền xuống
# services/inspection.py; không chạm DB. Không có endpoint đặt/gỡ khoá tay
# (khoá chỉ đổi theo kết quả kiểm định + cấu hình — ADR-IMM11-14).
from assetcore.services import inspection as insp_svc  # noqa: E402 — khối E2 thêm sau, giữ nguyên số dòng phía trên (cite OAS)


@frappe.whitelist()
def list_inspections(filters: str = "{}", scope: str = "all",
                     page: int = 1, page_size: int = 20) -> dict:
    """I-01 GET — danh sách phiếu kiểm định (trưởng khoa: chỉ khoa mình)."""
    rbac.require("inspection.read")
    try:
        f = parse_json(filters, default={}, field_name="filters")
    except ServiceError as e:
        return _err(e.message, e.code, http_status=e.http_status)
    return handle(insp_svc.list_inspections, f, scope=str(scope or "all"),
                  page=int(page or 1), page_size=int(page_size or 20))


@frappe.whitelist()
def get_inspection(name: str) -> dict:
    """I-02 GET — chi tiết + allowed_transitions[] (read-gate theo bản ghi ở service)."""
    rbac.require("inspection.read")
    return handle(insp_svc.get_inspection, name)


@frappe.whitelist(methods=["POST"])
def create_inspection(asset: str, inspection_type: str, planned_date: str = "",
                      inspection_org: str = "", linked_repair: str = "") -> dict:
    """I-03 POST — lập phiếu Planned (idempotent theo tài sản + loại chưa xong)."""
    rbac.require("inspection.create")
    return handle(insp_svc.create_inspection, asset=asset, inspection_type=inspection_type,
                  planned_date=planned_date or None, inspection_org=inspection_org or None,
                  linked_repair=linked_repair or None)


@frappe.whitelist(methods=["POST"])
def update_inspection(name: str, data: str = "{}") -> dict:
    """I-04 POST — sửa trường cho phép khi phiếu còn nháp (``findings`` thay toàn bộ)."""
    rbac.require("inspection.write")
    try:
        d = parse_json(data, default={}, field_name="data")
    except ServiceError as e:
        return _err(e.message, e.code, http_status=e.http_status)
    return handle(insp_svc.update_inspection, name, d)


@frappe.whitelist(methods=["POST"])
def transition_inspection(name: str, action: str, data: str = "{}") -> dict:
    """I-05 POST — action workflow (quyền theo workflow/DocPerm; Xác nhận = submit)."""
    rbac.require("inspection.read")
    try:
        d = parse_json(data, default={}, field_name="data")
    except ServiceError as e:
        return _err(e.message, e.code, http_status=e.http_status)
    return handle(insp_svc.transition_inspection, name, str(action or ""), d)


@frappe.whitelist(methods=["POST"])
def cancel_inspection(name: str, reason: str) -> dict:
    """I-06 POST — huỷ kết quả đã xác nhận (BR-11-30)."""
    rbac.require("inspection.cancel")
    return handle(insp_svc.cancel_inspection, name, str(reason or ""))


@frappe.whitelist()
def get_asset_inspection_status(asset: str) -> dict:
    """I-07 GET — trạng thái kiểm định của 1 tài sản (chi tiết tài sản, mobile)."""
    rbac.require("asset.read")
    try:
        assert_vendor_can_access("AC Asset", asset)
    except ServiceError as e:
        return _err(e.message, e.code, http_status=e.http_status)
    return handle(insp_svc.get_asset_inspection_status, asset)


@frappe.whitelist()
def list_regulations() -> dict:
    """I-08 GET — danh mục phải kiểm định + cờ is_effective hôm nay."""
    rbac.require("inspection.read")
    return handle(insp_svc.list_regulations)


@frappe.whitelist(methods=["POST"])
def save_regulation(data: str = "{}") -> dict:
    """I-09 POST — tạo/sửa danh mục + lộ trình (chỉ Inspection Manager — DocPerm ghi)."""
    rbac.require("inspection.write")
    try:
        d = parse_json(data, default={}, field_name="data")
    except ServiceError as e:
        return _err(e.message, e.code, http_status=e.http_status)
    return handle(insp_svc.save_regulation, d)


@frappe.whitelist()
def get_inspection_plan(year: int, department: str = "", regulation: str = "") -> dict:
    """I-10 GET — báo cáo "Kế hoạch kiểm định năm"."""
    rbac.require("inspection.read")
    return handle(insp_svc.get_inspection_plan, year=int(year),
                  department=department or None, regulation=regulation or None)


@frappe.whitelist()
def get_roadmap_progress(as_of: str = "", department: str = "") -> dict:
    """I-11 GET — báo cáo "Tiến độ lộ trình TT 24/2026"."""
    rbac.require("inspection.read")
    return handle(insp_svc.get_roadmap_progress, as_of=as_of or None,
                  department=department or None)


@frappe.whitelist()
def get_inspection_kpis() -> dict:
    """I-12 GET — thẻ dashboard kiểm định."""
    rbac.require("inspection.read")
    return handle(insp_svc.get_inspection_kpis)


@frappe.whitelist()
def get_inspection_log_print(asset: str) -> dict:
    """I-13 GET — #19 bản in "Sổ theo dõi kiểm định" của 1 thiết bị (html + cột/dòng xuất tệp)."""
    rbac.require("inspection.read")
    try:
        assert_vendor_can_access("AC Asset", asset)
    except ServiceError as e:
        return _err(e.message, e.code, http_status=e.http_status)
    return handle(insp_svc.get_inspection_log_print, asset)
