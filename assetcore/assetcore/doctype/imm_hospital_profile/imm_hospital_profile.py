# Copyright (c) 2026, AssetCore Team
"""Hồ sơ bệnh viện (Single) — controller chỉ uỷ quyền xuống service.

Nghiệp vụ: ``assetcore.services.hospital_profile`` (docs/imm-00/04_Backend_Design.md §VI.1).
"""
from frappe.model.document import Document

from assetcore.services import hospital_profile as svc


class IMMHospitalProfile(Document):
    def validate(self) -> None:
        svc.validate_hospital_profile(self)

    def on_update(self) -> None:
        svc.invalidate_hospital_profile_cache()
