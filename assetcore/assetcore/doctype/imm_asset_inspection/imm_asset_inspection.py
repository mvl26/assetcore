# Copyright (c) 2026, AssetCore Team
"""Phiếu kiểm định thiết bị (IMM-11, P1-E2) — controller chỉ uỷ quyền xuống services.inspection.
"""
from frappe.model.document import Document

from assetcore.services import inspection


class IMMAssetInspection(Document):
    def validate(self) -> None:
        """Bắt buộc theo trạng thái workflow + gợi ý hạn (BR-11-31)."""
        inspection.validate_inspection(self)

    def before_submit(self) -> None:
        """BR-11-31 + tự xác nhận + RSO chỉ bức xạ."""
        inspection.before_inspection_submit(self)

    def on_submit(self) -> None:
        """BR-11-25 / BR-11-26."""
        inspection.on_inspection_submit(self)

    def before_cancel(self) -> None:
        """BR-11-30 — không huỷ khi đã có bản mới hơn."""
        inspection.before_inspection_cancel(self)

    def on_cancel(self) -> None:
        """BR-11-30 — tính lại trạng thái tài sản."""
        inspection.on_inspection_cancel(self)
