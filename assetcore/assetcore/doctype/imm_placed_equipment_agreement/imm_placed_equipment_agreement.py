# Copyright (c) 2026, AssetCore Team
"""IMM Placed Equipment Agreement — hợp đồng đặt, mượn, thuê thiết bị (controller mỏng).

Logic ở ``assetcore.services.imm03_placed`` (BR-03-10…26, ADR-IMM03-E6b-01/02).
"""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import imm03_placed as svc
from assetcore.services.shared.state import rollup_status


class IMMPlacedEquipmentAgreement(Document):
    # Gia hạn = huỷ (docstatus 2) + amend; tài sản/phiếu trả vẫn trỏ về bản cũ cho tới khi
    # service chuyển sang bản mới ⇒ bỏ kiểm tra liên kết ngược của 2 DocType này.
    ignore_linked_doctypes = ("AC Asset", "Asset Transfer")

    def _rollup_status(self) -> None:
        """``status`` = rollup của ``workflow_state`` (SSoT) — ADR-CORE-01, như AC Asset."""
        self.status = rollup_status(self.doctype, self.workflow_state or "Draft")

    def before_insert(self) -> None:
        # Bản gia hạn (amend) chép từ bản cũ đang «Renewed» ⇒ bắt đầu lại từ Nháp.
        if self.amended_from:
            self.workflow_state = "Draft"

    def validate(self) -> None:
        svc.validate_agreement(self)
        self._rollup_status()

    def before_submit(self) -> None:
        svc.before_submit_agreement(self)

    def on_submit(self) -> None:
        svc.on_submit_agreement(self)

    def before_update_after_submit(self) -> None:
        self._rollup_status()

    def on_update_after_submit(self) -> None:
        svc.on_update_after_submit_agreement(self)

    def before_cancel(self) -> None:
        self._rollup_status()

    def on_cancel(self) -> None:
        self.db_set("status", rollup_status(self.doctype, self.workflow_state or "Draft"),
                    update_modified=False)
        svc.on_cancel_agreement(self)

    def on_update(self) -> None:
        svc.on_update_agreement(self)
