# Copyright (c) 2026, AssetCore Team
"""Repository — kế hoạch thay máy (IMM-13) và ngân sách năm (IMM-01)."""
from __future__ import annotations

import frappe

from .base import BaseRepository

DT_REPLACEMENT = "IMM Replacement Plan"
DT_BUDGET = "IMM Annual Budget"
_IN_USE = ("Active", "Under Maintenance", "Under Repair", "Calibrating", "Out of Service")


class ReplacementPlanRepo(BaseRepository):
    DOCTYPE = DT_REPLACEMENT

    @staticmethod
    def signals(repair_since: str) -> list[dict]:
        """Tuổi, tiền sửa và số lần hỏng của mọi máy thuộc sở hữu bệnh viện đang dùng.

        ``repair_since``: chỉ đếm lần sửa hoàn thành từ ngày này.
        """
        return frappe.db.sql(
            """SELECT a.name AS asset, a.asset_name, a.department, a.asset_category,
                      a.useful_life_years, a.gross_purchase_amount,
                      COALESCE(a.in_service_date, a.commissioning_date) AS used_from,
                      IFNULL(c.repair_cost, 0) AS repair_cost, IFNULL(r.repairs, 0) AS repairs
               FROM `tabAC Asset` a
               LEFT JOIN (SELECT asset, SUM(amount) AS repair_cost FROM `tabIMM Asset Cost Entry`
                          WHERE status = 'Active' AND cost_type = 'Sửa chữa' GROUP BY asset) c
                      ON c.asset = a.name
               LEFT JOIN (SELECT asset_ref, COUNT(*) AS repairs FROM `tabAsset Repair`
                          WHERE status IN ('Completed', 'Cannot Repair') AND open_datetime >= %(since)s
                          GROUP BY asset_ref) r ON r.asset_ref = a.name
               WHERE a.lifecycle_status IN %(st)s
                 AND IFNULL(a.ownership, '') != 'Đặt, mượn, thuê của bên thứ ba'""",
            {"since": repair_since, "st": _IN_USE}, as_dict=True)


class AnnualBudgetRepo(BaseRepository):
    DOCTYPE = DT_BUDGET

    @staticmethod
    def spent(year: int) -> dict[str, float]:
        """``{loại chi phí: đã chi}`` trong năm, từ sổ chi phí."""
        return {t: float(v or 0) for t, v in frappe.db.sql(
            """SELECT cost_type, SUM(amount) FROM `tabIMM Asset Cost Entry`
               WHERE status = 'Active' AND posting_date BETWEEN %s AND %s GROUP BY cost_type""",
            (f"{year}-01-01", f"{year}-12-31"))}

    @staticmethod
    def spent_by_quarter(year: int) -> list[float]:
        """Đã chi từng quý (không tính tiền thu từ thanh lý)."""
        got = {int(q): float(v or 0) for q, v in frappe.db.sql(
            """SELECT QUARTER(posting_date), SUM(amount) FROM `tabIMM Asset Cost Entry`
               WHERE status = 'Active' AND cost_type != 'Thu từ thanh lý'
                 AND posting_date BETWEEN %s AND %s GROUP BY QUARTER(posting_date)""",
            (f"{year}-01-01", f"{year}-12-31"))}
        return [got.get(q, 0.0) for q in (1, 2, 3, 4)]
