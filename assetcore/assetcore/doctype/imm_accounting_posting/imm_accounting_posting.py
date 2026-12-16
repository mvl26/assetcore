# Copyright (c) 2026, AssetCore Team
"""Hàng đợi bút toán sang ERPNext (P1-E5, ADR-IMM00-E5-03) — chỉ service ghi.

Logic ở ``services/accounting/erpnext_adapter``.
"""
from __future__ import annotations

from frappe.model.document import Document


class IMMAccountingPosting(Document):
    pass
