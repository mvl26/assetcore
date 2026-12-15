# Copyright (c) 2026, AssetCore Team
"""IMM Donation Checklist Template — bộ tiêu chí đánh giá thiết bị tài trợ (P1-E7).

ADR-IMM04-E7-03: câu hỏi được chép (snapshot) vào offer lúc tạo; sửa template chỉ ảnh hưởng
offer mới. Logic ở ``assetcore.services.donation.validate_template``.
"""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import donation as svc


class IMMDonationChecklistTemplate(Document):
    def validate(self) -> None:
        svc.validate_template(self)
