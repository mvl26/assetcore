# Copyright (c) 2026, AssetCore Team
"""IMM Equipment Norm — quyết định định mức TT 10/2026/TT-BYT (controller mỏng).

Logic ở ``assetcore.services.imm01_norm`` (BR-01-12, 20…24).
"""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import imm01_norm as svc
from assetcore.services.shared.state import rollup_status


class IMMEquipmentNorm(Document):
    def _rollup_status(self) -> None:
        """``status`` = rollup của ``workflow_state`` (SSoT) — ADR-CORE-01, như AC Asset."""
        self.status = rollup_status(self.doctype, self.workflow_state or "Draft")

    def validate(self) -> None:
        svc.validate_equipment_norm(self)
        self._rollup_status()

    def before_submit(self) -> None:
        svc.before_submit_equipment_norm(self)

    def on_submit(self) -> None:
        svc.on_submit_equipment_norm(self)

    def before_update_after_submit(self) -> None:
        svc.before_update_after_submit_equipment_norm(self)
        self._rollup_status()

    def on_update(self) -> None:
        svc.on_update_equipment_norm(self)

    def on_update_after_submit(self) -> None:
        svc.on_update_equipment_norm(self)
