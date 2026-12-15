# Copyright (c) 2026, AssetCore Team
"""Fixture dùng chung cho test thu hồi (IMM-10, P1-E8).

Tạo model/khoa/tài sản/user TẠM có tiền tố ``_TST-E8`` và dọn sạch bằng ``purge_e8``.
"""
from __future__ import annotations

import uuid

import frappe

from assetcore.tests._helpers._asset_cleanup import purge_asset

PREFIX = "_TST-E8"
BASE_ROLE = "AssetCore System User"
DT_NOTICE = "IMM Recall Notice"
DT_ACTION = "IMM Recall Asset Action"


def uid() -> str:
    return uuid.uuid4().hex[:8]


def ensure_fields() -> None:
    """Trường E8 là field chuẩn (ac_asset.json) — chỉ xác nhận site đã migrate."""
    assert frappe.get_meta("AC Asset").has_field("recall_block_use"), "chưa bench migrate"
    assert frappe.db.table_exists(DT_ACTION), "chưa bench migrate"


def _category() -> str:
    cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatE8"}, "name")
    if cat:
        return cat
    return frappe.get_doc({"doctype": "AC Asset Category",
                           "category_name": "_TestCatE8"}).insert(ignore_permissions=True).name


def make_model(byt_class: str = "B") -> str:
    doc = frappe.get_doc({
        "doctype": "IMM Device Model", "naming_series": "IMM-MDL-.YYYY.-.####",
        "model_name": f"{PREFIX} Bơm truyền dịch {uid()}", "manufacturer": "Mfr E8",
        "asset_category": _category(), "medical_device_class": "Class II",
    })
    if frappe.get_meta("IMM Device Model").has_field("byt_device_class"):
        doc.byt_device_class = byt_class
        doc.classification_basis = "Test E8 — NĐ 98/2021 Đ4"
        if byt_class in ("C", "D"):
            doc.classification_doc = "/files/phan-loai-test.pdf"
    doc.insert(ignore_permissions=True)
    return doc.name


def make_department(head: str | None = None) -> str:
    code = f"{PREFIX}-D{uid()}"
    return frappe.get_doc({
        "doctype": "AC Department", "department_name": f"Khoa test {code}",
        "department_code": code, "is_active": 1, "dept_head": head,
    }).insert(ignore_permissions=True).name


def make_asset(model: str, *, serial: str | None = None, lot: str | None = None,
               mfg: str | None = None, software: str | None = None,
               lifecycle_status: str = "Active", department: str | None = None) -> str:
    prev = frappe.flags.in_install
    frappe.flags.in_install = "frappe"
    try:
        return frappe.get_doc({
            "doctype": "AC Asset", "asset_name": f"{PREFIX} Máy {uid()}",
            "asset_category": _category(), "device_model": model,
            "manufacturer_sn": serial, "lot_no": lot, "manufacturing_date": mfg,
            "software_version": software, "lifecycle_status": lifecycle_status,
            "department": department,
        }).insert(ignore_permissions=True).name
    finally:
        frappe.flags.in_install = prev


def make_user(tag: str, roles: list[str]) -> str:
    email = f"_tst_e8_{tag}_{uid()}@assetcore.test"
    doc = frappe.get_doc({
        "doctype": "User", "email": email, "first_name": f"E8 {tag}", "enabled": 1,
        "user_type": "System User", "send_welcome_email": 0,
        "roles": [{"role": r} for r in dict.fromkeys([BASE_ROLE, *roles])],
    })
    doc.flags.ignore_permissions = True
    doc.insert()
    frappe.clear_cache(user=email)
    from assetcore.services.shared import rbac  # noqa: PLC0415

    rbac.invalidate_capabilities(email)
    return email


def drop_users(emails: list[str]) -> None:
    for e in emails:
        frappe.db.delete("Has Role", {"parent": e})
        frappe.db.delete("Notification Log", {"for_user": e})
        frappe.db.delete("User", {"name": e})


def purge_e8() -> None:
    """Xoá thông báo/dòng/khoá/tài sản/model/khoa tạm của test."""
    assets = frappe.get_all("AC Asset", filters={"asset_name": ("like", f"{PREFIX}%")},
                            pluck="name")
    for a in assets:
        frappe.db.delete(DT_ACTION, {"asset": a})
        frappe.db.delete("Asset Transfer", {"asset": a})
        frappe.db.delete("IMM Audit Trail", {"asset": a})
        purge_asset(a)
    for n in frappe.get_all(DT_NOTICE, filters={"title": ("like", f"{PREFIX}%")}, pluck="name"):
        frappe.db.delete(DT_ACTION, {"recall_notice": n})
        frappe.db.delete("IMM Recall Affected Model", {"parent": n})
        frappe.db.delete(DT_NOTICE, {"name": n})
    for m in frappe.get_all("IMM Device Model", filters={"model_name": ("like", f"{PREFIX}%")},
                            pluck="name"):
        if not frappe.db.exists("AC Asset", {"device_model": m}):
            frappe.db.delete("IMM Device Model", {"name": m})
    for d in frappe.get_all("AC Department", filters={"department_code": ("like", f"{PREFIX}%")},
                            pluck="name"):
        if not frappe.db.exists("AC Asset", {"department": d}):
            frappe.db.delete("AC Department", {"name": d})
