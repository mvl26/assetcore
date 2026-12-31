# Copyright (c) 2026, AssetCore Team
"""IMM-00 / P1-E5 — API tài chính tài sản: chi phí vòng đời (BC-09), hao mòn TT 141/2025,
và adapter kế toán ERPNext (§11.2, D1). Kê khai tài sản công (BC-15) có MỘT bản duy nhất:
``assetcore.api.imm05.get_public_asset_report`` (F-12 cũ đã bỏ, PO chốt 16/12/2026).

Namespace ``assetcore.api.finance`` (tách khỏi ``api/imm00.py``). Tier 1 mỏng: gate
capability là câu lệnh đầu, parse/cap tham số, gọi service qua ``handle``.
Spec: docs/imm-00/05_API_Specification.md §P1-E5 (F-01…F-14).
"""
from __future__ import annotations

import frappe

from assetcore.services import cost_ledger, depreciation_tt141, repair_cost, wear_rate_import
from assetcore.services.accounting import erpnext_adapter
from assetcore.services.shared import rbac
from assetcore.utils.api_handler import handle, parse_json

_PAGE_MAX = 100


def _page(page, page_size) -> tuple[int, int]:
    return max(1, int(page or 1)), max(1, min(int(page_size or 20), _PAGE_MAX))


# ── Chi phí vòng đời (BC-09) ─────────────────────────────────────────────────

@frappe.whitelist()
def get_asset_tco(asset: str, from_date: str = "", to_date: str = "") -> dict:
    """F-01 — chi phí vòng đời 1 thiết bị."""
    rbac.require("cost.read")
    return handle(cost_ledger.get_tco, asset, from_date or None, to_date or None)


@frappe.whitelist()
def list_cost_entries(asset: str = "", device_model: str = "", department: str = "",
                      cost_type: str = "", status: str = "", from_date: str = "",
                      to_date: str = "", include_cancelled: int = 0, page: int = 1,
                      page_size: int = 20) -> dict:
    """F-02 — dòng chi phí (mới nhất trước)."""
    rbac.require("cost.read")
    pg, ps = _page(page, page_size)
    filters = {"asset": asset, "device_model": device_model, "department": department,
               "cost_type": cost_type, "status": status, "from_date": from_date,
               "to_date": to_date, "include_cancelled": int(include_cancelled or 0)}
    return handle(cost_ledger.list_cost_entries, filters, page=pg, page_size=ps)


@frappe.whitelist(methods=["POST"])
def create_manual_cost_entry(asset: str, amount: float, period_from: str, period_to: str,
                             note: str = "") -> dict:
    """F-03 — kế toán nhập chi phí «Năng lượng, vận hành» theo kỳ."""
    rbac.require("cost.create_manual")
    return handle(cost_ledger.record_manual, asset, float(amount or 0), period_from,
                  period_to, note)


@frappe.whitelist()
def get_tco_report(group_by: str = "asset", from_date: str = "", to_date: str = "",
                   department: str = "") -> dict:
    """F-04 — báo cáo chi phí vòng đời nhóm theo thiết bị/model/khoa."""
    rbac.require("cost.read")
    return handle(cost_ledger.get_tco_report, group_by, from_date or None, to_date or None,
                  department or None)


@frappe.whitelist()
def get_source_costs(doctype: str, name: str) -> dict:
    """F-13 — ô chi phí của phiếu PM/sửa chữa/hiệu chuẩn/kiểm định + cờ được sửa."""
    return handle(cost_ledger.get_source_costs, doctype, name)


@frappe.whitelist(methods=["POST"])
def set_source_costs(doctype: str, name: str, costs: str = "") -> dict:
    """F-14 — ghi ô chi phí lên phiếu chưa hoàn thành (gate ``<miền>.write`` trong service)."""
    return handle(cost_ledger.set_source_costs, doctype, name, parse_json(costs, default={}))


# ── Hao mòn TT 141/2025 ──────────────────────────────────────────────────────

@frappe.whitelist()
def list_wear_rate_rules(include_expired: int = 0) -> dict:
    """F-05 — danh mục luật hao mòn."""
    rbac.require("asset.read")
    return handle(depreciation_tt141.list_wear_rate_rules, bool(int(include_expired or 0)))


@frappe.whitelist(methods=["POST"])
def save_wear_rate_rule(payload: str = "") -> dict:
    """F-05 — tạo/sửa luật hao mòn (+ gán cho nhóm tài sản qua ``categories``)."""
    rbac.require("accounting.configure")
    return handle(depreciation_tt141.save_wear_rate_rule, parse_json(payload, default={}))


@frappe.whitelist(methods=["POST"])
def import_wear_rate_rules(filename: str, content: str, dry_run: int = 1) -> dict:
    """F-05b — kiểm tra / nhập bảng tỷ lệ TT 141 Phụ lục 1 từ Excel (``content`` base64)."""
    rbac.require("accounting.configure")
    return handle(wear_rate_import.import_wear_rate_rules, filename, content,
                  bool(int(dry_run or 0)))


@frappe.whitelist()
def download_wear_rate_template() -> None:
    """F-05b — file mẫu nhập tỷ lệ hao mòn (chỉ hướng dẫn, không có số)."""
    rbac.require("accounting.configure")
    frappe.local.response.filename = "mau_ty_le_hao_mon_tt141.xlsx"
    frappe.local.response.filecontent = wear_rate_import.template_bytes()
    frappe.local.response.type = "download"


@frappe.whitelist(methods=["POST"])
def change_asset_wear_rule(asset: str, wear_rate_rule: str, reason: str = "") -> dict:
    """F-06 — đổi luật hao mòn của 1 tài sản (giữ kỳ đã ghi, bắt buộc lý do)."""
    rbac.require("accounting.configure")
    return handle(depreciation_tt141.change_asset_wear_rule, asset, wear_rate_rule, reason)


# ── Kế toán ERPNext (§11.2) ──────────────────────────────────────────────────

@frappe.whitelist()
def get_accounting_status() -> dict:
    """F-07 — adapter bật/tắt + lý do."""
    rbac.require("accounting.read")
    return handle(erpnext_adapter.get_status)


@frappe.whitelist()
def list_accounting_postings(status: str = "", event_type: str = "", period: str = "",
                             page: int = 1, page_size: int = 20) -> dict:
    """F-08 — hàng đợi bút toán."""
    rbac.require("accounting.read")
    pg, ps = _page(page, page_size)
    return handle(erpnext_adapter.list_postings,
                  {"status": status, "event_type": event_type, "period": period},
                  page=pg, page_size=ps)


@frappe.whitelist(methods=["POST"])
def retry_posting(name: str) -> dict:
    """F-09 — chạy lại bút toán bị bỏ qua/lỗi."""
    rbac.require("accounting.configure")
    return handle(erpnext_adapter.retry_posting, name)


@frappe.whitelist()
def get_reconciliation(period: str = "") -> dict:
    """F-10 — đối chiếu AssetCore ↔ ERPNext."""
    rbac.require("accounting.read")
    return handle(erpnext_adapter.get_reconciliation, period or None)


@frappe.whitelist()
def list_accounting_mappings() -> dict:
    """F-11 — danh sách ánh xạ tài khoản."""
    rbac.require("accounting.read")
    return handle(erpnext_adapter.list_mappings)


@frappe.whitelist(methods=["POST"])
def save_accounting_mapping(payload: str = "") -> dict:
    """F-11 — tạo/sửa ánh xạ tài khoản (kèm ``account_errors`` khi TK không tồn tại)."""
    rbac.require("accounting.configure")
    return handle(erpnext_adapter.save_mapping, parse_json(payload, default={}))


# ── Hạn mức và duyệt chi sửa chữa (G6-15) ────────────────────────────────────

@frappe.whitelist()
def list_approval_limits() -> dict:
    """Hạn mức duyệt chi theo vai trò."""
    rbac.require("repair_cost.read")
    return handle(repair_cost.list_limits)


@frappe.whitelist(methods=["POST"])
def save_approval_limit(payload: str = "") -> dict:
    """Thêm hoặc sửa một hạn mức."""
    rbac.require("approval_limit.write")
    return handle(repair_cost.save_limit, parse_json(payload, default={}))


@frappe.whitelist()
def get_repair_cost_status(repair: str) -> dict:
    """Tình hình duyệt chi của một phiếu sửa."""
    rbac.require("repair.read")
    return handle(repair_cost.get_repair_cost_status, repair)


@frappe.whitelist()
def list_repair_cost_requests(status: str = "", page: int = 1, page_size: int = 20) -> dict:
    """Danh sách phiếu xin duyệt chi."""
    rbac.require("repair_cost.read")
    return handle(repair_cost.list_requests, status, page, page_size)


@frappe.whitelist(methods=["POST"])
def request_repair_cost(repair: str, amount: float, reason: str = "", quotation: str = "") -> dict:
    """Xin duyệt chi cho phiếu sửa."""
    rbac.require("repair.write")
    return handle(repair_cost.request_approval, repair, amount, reason, quotation)


@frappe.whitelist(methods=["POST"])
def decide_repair_cost(name: str, approve: int, note: str = "") -> dict:
    """Duyệt hoặc từ chối chi."""
    rbac.require("repair_cost.read")
    return handle(repair_cost.decide, name, approve, note)
