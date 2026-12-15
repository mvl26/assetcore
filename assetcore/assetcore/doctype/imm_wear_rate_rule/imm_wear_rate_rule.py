# Copyright (c) 2026, AssetCore Team
"""Luật hao mòn TT 141/2025 (P1-E5, ADR-IMM00-E5-02) — controller mỏng.

Logic ở ``services/depreciation_tt141``.
"""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import depreciation_tt141


class IMMWearRateRule(Document):
    def validate(self) -> None:
        depreciation_tt141.validate_wear_rate_rule(self)
