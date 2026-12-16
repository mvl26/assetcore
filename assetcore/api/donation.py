# Copyright (c) 2026, AssetCore Team
"""P1-E7 — IMM-04 Tiếp nhận thiết bị tài trợ (docs/imm-04/05 §P1-E7).

Lớp HTTP mỏng: parse + cap tham số rồi gọi ``services/donation.py``. Gate capability
(``donation.*``) và mọi quy tắc nghiệp vụ (BR-04-30…53) nằm ở service.
"""
from __future__ import annotations

import frappe

from assetcore.services import donation as svc
from assetcore.utils.api_handler import handle, parse_json


@frappe.whitelist()
def list_donation_offers(filters: str = "", page: int = 1, page_size: int = 20) -> dict:
    """Danh sách đề nghị tài trợ (lọc trạng thái, bên tặng, hình thức, năm)."""
    return handle(svc.list_donation_offers, parse_json(filters, default={}),
                  page=max(1, int(page or 1)),
                  page_size=max(1, min(int(page_size or 20), 100)))


@frappe.whitelist()
def get_donation_offer(name: str) -> dict:
    """Chi tiết + đánh giá + ``allowed_actions`` + phiếu nghiệm thu đã sinh."""
    return handle(svc.get_donation_offer, name)


@frappe.whitelist(methods=["POST"])
def create_donation_offer(payload: str = "", from_needs_request: str = "") -> dict:
    """Tạo đề nghị (BR-04-30/31); ``from_needs_request`` điền sẵn khoa, model."""
    return handle(svc.create_donation_offer, parse_json(payload, default={}),
                  from_needs_request=from_needs_request or None)


@frappe.whitelist(methods=["POST"])
def update_donation_offer(name: str, payload: str = "") -> dict:
    """Sửa trường được phép theo trạng thái."""
    return handle(svc.update_donation_offer, name, parse_json(payload, default={}))


@frappe.whitelist(methods=["POST"])
def answer_donation_criteria(name: str, answers: str = "") -> dict:
    """Trả lời tiêu chí đánh giá (BR-04-32/33) → điểm + cờ tiêu chí loại trừ."""
    return handle(svc.answer_donation_criteria, name, parse_json(answers, default=[]))


@frappe.whitelist(methods=["POST"])
def transition_donation_offer(name: str, action: str, values: str = "") -> dict:
    """Chuyển trạng thái D01–D09 theo khoá ``action`` (BR-04-32…48)."""
    return handle(svc.transition_donation_offer, name, action,
                  values=parse_json(values, default={}))


@frappe.whitelist(methods=["POST"])
def cancel_donation_offer(name: str, reason: str = "") -> dict:
    """Huỷ tiếp nhận sau quyết định (BR-04-49)."""
    return handle(svc.cancel_donation_offer, name, reason)


@frappe.whitelist()
def preview_donation_rules(name: str = "", payload: str = "") -> dict:
    """Xem trước định mức, thẩm quyền, phân bổ giá trị (BR-04-36/37/39) — không ghi."""
    return handle(svc.preview_donation_rules, name=name or None,
                  payload=parse_json(payload, default={}))


@frappe.whitelist()
def list_donation_templates() -> dict:
    """Danh sách template bộ tiêu chí (ADR-IMM04-E7-03)."""
    return handle(svc.list_donation_templates)


@frappe.whitelist(methods=["POST"])
def save_donation_template(payload: str = "") -> dict:
    """Tạo/sửa template bộ tiêu chí."""
    return handle(svc.save_donation_template, parse_json(payload, default={}))


@frappe.whitelist()
def get_donation_print(name: str, template: str = "assessment_sheet") -> dict:
    """Bản in HTML: ``assessment_sheet`` | ``decline_letter`` (PF-E7-01/02)."""
    return handle(svc.get_donation_print, name, template)


@frappe.whitelist()
def get_annual_donation_report(year: int = 0) -> dict:
    """Báo cáo tài trợ theo năm (RP-E7-01)."""
    return handle(svc.get_annual_donation_report, int(year or 0))
