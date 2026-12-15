# Copyright (c) 2026, AssetCore Team
"""Ngày làm việc — cộng/trừ/đếm, nghỉ Thứ Bảy + Chủ nhật + ngày lễ cấu hình được.

KHÔNG dùng ``Holiday List`` của ERPNext (D1: AssetCore không phụ thuộc ERPNext).
Ngày lễ mặc định lấy từ bảng ``holidays`` của ``IMM Hospital Profile``; mọi hàm nhận
``holidays`` tường minh để tính thuần (test, mô phỏng). Spec: docs/imm-00/04_Backend_Design.md §VI.2–VI.3.

Quy ước:
  * ``add_working_days(start, n)`` — KHÔNG tính ngày ``start``. n > 0 tiến, n < 0 lùi,
    n = 0 trả ``start`` (kể cả khi ``start`` là ngày nghỉ).
    Ví dụ (E4, Đ29 NĐ 186/2025): hồ sơ đủ Thứ Hai 04/01/2027 + 20 ⇒ 01/02/2027.
  * ``count_working_days(start, end)`` — nghịch đảo của ``add_working_days``:
    end >= start ⇒ số ngày làm việc trong (start, end];
    end <  start ⇒ ``-(số ngày làm việc trong [end, start))``.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from frappe.utils import getdate

#: ``date.weekday()``: Thứ Hai = 0 … Chủ nhật = 6. Mặc định nghỉ Thứ Bảy + Chủ nhật.
DEFAULT_WEEKEND: tuple[int, ...] = (5, 6)

_ONE = timedelta(days=1)


def normalize_holidays(holidays: Iterable[Any] | None) -> frozenset[date]:
    """Chuẩn hoá danh sách ngày lễ (date/str/datetime) — bỏ giá trị rỗng."""
    return frozenset(getdate(h) for h in (holidays or ()) if h)


def _resolve(holidays: Iterable[Any] | None) -> frozenset[date]:
    if holidays is None:
        # Lazy import: tránh vòng import services/shared → services/hospital_profile.
        from assetcore.services.hospital_profile import get_configured_holidays

        return get_configured_holidays()
    if isinstance(holidays, frozenset) and all(isinstance(h, date) for h in holidays):
        return holidays
    return normalize_holidays(holidays)


def _is_working(d: date, hol: frozenset[date], weekend: tuple[int, ...]) -> bool:
    return d.weekday() not in weekend and d not in hol


def is_working_day(day: Any, holidays: Iterable[Any] | None = None, *,
                   weekend: tuple[int, ...] = DEFAULT_WEEKEND) -> bool:
    """True nếu ``day`` không rơi vào cuối tuần hay ngày lễ."""
    return _is_working(getdate(day), _resolve(holidays), weekend)


def next_working_day(day: Any, holidays: Iterable[Any] | None = None, *,
                     weekend: tuple[int, ...] = DEFAULT_WEEKEND) -> date:
    """``day`` nếu là ngày làm việc, ngược lại ngày làm việc kế tiếp."""
    d, hol = getdate(day), _resolve(holidays)
    _guard_weekend(weekend)
    while not _is_working(d, hol, weekend):
        d += _ONE
    return d


def add_working_days(start: Any, n: int, holidays: Iterable[Any] | None = None, *,
                     weekend: tuple[int, ...] = DEFAULT_WEEKEND) -> date:
    """Cộng (n > 0) hoặc trừ (n < 0) ``n`` ngày làm việc kể từ ``start`` (không tính ``start``)."""
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError("n phải là số nguyên ngày làm việc")
    d, hol = getdate(start), _resolve(holidays)
    _guard_weekend(weekend)
    step = _ONE if n > 0 else -_ONE
    remaining = abs(n)
    while remaining:
        d += step
        if _is_working(d, hol, weekend):
            remaining -= 1
    return d


def count_working_days(start: Any, end: Any, holidays: Iterable[Any] | None = None, *,
                       weekend: tuple[int, ...] = DEFAULT_WEEKEND) -> int:
    """Số ngày làm việc từ ``start`` tới ``end`` (xem quy ước đầu module)."""
    s, e, hol = getdate(start), getdate(end), _resolve(holidays)
    if e >= s:
        lo, hi, sign = s + _ONE, e, 1          # (start, end]
    else:
        lo, hi, sign = e, s - _ONE, -1         # [end, start)
    total = 0
    d = lo
    while d <= hi:
        if _is_working(d, hol, weekend):
            total += 1
        d += _ONE
    return sign * total


def _guard_weekend(weekend: tuple[int, ...]) -> None:
    if len(set(weekend)) >= 7:
        raise ValueError("weekend không được gồm cả 7 ngày trong tuần")
