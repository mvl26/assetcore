# Copyright (c) 2026, AssetCore Team
"""API kiểm tra máy đầu ca (IMM-07). Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md §1."""
from __future__ import annotations

import frappe

from assetcore.services import daily_check as svc
from assetcore.services.shared import rbac
from assetcore.utils.api_handler import handle, parse_json


@frappe.whitelist()
def get_shift_board(check_date: str = "", shift: str = "") -> dict:
    """Máy phải kiểm tra trong ca và kết quả đã ghi."""
    rbac.require("daily_check.read")
    return handle(svc.get_shift_board, check_date or None, shift or None)


@frappe.whitelist()
def list_checks(asset: str = "", page: int = 1, page_size: int = 20) -> dict:
    """Nhật ký dùng máy."""
    rbac.require("daily_check.read")
    return handle(svc.list_checks, asset, page, page_size)


@frappe.whitelist()
def list_templates() -> dict:
    """Bảng kiểm theo nhóm thiết bị."""
    rbac.require("daily_check.read")
    return handle(svc.list_templates)


@frappe.whitelist(methods=["POST"])
def record_check(asset: str, items: str = "", check_date: str = "", shift: str = "",
                 run_hours: float = 0, note: str = "") -> dict:
    """Ghi phiếu kiểm tra một máy."""
    rbac.require("daily_check.create")
    return handle(svc.record_check, asset, parse_json(items, default=[]), check_date=check_date or None,
                  shift=shift, run_hours=run_hours, note=note)


@frappe.whitelist(methods=["POST"])
def link_incident(name: str, incident: str) -> dict:
    """Gắn báo hỏng vào phiếu kiểm tra không đạt."""
    rbac.require("daily_check.create")
    return handle(svc.link_incident, name, incident)


@frappe.whitelist(methods=["POST"])
def save_template(payload: str = "") -> dict:
    """Tạo hoặc sửa bảng kiểm."""
    rbac.require("daily_check.template")
    return handle(svc.save_template, parse_json(payload, default={}))
