# Copyright (c) 2026, AssetCore Team
"""Tier 3 — truy cập dữ liệu HỢP ĐỒNG ĐẶT, MƯỢN THIẾT BỊ (P1-E6b, IMM-03).

Truy vấn nội bộ (kiểm tra trùng hợp đồng, job ngày/tháng, chặn thanh lý) là logic miền
cấp toàn viện ⇒ ``frappe.get_all``. Danh sách cho người dùng đi qua ``frappe.get_list``
(áp DocPerm + ``permission_query_conditions`` lọc Vendor Engineer theo NCC — BR-03-25).

Spec: docs/imm-03/04_Backend_Design.md §P1-E6b.
"""
from __future__ import annotations

from typing import Any

import frappe

DT_PEA = "IMM Placed Equipment Agreement"
DT_LINE = "IMM Placed Agreement Asset"
DT_ASSET = "AC Asset"
DT_SCHED = "AC Asset Depreciation Schedule"
DT_AUDIT = "IMM Audit Trail"
DT_TECH = "AC Authorized Technician"

LINE_IN_USE = "Đang sử dụng"


class PlacedAgreementRepo:
    """Đọc/ghi phụ trợ cho ``IMM Placed Equipment Agreement``."""

    DOCTYPE = DT_PEA

    @staticmethod
    def exists(name: str) -> bool:
        return bool(name and frappe.db.exists(DT_PEA, name))

    @staticmethod
    def active_lines_of_asset(asset: str, *, exclude: tuple[str, ...] = ()) -> list[dict]:
        """Dòng ``Đang sử dụng`` của ``asset`` ở hợp đồng chưa huỷ (docstatus 0/1)."""
        rows = frappe.get_all(
            DT_LINE,
            filters={"asset": asset, "line_status": LINE_IN_USE, "parenttype": DT_PEA},
            fields=["name", "parent"],
        )
        out = []
        for r in rows:
            if r.parent in exclude:
                continue
            info = frappe.db.get_value(DT_PEA, r.parent, ["docstatus", "workflow_state",
                                                          "contract_no"], as_dict=True)
            if info and info.docstatus < 2:
                out.append({"line": r.name, "agreement": r.parent, **info})
        return out

    @staticmethod
    def set_line(line_name: str, values: dict) -> None:
        frappe.db.set_value(DT_LINE, line_name, values, update_modified=False)

    @staticmethod
    def set_asset(asset: str, values: dict) -> None:
        frappe.db.set_value(DT_ASSET, asset, values)

    @staticmethod
    def asset_row(asset: str) -> dict | None:
        fields = ["name", "asset_name", "manufacturer_sn", "lifecycle_status", "department",
                  "ownership", "placed_agreement", "supplier", "asset_category",
                  "gross_purchase_amount", "depreciation_method", "total_depreciation_months"]
        return frappe.db.get_value(DT_ASSET, asset, fields, as_dict=True)

    @staticmethod
    def depreciation_counts(asset: str) -> dict[str, int]:
        rows = frappe.get_all(DT_SCHED, filters={"parent": asset, "parenttype": DT_ASSET},
                              fields=["status", "count(name) as n"], group_by="status")
        return {r.status: int(r.n) for r in rows}

    @staticmethod
    def agreements_in_states(states: tuple[str, ...]) -> list[dict]:
        return frappe.get_all(
            DT_PEA, filters={"workflow_state": ["in", list(states)], "docstatus": 1},
            fields=["name", "contract_no", "supplier", "department", "start_date", "end_date",
                    "workflow_state", "committed_volume", "volume_uom", "original_start_date"],
        )

    @staticmethod
    def volume_used(agreement: str) -> float:
        val = frappe.db.sql(
            "SELECT COALESCE(SUM(used_volume), 0) FROM `tabIMM Placed Agreement Volume Log` "
            "WHERE parent = %s AND parenttype = %s", (agreement, DT_PEA))
        return float(val[0][0] or 0) if val else 0.0

    @staticmethod
    def audit_exists(event_type: str, ref_name: str, marker: str) -> bool:
        return bool(frappe.db.exists(DT_AUDIT, {
            "event_type": event_type, "ref_doctype": DT_PEA, "ref_name": ref_name,
            "change_summary": ["like", f"%{marker}%"]}))

    @staticmethod
    def latest_audit(event_type: str, ref_name: str) -> dict | None:
        """Dòng audit mới nhất (actor, timestamp) của 1 sự kiện trên hợp đồng."""
        rows = frappe.get_all(DT_AUDIT, filters={"ref_doctype": DT_PEA, "ref_name": ref_name,
                                                 "event_type": event_type},
                              fields=["actor", "timestamp", "change_summary"],
                              order_by="creation desc", limit=1)
        return rows[0] if rows else None

    @staticmethod
    def responsibility_of_asset(asset: str) -> dict | None:
        """Hợp đồng đặt của tài sản bên thứ ba: NCC + trách nhiệm bảo trì / hiệu chuẩn.

        Chỉ hợp đồng chưa huỷ (docstatus < 2). Tài sản không gắn hợp đồng ⇒ ``None``.
        """
        if not asset or not frappe.get_meta(DT_ASSET).has_field("placed_agreement"):
            return None
        row = frappe.db.get_value(DT_ASSET, asset, ["placed_agreement", "responsible_technician"],
                                  as_dict=True)
        if not row or not row.placed_agreement:
            return None
        pea = frappe.db.get_value(
            DT_PEA, {"name": row.placed_agreement, "docstatus": ("<", 2)},
            ["name", "supplier", "maintenance_responsibility",
             "calibration_inspection_responsibility"], as_dict=True)
        if not pea:
            return None
        pea["responsible_technician"] = row.responsible_technician
        return pea

    @staticmethod
    def supplier_engineers(supplier: str) -> list[str]:
        """User đang hoạt động có role ``Vendor Engineer`` khớp email KTV uỷ quyền của NCC
        (thứ tự theo bảng con)."""
        emails = frappe.get_all(DT_TECH, filters={"parent": supplier, "parenttype": "AC Supplier",
                                                  "email": ("is", "set")},
                                pluck="email", order_by="idx asc")
        out = []
        for email in dict.fromkeys(emails):
            if (frappe.db.get_value("User", email, "enabled")
                    and frappe.db.exists("Has Role", {"parent": email, "role": "Vendor Engineer",
                                                      "parenttype": "User"})):
                out.append(email)
        return out

    @staticmethod
    def vendor_suppliers(user: str) -> list[str]:
        """NCC mà ``user`` là kỹ thuật viên được uỷ quyền (khớp email)."""
        return sorted(set(frappe.get_all(
            DT_TECH, filters={"email": user, "parenttype": "AC Supplier"}, pluck="parent")))

    @staticmethod
    def list_for_user(filters: list, *, start: int, page_len: int) -> list[dict]:
        return frappe.get_list(
            DT_PEA, filters=filters,
            fields=["name", "agreement_type", "supplier", "contract_no", "department",
                    "start_date", "end_date", "status", "workflow_state", "docstatus",
                    "maintenance_responsibility"],
            order_by="end_date asc, modified desc", start=start, page_length=page_len)

    @staticmethod
    def count_for_user(filters: list) -> int:
        return len(frappe.get_list(DT_PEA, filters=filters, pluck="name", limit_page_length=0))

    @staticmethod
    def in_use_counts(agreements: list[str]) -> dict[str, int]:
        if not agreements:
            return {}
        rows = frappe.get_all(
            DT_LINE, filters={"parent": ["in", agreements], "parenttype": DT_PEA,
                              "line_status": LINE_IN_USE},
            fields=["parent", "count(name) as n"], group_by="parent")
        return {r.parent: int(r.n) for r in rows}

    @staticmethod
    def names(doctype: str, ids: set, field: str) -> dict[str, Any]:
        ids = {i for i in ids if i}
        if not ids:
            return {}
        return {r.name: r.get(field) for r in frappe.get_all(
            doctype, filters={"name": ["in", list(ids)]}, fields=["name", field])}

    @staticmethod
    def assets_info(assets: list[str]) -> dict[str, dict]:
        if not assets:
            return {}
        fields = ["name", "asset_name", "lifecycle_status", "department", "manufacturer_sn",
                  "next_calibration_date"]
        meta = frappe.get_meta(DT_ASSET)
        fields += [f for f in ("inspection_status", "next_inspection_due") if meta.has_field(f)]
        return {r.name: r for r in frappe.get_all(
            DT_ASSET, filters={"name": ["in", assets]}, fields=fields)}

    @staticmethod
    def report_lines(filters: dict) -> list[dict]:
        """Dòng thiết bị ``Đang sử dụng`` của hợp đồng hiệu lực, theo bộ lọc COO §7.5."""
        cond = ["p.docstatus = 1", "l.line_status = %(in_use)s",
                "p.workflow_state IN ('Active', 'Expiring', 'Expired')"]
        params: dict[str, Any] = {"in_use": LINE_IN_USE}
        for key in ("supplier", "department", "status"):
            if filters.get(key):
                col = "p.workflow_state" if key == "status" else f"p.{key}"
                cond.append(f"{col} = %({key})s")
                params[key] = filters[key]
        return frappe.db.sql(f"""
            SELECT p.name AS agreement, p.contract_no, p.agreement_type, p.supplier,
                   p.department, p.start_date, p.end_date, p.workflow_state AS status,
                   p.maintenance_responsibility, p.calibration_inspection_responsibility,
                   l.asset, l.serial_snapshot, l.received_date
            FROM `tabIMM Placed Agreement Asset` l
            JOIN `tabIMM Placed Equipment Agreement` p ON p.name = l.parent
            WHERE {' AND '.join(cond)}
            ORDER BY p.supplier, p.end_date, l.idx
        """, params, as_dict=True)
