"""C4: ``Asset Repair.serial_no`` chưa từng được điền (trường thiếu ``fetch_from``) ⇒ phiếu
sửa chữa hiện "Số serial: —" dù tài sản có số serial NSX.

Trường nay ``fetch_from: asset_ref.manufacturer_sn``; patch điền cho phiếu cũ từ
``AC Asset.manufacturer_sn``. Chỉ ghi dòng đang rỗng ⇒ idempotent.
"""
from __future__ import annotations

import frappe


def execute() -> None:
    """Điền số serial cho phiếu sửa chữa cũ từ tài sản gốc."""
    if not frappe.db.exists("DocType", "Asset Repair"):
        return
    frappe.db.sql(
        """UPDATE `tabAsset Repair` r JOIN `tabAC Asset` a ON a.name = r.asset_ref
        SET r.serial_no = a.manufacturer_sn
        WHERE IFNULL(r.serial_no, '') = '' AND IFNULL(a.manufacturer_sn, '') != ''"""
    )
