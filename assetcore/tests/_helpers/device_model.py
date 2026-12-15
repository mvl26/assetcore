# Copyright (c) 2026, AssetCore Team
"""Fixture dùng chung: ``IMM Device Model`` hợp lệ theo phân loại NĐ98 (P1-E1).

Từ P1-E1 model bắt buộc ``byt_device_class`` (A–D) + ``classification_basis``; loại
C/D bắt buộc thêm ``classification_doc`` (BR-05-26, BR-05-32). Helper này dựng đủ các
trường đó để test của mọi module không phải lặp lại.
"""
from __future__ import annotations

import frappe

#: Căn cứ phân loại mẫu cho fixture (giá trị tự do, chỉ cần khác rỗng).
TEST_CLASSIFICATION_BASIS = "Quy tắc 1, Phụ lục I NĐ98 (fixture test)"
#: Đường dẫn tệp kết quả phân loại giả cho loại C/D (Attach chỉ lưu chuỗi URL).
TEST_CLASSIFICATION_DOC = "/files/_test_ket_qua_phan_loai.pdf"


def ensure_category(name: str, **extra) -> str:
    """Trả ``name`` của ``AC Asset Category`` có ``category_name`` = ``name`` (tạo nếu thiếu)."""
    existing = frappe.db.get_value("AC Asset Category", {"category_name": name}, "name")
    if existing:
        if extra:
            frappe.db.set_value("AC Asset Category", existing, extra)
        return existing
    doc = frappe.get_doc({"doctype": "AC Asset Category", "category_name": name, **extra})
    doc.insert(ignore_permissions=True)
    return doc.name


def classification_fields(byt_class: str) -> dict:
    """Bộ trường phân loại hợp lệ cho ``byt_class`` (A/B/C/D)."""
    fields = {
        "byt_device_class": byt_class,
        "classification_basis": TEST_CLASSIFICATION_BASIS,
    }
    if byt_class in ("C", "D"):
        fields["classification_doc"] = TEST_CLASSIFICATION_DOC
    return fields


def make_device_model(
    model_name: str,
    category: str,
    byt_class: str = "B",
    manufacturer: str = "_Test Mfr E1",
    **extra,
) -> str:
    """Tạo ``IMM Device Model`` hợp lệ; trả ``name``."""
    doc = frappe.get_doc({
        "doctype": "IMM Device Model",
        "model_name": model_name,
        "manufacturer": manufacturer,
        "asset_category": category,
        **classification_fields(byt_class),
        **extra,
    })
    doc.insert(ignore_permissions=True)
    return doc.name


def make_asset_of_model(device_model: str, category: str, asset_name: str, **extra) -> str:
    """Tạo ``AC Asset`` gắn ``device_model`` (cờ ``in_install`` như fixture IMM-08); trả ``name``."""
    import time

    if not frappe.db.exists("AC UOM", "Cái"):
        frappe.get_doc({"doctype": "AC UOM", "uom_name": "Cái"}).insert(ignore_permissions=True)
    prev = frappe.flags.in_install
    frappe.flags.in_install = "frappe"
    try:
        doc = frappe.get_doc({
            "doctype": "AC Asset",
            "asset_name": asset_name,
            "asset_category": category,
            "device_model": device_model,
            "manufacturer_sn": f"SN-E1-{frappe.generate_hash(length=8)}-{int(time.time()) % 100000}",
            **extra,
        })
        doc.insert(ignore_permissions=True)
        return doc.name
    finally:
        frappe.flags.in_install = prev
