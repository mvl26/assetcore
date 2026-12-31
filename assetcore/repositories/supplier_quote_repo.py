# Copyright (c) 2026, AssetCore Team
"""Repository — hỏi giá và cổng nhà cung cấp (IMM-03)."""
from __future__ import annotations

import frappe

from .base import BaseRepository
from .placed_agreement_repo import PlacedAgreementRepo

DT_QUOTE = "IMM Quotation Request"


class QuotationRequestRepo(BaseRepository):
    DOCTYPE = DT_QUOTE


class SupplierPortalRepo:
    """Những gì một kỹ thuật viên của nhà cung cấp được xem: đúng việc và hợp đồng của họ."""

    @staticmethod
    def suppliers_of(user: str) -> list[str]:
        return PlacedAgreementRepo.vendor_suppliers(user)

    @staticmethod
    def open_repairs(user: str) -> list[dict]:
        return frappe.get_all(
            "Asset Repair", filters={"assigned_to": user, "docstatus": ["!=", 2],
                                     "status": ["not in", ["Completed", "Cannot Repair", "Cancelled"]]},
            fields=["name", "asset_ref as asset", "status", "priority", "failure_description", "open_datetime"],
            order_by="open_datetime asc", limit_page_length=50)

    @staticmethod
    def open_pms(user: str) -> list[dict]:
        return frappe.get_all(
            "PM Work Order", filters={"assigned_to": user, "docstatus": ["!=", 2],
                                      "status": ["not in", ["Completed", "Cancelled"]]},
            fields=["name", "asset_ref as asset", "status", "due_date"],
            order_by="due_date asc", limit_page_length=50)

    @staticmethod
    def contracts(suppliers: list[str]) -> list[dict]:
        return frappe.get_all(
            "Service Contract", filters={"supplier": ["in", suppliers], "docstatus": ["!=", 2]},
            fields=["name", "contract_code", "contract_title", "contract_start", "contract_end",
                    "sla_response_hours"], order_by="contract_end desc", limit_page_length=20)

    @staticmethod
    def latest_scorecard(suppliers: list[str]) -> dict | None:
        rows = frappe.get_all(
            "IMM Vendor Scorecard", filters={"supplier": ["in", suppliers]},
            fields=["name", "period_year", "period_quarter", "overall_score"],
            order_by="period_year desc, period_quarter desc", limit_page_length=1)
        return rows[0] if rows else None
