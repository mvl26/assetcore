"""P1-E8 #23: ``IMM Recall Notice.recall_level`` đổi Data → Select — chuẩn hoá dữ liệu cũ.

Văn bản cũ nhận ra được ("1", "Cấp I", "Class II"…) ⇒ giá trị chuẩn ``RecallLevel``.
Không nhận ra ⇒ ``Khác`` và nguyên văn được nối vào ``scope_note`` (không mất thông tin).
Chỉ đụng dòng có giá trị ngoài danh sách chuẩn ⇒ idempotent.
"""
from __future__ import annotations

import frappe

from assetcore.services.shared.constants import RecallLevel

_DT = "IMM Recall Notice"


def execute() -> None:
    """Quy mọi ``recall_level`` ngoài danh sách chọn về giá trị chuẩn."""
    if not frappe.db.exists("DocType", _DT):
        return
    rows = frappe.db.sql(
        "SELECT name, recall_level, scope_note FROM `tabIMM Recall Notice`"
        " WHERE IFNULL(recall_level, '') != ''", as_dict=True)
    for r in rows:
        if r.recall_level in RecallLevel.ALL:
            continue
        level = RecallLevel.normalize(r.recall_level)
        values: dict = {"recall_level": level or RecallLevel.OTHER}
        if not level:
            note = f"Mức độ theo văn bản (trước chuẩn hoá): {r.recall_level}"
            values["scope_note"] = f"{r.scope_note}\n{note}" if r.scope_note else note
        frappe.db.set_value(_DT, r.name, values, update_modified=False)
