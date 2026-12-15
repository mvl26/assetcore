# Copyright (c) 2026, AssetCore Team
"""IMM Asset Loss Case — hồ sơ tài sản bị mất (controller mỏng).

Logic ở ``assetcore.services.imm05_stocktake`` (BR-05-E3-17/22/23; NĐ 186/2025 Đ34–Đ35).
"""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import imm05_stocktake as svc
from assetcore.services.shared.state import rollup_status


class IMMAssetLossCase(Document):
    """Hồ sơ mất — ``status`` là rollup của ``workflow_state`` (ADR-CORE-01)."""

    def _rollup_status(self) -> None:
        self.status = rollup_status(self.doctype, self.workflow_state or "Draft")

    def validate(self) -> None:
        svc.validate_loss_case(self)
        self._rollup_status()

    def before_submit(self) -> None:
        svc.before_decide_loss_case(self)

    def before_update_after_submit(self) -> None:
        svc.validate_loss_case(self)
        self._rollup_status()

    def before_cancel(self) -> None:
        self._rollup_status()

    def on_update(self) -> None:
        svc.on_loss_case_state_change(self)

    def on_submit(self) -> None:
        svc.on_loss_case_state_change(self)

    def on_update_after_submit(self) -> None:
        svc.on_loss_case_state_change(self)
