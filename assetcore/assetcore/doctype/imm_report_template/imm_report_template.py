# Copyright (c) 2026, AssetCore Team
"""IMM Report Template — biểu mẫu báo cáo có phiên bản (cấu hình pháp lý, BR-00-64)."""
from __future__ import annotations

from frappe.model.document import Document

from assetcore.services.shared import legal_config


class IMMReportTemplate(Document):
    """Không trùng khoảng hiệu lực cho cùng (mã báo cáo, chế độ kế toán)."""

    def validate(self) -> None:
        legal_config.validate_legal_config(self, key_fields=("report_code", "applies_to_regime"))
        from assetcore.services.imm05_stocktake import validate_report_template

        validate_report_template(self)
