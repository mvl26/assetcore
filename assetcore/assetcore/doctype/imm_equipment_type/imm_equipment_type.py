# Copyright (c) 2026, AssetCore Team
"""IMM Equipment Type — chủng loại định mức TT 10/2026 (controller mỏng)."""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import imm01_norm as svc


class IMMEquipmentType(Document):
    def validate(self) -> None:
        svc.validate_equipment_type(self)
