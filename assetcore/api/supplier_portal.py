# Copyright (c) 2026, AssetCore Team
"""API hỏi giá và cổng nhà cung cấp (IMM-03). Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md §7."""
from __future__ import annotations

import frappe

from assetcore.services import supplier_portal as svc
from assetcore.services.shared import rbac
from assetcore.utils.api_handler import handle, parse_json


@frappe.whitelist()
def get_portal() -> dict:
    """Trang chính của nhà cung cấp."""
    rbac.require("quotation.read")
    return handle(svc.get_portal)


@frappe.whitelist()
def list_quotations(status: str = "", page: int = 1, page_size: int = 20) -> dict:
    """Danh sách phiếu hỏi giá."""
    rbac.require("quotation.read")
    return handle(svc.list_quotations, status, page, page_size)


@frappe.whitelist()
def get_quotation(name: str) -> dict:
    """Chi tiết phiếu hỏi giá."""
    rbac.require("quotation.read")
    return handle(svc.get_quotation, name)


@frappe.whitelist(methods=["POST"])
def create_quotation(payload: str = "") -> dict:
    """Hỏi giá một nhà cung cấp."""
    rbac.require("quotation.create")
    return handle(svc.create_quotation, parse_json(payload, default={}))


@frappe.whitelist(methods=["POST"])
def submit_quotation(name: str, items: str = "", note: str = "") -> dict:
    """Nhà cung cấp gửi báo giá."""
    rbac.require("quotation.read")
    return handle(svc.submit_quotation, name, parse_json(items, default=[]), note)


@frappe.whitelist(methods=["POST"])
def close_quotation(name: str) -> dict:
    """Đóng phiếu hỏi giá."""
    rbac.require("quotation.create")
    return handle(svc.close_quotation, name)
