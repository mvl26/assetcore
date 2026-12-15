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
