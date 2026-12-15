"""P1-E5 (OQ-E5-03): khởi tạo ``IMM Hospital Profile.norm_check_enabled``.

Trường mới mặc định theo ``public_asset_rules_apply`` (tài sản công ⇒ định mức CHẶN;
ngoài công lập ⇒ chỉ cảnh báo). Patch chỉ ghi khi trường CHƯA từng được lưu — người
dùng đã chỉnh tay thì giữ nguyên. Idempotent; không gán chủng loại cho dữ liệu cũ
(hồ sơ cũ không bị kiểm tra lại — BR-01-12 chỉ áp khi lưu/duyệt mới).
"""
from __future__ import annotations

import frappe

_DT = "IMM Hospital Profile"
_FIELD = "norm_check_enabled"


def execute() -> None:
    if not frappe.db.exists("DocType", _DT):
        return
    if not frappe.get_meta(_DT).has_field(_FIELD):
        return
    stored = frappe.db.sql(
        "select value from `tabSingles` where doctype=%s and field=%s", (_DT, _FIELD))
    if stored and stored[0][0] not in (None, ""):
        return
    public = frappe.db.get_single_value(_DT, "public_asset_rules_apply")
    frappe.db.set_single_value(_DT, _FIELD, 1 if public else 0)
    frappe.cache.delete_value("ac_hospital_profile")
