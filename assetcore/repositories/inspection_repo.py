# Copyright (c) 2026, AssetCore Team
"""Tier 3 — truy cập dữ liệu phân hệ Kiểm định (IMM-11, P1-E2).

* ``InspectionRepo`` — ``IMM Asset Inspection`` (phiếu kiểm định).
* ``InspectionRegulationRepo`` — ``IMM Inspection Regulation`` + bảng lộ trình.

Chỉ đọc/ghi thô, không nghiệp vụ (nghiệp vụ ở ``services/inspection.py``).
"""
from __future__ import annotations

from typing import Any

import frappe

#: Trạng thái workflow của phiếu CHƯA xong (docstatus 0, chưa huỷ).
OPEN_STATES: tuple[str, ...] = ("Planned", "Scheduled", "Performed", "Rejected")


class InspectionRepo:
    """``IMM Asset Inspection``."""

    DOCTYPE = "IMM Asset Inspection"
    LIST_FIELDS = [
        "name", "asset", "asset_name", "department", "regulation", "regime",
        "inspection_type", "workflow_state", "docstatus", "planned_date",
        "inspection_date", "result", "valid_until", "inspection_org", "cost",
        "auto_generated", "linked_repair", "suggested_repair", "modified",
    ]

    @classmethod
    def last_submitted(cls, asset: str, *, result: str | None = None) -> dict | None:
        """Bản đã xác nhận (docstatus 1) mới nhất theo ``inspection_date`` rồi ``creation``."""
        filters: dict[str, Any] = {"asset": asset, "docstatus": 1}
        if result:
            filters["result"] = result
        rows = frappe.get_all(
            cls.DOCTYPE, filters=filters,
            fields=["name", "result", "inspection_date", "valid_until", "inspection_type",
                    "creation"],
            order_by="inspection_date desc, creation desc", limit=1,
        )
        return rows[0] if rows else None

    @classmethod
    def newer_submitted(cls, asset: str, name: str, inspection_date: Any,
                        creation: Any) -> str | None:
        """Bản đã xác nhận MỚI HƠN ``name`` (BR-11-30)."""
        rows = frappe.get_all(
            cls.DOCTYPE,
            filters={"asset": asset, "docstatus": 1, "name": ("!=", name)},
            fields=["name", "inspection_date", "creation"],
            order_by="inspection_date desc, creation desc",
        )
        for r in rows:
            if r.inspection_date and inspection_date and r.inspection_date > inspection_date:
                return r.name
            if r.inspection_date == inspection_date and r.creation > creation:
                return r.name
        return None

    @classmethod
    def open_for_asset(cls, asset: str, *, inspection_type: str | None = None,
                       linked_repair: str | None = None) -> str | None:
        """Phiếu chưa xong (Planned/Scheduled/Performed/Rejected) của tài sản."""
        filters: dict[str, Any] = {"asset": asset, "docstatus": 0,
                                   "workflow_state": ("in", list(OPEN_STATES))}
        if inspection_type:
            filters["inspection_type"] = inspection_type
        if linked_repair:
            filters["linked_repair"] = linked_repair
        rows = frappe.get_all(cls.DOCTYPE, filters=filters, pluck="name",
                              order_by="creation asc", limit=1)
        return rows[0] if rows else None

    @classmethod
    def last_pass_cost(cls, regulation: str, inspection_org: str | None) -> float | None:
        """``cost`` của lần Đạt gần nhất cùng regulation (+ tổ chức nếu có)."""
        filters: dict[str, Any] = {"regulation": regulation, "docstatus": 1, "result": "Đạt"}
        if inspection_org:
            filters["inspection_org"] = inspection_org
        rows = frappe.get_all(cls.DOCTYPE, filters=filters, fields=["cost"],
                              order_by="inspection_date desc", limit=1)
        return rows[0].cost if rows else None

    @classmethod
    def last_org(cls, asset: str) -> str | None:
        rows = frappe.get_all(cls.DOCTYPE, filters={"asset": asset, "inspection_org": ("is", "set")},
                              fields=["inspection_org"], order_by="creation desc", limit=1)
        return rows[0].inspection_org if rows else None


class InspectionRegulationRepo:
    """``IMM Inspection Regulation`` + ``IMM Inspection Deadline Rule``."""

    DOCTYPE = "IMM Inspection Regulation"
    RULE_DOCTYPE = "IMM Inspection Deadline Rule"
    FIELDS = ["name", "code", "device_type_name", "regime", "legal_reference",
              "inspection_procedure_ref", "cycle_months", "cycle_source",
              "required_before_first_use", "required_after_major_repair",
              "reminder_days", "plan_lead_days", "effective_from", "effective_to"]

    @classmethod
    def rules(cls, regulation: str) -> list[dict]:
        return frappe.get_all(
            cls.RULE_DOCTYPE,
            filters={"parent": regulation, "parenttype": cls.DOCTYPE,
                     "parentfield": "deadline_rule"},
            fields=["purchased_from", "purchased_to", "deadline_type", "fixed_deadline",
                    "legal_reference"],
            order_by="idx asc",
        )

    @classmethod
    def list_all(cls) -> list[dict]:
        return frappe.get_all(cls.DOCTYPE, fields=cls.FIELDS, order_by="code asc")

    @classmethod
    def current_values(cls, regulation: str, fields: tuple[str, ...]) -> dict:
        """Giá trị đang lưu (rỗng nếu chưa có dòng) — dùng khi nạp lại fixture."""
        if not regulation or not frappe.db.exists(cls.DOCTYPE, regulation):
            return {}
        return frappe.db.get_value(cls.DOCTYPE, regulation, list(fields), as_dict=True) or {}

    @classmethod
    def versions(cls, regulation: str, limit: int = 50) -> list[dict]:
        """Bản ghi ``Version`` (track_changes) của một dòng, mới nhất trước."""
        return frappe.get_all("Version", filters={"ref_doctype": cls.DOCTYPE, "docname": regulation},
                              fields=["owner", "creation", "data"], order_by="creation desc",
                              limit_page_length=limit)

    @classmethod
    def models_using(cls, regulation: str) -> list[str]:
        if not frappe.get_meta("IMM Device Model").has_field("inspection_regulation"):
            return []
        return frappe.get_all("IMM Device Model",
                              filters={"inspection_regulation": regulation}, pluck="name")


class InspectionAssetRepo:
    """Đọc ``AC Asset`` cho phân hệ kiểm định (section kiểm định trong ac_asset.json)."""

    DOCTYPE = "AC Asset"

    @classmethod
    def model_regulation(cls, device_model: str | None) -> str | None:
        if not device_model or not frappe.get_meta("IMM Device Model").has_field(
                "inspection_regulation"):
            return None
        return frappe.db.get_value("IMM Device Model", device_model, "inspection_regulation")

    @classmethod
    def candidate_assets(cls) -> list[str]:
        """Tài sản chưa thanh lý có ``requires_inspection = 1`` hoặc model đã gán regulation."""
        out: set[str] = set()
        if frappe.get_meta(cls.DOCTYPE).has_field("requires_inspection"):
            out.update(frappe.get_all(cls.DOCTYPE, filters={
                "requires_inspection": 1, "lifecycle_status": ("!=", "Decommissioned")},
                pluck="name"))
        if frappe.get_meta("IMM Device Model").has_field("inspection_regulation"):
            models = frappe.get_all("IMM Device Model",
                                    filters={"inspection_regulation": ("is", "set")}, pluck="name")
            if models:
                out.update(frappe.get_all(cls.DOCTYPE, filters={
                    "device_model": ("in", models),
                    "lifecycle_status": ("!=", "Decommissioned")}, pluck="name"))
        return sorted(out)

    @classmethod
    def assets_of_models(cls, models: list[str]) -> list[str]:
        if not models:
            return []
        return frappe.get_all(cls.DOCTYPE, filters={
            "device_model": ("in", models), "lifecycle_status": ("!=", "Decommissioned")},
            pluck="name")


def users_with_roles(roles: list[str]) -> list[str]:
    """User đang bật có ít nhất một role trong ``roles`` (loại Administrator/Guest)."""
    if not roles:
        return []
    users = frappe.get_all("Has Role", filters={"role": ("in", roles), "parenttype": "User"},
                           pluck="parent", distinct=True)
    users = [u for u in users if u not in ("Administrator", "Guest")]
    if not users:
        return []
    return frappe.get_all("User", filters={"name": ("in", users), "enabled": 1}, pluck="name")


def department_head(department: str | None) -> str | None:
    """Trưởng khoa theo ``AC Department.dept_head`` (OQ-E2-06)."""
    if not department:
        return None
    return frappe.db.get_value("AC Department", department, "dept_head") or None


def departments_headed_by(user: str) -> list[str]:
    return frappe.get_all("AC Department", filters={"dept_head": user}, pluck="name")
