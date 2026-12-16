# Copyright (c) 2026, AssetCore Team
# REST API cho Module IMM-05 — Asset Document Repository.
# Tier 1 — parse HTTP input → gọi services.imm05 → _ok / _err envelope.

from __future__ import annotations

import frappe

from assetcore.services import imm05 as svc
from assetcore.services.shared import ServiceError
from assetcore.services.shared import rbac
from assetcore.utils.api_handler import handle as _handle
from assetcore.utils.api_handler import parse_json as _parse_json
from assetcore.utils.helpers import _err

# AUTH-02 — capability identifiers (Document domain, auto-built in rbac.CAPABILITY_MAP).
_CAP_DOC_CREATE = "document" + ".create"
_CAP_DOC_WRITE  = "document" + ".write"
_CAP_DOC_APPROVE = "doc.approve"


# ─── Documents ───────────────────────────────────────────────────────────────

@frappe.whitelist()
def list_documents(filters: str = "{}", page: int = 1, page_size: int = 20) -> dict:
    try:
        f = _parse_json(filters, field_name="filters")
    except ServiceError as e:
        return _err(e.message, e.code)
    return _handle(svc.list_documents, f, page=int(page), page_size=int(page_size))


@frappe.whitelist()
def get_document(name: str) -> dict:
    return _handle(svc.get_document, name)


@frappe.whitelist()
def create_document(doc_data: str = "{}") -> dict:
    # AUTH-02 — explicit gate; FE button hide is not a security control.
    rbac.require(_CAP_DOC_CREATE)
    try:
        data = _parse_json(doc_data, field_name="doc_data")
    except ServiceError as e:
        return _err(e.message, e.code)
    return _handle(svc.create_document, data)


@frappe.whitelist()
def submit_for_review(name: str) -> dict:
    rbac.require(_CAP_DOC_WRITE)
    return _handle(svc.submit_for_review, name)


@frappe.whitelist()
def update_document(name: str, doc_data: str = "{}") -> dict:
    rbac.require(_CAP_DOC_WRITE)
    try:
        data = _parse_json(doc_data, field_name="doc_data")
    except ServiceError as e:
        return _err(e.message, e.code)
    return _handle(svc.update_document, name, data)


@frappe.whitelist()
def approve_document(name: str) -> dict:
    rbac.require(_CAP_DOC_APPROVE)
    return _handle(svc.approve_document, name)


@frappe.whitelist()
def reject_document(name: str, rejection_reason: str = "") -> dict:
    rbac.require(_CAP_DOC_APPROVE)
    return _handle(svc.reject_document, name, rejection_reason)


@frappe.whitelist()
def archive_document(name: str, reason: str = "") -> dict:
    rbac.require(_CAP_DOC_WRITE)
    return _handle(svc.archive_document, name, reason)


# ─── Asset-centric ────────────────────────────────────────────────────────────

@frappe.whitelist()
def get_asset_documents(asset: str) -> dict:
    return _handle(svc.get_asset_documents, asset)


# ─── Dashboards ───────────────────────────────────────────────────────────────

@frappe.whitelist()
def get_dashboard_stats() -> dict:
    return _handle(svc.get_dashboard_stats)


@frappe.whitelist()
def get_expiring_documents(days: int = 90) -> dict:
    return _handle(svc.get_expiring_documents, int(days))


@frappe.whitelist()
def get_compliance_by_dept() -> dict:
    return _handle(svc.get_compliance_by_dept)


# ─── History ──────────────────────────────────────────────────────────────────

@frappe.whitelist()
def get_document_history(name: str) -> dict:
    return _handle(svc.get_document_history, name)


# ─── Document Requests ────────────────────────────────────────────────────────

@frappe.whitelist()
def create_document_request(
    asset_ref: str,
    doc_type_required: str,
    doc_category: str = "Legal",
    assigned_to: str = "",
    due_date: str = "",
    priority: str = "Medium",
    request_note: str = "",
    source_type: str = "Manual",
) -> dict:
    return _handle(
        svc.create_document_request,
        asset_ref=asset_ref, doc_type_required=doc_type_required,
        doc_category=doc_category, assigned_to=assigned_to or None,
        due_date=due_date or None, priority=priority,
        request_note=request_note, source_type=source_type,
    )


@frappe.whitelist()
def get_document_requests(asset_ref: str = "", status: str = "") -> dict:
    return _handle(svc.get_document_requests, asset_ref, status)


# ─── Exempt ───────────────────────────────────────────────────────────────────

@frappe.whitelist()
def mark_exempt(asset_ref: str, doc_type_detail: str,
                exempt_reason: str, exempt_proof: str) -> dict:
    return _handle(
        svc.mark_exempt,
        asset_ref=asset_ref, doc_type_detail=doc_type_detail,
        exempt_reason=exempt_reason, exempt_proof=exempt_proof,
    )


# ─── P1-E1 — Sổ phân loại TTBYT theo loại A–D (NĐ98, BR-05-32) ───────────────

@frappe.whitelist()
def get_device_class_register(filters: str = "") -> dict:
    """Sổ theo dõi phân loại: nhóm loại × khoa × model, kèm số lưu hành.

    Đọc qua ``frappe.get_list`` ⇒ tự áp quyền + phạm vi dòng của người gọi.
    """
    from assetcore.services import device_class  # noqa: PLC0415

    try:
        f = _parse_json(filters, default={}, field_name="filters")
    except ServiceError as e:
        return _err(e.message, e.code, http_status=e.http_status)
    return _handle(device_class.get_device_class_register, f)


# ═════════════════════════════════════════════════════════════════════════════
# P1-E3 — Kiểm kê thiết bị + hồ sơ tài sản bị mất + BC-15 (docs/imm-05/05 §P1-E3)
# Gate capability nằm ở service (stocktake.* — miền D3 Stocktake); quyền dòng theo DocPerm.
# ═════════════════════════════════════════════════════════════════════════════
from assetcore.services import imm05_public_asset as svc_bc15  # noqa: E402
from assetcore.services import imm05_public_disclosure as svc_disc  # noqa: E402
from assetcore.services import imm05_stocktake as svc_stk  # noqa: E402


def _binary(result: tuple[str, bytes]) -> None:
    filename, content = result
    frappe.local.response.filename = filename
    frappe.local.response.filecontent = content
    frappe.local.response.type = "binary"


def _page_size(value, default: int, cap: int) -> int:
    return max(1, min(int(value or default), cap))


@frappe.whitelist()
def list_stocktakes(filters: str = "", page: int = 1, page_size: int = 20) -> dict:
    """S-01 — danh sách phiên kiểm kê (lọc trạng thái/loại/năm/tìm tên)."""
    return _handle(svc_stk.list_stocktakes, _parse_json(filters, default={}),
                   page=int(page or 1), page_size=_page_size(page_size, 20, 100))


@frappe.whitelist()
def get_stocktake(name: str) -> dict:
    """S-02 — phiên + số tổng hợp + tiến độ theo khoa + allowed_transitions + cờ can_*."""
    return _handle(svc_stk.get_stocktake, name)


@frappe.whitelist(methods=["POST"])
def create_stocktake(payload: str = "") -> dict:
    """S-03 — tạo phiên kiểm kê (Nháp)."""
    return _handle(svc_stk.create_stocktake, _parse_json(payload, default={}))


@frappe.whitelist(methods=["POST"])
def update_stocktake(name: str, payload: str = "") -> dict:
    """S-03 — sửa phiên (sau khi mở quét chỉ còn ghi chú, ngày kết thúc, biên bản)."""
    return _handle(svc_stk.update_stocktake, name, _parse_json(payload, default={}))


@frappe.whitelist(methods=["POST"])
def transition_stocktake(name: str, action: str) -> dict:
    """S-04 — Duyệt kế hoạch / Trả lại / Bắt đầu / Kết thúc quét / Mở lại / Đóng / Huỷ."""
    return _handle(svc_stk.transition_stocktake, name, action)


@frappe.whitelist()
def list_stocktake_lines(stocktake: str, filters: str = "", page: int = 1,
                         page_size: int = 50) -> dict:
    """S-05 — dòng kiểm kê phân trang."""
    return _handle(svc_stk.list_lines, stocktake, _parse_json(filters, default={}),
                   page=int(page or 1), page_size=_page_size(page_size, 50, 200))


@frappe.whitelist(methods=["POST"])
def scan_stocktake_asset(stocktake: str, code: str = "", department: str = "",
                         location: str = "", condition: str = "", method: str = "") -> dict:
    """S-06 — ghi nhận một thiết bị (QR hoặc nhập tay); quét trùng cập nhật dòng cũ."""
    return _handle(svc_stk.scan_asset, stocktake, code, department or None, location or None,
                   condition or None, method or None)


@frappe.whitelist(methods=["POST"])
def record_stocktake_surplus(stocktake: str, payload: str = "") -> dict:
    """S-07 — dòng «Thừa» (ảnh + mô tả bắt buộc)."""
    return _handle(svc_stk.record_surplus, stocktake, _parse_json(payload, default={}))


@frappe.whitelist(methods=["POST"])
def mark_unchecked_missing(stocktake: str) -> dict:
    """S-08 — Hội đồng chuyển dòng «Chưa kiểm» thành «Không tìm thấy»."""
    return _handle(svc_stk.mark_unchecked_missing, stocktake)


@frappe.whitelist(methods=["POST"])
def resolve_stocktake_line(line: str, resolution: str, note: str = "",
                           payload: str = "") -> dict:
    """S-09 — chọn hướng xử lý chênh lệch (sinh Asset Transfer / Loss Case / AC Asset)."""
    return _handle(svc_stk.resolve_line, line, resolution, note or None,
                   _parse_json(payload, default={}))


@frappe.whitelist(methods=["POST"])
def approve_line_adjustment(line: str) -> dict:
    """S-10 — kế toán tài sản duyệt điều chỉnh giá trị sau kiểm kê."""
    return _handle(svc_stk.approve_line_adjustment, line)


@frappe.whitelist()
def get_stocktake_minutes(stocktake: str, department: str = "") -> dict:
    """S-11 — biên bản kiểm kê (HTML) theo mẫu của chế độ kế toán."""
    return _handle(svc_stk.get_minutes, stocktake, department or None)


@frappe.whitelist()
def export_stocktake_discrepancies(stocktake: str) -> None:
    """S-12 — tệp .xlsx danh sách chênh lệch và hướng xử lý."""
    _binary(svc_stk.export_discrepancies(stocktake))


@frappe.whitelist()
def get_location_rate_trend() -> dict:
    """S-13 — KPI tỷ lệ định vị được thiết bị qua các năm."""
    return _handle(svc_stk.get_location_rate_trend)


@frappe.whitelist()
def list_loss_cases(filters: str = "", page: int = 1, page_size: int = 20) -> dict:
    """L-01 — danh sách hồ sơ tài sản bị mất."""
    return _handle(svc_stk.list_loss_cases, _parse_json(filters, default={}),
                   page=int(page or 1), page_size=_page_size(page_size, 20, 100))


@frappe.whitelist()
def get_loss_case(name: str) -> dict:
    """L-02 — hồ sơ tài sản bị mất + allowed_transitions."""
    return _handle(svc_stk.get_loss_case, name)


@frappe.whitelist(methods=["POST"])
def update_loss_case(name: str, payload: str = "") -> dict:
    """L-03 — cập nhật nguyên nhân, trách nhiệm, quyết định, ngày ghi giảm."""
    return _handle(svc_stk.update_loss_case, name, _parse_json(payload, default={}))


@frappe.whitelist(methods=["POST"])
def transition_loss_case(name: str, action: str) -> dict:
    """L-04 — Bắt đầu điều tra / Trình / Trả lại / Ghi nhận quyết định / Ghi giảm / Tìm thấy."""
    return _handle(svc_stk.transition_loss_case, name, action)


@frappe.whitelist()
def get_public_asset_report(period_from: str = "", period_to: str = "", department: str = "",
                            category: str = "", funding_source: str = "",
                            asset_origin: str = "") -> dict:
    """R-01 — BC-15 báo cáo kê khai tài sản công (NĐ 186/2025, TT 120/2025)."""
    return _handle(svc_bc15.build_report, period_from or None, period_to or None,
                   department or None, category or None, funding_source or None,
                   asset_origin or None)


@frappe.whitelist()
def export_public_asset_report(period_from: str = "", period_to: str = "",
                               department: str = "", category: str = "",
                               funding_source: str = "", asset_origin: str = "") -> None:
    """R-02 — BC-15 xuất .xlsx đúng cột mẫu (+ sheet tổng theo nguồn vốn)."""
    _binary(svc_bc15.export_report(period_from or None, period_to or None, department or None,
                                   category or None, funding_source or None, asset_origin or None))


@frappe.whitelist()
def get_public_disclosure_report(period_from: str = "", period_to: str = "") -> dict:
    """R-04 — công khai tài sản công NĐ 186/2025 Đ104–Đ105 (hình thành · sử dụng · xử lý)."""
    return _handle(svc_disc.build_disclosure, period_from or None, period_to or None)


@frappe.whitelist()
def export_public_disclosure_report(period_from: str = "", period_to: str = "") -> None:
    """R-05 — xuất .xlsx công khai tài sản công (mỗi phần một sheet, cột theo mẫu)."""
    _binary(svc_disc.export_disclosure(period_from or None, period_to or None))


@frappe.whitelist()
def list_report_templates(report_code: str = "") -> dict:
    """R-03 — biểu mẫu báo cáo có phiên bản (đang hiệu lực + lịch sử)."""
    return _handle(svc_stk.list_report_templates, report_code or None)
