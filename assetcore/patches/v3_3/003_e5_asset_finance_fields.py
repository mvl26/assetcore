"""P1-E5 (04 §P1-E5.5): trường kê khai trên tài sản cũ.

* ``asset_origin = Mua sắm`` cho tài sản mint từ nghiệm thu (có ``commissioning_ref``) của
  bệnh viện; thiết bị bên thứ ba ⇒ «Thiết bị đặt, mượn…». Chỉ ghi dòng đang rỗng.
* ``is_public_asset`` tính lại theo hồ sơ bệnh viện (BR-00-71).
* KHÔNG gán ``wear_rate_rule`` — kế toán gán (OQ-E5-10).
Idempotent.
"""
from __future__ import annotations

import frappe

_DT = "AC Asset"
_HOSPITAL = "Sở hữu của bệnh viện"


def execute() -> None:
    if not frappe.db.exists("DocType", _DT):
        return
    meta = frappe.get_meta(_DT)
    if not meta.has_field("asset_origin"):
        return
    from assetcore.services.asset_finance import AssetOrigin, recompute_public_asset_flags

    own = "IFNULL(ownership, %(h)s)" if meta.has_field("ownership") else "%(h)s"
    frappe.db.sql(
        f"""UPDATE `tabAC Asset` SET asset_origin = %(origin)s
            WHERE IFNULL(asset_origin, '') = '' AND IFNULL(commissioning_ref, '') != ''
              AND {own} = %(h)s""",
        {"origin": AssetOrigin.PURCHASE, "h": _HOSPITAL},
    )
    if meta.has_field("ownership"):
        frappe.db.sql(
            """UPDATE `tabAC Asset` SET asset_origin = %(origin)s
               WHERE IFNULL(asset_origin, '') = '' AND IFNULL(ownership, %(h)s) != %(h)s""",
            {"origin": AssetOrigin.PLACED, "h": _HOSPITAL},
        )
    recompute_public_asset_flags()
