# Copyright (c) 2026, AssetCore Team
"""IMM Replacement Plan — controller mỏng; nghiệp vụ ở lớp service."""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import replacement


class IMMReplacementPlan(Document):
    def validate(self) -> None:
        replacement.validate_plan(self)
