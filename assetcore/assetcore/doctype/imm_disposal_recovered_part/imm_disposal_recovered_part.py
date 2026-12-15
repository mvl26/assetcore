# Copyright (c) 2026, AssetCore Team and contributors
"""IMM Disposal Recovered Part — bảng con P1-E4 (docs/imm-14/04_Backend_Design.md §P1-E4.1)."""
from frappe.model.document import Document


class IMMDisposalRecoveredPart(Document):
    """Bảng con, không có logic riêng (validate ở service imm14_disposal)."""

    pass
