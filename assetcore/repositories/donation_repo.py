# Copyright (c) 2026, AssetCore Team
"""Tier 3 — truy cập dữ liệu TIẾP NHẬN TÀI TRỢ (P1-E7, IMM-04).

Truy vấn nội bộ (phiếu nghiệm thu sinh từ offer, job nhắc hằng ngày, template mặc định) là
logic miền ⇒ ``frappe.get_all``. Danh sách cho người dùng đi qua ``frappe.get_list`` (áp
DocPerm — LL-BE-42: ``total`` đếm bằng cùng truy vấn với ``items``).

Spec: docs/imm-04/04_Backend_Design.md §P1-E7.
"""
from __future__ import annotations

from typing import Any

import frappe

DT_OFFER = "IMM Donation Offer"
DT_ITEM = "IMM Donation Item"
DT_CRITERION = "IMM Donation Criterion"
DT_TEMPLATE = "IMM Donation Checklist Template"
DT_COMM = "Asset Commissioning"
DT_ASSET = "AC Asset"
DT_MODEL = "IMM Device Model"
DT_DEPT = "AC Department"
DT_PROFILE = "IMM Hospital Profile"

_LIST_FIELDS = ["name", "donor_name", "donor_type", "donation_form", "receiving_department",
                "workflow_state", "docstatus", "recognized_value", "has_used_equipment",
                "assessment_score", "critical_fail", "commissioning_count",
                "commissioning_closed_count", "creation", "modified", "state_changed_on"]


class DonationRepo:
    """Đọc/ghi phụ trợ cho ``IMM Donation Offer`` và phiếu nghiệm thu sinh ra."""

    DOCTYPE = DT_OFFER

    @staticmethod
    def exists(name: str) -> bool:
        return bool(name and frappe.db.exists(DT_OFFER, name))

    @staticmethod
    def offer_header(name: str) -> dict:
        return frappe.db.get_value(DT_OFFER, name, ["name", "docstatus", "workflow_state",
                                                    "received_date", "donor_name"],
                                   as_dict=True) or {}

    # ── template ────────────────────────────────────────────────────────────
    @staticmethod
    def default_templates() -> list[dict]:
        return frappe.get_all(DT_TEMPLATE, filters={"is_default": 1},
                              fields=["name", "effective_from", "effective_to", "legal_reference"],
                              order_by="effective_from desc, name asc")

    @staticmethod
    def template_items(template: str) -> list[dict]:
        return frappe.get_all("IMM Donation Checklist Item",
                              filters={"parent": template, "parenttype": DT_TEMPLATE},
                              fields=["name", "criterion_group", "question", "is_critical",
                                      "applies_to", "sort_order", "item_key", "idx"],
                              order_by="sort_order asc, idx asc")

    @staticmethod
    def list_templates() -> list[dict]:
        return frappe.get_list(DT_TEMPLATE, fields=["name", "template_name", "is_default",
                                                    "legal_reference", "effective_from",
                                                    "effective_to", "modified"],
                               order_by="effective_from desc", limit_page_length=0)

    # ── phiếu nghiệm thu ───────────────────────────────────────────────────
    @staticmethod
    def commissionings(offer: str) -> list[dict]:
        return frappe.get_all(DT_COMM, filters={"donation_offer": offer},
                              fields=["name", "workflow_state", "docstatus", "final_asset",
                                      "donation_item_row", "donation_unit_index", "master_item",
                                      "vendor_serial_no", "purchase_price"],
                              order_by="creation asc, name asc")

    @staticmethod
    def commissioning_for_unit(offer: str, row: str, index: int) -> str | None:
        return frappe.db.get_value(DT_COMM, {"donation_offer": offer, "donation_item_row": row,
                                             "donation_unit_index": index,
                                             "docstatus": ["<", 2]}, "name")

    @staticmethod
    def commissioning_source(name: str) -> dict:
        return frappe.db.get_value(DT_COMM, name, ["source_type", "donation_offer"],
                                   as_dict=True) or {}

    @staticmethod
    def set_offer(name: str, values: dict) -> None:
        frappe.db.set_value(DT_OFFER, name, values, update_modified=False)

    # ── danh sách / báo cáo ─────────────────────────────────────────────────
    @staticmethod
    def list_for_user(filters: list, *, start: int, page_len: int) -> list[Any]:
        return frappe.get_list(DT_OFFER, filters=filters, fields=_LIST_FIELDS,
                               order_by="modified desc", start=start, page_length=page_len)

    @staticmethod
    def count_for_user(filters: list) -> int:
        return len(frappe.get_list(DT_OFFER, filters=filters, pluck="name",
                                   limit_page_length=0))

    @staticmethod
    def offers_for_report(year: int) -> list[Any]:
        return frappe.get_list(
            DT_OFFER,
            filters=[[DT_OFFER, "creation", ">=", f"{year}-01-01"],
                     [DT_OFFER, "creation", "<", f"{year + 1}-01-01"]],
            fields=["name", "donor_name", "donor_type", "donation_form", "workflow_state",
                    "docstatus", "recognized_value"],
            limit_page_length=0)

    @staticmethod
    def unit_counts(offers: list[str]) -> dict[str, int]:
        if not offers:
            return {}
        rows = frappe.get_all(DT_ITEM, filters={"parent": ["in", offers], "parenttype": DT_OFFER},
                              fields=["parent", "qty"])
        out: dict[str, int] = {}
        for r in rows:
            out[r.parent] = out.get(r.parent, 0) + int(r.qty or 0)
        return out

    @staticmethod
    def stale_candidates(states: tuple[str, ...]) -> list[Any]:
        return frappe.get_all(DT_OFFER, filters={"workflow_state": ["in", list(states)],
                                                 "docstatus": ["<", 2]},
                              fields=["name", "donor_name", "workflow_state", "state_changed_on",
                                      "creation", "last_reminded_on", "owner"])

    @staticmethod
    def names(doctype: str, ids: set, field: str) -> dict[str, str]:
        ids = {i for i in ids if i}
        if not ids:
            return {}
        rows = frappe.get_all(doctype, filters={"name": ["in", list(ids)]},
                              fields=["name", field])
        return {r.name: r.get(field) for r in rows}

    @staticmethod
    def authority_rules() -> list[Any]:
        return frappe.get_all("IMM Donation Authority Rule",
                              filters={"parent": DT_PROFILE, "parenttype": DT_PROFILE},
                              fields=["donation_form", "min_value", "max_value", "authority_level",
                                      "legal_reference", "effective_from", "effective_to"])

    @staticmethod
    def needs_request(name: str) -> dict:
        return frappe.db.get_value("IMM Needs Request", name,
                                   ["name", "requesting_department", "device_model_ref",
                                    "quantity", "funding_source"], as_dict=True) or {}
