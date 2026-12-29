# Copyright (c) 2026, AssetCore Team
"""IMM Radiation Worker — controller mỏng; nghiệp vụ ở lớp service."""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services import radiation


class IMMRadiationWorker(Document):
    def validate(self) -> None:
        radiation.validate_worker(self)
