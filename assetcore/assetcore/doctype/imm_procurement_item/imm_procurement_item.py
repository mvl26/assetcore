# Copyright (c) 2026, AssetCore Team
"""Child table — dòng hàng hoá của IMM Procurement Decision (IMM-03, TT 57/2025).

Luật nghiệp vụ nằm ở `services.imm03._validate_tt57_grouping`, chạy từ
`validate()` của Decision cha.
"""
from frappe.model.document import Document


class IMMProcurementItem(Document):
    pass
