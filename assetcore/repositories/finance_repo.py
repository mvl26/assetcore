# Copyright (c) 2026, AssetCore Team
"""Tier 3 — truy cập dữ liệu tài chính tài sản (P1-E5, IMM-00).

Sổ chi phí vòng đời (``IMM Asset Cost Entry``), luật hao mòn (``IMM Wear Rate Rule``),
ánh xạ và hàng đợi bút toán ERPNext (``IMM Accounting Mapping``/``Posting``).

Truy vấn tổng hợp (TCO, báo cáo, cảnh báo, hàng đợi) là logic miền toàn viện ⇒ scope
"internal" (``frappe.get_all``/SQL); danh sách cho người dùng đi qua
``BaseRepository.list`` scope "user" (áp DocPerm). Spec: docs/imm-00/04 §P1-E5.
"""
from __future__ import annotations

from datetime import date
from typing import Any

import frappe

from assetcore.repositories.base import BaseRepository

DT_COST = "IMM Asset Cost Entry"
DT_RULE = "IMM Wear Rate Rule"
DT_MAPPING = "IMM Accounting Mapping"
DT_POSTING = "IMM Accounting Posting"
DT_ASSET = "AC Asset"
DT_SCHED = "AC Asset Depreciation Schedule"

COST_STATUS_ACTIVE = "Active"
COST_STATUS_CANCELLED = "Cancelled"


class CostEntryRepo(BaseRepository):
    """Dòng chi phí vòng đời."""

    DOCTYPE = DT_COST

    @staticmethod
    def lock_active(source_doctype: str, source_name: str, cost_type: str) -> str | None:
        """Dòng ``Active`` của khoá (nguồn, loại) — ``FOR UPDATE`` để idempotent (BR-00-67)."""
        rows = frappe.db.sql(
            f"""SELECT name FROM `tab{DT_COST}`
                WHERE source_doctype = %s AND source_name = %s AND cost_type = %s
                  AND status = %s
                LIMIT 1 FOR UPDATE""",
            (source_doctype, source_name, cost_type, COST_STATUS_ACTIVE),
        )
        return rows[0][0] if rows else None

    @staticmethod
    def active_for_source(source_doctype: str, source_name: str) -> list[dict]:
        return frappe.get_all(
            DT_COST,
            filters={"source_doctype": source_doctype, "source_name": source_name,
                     "status": COST_STATUS_ACTIVE},
            fields=["name", "asset", "cost_type", "amount"],
        )

    @staticmethod
    def sum_by_type(asset: str, from_date: Any = None, to_date: Any = None) -> dict[str, float]:
        """Tổng ``amount`` dòng ``Active`` theo ``cost_type`` cho 1 tài sản."""
        cond, params = _date_clause(from_date, to_date)
        rows = frappe.db.sql(
            f"""SELECT cost_type, SUM(amount) AS total, COUNT(*) AS n
                FROM `tab{DT_COST}`
                WHERE asset = %(asset)s AND status = 'Active' {cond}
                GROUP BY cost_type""",
            {"asset": asset, **params}, as_dict=True,
        )
        return {r.cost_type: float(r.total or 0) for r in rows}

    @staticmethod
    def aggregate(from_date: Any = None, to_date: Any = None,
                  department: str | None = None) -> list[dict]:
        """(asset, department, device_model, cost_type, total) — cho báo cáo BC-09."""
        cond, params = _date_clause(from_date, to_date)
        if department:
            cond += " AND department = %(department)s"
            params["department"] = department
        return frappe.db.sql(
            f"""SELECT asset, IFNULL(department, '') AS department,
                       IFNULL(device_model, '') AS device_model, cost_type,
                       SUM(amount) AS total
                FROM `tab{DT_COST}`
                WHERE status = 'Active' {cond}
                GROUP BY asset, department, device_model, cost_type""",
            params, as_dict=True,
        )

    @staticmethod
    def repair_totals_since(since: date, cost_types: tuple[str, ...]) -> list[dict]:
        """Tổng chi phí sửa chữa/phụ tùng theo tài sản từ ``since`` (BR-00-77)."""
        ph = ", ".join(["%s"] * len(cost_types))
        return frappe.db.sql(
            f"""SELECT c.asset, SUM(c.amount) AS total, a.gross_purchase_amount AS gross,
                       a.asset_name
                FROM `tab{DT_COST}` c JOIN `tab{DT_ASSET}` a ON a.name = c.asset
                WHERE c.status = 'Active' AND c.posting_date >= %s AND c.cost_type IN ({ph})
                GROUP BY c.asset, a.gross_purchase_amount, a.asset_name""",
            (since, *cost_types), as_dict=True,
        )


class WearRateRuleRepo(BaseRepository):
    DOCTYPE = DT_RULE

    @staticmethod
    def fetch(name: str) -> dict | None:
        return frappe.db.get_value(
            DT_RULE, name,
            ["name", "rule_code", "asset_class_name", "applies_to_regime", "useful_life_years",
             "annual_wear_rate", "legal_reference", "effective_from", "effective_to"],
            as_dict=True,
        )


    @staticmethod
    def versions_of(asset_class_name: str, regime: str | None) -> list[dict]:
        """Mọi phiên bản (cùng loại tài sản + chế độ kế toán), cũ → mới theo hiệu lực."""
        return frappe.get_all(
            DT_RULE, filters={"asset_class_name": asset_class_name,
                              "applies_to_regime": regime or ""},
            fields=["name", "rule_code", "asset_class_name", "applies_to_regime",
                    "useful_life_years", "annual_wear_rate", "legal_reference",
                    "effective_from", "effective_to"],
            order_by="effective_from asc")

    @staticmethod
    def categories_without_rule(limit: int = 50) -> tuple[int, list[str]]:
        """Nhóm tài sản đang dùng chưa gán luật hao mòn: (tổng, tên ≤ ``limit``)."""
        flt: dict = {"wear_rate_rule": ["is", "not set"]}
        if frappe.get_meta("AC Asset Category").has_field("is_active"):
            flt["is_active"] = 1
        names = frappe.get_all("AC Asset Category", filters=flt, pluck="category_name",
                               order_by="category_name asc", limit_page_length=0)
        return len(names), names[:limit]


class AccountingMappingRepo(BaseRepository):
    DOCTYPE = DT_MAPPING

    @staticmethod
    def active(company: str) -> list[dict]:
        return frappe.get_all(DT_MAPPING, filters={"company": company, "is_active": 1},
                              fields=["*"], order_by="name asc")


class AccountingPostingRepo(BaseRepository):
    DOCTYPE = DT_POSTING

    @staticmethod
    def find_key(event_type: str, source_doctype: str, source_name: str,
                 period: str | None) -> str | None:
        return frappe.db.get_value(DT_POSTING, {
            "event_type": event_type, "source_doctype": source_doctype,
            "source_name": source_name, "period": period or "",
            "status": ("!=", "Cancelled"),
        }, "name")

    @staticmethod
    def pending(limit: int) -> list[str]:
        return frappe.get_all(DT_POSTING, filters={"status": "Pending"}, pluck="name",
                              order_by="creation asc", limit_page_length=limit)

    @staticmethod
    def for_source(source_doctype: str, source_name: str) -> list[dict]:
        return frappe.get_all(DT_POSTING, filters={"source_doctype": source_doctype,
                                                   "source_name": source_name},
                              fields=["name", "status", "journal_entry"])

    @staticmethod
    def drafted_wear(company: str) -> list[dict]:
        return frappe.get_all(DT_POSTING, filters={"event_type": "Hao mòn", "company": company,
                                                   "status": "Drafted"},
                              fields=["name", "period", "journal_entry"])

    @staticmethod
    def by_status(status: str) -> list[dict]:
        return frappe.get_all(DT_POSTING, filters={"status": status},
                              fields=["name", "journal_entry"])


class DepreciationRepo:
    """Đọc dòng lịch hao mòn cho tổng hợp kỳ (bút toán hao mòn, BR-00-83)."""

    @staticmethod
    def unjournaled_until(end: date) -> list[dict]:
        """Kỳ đã thực thi, chưa gắn JE, tới ``end`` — tài sản của bệnh viện (BR-00-81/83)."""
        has_own = frappe.get_meta(DT_ASSET).has_field("ownership")
        own = ("AND IFNULL(a.ownership, 'Sở hữu của bệnh viện') = 'Sở hữu của bệnh viện'"
               if has_own else "")
        has_fs = frappe.get_meta(DT_ASSET).has_field("funding_source")
        fs = "IFNULL(a.funding_source, '')" if has_fs else "''"
        return frappe.db.sql(
            f"""SELECT d.name, d.parent AS asset, d.depreciation_amount AS amount,
                       a.asset_category, {fs} AS funding_source,
                       IFNULL(a.department, '') AS department
                FROM `tab{DT_SCHED}` d JOIN `tab{DT_ASSET}` a ON a.name = d.parent
                WHERE d.status = 'Executed' AND d.scheduled_date <= %s
                  AND IFNULL(d.journal_entry, '') = '' AND d.parenttype = 'AC Asset' {own}""",
            (end,), as_dict=True,
        )


def _date_clause(from_date: Any, to_date: Any) -> tuple[str, dict]:
    cond, params = "", {}
    if from_date:
        cond += " AND posting_date >= %(from_date)s"
        params["from_date"] = from_date
    if to_date:
        cond += " AND posting_date <= %(to_date)s"
        params["to_date"] = to_date
    return cond, params
