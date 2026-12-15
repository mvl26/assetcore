# Copyright (c) 2026, AssetCore Team
"""Tham số pháp lý dùng chung (ADR-IMM00-E5-04) — controller mỏng.

Logic ở ``services/shared/legal_config``; đọc giá trị qua ``legal_config.get_parameter``.
"""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services.shared import legal_config


class IMMLegalParameter(Document):
    def validate(self) -> None:
        legal_config.validate_legal_parameter(self)

    def on_update(self) -> None:
        legal_config.on_update_legal_parameter(self)
