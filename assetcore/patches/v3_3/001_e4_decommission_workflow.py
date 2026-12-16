"""P1-E4 (ADR-IMM14-E4-01/04): chuyển dữ liệu ``Asset Decommission`` sang workflow pháp lý.

1. ``disposal_method`` (cũ) → ``disposal_type`` theo ``imm14_disposal.LEGACY_METHOD_MAP``
   ("Lưu trữ" không phải hình thức xử lý ⇒ để trống, người dùng chọn lại).
2. ``workflow_state``: docstatus 1 (đã duyệt theo luồng cũ — tài sản đã Decommissioned) ⇒
   ``Completed``; docstatus 0 ⇒ ``Draft``; docstatus 2 ⇒ ``Cancelled``.
3. ``procedure_type`` theo hồ sơ bệnh viện hiện tại (chỉ khi còn trống).
4. Ghi ``IMM Audit Trail`` "chuyển dữ liệu E4" cho mỗi hồ sơ đổi.

Idempotent: hồ sơ đã có ``disposal_type`` và ``workflow_state`` hợp lệ thì bỏ qua.
"""
from __future__ import annotations

import frappe

_DT = "Asset Decommission"


def _target_state(r) -> str | None:
    """Trạng thái mới của hồ sơ luồng cũ; ``None`` = giữ nguyên.

    "Approved" luồng cũ chỉ đổi thành Completed khi tài sản ĐÃ Decommissioned (tránh đụng
    hồ sơ duyệt nội bộ của luồng mới nếu patch chạy lại).
    """
    if r.docstatus == 1 and r.workflow_state in ("Approved", None, ""):
        status = frappe.db.get_value("AC Asset", r.asset, "lifecycle_status")
        return "Completed" if status == "Decommissioned" else None
    if r.docstatus == 2 and r.workflow_state != "Cancelled":
        return "Cancelled"
    if r.docstatus == 0 and not r.workflow_state:
        return "Draft"
    return None


def execute() -> None:
    if not frappe.db.exists("DocType", _DT):
        return
    meta = frappe.get_meta(_DT)
    if not meta.has_field("disposal_type"):
        return
    from assetcore.services.imm14_disposal import (  # noqa: PLC0415
        LEGACY_METHOD_MAP, PROC_INTERNAL, PROC_PUBLIC)
    from assetcore.utils.lifecycle import log_audit_event  # noqa: PLC0415

    public = frappe.db.get_single_value("IMM Hospital Profile", "public_asset_rules_apply")
    proc = PROC_PUBLIC if public else PROC_INTERNAL
    rows = frappe.get_all(_DT, fields=["name", "asset", "docstatus", "workflow_state",
                                       "disposal_method", "disposal_type", "procedure_type"])
    for r in rows:
        updates: dict = {}
        if not r.disposal_type and r.disposal_method in LEGACY_METHOD_MAP:
            updates["disposal_type"] = LEGACY_METHOD_MAP[r.disposal_method]
        target = _target_state(r)
        if target:
            updates["workflow_state"] = target
        if not r.procedure_type:
            updates["procedure_type"] = proc
        if not updates:
            continue
        frappe.db.set_value(_DT, r.name, updates, update_modified=False)
        try:
            log_audit_event(
                asset=r.asset or "", event_type="State Change", actor="Administrator",
                ref_doctype=_DT, ref_name=r.name, from_status=r.workflow_state,
                to_status=updates.get("workflow_state", r.workflow_state),
                change_summary="Chuyển dữ liệu E4 (workflow pháp lý): "
                               + ", ".join(f"{k}={v}" for k, v in updates.items()))
        except Exception:  # noqa: BLE001 — audit lỗi không chặn migrate
            frappe.log_error(frappe.get_traceback(), "E4 patch audit")
