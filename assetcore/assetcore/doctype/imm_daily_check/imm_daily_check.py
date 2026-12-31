# Copyright (c) 2026, AssetCore Team
"""IMM Daily Check — controller mỏng; nghiệp vụ ở lớp service."""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import daily_check


class IMMDailyCheck(Document):
    def validate(self) -> None:
        daily_check.validate_daily_check(self)
