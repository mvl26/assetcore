# Copyright (c) 2026, AssetCore Team
"""IMM Asset Stocktake — phiên kiểm kê thiết bị (controller mỏng).

Logic ở ``assetcore.services.imm05_stocktake`` (BR-05-E3-01…25, docs/imm-05 §P1-E3).
"""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import imm05_stocktake as svc
from assetcore.services.shared.state import rollup_status


class IMMAssetStocktake(Document):
    """Phiên kiểm kê — ``status`` là rollup của ``workflow_state`` (ADR-CORE-01)."""

    # Dòng kiểm kê là DocType riêng trỏ về phiên — không chặn huỷ vì liên kết ngược.
    ignore_linked_doctypes = ("IMM Asset Stocktake Line",)

    def _rollup_status(self) -> None:
        self.status = rollup_status(self.doctype, self.workflow_state or "Draft")

    def validate(self) -> None:
        svc.validate_stocktake(self)
        self._rollup_status()

    def before_submit(self) -> None:
        svc.before_close_stocktake(self)

    def before_update_after_submit(self) -> None:
        self._rollup_status()

    def before_cancel(self) -> None:
        self._rollup_status()

    def on_update(self) -> None:
        svc.on_stocktake_state_change(self)

    def on_submit(self) -> None:
        svc.on_stocktake_state_change(self)

    def on_update_after_submit(self) -> None:
        svc.on_stocktake_state_change(self)
