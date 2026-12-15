"""Unit test cho ``services/shared/working_days`` — cộng/trừ/đếm ngày làm việc.

Quy ước (docs/imm-00/04_Backend_Design.md §VI.2–VI.3):
  * Nghỉ Thứ Bảy + Chủ nhật (mặc định) + danh sách ngày lễ cấu hình được.
  * ``add_working_days(start, n)``: KHÔNG tính ngày ``start``; n âm = lùi; n = 0 trả ``start``.
  * ``count_working_days(start, end)``: số ngày làm việc trong (start, end] — nghịch đảo
    của ``add_working_days``; end < start ⇒ ``-(số ngày làm việc trong [end, start))``.

Run: bench --site <site> run-tests --module assetcore.tests.utils.test_working_days
"""
from __future__ import annotations

import unittest
from datetime import date, datetime

from assetcore.services.shared.working_days import (
    add_working_days,
    count_working_days,
    is_working_day,
    next_working_day,
    normalize_holidays,
)

NO_HOLIDAYS: frozenset[date] = frozenset()


class TestIsWorkingDay(unittest.TestCase):
    def test_weekday_is_working(self):
        self.assertTrue(is_working_day(date(2027, 1, 4), NO_HOLIDAYS))   # Thứ Hai

    def test_weekend_is_not_working(self):
        self.assertFalse(is_working_day(date(2027, 1, 2), NO_HOLIDAYS))  # Thứ Bảy
        self.assertFalse(is_working_day(date(2027, 1, 3), NO_HOLIDAYS))  # Chủ nhật

    def test_holiday_is_not_working(self):
        self.assertFalse(is_working_day(date(2027, 1, 1), {date(2027, 1, 1)}))

    def test_accepts_strings_and_datetimes(self):
        self.assertTrue(is_working_day("2027-01-04", ["2027-01-01"]))
        self.assertFalse(is_working_day(datetime(2027, 1, 1, 9, 30), ["2027-01-01"]))

    def test_custom_weekend_only_sunday(self):
        self.assertTrue(is_working_day(date(2027, 1, 2), NO_HOLIDAYS, weekend=(6,)))
        self.assertFalse(is_working_day(date(2027, 1, 3), NO_HOLIDAYS, weekend=(6,)))


class TestAddWorkingDays(unittest.TestCase):
    def test_ba_example_20_working_days(self):
        """Tài liệu BA (E4): hồ sơ đủ Thứ Hai 04/01/2027 + 20 ngày làm việc."""
        self.assertEqual(add_working_days(date(2027, 1, 4), 20, NO_HOLIDAYS),
                         date(2027, 2, 1))

    def test_holiday_pushes_deadline(self):
        self.assertEqual(add_working_days(date(2027, 1, 4), 20, {date(2027, 1, 15)}),
                         date(2027, 2, 2))

    def test_friday_plus_one_is_monday(self):
        self.assertEqual(add_working_days(date(2027, 1, 8), 1, NO_HOLIDAYS),
                         date(2027, 1, 11))

    def test_start_on_weekend(self):
        self.assertEqual(add_working_days(date(2026, 12, 19), 1, NO_HOLIDAYS),
                         date(2026, 12, 21))

    def test_zero_returns_start_even_on_weekend(self):
        self.assertEqual(add_working_days(date(2026, 12, 19), 0, NO_HOLIDAYS),
                         date(2026, 12, 19))

    def test_negative_goes_back_over_holiday(self):
        self.assertEqual(add_working_days(date(2027, 1, 4), -1, {date(2027, 1, 1)}),
                         date(2026, 12, 31))

    def test_string_input_and_holidays(self):
        self.assertEqual(add_working_days("2027-01-04", 20, ["2027-01-15"]), date(2027, 2, 2))

    def test_rejects_non_integer(self):
        with self.assertRaises(TypeError):
            add_working_days(date(2027, 1, 4), 1.5, NO_HOLIDAYS)


class TestCountWorkingDays(unittest.TestCase):
    def test_same_day_is_zero(self):
        self.assertEqual(count_working_days(date(2027, 1, 4), date(2027, 1, 4), NO_HOLIDAYS), 0)

    def test_one_week(self):
        self.assertEqual(count_working_days(date(2027, 1, 4), date(2027, 1, 11), NO_HOLIDAYS), 5)

    def test_excludes_holidays(self):
        self.assertEqual(
            count_working_days(date(2026, 12, 31), date(2027, 1, 4), {date(2027, 1, 1)}), 1)

    def test_reversed_is_negative(self):
        self.assertEqual(count_working_days(date(2027, 1, 11), date(2027, 1, 4), NO_HOLIDAYS), -5)

    def test_inverse_of_add(self):
        hol = {date(2027, 1, 1), date(2027, 2, 5), date(2027, 2, 8)}
        for start in (date(2026, 12, 19), date(2027, 1, 4), date(2027, 2, 3)):
            for n in (-7, -1, 0, 1, 5, 20, 33):
                end = add_working_days(start, n, hol)
                if n == 0:
                    continue
                self.assertEqual(count_working_days(start, end, hol), n, (start, n))


class TestHelpers(unittest.TestCase):
    def test_next_working_day(self):
        self.assertEqual(next_working_day(date(2027, 1, 1), {date(2027, 1, 1)}), date(2027, 1, 4))
        self.assertEqual(next_working_day(date(2027, 1, 4), NO_HOLIDAYS), date(2027, 1, 4))

    def test_normalize_holidays_ignores_blank(self):
        self.assertEqual(normalize_holidays(["2027-01-01", None, "", date(2027, 1, 2)]),
                         frozenset({date(2027, 1, 1), date(2027, 1, 2)}))


if __name__ == "__main__":
    unittest.main()
