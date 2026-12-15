# Copyright (c) 2026, AssetCore Team
"""Sổ chi phí vòng đời (P1-E5, ADR-IMM00-E5-01) — controller mỏng.

Logic ở ``services/cost_ledger``: chỉ service ghi dòng từ chứng từ nguồn; nhập tay chỉ
dòng «Năng lượng, vận hành»; không xoá.
"""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import cost_ledger


class IMMAssetCostEntry(Document):
    def validate(self) -> None:
        cost_ledger.validate_cost_entry(self)

    def after_insert(self) -> None:
        cost_ledger.after_insert_cost_entry(self)

    def on_trash(self) -> None:
        cost_ledger.on_trash_cost_entry(self)
