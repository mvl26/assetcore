"""P1-E7 (docs/imm-04/04 §P1-E7): đặt ``Asset Commissioning.source_type = Mua sắm`` cho phiếu cũ.

Phiếu nghiệm thu có trước E7 đều sinh từ mua sắm (có PO + nhà cung cấp). Phiếu nguồn tài
trợ chỉ sinh từ ``IMM Donation Offer`` (BR-04-40). Chỉ ghi dòng đang rỗng ⇒ idempotent.
"""
from __future__ import annotations

import frappe

_DT = "Asset Commissioning"
_PURCHASE = "Mua sắm"


def execute() -> None:
    """Điền nguồn ``Mua sắm`` cho mọi phiếu nghiệm thu chưa có nguồn."""
    if not frappe.db.exists("DocType", _DT) or not frappe.get_meta(_DT).has_field("source_type"):
        return
    frappe.db.sql(
        "UPDATE `tabAsset Commissioning` SET source_type = %s WHERE IFNULL(source_type, '') = ''",
        (_PURCHASE,),
    )
