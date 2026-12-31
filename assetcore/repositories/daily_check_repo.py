# Copyright (c) 2026, AssetCore Team
"""Repository — kiểm tra đầu ca (IMM-07)."""
from __future__ import annotations

import frappe

from .base import BaseRepository

DT_CHECK = "IMM Daily Check"
DT_TEMPLATE = "IMM Daily Check Template"
DT_ITEM = "IMM Daily Check Item"


class DailyCheckTemplateRepo(BaseRepository):
    DOCTYPE = DT_TEMPLATE

    @staticmethod
    def active_by_category() -> dict[str, str]:
        """``{nhóm thiết bị: bảng kiểm}`` đang dùng."""
        return {r.asset_category: r.name for r in frappe.get_all(
            DT_TEMPLATE, filters={"is_active": 1}, fields=["name", "asset_category"],
            limit_page_length=0)}

    @staticmethod
    def labels(templates: list[str]) -> dict[str, list[str]]:
        """``{bảng kiểm: [nội dung…]}`` theo thứ tự nhập."""
        out: dict[str, list[str]] = {}
        if not templates:
            return out
        for r in frappe.get_all(DT_ITEM, filters={"parenttype": DT_TEMPLATE, "parent": ["in", templates]},
                                fields=["parent", "label"], order_by="parent asc, idx asc",
                                limit_page_length=0):
            out.setdefault(r.parent, []).append(r.label)
        return out


class DailyCheckRepo(BaseRepository):
    DOCTYPE = DT_CHECK

    @staticmethod
    def of_shift(check_date: str, shift: str, assets: list[str]) -> dict[str, dict]:
        """``{máy: phiếu đã ghi}`` trong một ca."""
        if not assets:
            return {}
        return {r.asset: r for r in frappe.get_all(
            DT_CHECK, filters={"check_date": check_date, "shift": shift, "asset": ["in", assets]},
            fields=["name", "asset", "result", "run_hours", "incident_report", "checked_at"],
            limit_page_length=0)}

    @staticmethod
    def assets_to_check(categories: list[str], department: str | None) -> list[dict]:
        """Máy đang dùng thuộc các nhóm phải kiểm tra (theo khoa nếu có)."""
        if not categories:
            return []
        flt: dict = {"asset_category": ["in", categories], "lifecycle_status": "Active"}
        if department:
            flt["department"] = department
        return frappe.get_all("AC Asset", filters=flt,
                              fields=["name", "asset_name", "asset_category", "department", "location"],
                              order_by="asset_name asc, name asc", limit_page_length=300)
