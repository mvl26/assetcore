# Copyright (c) 2026, AssetCore Team
"""Dòng hạn nộp báo cáo định kỳ của ``IMM Hospital Profile`` (COO §11.1, Q6).

Kiểm tra nằm ở ``services.hospital_profile.validate_hospital_profile``; job nhắc ở
``services.report_deadline.remind_report_deadlines``.
"""
from frappe.model.document import Document


class IMMReportDeadline(Document):
    pass
