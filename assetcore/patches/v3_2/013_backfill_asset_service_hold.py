"""BR-00-59: tạo khoá ngừng hoạt động cho thiết bị ĐANG 'Out of Service' từ trước.

Trước BR-00-59 nguồn khoá không được lưu — chỉ suy ra từ lifecycle event gần nhất vào
'Out of Service'. Thiết bị đang OoS mà không có khoá nào thì cổng "chỉ trở lại hoạt động
khi mọi khoá đã gỡ" sẽ coi như không bị khoá. Patch này dựng lại ĐÚNG MỘT khoá cho mỗi
thiết bị như vậy, lấy nguồn từ event gần nhất (đúng cách hệ thống cũ vẫn hiểu), không có
event thì là khoá thủ công trên chính tài sản. Sau đó tính ``out_of_service_reason``.

An toàn: idempotent (thiết bị đã có khoá hiệu lực ⇒ bỏ qua); không đổi
``lifecycle_status``; mỗi khoá tạo ra đều ghi audit (qua ``asset_hold.place_hold``).
"""
from __future__ import annotations

import frappe

_DT = "AC Asset"
_OOS = "Out of Service"


def backfill() -> int:
    """Trả số thiết bị đã được tạo khoá."""
    if not frappe.db.table_exists("AC Asset Service Hold"):
        return 0
    from assetcore.services import asset_hold

    created = 0
    for asset in frappe.get_all(_DT, filters={"lifecycle_status": _OOS}, pluck="name"):
        if asset_hold.has_active_hold(asset):
            continue
        ale = frappe.get_all(
            "Asset Lifecycle Event",
            filters={"asset": asset, "to_status": _OOS},
            fields=["root_doctype", "root_record", "notes"],
            order_by="timestamp desc, creation desc",
            limit=1,
        )
        src_dt, src_name, note = _DT, asset, "Dữ liệu trước BR-00-59"
        if ale and ale[0].root_doctype and ale[0].root_record:
            src_dt, src_name = ale[0].root_doctype, ale[0].root_record
            note = ale[0].notes or note
        asset_hold.place_hold(asset, src_dt, src_name, reason=note, actor="Administrator")
        created += 1
    return created


def execute() -> None:
    n = backfill()
    print(f"[013_backfill_asset_service_hold] đã tạo khoá cho {n} thiết bị đang Ngừng hoạt động")
