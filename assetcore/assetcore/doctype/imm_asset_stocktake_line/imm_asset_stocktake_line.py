# Copyright (c) 2026, AssetCore Team
"""IMM Asset Stocktake Line — một dòng kiểm kê (controller mỏng).

Ghi qua ``assetcore.services.imm05_stocktake`` (khoá dòng khi quét — BR-05-E3-06).
"""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import imm05_stocktake as svc


class IMMAssetStocktakeLine(Document):
    """Dòng kiểm kê — loại chênh lệch luôn tính lại từ dữ liệu (BR-05-E3-08/09)."""

    def validate(self) -> None:
        svc.validate_line(self)
