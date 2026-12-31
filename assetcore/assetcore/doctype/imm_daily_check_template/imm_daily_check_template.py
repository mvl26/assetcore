# Copyright (c) 2026, AssetCore Team
"""IMM Daily Check Template — controller mỏng; nghiệp vụ ở lớp service."""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import daily_check


class IMMDailyCheckTemplate(Document):
    def validate(self) -> None:
        daily_check.validate_template(self)
