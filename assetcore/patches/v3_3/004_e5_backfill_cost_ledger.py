"""P1-E5 (OQ-E5-06): dựng sổ chi phí từ chứng từ đã submit trước Đợt 3.

PM Work Order / Asset Repair / IMM Asset Calibration / IMM Asset Inspection ``docstatus = 1``
có chi phí > 0 ⇒ ``cost_ledger.on_source_submit`` (idempotent theo nguồn + loại; bỏ qua
chi phí = 0 và bên chịu ≠ bệnh viện). Trước Đợt 3 các phiếu không có trường chi phí ⇒ thực
tế chỉ dựng được phần phụ tùng của phiếu sửa chữa (``total_parts_cost``).
"""
from __future__ import annotations

import frappe


def execute() -> None:
    from assetcore.services import cost_ledger

    if not frappe.db.exists("DocType", "IMM Asset Cost Entry"):
        return
    frappe.reload_doc("assetcore", "doctype", "imm_asset_cost_entry")
    for dt, spec in cost_ledger.SOURCE_SPEC.items():
        if not frappe.db.exists("DocType", dt) or not frappe.get_meta(dt).has_field(spec["amount"]):
            continue
        for name in frappe.get_all(dt, filters={"docstatus": 1}, pluck="name"):
            doc = frappe.get_doc(dt, name)
            cost_ledger.compute_source_totals(doc)
            if doc.get(spec["amount"]):
                frappe.db.set_value(dt, name, spec["amount"], doc.get(spec["amount"]),
                                    update_modified=False)
                cost_ledger.on_source_submit(doc)
