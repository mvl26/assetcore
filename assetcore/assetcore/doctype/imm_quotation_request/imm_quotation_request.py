# Copyright (c) 2026, AssetCore Team
"""IMM Quotation Request — controller mỏng; nghiệp vụ ở lớp service."""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import supplier_portal


class IMMQuotationRequest(Document):
    def validate(self) -> None:
        supplier_portal.validate_quotation_request(self)
