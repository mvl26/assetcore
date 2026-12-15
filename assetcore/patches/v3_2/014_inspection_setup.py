# Copyright (c) 2026, AssetCore Team
"""P1-E2 (IMM-11 Kiểm định) — dựng trường kiểm định + rule INSP-001 + tính trạng thái ban đầu.

1. Nạp DocType kiểm định + section ``Kiểm định (pháp lý)`` mới thêm cuối ``ac_asset.json``
   / ``imm_device_model.json``.
2. ``IMM Compliance Rule`` ``INSP-001`` (ADR-IMM11-16, BR-11-36) nếu chưa có.
3. ``refresh_asset`` cho mọi tài sản có model đã gán danh mục (thường 0 ở lần đầu).

Idempotent. Spec: docs/imm-11/04 §P1-E2.7.
"""
from __future__ import annotations

import json

import frappe

INSP_001 = {
    "doctype": "IMM Compliance Rule",
    "rule_code": "INSP-001",
    "rule_name": "Tỷ lệ thiết bị kiểm định còn hạn",
    "source_module": "IMM-11",
    "category": "Safety",
    "severity": "High",
    "evaluation_frequency": "Daily",
    "data_source_doctype": "AC Asset",
    "regulatory_reference": "TT 05/2022/TT-BYT Đ5, Đ8 (sửa bởi TT 24/2026/TT-BYT)",
    "owner_role": "Inspection Manager",
    "is_active": 1,
    "threshold_definition": json.dumps({
        "metric": "ratio", "op": "<", "value": 100,
        "numerator_filters": {"requires_inspection": 1, "inspection_status": "Đạt",
                              "lifecycle_status": ["!=", "Decommissioned"]},
        "denominator_filters": {"requires_inspection": 1,
                                "lifecycle_status": ["!=", "Decommissioned"]},
        "per_record_findings": {"filters": {
            "requires_inspection": 1, "inspection_status": ["in", ["Quá hạn", "Không đạt"]],
            "lifecycle_status": ["!=", "Decommissioned"]}},
    }, ensure_ascii=False),
}


def ensure_insp_001() -> str:
    """Tạo rule INSP-001 nếu chưa có. Returns tên rule."""
    if frappe.db.exists("IMM Compliance Rule", "INSP-001"):
        return "INSP-001"
    doc = frappe.get_doc(INSP_001)
    doc.flags.ignore_links = True
    doc.insert(ignore_permissions=True)
    return doc.name


def execute() -> None:
    from assetcore.services import inspection

    for dt in ("imm_inspection_deadline_rule", "imm_inspection_finding",
               "imm_inspection_regulation", "imm_asset_inspection",
               "imm_device_model", "ac_asset"):
        frappe.reload_doc("assetcore", "doctype", dt)
    ensure_insp_001()
    for asset in inspection.InspectionAssetRepo.candidate_assets():
        try:
            inspection.refresh_asset(asset, actor="Administrator")
        except Exception:
            frappe.log_error(frappe.get_traceback(), f"014_inspection_setup {asset}")
