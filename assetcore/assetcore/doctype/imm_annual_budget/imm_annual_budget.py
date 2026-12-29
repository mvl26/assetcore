# Copyright (c) 2026, AssetCore Team
"""IMM Annual Budget — controller mỏng; nghiệp vụ ở lớp service."""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import annual_budget


class IMMAnnualBudget(Document):
    def validate(self) -> None:
        annual_budget.validate_budget(self)
