"""#30 (§10.1): điền ``AC Asset Service Hold.reason_code`` cho khoá có trước trường này.

Lý do suy từ loại nguồn khoá (``HoldReason.BY_SOURCE``); nguồn không có trong bảng ⇒
``Other``. Chỉ ghi dòng đang rỗng ⇒ idempotent, không đè lý do đã ghi.
"""
from __future__ import annotations

import frappe

from assetcore.services.shared.constants import HoldReason

_DT = "AC Asset Service Hold"


def execute() -> None:
    """Điền lý do có cấu trúc theo loại nguồn cho mọi khoá chưa có lý do."""
    if not frappe.db.exists("DocType", _DT) or not frappe.get_meta(_DT).has_field("reason_code"):
        return
    for source_doctype, code in HoldReason.BY_SOURCE.items():
        frappe.db.sql(
            "UPDATE `tabAC Asset Service Hold` SET reason_code = %s"
            " WHERE IFNULL(reason_code, '') = '' AND source_doctype = %s",
            (code, source_doctype),
        )
    frappe.db.sql(
        "UPDATE `tabAC Asset Service Hold` SET reason_code = %s WHERE IFNULL(reason_code, '') = ''",
        (HoldReason.OTHER,),
    )
