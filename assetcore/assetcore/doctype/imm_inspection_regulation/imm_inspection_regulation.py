# Copyright (c) 2026, AssetCore Team
"""Cấu hình pháp lý — danh mục loại TTBYT phải kiểm định (TT 05/2022 Đ5) + lộ trình (Đ8 sửa đổi).

Văn bản đổi ⇒ sửa dữ liệu (`effective_to`), không sửa code (legal_config).
"""
from frappe.model.document import Document

from assetcore.services import inspection


class IMMInspectionRegulation(Document):
    def before_import(self) -> None:
        """Nạp lại fixture khi migrate ⇒ giữ chu kỳ site đã nhập (Q3)."""
        inspection.keep_site_cycle_on_import(self)

    def validate(self) -> None:
        """Hợp đồng legal_config + lộ trình không giao nhau."""
        inspection.validate_regulation(self)

    def on_update(self) -> None:
        """Đổi hiệu lực/lộ trình ⇒ tính lại tài sản của các model dùng dòng này."""
        inspection.on_regulation_update(self)
