# Copyright (c) 2026, AssetCore Team
"""Tier 3 — truy cập dữ liệu CẤU HÌNH hệ thống (P1 Đợt 0).

* ``HospitalProfileRepo`` — đọc DocType Single ``IMM Hospital Profile``.
* ``LegalConfigRepo`` — đọc chung cho mọi bảng cấu hình pháp lý (DocType truyền vào).

Đây là dữ liệu cấu hình dùng chung toàn site (không thuộc phạm vi dòng của người dùng),
nên đọc bằng ``frappe.get_all`` (không row-scope). Không DocType nào ở đây có
``permission_query_conditions``.
"""
from __future__ import annotations

from typing import Any

import frappe


class HospitalProfileRepo:
    """Single ``IMM Hospital Profile`` (+ bảng con ``IMM Hospital Holiday``)."""

    DOCTYPE = "IMM Hospital Profile"
    HOLIDAY_DOCTYPE = "IMM Hospital Holiday"
    DEADLINE_DOCTYPE = "IMM Report Deadline"
    DEADLINE_FIELDS = ("name", "report_code", "report_name", "frequency", "due_month",
                       "due_day", "remind_days_before", "notify_role", "legal_reference",
                       "is_active", "last_reminded_for")
    FIELDS = ("ownership_type", "public_asset_rules_apply", "accounting_regime",
              "governing_body", "company", "norm_check_enabled",
              # P1-E5 (§P1-E5.3e) — tài chính & kê khai
              "wear_posting_frequency", "pause_wear_when_out_of_service",
              "erpnext_posting_enabled")

    @classmethod
    def load(cls) -> dict[str, Any]:
        """Giá trị đã lưu của hồ sơ; ``{}`` nếu Single chưa từng được lưu."""
        values = frappe.db.get_singles_dict(cls.DOCTYPE) or {}
        out = {f: values.get(f) for f in cls.FIELDS if f in values}
        if not out:
            return {}
        out["holidays"] = [
            r.holiday_date for r in frappe.get_all(
                cls.HOLIDAY_DOCTYPE,
                filters={"parent": cls.DOCTYPE, "parenttype": cls.DOCTYPE,
                         "parentfield": "holidays"},
                fields=["holiday_date"], order_by="holiday_date asc",
            )
        ]
        out["report_deadlines"] = cls.report_deadlines()
        return out

    @classmethod
    def report_deadlines(cls) -> list[dict[str, Any]]:
        """Dòng ``report_deadlines`` (Q6) theo thứ tự nhập; ``[]`` khi bảng chưa migrate."""
        if not frappe.db.table_exists(cls.DEADLINE_DOCTYPE):
            return []
        return frappe.get_all(
            cls.DEADLINE_DOCTYPE,
            filters={"parent": cls.DOCTYPE, "parenttype": cls.DOCTYPE,
                     "parentfield": "report_deadlines"},
            fields=list(cls.DEADLINE_FIELDS), order_by="idx asc",
        )

    @classmethod
    def mark_deadline_reminded(cls, row_name: str, due_date: Any) -> None:
        """Ghi hạn đã nhắc lên dòng con (không đổi ``modified`` của hồ sơ)."""
        frappe.db.set_value(cls.DEADLINE_DOCTYPE, row_name, "last_reminded_for", due_date,
                            update_modified=False)


class LegalConfigRepo:
    """Đọc dòng của một bảng cấu hình pháp lý theo khoảng hiệu lực."""

    @staticmethod
    def list_effective(doctype: str, on_date: Any, *, filters: dict | None,
                       fields: list[str], order_by: str) -> list[dict]:
        """Dòng có ``effective_from <= on_date`` và (``effective_to`` trống hoặc >= on_date)."""
        flt = dict(filters or {})
        flt_list = [[doctype, k, *(v if isinstance(v, (list, tuple)) else ["=", v])]
                    for k, v in flt.items()]
        flt_list.append([doctype, "effective_from", "<=", on_date])
        return frappe.get_all(
            doctype, filters=flt_list,
            or_filters=[[doctype, "effective_to", "is", "not set"],
                        [doctype, "effective_to", ">=", on_date]],
            fields=fields, order_by=order_by,
        )

    @staticmethod
    def list_same_key(doctype: str, key_values: dict, *, exclude_name: str | None,
                      scope_filters: dict | None) -> list[dict]:
        """Các dòng khác cùng khoá nghiệp vụ (để kiểm tra trùng khoảng hiệu lực)."""
        flt = [[doctype, k, "=", v] for k, v in key_values.items()]
        for k, v in (scope_filters or {}).items():
            flt.append([doctype, k, *(v if isinstance(v, (list, tuple)) else ["=", v])])
        if exclude_name:
            flt.append([doctype, "name", "!=", exclude_name])
        return frappe.get_all(doctype, filters=flt,
                              fields=["name", "effective_from", "effective_to"])
