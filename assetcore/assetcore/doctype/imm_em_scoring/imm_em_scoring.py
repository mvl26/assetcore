# Copyright (c) 2026, AssetCore Team
"""IMM EM Scoring — phiếu chấm điểm EM (Fennigkoh–Smith) cho một model thiết bị.

P1-E1 / NT-12 (docs/imm-08 §P1-E1). Controller CHỈ uỷ quyền cho
``assetcore.services.em_scoring`` — không chứa nghiệp vụ.
"""
from __future__ import annotations

import frappe
from frappe.model.document import Document

from assetcore.services import em_scoring


class IMMEMScoring(Document):
    """Phiếu chấm điểm EM — workflow Draft → Pending Approval → Approved → Superseded."""

    def validate(self) -> None:
        """BR-08-21…24: tính EM phía server, kiểm lý do lệch chu kỳ, đóng dấu duyệt."""
        em_scoring.validate_scoring(self)

    def on_update(self) -> None:
        """BR-08-26/27/31/34: audit mỗi chuyển trạng thái + hiệu ứng khi được duyệt."""
        em_scoring.on_scoring_update(self)

    def on_trash(self) -> None:
        """BR-08-28: không xoá bản đã duyệt/đã bị thay thế (giữ lịch sử)."""
        em_scoring.guard_delete(self)


def on_doctype_update() -> None:
    """Index tra bản Approved mới nhất theo model (resolver chu kỳ PM gọi mỗi lần sinh lịch)."""
    frappe.db.add_index("IMM EM Scoring", ["device_model", "workflow_state"])
