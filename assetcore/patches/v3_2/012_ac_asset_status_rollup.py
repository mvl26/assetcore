"""T17 (ADR-CORE-01): tính lại ``AC Asset.status`` từ ``lifecycle_status``.

Bối cảnh: workflow "AC Asset Lifecycle" bind vào ``lifecycle_status`` (SSoT). ``status``
(enum registry cũ) chưa từng được service nào ghi ⇒ bản ghi cũ đọng ở default
'Submitted' dù thiết bị đã Active / Out of Service. Từ T17, ``status`` là rollup chỉ đọc
theo ``ROLLUP_MAP['AC Asset']`` (``services/shared/state.py``) — patch này đưa dữ liệu
cũ về đúng bất biến đó.

An toàn:
  - **Idempotent**: chỉ ghi dòng lệch ⇒ chạy lần 2 sửa 0 bản ghi.
  - SQL UPDATE theo từng giá trị lifecycle (8 câu), KHÔNG chạy controller/hook, KHÔNG
    đụng ``modified`` — đây là sửa trường dẫn xuất, không phải chuyển trạng thái.
  - Giá trị lifecycle ngoài bảng ánh xạ: KHÔNG đoán, chỉ đếm và in ra để xử lý riêng.
"""
from __future__ import annotations

import frappe

from assetcore.services.shared.state import ROLLUP_MAP

_DT = "AC Asset"


def backfill() -> int:
    """Đồng bộ ``status = rollup(lifecycle_status)``. Trả số bản ghi đã sửa."""
    if not frappe.db.table_exists(_DT) or not frappe.db.has_column(_DT, "lifecycle_status"):
        return 0
    fixed = 0
    for lifecycle, status in ROLLUP_MAP[_DT].items():
        fixed += frappe.db.count(_DT, {"lifecycle_status": lifecycle, "status": ("!=", status)})
        frappe.db.sql(
            "UPDATE `tabAC Asset` SET `status` = %s "
            "WHERE `lifecycle_status` = %s AND (`status` IS NULL OR `status` != %s)",
            (status, lifecycle, status),
        )
    unknown = frappe.db.sql(
        "SELECT COUNT(*) FROM `tabAC Asset` WHERE `lifecycle_status` NOT IN %s",
        (tuple(ROLLUP_MAP[_DT]),),
    )[0][0]
    if unknown:
        print(f"[012_ac_asset_status_rollup] {unknown} bản ghi có lifecycle_status ngoài ROLLUP_MAP — giữ nguyên")
    return fixed


def execute() -> None:
    fixed = backfill()
    print(f"[012_ac_asset_status_rollup] đã sửa status của {fixed} AC Asset")
