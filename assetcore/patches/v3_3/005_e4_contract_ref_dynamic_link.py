"""P1-E4 (BR-14-32): ``Asset Decommission.contract_ref`` từ Data sang Dynamic Link.

Giá trị cũ là chuỗi tự do. Tên trùng một ``AC Purchase`` ⇒ gán loại ``AC Purchase``; trùng
một ``IMM Procurement Decision`` ⇒ gán loại đó; không khớp chứng từ nào ⇒ xoá liên kết và
giữ nguyên chuỗi cũ trong một ghi chú trên hồ sơ (không mất dữ liệu, không đoán).
"""
from __future__ import annotations

import frappe

_DT = "Asset Decommission"
_TARGETS = ("AC Purchase", "IMM Procurement Decision")


def execute() -> None:
    if not frappe.db.has_column(_DT, "contract_ref"):
        return
    rows = frappe.db.sql(
        f"""select name, contract_ref from `tab{_DT}`
            where ifnull(contract_ref, '') != ''
              and ifnull(contract_ref_doctype, '') = ''""", as_dict=True)
    for row in rows:
        target = next((dt for dt in _TARGETS
                       if frappe.db.exists("DocType", dt)
                       and frappe.db.exists(dt, row.contract_ref)), None)
        if target:
            frappe.db.set_value(_DT, row.name, "contract_ref_doctype", target,
                                update_modified=False)
            continue
        frappe.db.set_value(_DT, row.name, "contract_ref", None, update_modified=False)
        frappe.get_doc({
            "doctype": "Comment", "comment_type": "Comment",
            "reference_doctype": _DT, "reference_name": row.name,
            "content": ("Chuyển «Gói thầu / hợp đồng liên quan» sang liên kết chứng từ: giá trị "
                        f"cũ «{row.contract_ref}» không khớp đơn mua hàng hay quyết định mua sắm "
                        "nào — đã bỏ liên kết, chọn lại chứng từ nếu cần."),
        }).insert(ignore_permissions=True)
