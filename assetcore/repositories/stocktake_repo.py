# Copyright (c) 2026, AssetCore Team
"""Truy cập dữ liệu kiểm kê thiết bị — P1-E3 (docs/imm-05/04 §P1-E3).

Dòng kiểm kê là DocType riêng (không bảng con) để chịu vài nghìn dòng và nhiều người quét
song song: sinh dòng bằng ``bulk_insert``, quét khoá MỘT dòng (``FOR UPDATE``), số tổng hợp
tính bằng ``GROUP BY`` khi đọc — không cộng dồn trên phiếu (tránh hot-row lock).
"""
from __future__ import annotations

from typing import Any

import frappe
from frappe.utils import now_datetime

DT_STK = "IMM Asset Stocktake"
DT_LINE = "IMM Asset Stocktake Line"
DT_LOSS = "IMM Asset Loss Case"
DT_TEMPLATE = "IMM Report Template"
DT_ASSET = "AC Asset"

#: Trạng thái phiên còn mở quét / đối chiếu (BR-05-E3-03, 05).
OPEN_STATES = ("In Progress", "Reconciling")

_SNAPSHOT_FIELDS = ("name", "asset_name", "asset_code", "asset_category", "department",
                    "location", "lifecycle_status", "gross_purchase_amount",
                    "accumulated_depreciation", "current_book_value")

_LINE_INSERT_FIELDS = (
    "name", "creation", "modified", "owner", "modified_by", "docstatus", "idx", "stocktake",
    "line_key", "asset", "asset_name", "asset_code", "asset_category", "is_third_party",
    "book_department", "book_location", "book_lifecycle_status", "book_value",
    "book_accumulated_wear", "book_residual_value", "scan_status", "discrepancy_type",
    "scan_count",
)


class StocktakeRepo:
    """Tầng 3 — truy vấn thuần, không quyết định nghiệp vụ."""

    # ── phạm vi + sinh dòng ────────────────────────────────────────────────────
    @staticmethod
    def scope_assets(departments: list[str], categories: list[str]) -> list[dict]:
        """AC Asset trong phạm vi: khác Decommissioned, chưa huỷ (BR-05-E3-04)."""
        filters: list = [[DT_ASSET, "lifecycle_status", "!=", "Decommissioned"],
                         [DT_ASSET, "docstatus", "<", 2]]
        if departments:
            filters.append([DT_ASSET, "department", "in", departments])
        if categories:
            filters.append([DT_ASSET, "asset_category", "in", categories])
        fields = list(_SNAPSHOT_FIELDS)
        if frappe.get_meta(DT_ASSET).has_field("ownership"):
            fields.append("ownership")
        return frappe.get_all(DT_ASSET, filters=filters, fields=fields, order_by="name asc",
                              limit_page_length=0)

    @staticmethod
    def bulk_insert_lines(rows: list[dict]) -> int:
        """Chèn hàng loạt dòng kiểm kê (bỏ qua ORM — vài nghìn dòng/phiên)."""
        if not rows:
            return 0
        now = now_datetime()
        user = frappe.session.user
        values = []
        for i, r in enumerate(rows, start=1):
            values.append(tuple({
                "name": frappe.generate_hash(length=10), "creation": now, "modified": now,
                "owner": user, "modified_by": user, "docstatus": 0, "idx": i,
                "scan_status": "Chưa kiểm", "discrepancy_type": "Không", "scan_count": 0,
                **r,
            }.get(f) for f in _LINE_INSERT_FIELDS))
        frappe.db.bulk_insert(DT_LINE, fields=list(_LINE_INSERT_FIELDS), values=values,
                              chunk_size=500)
        return len(values)

    @staticmethod
    def line_count(stocktake: str) -> int:
        return frappe.db.count(DT_LINE, {"stocktake": stocktake})

    # ── quét song song ─────────────────────────────────────────────────────────
    @staticmethod
    def lock_line_for_asset(stocktake: str, asset: str) -> str | None:
        """Khoá DÒNG của tài sản trong phiên (``SELECT … FOR UPDATE``) — BR-05-E3-06."""
        row = frappe.db.sql(
            f"SELECT name FROM `tab{DT_LINE}` WHERE stocktake=%s AND asset=%s FOR UPDATE",
            (stocktake, asset))
        return row[0][0] if row else None

    @staticmethod
    def lock_line(name: str) -> bool:
        return bool(frappe.db.sql(f"SELECT name FROM `tab{DT_LINE}` WHERE name=%s FOR UPDATE",
                                  (name,)))

    @staticmethod
    def find_asset(code: str) -> str | None:
        """Tra tài sản theo token QR, mã, số hiệu hoặc serial (nhập tay)."""
        for field in ("qr_token", "name", "asset_code", "manufacturer_sn"):
            name = frappe.db.get_value(DT_ASSET, {field: code}, "name")
            if name:
                return name
        return None

    # ── tổng hợp ───────────────────────────────────────────────────────────────
    @staticmethod
    def counts(stocktake: str) -> dict[str, int]:
        """Đếm theo kết quả + loại chênh lệch (1 câu GROUP BY)."""
        rows = frappe.db.sql(
            f"""SELECT scan_status, discrepancy_type, condition_mismatch, COUNT(*) AS n,
                       SUM(CASE WHEN asset IS NOT NULL AND asset != '' THEN 1 ELSE 0 END) AS booked
                FROM `tab{DT_LINE}` WHERE stocktake=%s
                GROUP BY scan_status, discrepancy_type, condition_mismatch""",
            (stocktake,), as_dict=True)
        out = {"book_count": 0, "checked_count": 0, "found_count": 0, "missing_count": 0,
               "surplus_count": 0, "mislocated_count": 0, "wrong_condition_count": 0,
               "unchecked_count": 0}
        for r in rows:
            n = int(r.n or 0)
            if r.scan_status != "Thừa":
                out["book_count"] += n
            if r.scan_status == "Chưa kiểm":
                out["unchecked_count"] += n
            else:
                out["checked_count"] += n
            if r.scan_status == "Có":
                out["found_count"] += n
            elif r.scan_status == "Không tìm thấy":
                out["missing_count"] += n
            elif r.scan_status == "Thừa":
                out["surplus_count"] += n
            if r.discrepancy_type == "Sai vị trí":
                out["mislocated_count"] += n
            if r.discrepancy_type == "Sai tình trạng" or r.condition_mismatch:
                out["wrong_condition_count"] += n
        return out

    @staticmethod
    def progress_by_department(stocktake: str) -> list[dict]:
        """Đã kiểm / tổng theo khoa trên sổ (BR-05-E3-24b)."""
        return frappe.db.sql(
            f"""SELECT l.book_department AS department, d.department_name,
                       COUNT(*) AS total,
                       SUM(CASE WHEN l.scan_status != 'Chưa kiểm' THEN 1 ELSE 0 END) AS checked,
                       SUM(CASE WHEN l.scan_status = 'Có' THEN 1 ELSE 0 END) AS found,
                       SUM(CASE WHEN l.scan_status = 'Không tìm thấy' THEN 1 ELSE 0 END) AS missing
                FROM `tab{DT_LINE}` l
                LEFT JOIN `tabAC Department` d ON d.name = l.book_department
                WHERE l.stocktake=%s AND l.scan_status != 'Thừa'
                GROUP BY l.book_department, d.department_name
                ORDER BY d.department_name""",
            (stocktake,), as_dict=True)

    @staticmethod
    def lines(stocktake: str, filters: list | None = None, *, fields: list[str] | None = None,
              start: int = 0, page_len: int = 0, order_by: str = "asset_name asc") -> list[dict]:
        f = [[DT_LINE, "stocktake", "=", stocktake]] + (filters or [])
        return frappe.get_all(DT_LINE, filters=f, fields=fields or ["*"], order_by=order_by,
                              limit_start=start, limit_page_length=page_len)

    @staticmethod
    def count_lines(stocktake: str, filters: list | None = None) -> int:
        f = [[DT_LINE, "stocktake", "=", stocktake]] + (filters or [])
        return frappe.db.count(DT_LINE, f)

    @staticmethod
    def unchecked_assets(stocktake: str, limit: int = 20) -> list[str]:
        return frappe.get_all(DT_LINE, filters={"stocktake": stocktake, "scan_status": "Chưa kiểm"},
                              pluck="asset", order_by="asset asc", limit_page_length=limit)

    @staticmethod
    def mark_unchecked_missing(stocktake: str, user: str) -> list[str]:
        """Hội đồng xác nhận: Chưa kiểm ⇒ Không tìm thấy (BR-05-E3-12). Trả mã tài sản."""
        assets = frappe.get_all(DT_LINE, filters={"stocktake": stocktake,
                                                  "scan_status": "Chưa kiểm"}, pluck="asset",
                                limit_page_length=0)
        if assets:
            frappe.db.sql(
                f"""UPDATE `tab{DT_LINE}` SET scan_status='Không tìm thấy', discrepancy_type='Thiếu',
                        scan_method='Hội đồng xác nhận', scanned_by=%s, scanned_at=%s,
                        modified=%s, modified_by=%s
                    WHERE stocktake=%s AND scan_status='Chưa kiểm'""",
                (user, now_datetime(), now_datetime(), user, stocktake))
        return [a for a in assets if a]

    # ── chồng phạm vi / cảnh báo điều chuyển ───────────────────────────────────
    @staticmethod
    def open_stocktakes_for_asset(asset: str, exclude: str | None = None) -> list[str]:
        rows = frappe.db.sql(
            f"""SELECT DISTINCT s.name FROM `tab{DT_LINE}` l
                JOIN `tab{DT_STK}` s ON s.name = l.stocktake
                WHERE l.asset=%s AND s.workflow_state IN %s AND s.name != %s""",
            (asset, OPEN_STATES, exclude or ""))
        return [r[0] for r in rows]

    @staticmethod
    def overlapping_open_assets(assets: list[str], exclude: str) -> list[str]:
        if not assets:
            return []
        rows = frappe.db.sql(
            f"""SELECT DISTINCT l.asset FROM `tab{DT_LINE}` l
                JOIN `tab{DT_STK}` s ON s.name = l.stocktake
                WHERE s.workflow_state IN %s AND s.name != %s AND l.asset IN %s
                LIMIT 20""",
            (OPEN_STATES, exclude, tuple(assets)))
        return [r[0] for r in rows]

    # ── hồ sơ mất ──────────────────────────────────────────────────────────────
    @staticmethod
    def open_loss_case(asset: str, exclude: str | None = None) -> str | None:
        return frappe.db.get_value(DT_LOSS, {
            "asset": asset, "name": ["!=", exclude or ""], "docstatus": ["<", 2],
            "workflow_state": ["not in", ["Found", "Written Off"]]}, "name")

    @staticmethod
    def loss_cases_pending() -> list[dict]:
        return frappe.get_all(DT_LOSS, filters={
            "docstatus": 0, "workflow_state": ["in", ["Draft", "Investigating",
                                                      "Submitted to Authority"]]},
            fields=["name", "asset", "asset_name", "discovered_date", "investigation_deadline",
                    "last_reminder_mark", "source_stocktake"], limit_page_length=0)

    @staticmethod
    def loss_cases_awaiting_writeoff() -> list[dict]:
        """Hồ sơ mất đã có quyết định, chưa ghi giảm (nhắc hạn ghi giảm sổ)."""
        return frappe.get_all(DT_LOSS, filters={"workflow_state": "Decided"},
                              fields=["name", "asset", "asset_name", "decision_no",
                                      "decision_date", "writeoff_deadline",
                                      "writeoff_reminder_mark"], limit_page_length=0)

    # ── tiện ích ───────────────────────────────────────────────────────────────
    @staticmethod
    def names(doctype: str, keys: set, field: str) -> dict[str, Any]:
        keys = {k for k in keys if k}
        if not keys:
            return {}
        return {r.name: r.get(field) for r in frappe.get_all(
            doctype, filters={"name": ["in", list(keys)]}, fields=["name", field],
            limit_page_length=0)}

    @staticmethod
    def list_for_user(doctype: str, filters: list, *, fields: list[str], start: int,
                      page_len: int, order_by: str = "modified desc") -> list[dict]:
        return frappe.get_list(doctype, filters=filters, fields=fields, order_by=order_by,
                               limit_start=start, limit_page_length=page_len)

    @staticmethod
    def count_for_user(doctype: str, filters: list) -> int:
        return len(frappe.get_list(doctype, filters=filters, pluck="name", limit_page_length=0))

    @staticmethod
    def closed_annual_stocktakes() -> list[dict]:
        return frappe.get_all(DT_STK, filters={"workflow_state": "Closed",
                                               "stocktake_type": "Định kỳ năm"},
                              fields=["name", "title", "reference_date", "book_count",
                                      "found_count", "missing_count", "location_rate"],
                              order_by="reference_date asc", limit_page_length=0)

    @staticmethod
    def annual_exists(year: int) -> bool:
        return bool(frappe.db.exists(DT_STK, {
            "stocktake_type": "Định kỳ năm", "docstatus": ["<", 2],
            "workflow_state": ["!=", "Cancelled"],
            "reference_date": ["between", [f"{year}-01-01", f"{year}-12-31"]]}))
