# Copyright (c) 2026, AssetCore Team
"""API kế hoạch thay máy (IMM-13) và ngân sách năm (IMM-01).
Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md §4, §5."""
from __future__ import annotations

import frappe

from assetcore.services import annual_budget, replacement
from assetcore.services.shared import rbac
from assetcore.utils.api_handler import handle, parse_json


@frappe.whitelist()
def list_replacement_candidates(limit: int = 100) -> dict:
    """Máy nên xem xét thay."""
    rbac.require("needs.read")
    return handle(replacement.list_candidates, limit)


@frappe.whitelist()
def get_replacement_plan(year: int) -> dict:
    """Kế hoạch thay máy của một năm."""
    rbac.require("needs.read")
    return handle(replacement.get_plan, year)


@frappe.whitelist(methods=["POST"])
def save_replacement_plan(year: int, items: str = "") -> dict:
    """Lưu danh sách máy cần thay."""
    rbac.require("needs.write")
    return handle(replacement.save_plan, year, parse_json(items, default=[]))


@frappe.whitelist(methods=["POST"])
def approve_replacement_plan(year: int) -> dict:
    """Duyệt kế hoạch thay máy."""
    rbac.require("needs.submit")
    return handle(replacement.approve_plan, year)


@frappe.whitelist(methods=["POST"])
def create_replacement_request(year: int, asset: str) -> dict:
    """Tạo đề nghị mua cho một máy trong kế hoạch đã duyệt."""
    rbac.require("needs.create")
    return handle(replacement.create_needs_request, year, asset)


@frappe.whitelist()
def get_annual_budget(year: int = 0) -> dict:
    """Dự toán một năm và số đã chi."""
    rbac.require("budget.read")
    return handle(annual_budget.get_budget, year)


@frappe.whitelist(methods=["POST"])
def save_annual_budget(year: int, lines: str = "") -> dict:
    """Lưu dự toán."""
    rbac.require("budget.write")
    return handle(annual_budget.save_budget, year, parse_json(lines, default=[]))


@frappe.whitelist(methods=["POST"])
def submit_annual_budget(year: int) -> dict:
    """Gửi kế toán duyệt."""
    rbac.require("budget.write")
    return handle(annual_budget.submit_budget, year)


@frappe.whitelist(methods=["POST"])
def decide_annual_budget(year: int, approve: int, reason: str = "") -> dict:
    """Duyệt hoặc trả lại dự toán."""
    rbac.require(annual_budget.APPROVE_CAP)
    return handle(annual_budget.decide_budget, year, approve, reason)
