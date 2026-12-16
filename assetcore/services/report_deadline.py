# Copyright (c) 2026, AssetCore Team
"""IMM-00 — nhắc hạn nộp báo cáo định kỳ theo ``IMM Hospital Profile.report_deadlines``.

COO §11.1 + Q6: hạn nộp kê khai (BC-15, …) do kế toán / cơ quan chủ quản xác nhận theo
từng bệnh viện, nên KHÔNG có giá trị mặc định trong code. Bảng trống ⇒ job không làm gì.

Cách tính hạn (``next_due_date``):
  * Năm  — ngày ``due_day`` tháng ``due_month`` hằng năm.
  * Quý  — ngày ``due_day`` của tháng đầu mỗi quý (1, 4, 7, 10).
  * Tháng — ngày ``due_day`` hằng tháng.
  Tháng ngắn hơn ``due_day`` ⇒ lấy ngày cuối tháng.

Job hằng ngày (``remind_report_deadlines``): hạn kế tiếp nằm trong ``remind_days_before``
ngày tới và chưa nhắc cho hạn đó (``last_reminded_for``) ⇒ thông báo (chuông + email) cho
người giữ ``notify_role`` (mặc định ``Asset Accountant``) rồi ghi ``last_reminded_for``.
Notification Log là bản ghi bất biến của lần nhắc.
"""
from __future__ import annotations

import calendar
from datetime import date
from typing import Any

import frappe
from frappe.utils import cint, getdate, nowdate

from assetcore.repositories.config_repo import HospitalProfileRepo
from assetcore.services.hospital_profile import ReportFrequency
from assetcore.utils.messages import MSG

DEFAULT_NOTIFY_ROLE = "Asset Accountant"
_QUARTER_MONTHS = (1, 4, 7, 10)


def _on(year: int, month: int, day: int) -> date:
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(max(day, 1), last))


def next_due_date(row: dict[str, Any], today: date) -> date | None:
    """Hạn nộp gần nhất ≥ ``today`` của một dòng; ``None`` nếu dòng thiếu dữ liệu."""
    freq = row.get("frequency") or ReportFrequency.YEARLY
    day = cint(row.get("due_day"))
    if not 1 <= day <= 31:
        return None
    if freq == ReportFrequency.YEARLY:
        month = cint(row.get("due_month"))
        if not 1 <= month <= 12:
            return None
        due = _on(today.year, month, day)
        return due if due >= today else _on(today.year + 1, month, day)
    months = _QUARTER_MONTHS if freq == ReportFrequency.QUARTERLY else tuple(range(1, 13))
    for year in (today.year, today.year + 1):
        for m in months:
            due = _on(year, m, day)
            if due >= today:
                return due
    return None


def due_reminders(rows: list[dict[str, Any]], today: date) -> list[tuple[dict, date]]:
    """Các dòng cần nhắc hôm nay kèm hạn nộp (thuần — không chạm DB)."""
    out: list[tuple[dict, date]] = []
    for row in rows:
        if not cint(row.get("is_active")):
            continue
        due = next_due_date(row, today)
        if due is None:
            continue
        if (due - today).days > max(cint(row.get("remind_days_before")), 0):
            continue
        last = row.get("last_reminded_for")
        if last and getdate(last) == due:
            continue
        out.append((row, due))
    return out


def remind_report_deadlines() -> int:
    """Hằng ngày (``hooks.scheduler_events``): nhắc hạn nộp báo cáo; trả số dòng đã nhắc."""
    rows = HospitalProfileRepo.report_deadlines()
    if not rows:
        return 0
    today = getdate(nowdate())
    sent = 0
    for row, due in due_reminders(rows, today):
        try:
            if _notify(row, due, today):
                HospitalProfileRepo.mark_deadline_reminded(row["name"], due)
                sent += 1
        except Exception:
            frappe.log_error(frappe.get_traceback(),
                             f"IMM-00 report deadline reminder {row.get('report_code')}")
    return sent


def _notify(row: dict, due: date, today: date) -> bool:
    """Gửi nhắc; ``False`` khi không ai giữ vai trò nhận (để hôm sau thử lại)."""
    from assetcore.services import notifications
    from assetcore.services.shared.ac_users import ac_user_names
    from assetcore.utils.notify import render

    role = row.get("notify_role") or DEFAULT_NOTIFY_ROLE
    users = sorted(ac_user_names(role=role))
    if not users:
        frappe.log_error(f"Không có người giữ vai trò {role} để nhắc hạn {row.get('report_code')}",
                         "IMM-00 report deadline reminder")
        return False
    title, message, _entry = render(
        MSG.IMM00_REPORT_DEADLINE_REMINDER, report=row.get("report_name") or row.get("report_code"),
        code=row.get("report_code"), due_date=due.strftime("%d/%m/%Y"), days=(due - today).days)
    notifications._dispatch(users, title, message, frappe.get_single(HospitalProfileRepo.DOCTYPE))
    return True
