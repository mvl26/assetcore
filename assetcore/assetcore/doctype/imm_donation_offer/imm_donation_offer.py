# Copyright (c) 2026, AssetCore Team
"""IMM Donation Offer — đề nghị tài trợ, viện trợ, tặng cho (controller mỏng).

Logic ở ``assetcore.services.donation`` (BR-04-30…53, ADR-IMM04-E7-01…03).
"""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import donation as svc


class IMMDonationOffer(Document):
    # Huỷ offer xoá phiếu nghiệm thu Draft của nó (BR-04-49) — không chặn bởi liên kết ngược.
    ignore_linked_doctypes = ("Asset Commissioning",)

    def before_insert(self) -> None:
        svc.before_insert_offer(self)

    def validate(self) -> None:
        svc.validate_offer(self)

    def on_update(self) -> None:
        svc.on_update_offer(self)

    def before_submit(self) -> None:
        svc.before_submit_offer(self)

    def on_submit(self) -> None:
        svc.on_submit_offer(self)

    def before_update_after_submit(self) -> None:
        svc.before_update_after_submit_offer(self)

    def on_update_after_submit(self) -> None:
        svc.on_update_after_submit_offer(self)

    def before_cancel(self) -> None:
        svc.before_cancel_offer(self)

    def on_cancel(self) -> None:
        svc.on_cancel_offer(self)
