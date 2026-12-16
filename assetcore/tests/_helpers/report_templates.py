# Copyright (c) 2026, AssetCore Team
"""#19 — bảo đảm các phiên bản ``IMM Report Template`` của fixture có trên site test.

``bench migrate`` import fixture, nhưng site test dựng trước có thể chưa có ⇒ nạp đúng bản
ghi từ ``fixtures/imm_report_template.json`` (không tự chế dữ liệu khác fixture).
"""
from __future__ import annotations

import json
import os

import frappe

from assetcore.tests._helpers.paths import APP_ROOT

DT = "IMM Report Template"


def ensure_report_templates(*codes: str) -> None:
    """Chèn bản ghi fixture của ``codes`` còn thiếu (giữ nguyên bản ghi đã có)."""
    with open(os.path.join(APP_ROOT, "fixtures", "imm_report_template.json"), encoding="utf-8") as fh:
        records = json.load(fh)
    for r in records:
        if r["report_code"] in codes and not frappe.db.exists(DT, r["name"]):
            doc = frappe.get_doc(r)
            doc.insert(ignore_permissions=True, set_name=r["name"])
