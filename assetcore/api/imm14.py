# Copyright (c) 2026, AssetCore Team
"""IMM-14 — Giải nhiệm thiết bị (Decommission Closure Gate) API endpoints.

MVP vòng 2 (giữ tên): create_decommission · approve_decommission · get_decommission ·
list_decommissions. P1-E4 (docs/imm-14/05 §P1-E4.2): update_decommission ·
transition_decommission · bulk_transition_decommissions · cancel_decommission ·
preview_disposal_rules · list_disposal_candidates · get_dossier_print ·
get_disposal_proceeds_register · get_disposal_deadline_widget. P1 #18: download_dossier_pdf.

Naming contract BE↔FE: tên function = path FE gọi
(/api/method/assetcore.api.imm14.<name>).

Logic ở service layer (CLAUDE.md §15); API chỉ gate quyền + envelope chuẩn.
ServiceError → envelope error (qua `handle`). InvalidAssetTransition (NEG-09 /
gate) → bắt riêng, map BAD_STATE, message VI từ exception (KHÔNG leak traceback).

Base URL: /api/method/assetcore.api.imm14
"""
from __future__ import annotations

import frappe

from assetcore.utils.api_handler import handle, parse_json
from assetcore.utils.api_handler import _service_error_to_envelope
from assetcore.utils.response import _err
from assetcore.utils.response import ErrorCode
from assetcore.services.shared import rbac
from assetcore.services.shared import ServiceError
from assetcore.services import imm14 as svc
from assetcore.services import imm14_disposal as disposal
from frappe.utils import flt

_CAP_CREATE = "decommission.create"   # → ("Asset Decommission", "create")
_CAP_APPROVE = "decommission.approve"  # → ("Asset Decommission", "submit")
_CAP_READ = "decommission.read"        # → ("Asset Decommission", "read")
_CAP_WRITE = "disposal.write"          # → ("Asset Decommission", "write") — P1-E4
_CAP_SUBMIT = "disposal.submit"        # → ("Asset Decommission", "submit") — P1-E4


@frappe.whitelist(methods=["POST"])
def create_decommission(
    asset: str,
    disposal_method: str = "",
    decommission_reason: str = "",
    patient_data_sanitized: int = 0,
    responsible: str = "",
    sanitization_note: str = "",
    disposal_type: str = "",
    liquidation_form: str = "",
    liquidation_ground: str = "",
    dossier_no: str = "",
    transfer_ref: str = "",
):
    """Tạo hồ sơ xử lý tài sản ở Draft. KHÔNG đổi asset status (BR-14-09/10/36).

    ``disposal_method`` cũ vẫn nhận một bản phát hành (ánh xạ sang ``disposal_type``).
    """
    rbac.require(_CAP_CREATE)
    return handle(
        svc.create_decommission,
        asset=asset,
        disposal_method=disposal_method or "",
        decommission_reason=decommission_reason or "",
        patient_data_sanitized=int(patient_data_sanitized or 0),
        responsible=responsible,
        sanitization_note=sanitization_note or "",
        disposal_type=disposal_type or "",
        liquidation_form=liquidation_form or "",
        liquidation_ground=liquidation_ground or "",
        dossier_no=dossier_no or "",
        transfer_ref=transfer_ref or "",
    )


@frappe.whitelist(methods=["POST"])
def approve_decommission(name: str, values: str = ""):
    """Tương thích (05 §P1-E4.1): chạy action dẫn tới Decided/Approved.

    ``values`` (JSON) = trường quyết định ghi cùng lúc (số, ngày, tệp, kết quả).
    InvalidAssetTransition (NEG-09 / state-machine) không phải ServiceError →
    bắt riêng, map BAD_STATE, message VI từ exception. KHÔNG để leak 'Lỗi hệ thống'.
    """
    rbac.require(_CAP_APPROVE)
    try:
        v = parse_json(values, default={}, field_name="values")
    except ServiceError as e:
        return _service_error_to_envelope(e)
    return _guarded(svc.approve_decommission, name, v)


def _guarded(fn, *args, **kwargs):
    """``handle`` + bắt InvalidAssetTransition (NEG-09 khi hoàn tất) → BAD_STATE 409."""
    from assetcore.services.imm00 import InvalidAssetTransition
    try:
        return handle(fn, *args, **kwargs)
    except InvalidAssetTransition as e:
        frappe.db.rollback()
        return _err(str(e), ErrorCode.BAD_STATE, http_status=409)


@frappe.whitelist()
def get_decommission(name: str):
    """Đọc chi tiết hồ sơ giải nhiệm (enrich asset_name, responsible_name, lifecycle)."""
    rbac.require(_CAP_READ)
    return handle(svc.get_decommission, name)


@frappe.whitelist()
def list_decommissions(filters: str = "{}", page: int = 1, page_size: int = 20):
    """Danh sách "Biên bản giải nhiệm" (Asset Decommission) — read-only, RBAC-scoped.

    Naming contract BE↔FE: FE gọi ``assetcore.api.imm14.list_decommissions``.

    RBAC: ``rbac.require('decommission.read')`` chặn cứng ở BE (user thiếu quyền →
    PermissionError 403). Service dùng ``frappe.get_list`` (áp DocPerm Asset
    Decommission) → KHÔNG ignore_permissions, KHÔNG rò hồ sơ ngoài scope.

    ``filters`` (JSON): whitelist workflow_state / disposal_method / asset. Malformed
    → ServiceError(INVALID_PARAMS) chuyển thành Error-trên-HTTP-200 (KHÔNG raise→500).
    """
    rbac.require(_CAP_READ)
    try:
        f = parse_json(filters, default={}, field_name="filters")
    except ServiceError as e:
        return _service_error_to_envelope(e)
    return handle(svc.list_decommissions, f, page=max(1, int(page or 1)),
                  page_size=max(1, min(int(page_size or 20), 100)))


# ── P1-E4 (docs/imm-14/05 §P1-E4.2) ─────────────────────────────────────────

@frappe.whitelist()
def search_contract_refs(doctype: str, query: str = "", limit: int = 20):
    """BR-14-32 — tìm đơn mua hàng / quyết định mua sắm cho trường gói thầu / hợp đồng."""
    rbac.require(_CAP_READ)
    return handle(disposal.search_contract_refs, doctype, query, limit)


@frappe.whitelist()
def list_parts_receipt_warehouses(name: str):
    """BR-14-16 — kho chọn được cho phiếu nhập phụ tùng thu hồi của hồ sơ."""
    rbac.require(_CAP_READ)
    return handle(disposal.list_parts_receipt_warehouses, name)


@frappe.whitelist(methods=["POST"])
def create_parts_receipt(name: str, warehouse: str = ""):
    """BR-14-16 — lập phiếu nhập kho nháp phụ tùng thu hồi, kho do người dùng chọn."""
    rbac.require(_CAP_READ)
    return handle(disposal.create_parts_receipt, name, warehouse)


@frappe.whitelist(methods=["POST"])
def update_decommission(name: str, values: str = ""):
    """Sửa trường được phép ở trạng thái hiện tại (sau submit chỉ trường allow_on_submit)."""
    rbac.require(_CAP_WRITE)
    try:
        v = parse_json(values, default={}, field_name="values")
    except ServiceError as e:
        return _service_error_to_envelope(e)
    return handle(disposal.update_decommission, name, v)


@frappe.whitelist(methods=["POST"])
def transition_decommission(name: str, action: str, values: str = ""):
    """Action workflow T01–T19 (quyền theo Workflow + DocPerm); ``values`` ghi cùng lúc."""
    rbac.require(_CAP_READ)
    try:
        v = parse_json(values, default={}, field_name="values")
    except ServiceError as e:
        return _service_error_to_envelope(e)
    return _guarded(disposal.transition_decommission, name, str(action or ""), v)


@frappe.whitelist(methods=["POST"])
def bulk_transition_decommissions(dossier_no: str, action: str, values: str = ""):
    """Một action cho mọi hồ sơ cùng ``dossier_no`` (tất cả hoặc không — ADR-IMM14-E4-03)."""
    rbac.require(_CAP_SUBMIT)
    try:
        v = parse_json(values, default={}, field_name="values")
    except ServiceError as e:
        return _service_error_to_envelope(e)
    return _guarded(disposal.bulk_transition_decommissions, str(dossier_no or ""),
                    str(action or ""), v)


@frappe.whitelist(methods=["POST"])
def cancel_decommission(name: str, reason: str = "", revocation_file: str = ""):
    """BR-14-30: rút (trước quyết định) / huỷ (Decided…Executing) + gỡ khoá; sau đó chặn."""
    rbac.require(_CAP_READ)
    return _guarded(disposal.cancel_decommission, name, str(reason or ""),
                    revocation_file or None)


@frappe.whitelist()
def preview_disposal_rules(asset: str, disposal_type: str, liquidation_form: str = "",
                           liquidation_ground: str = "", estimated_repair_cost: str = "",
                           revalued_amount: str = "", reference_new_price: str = ""):
    """Xem trước tỷ lệ sửa, thời gian sử dụng, phương thức bán, thẩm quyền (không ghi DB)."""
    rbac.require(_CAP_READ)
    return handle(disposal.preview_disposal_rules, asset, disposal_type,
                  liquidation_form=liquidation_form or "",
                  liquidation_ground=liquidation_ground or "",
                  estimated_repair_cost=flt(estimated_repair_cost),
                  revalued_amount=flt(revalued_amount),
                  reference_new_price=flt(reference_new_price))


@frappe.whitelist()
def list_disposal_candidates():
    """BR-14-38: thiết bị nên xem xét lập hồ sơ (hết thời gian sử dụng / ngừng dùng lâu)."""
    rbac.require(_CAP_CREATE)
    return handle(disposal.list_disposal_candidates)


@frappe.whitelist()
def get_dossier_print(template: str, dossier_no: str = "", name: str = ""):
    """HTML mẫu 01/TSC-XLTS (theo ``dossier_no``), 02/TSC-BBGN / báo cáo ngừng sử dụng (``name``)."""
    rbac.require(_CAP_READ)
    return handle(disposal.get_dossier_print, template=str(template or ""),
                  dossier_no=dossier_no or "", name=name or "")


@frappe.whitelist()
def download_dossier_pdf(template: str, dossier_no: str = "", name: str = ""):
    """Tệp PDF của mẫu in (cùng nội dung ``get_dossier_print``). Lỗi nghiệp vụ ⇒ envelope JSON."""
    rbac.require(_CAP_READ)
    try:
        filename, content = disposal.get_dossier_pdf(
            template=str(template or ""), dossier_no=dossier_no or "", name=name or "")
    except ServiceError as e:
        return _service_error_to_envelope(e)
    frappe.local.response.filename = filename
    frappe.local.response.filecontent = content
    frappe.local.response.type = "download"
    return None


@frappe.whitelist()
def get_disposal_proceeds_register(from_date: str = "", to_date: str = ""):
    """RP-E4-01: sổ theo dõi tiền thu thanh lý, bán tài sản."""
    rbac.require(_CAP_READ)
    return handle(disposal.get_disposal_proceeds_register, from_date or None, to_date or None)


@frappe.whitelist()
def get_disposal_deadline_widget():
    """RP-E4-02: hồ sơ mở theo trạng thái + số quá hạn từng mốc."""
    rbac.require(_CAP_READ)
    return handle(disposal.get_disposal_deadline_widget)
