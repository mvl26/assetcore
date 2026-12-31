# Copyright (c) 2026, AssetCore Team
"""IMM Approval Limit — controller mỏng; nghiệp vụ ở lớp service."""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import repair_cost


class IMMApprovalLimit(Document):
    def validate(self) -> None:
        repair_cost.validate_limit(self)
