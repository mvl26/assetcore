# Copyright (c) 2026, AssetCore Team
"""Ánh xạ tài khoản ERPNext (P1-E5 §11.2, D1) — controller mỏng.

Logic ở ``services/accounting/erpnext_adapter``.
"""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services.accounting import erpnext_adapter


class IMMAccountingMapping(Document):
    def validate(self) -> None:
        erpnext_adapter.validate_mapping(self)
