"""P1-E6b (OQ-E6b-08): đặt ``AC Asset.ownership = Sở hữu của bệnh viện`` cho tài sản cũ.

Tài sản có trước E6b mặc định là của bệnh viện; thiết bị thực ra là đặt, mượn thì người
dùng gắn vào hợp đồng (``imm03_placed.attach_asset`` — huỷ kỳ hao mòn Pending, giữ kỳ đã
chạy, báo kế toán). Chỉ ghi dòng đang rỗng ⇒ idempotent, không đè dữ liệu đã gắn hợp đồng.
"""
from __future__ import annotations

import frappe

_DT = "AC Asset"
_HOSPITAL = "Sở hữu của bệnh viện"


def execute() -> None:
    if not frappe.db.exists("DocType", _DT) or not frappe.get_meta(_DT).has_field("ownership"):
        return
    frappe.db.sql(
        "UPDATE `tabAC Asset` SET ownership = %s WHERE IFNULL(ownership, '') = ''",
        (_HOSPITAL,),
    )
