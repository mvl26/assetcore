# Copyright (c) 2026, AssetCore Team
"""P1-E8 (IMM-10 thu hồi) — dựng DocType + chuyển dữ liệu thông báo cũ + rule RECALL-001.

1. Nạp ``IMM Recall Affected Model`` / ``IMM Recall Asset Action`` / ``IMM Recall Notice`` và
   section "Định danh sản xuất và thu hồi" mới ở cuối ``ac_asset.json`` /
   ``asset_commissioning.json``.
2. Thông báo trước E8 (chỉ có ``status`` Active/Closed, 1 ``device_model``): đặt
   ``workflow_state`` tương ứng (ADR-IMM10-03), chép ``device_model`` vào bảng
   ``affected_models``. Chưa chạy đối chiếu ⇒ API mobile vẫn cảnh báo theo model (BR-10-28).
3. BR-10-27: tài sản mint từ nghiệm thu có ``udi_code`` = mã QR nội bộ ⇒ chuyển sang
   ``internal_tag_qr``, xoá khỏi ``udi_code``.
4. ``IMM Compliance Rule`` ``RECALL-001`` (BR-10-19) nếu chưa có.

Idempotent. Spec: docs/imm-10/04 §P1-E8.
"""
from __future__ import annotations

import json

import frappe

RECALL_001 = {
    "doctype": "IMM Compliance Rule",
    "rule_code": "RECALL-001",
    "rule_name": "Tỷ lệ dòng thu hồi được xử lý đúng hạn",
    "source_module": "IMM-10",
    "category": "Safety",
    "severity": "High",
    "evaluation_frequency": "Daily",
    "data_source_doctype": "IMM Recall Asset Action",
    "regulatory_reference": "NĐ 98/2021/NĐ-CP Đ33–Đ39",
    "owner_role": "Recall Manager",
    "is_active": 1,
    "threshold_definition": json.dumps({
        "metric": "ratio", "op": "<", "value": 100,
        "numerator_filters": {"deadline_status": "Đúng hạn"},
        "denominator_filters": {"deadline_status": ["in", ["Đúng hạn", "Trễ hạn", "Quá hạn"]]},
    }, ensure_ascii=False),
}


def ensure_recall_001() -> str:
    """Tạo rule RECALL-001 nếu chưa có. Returns tên rule."""
    if frappe.db.exists("IMM Compliance Rule", "RECALL-001"):
        return "RECALL-001"
    doc = frappe.get_doc(RECALL_001)
    doc.flags.ignore_links = True
    doc.insert(ignore_permissions=True)
    return doc.name


def backfill_notices() -> int:
    """Thông báo cũ: workflow_state theo status + bảng affected_models từ device_model."""
    n = 0
    for r in frappe.get_all("IMM Recall Notice",
                            fields=["name", "status", "workflow_state", "device_model"]):
        if not r.workflow_state:
            state = {"Active": "Active", "Closed": "Closed"}.get(r.status or "", "Draft")
            frappe.db.set_value("IMM Recall Notice", r.name, "workflow_state", state,
                                update_modified=False)
            n += 1
        if r.device_model and not frappe.db.exists("IMM Recall Affected Model",
                                                    {"parent": r.name}):
            frappe.get_doc({
                "doctype": "IMM Recall Affected Model", "parent": r.name,
                "parenttype": "IMM Recall Notice", "parentfield": "affected_models",
                "idx": 1, "device_model": r.device_model,
            }).db_insert()
    return n


def move_internal_qr() -> int:
    """BR-10-27: udi_code đang chứa mã QR nội bộ của phiếu nghiệm thu ⇒ internal_tag_qr."""
    rows = frappe.db.sql(
        "SELECT a.name, c.internal_tag_qr FROM `tabAC Asset` a"
        " JOIN `tabAsset Commissioning` c ON c.name = a.commissioning_ref"
        " WHERE IFNULL(c.internal_tag_qr, '') != '' AND a.udi_code = c.internal_tag_qr",
        as_dict=True)
    for r in rows:
        frappe.db.set_value("AC Asset", r.name, {"internal_tag_qr": r.internal_tag_qr,
                                                 "udi_code": ""}, update_modified=False)
    return len(rows)


def execute() -> None:
    for dt in ("imm_recall_affected_model", "imm_recall_asset_action", "imm_recall_notice",
               "ac_asset", "asset_commissioning"):
        frappe.reload_doc("assetcore", "doctype", dt)
    backfill_notices()
    move_internal_qr()
    ensure_recall_001()
