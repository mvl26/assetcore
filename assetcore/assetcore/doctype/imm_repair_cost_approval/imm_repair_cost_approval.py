# Copyright (c) 2026, AssetCore Team
"""IMM Repair Cost Approval — controller mỏng; nghiệp vụ ở lớp service."""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import repair_cost


class IMMRepairCostApproval(Document):
    def validate(self) -> None:
        repair_cost.validate_request(self)
