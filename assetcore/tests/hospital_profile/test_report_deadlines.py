"""Test bảng ``report_deadlines`` của ``IMM Hospital Profile`` + job nhắc hạn nộp (Q6).

Spec: docs/imm-00/04_Backend_Design.md §VI.1 (P1 §11.1, Q6). Hạn cụ thể chờ kế toán xác
nhận ⇒ code không có giá trị mặc định; bảng trống ⇒ job không làm gì.

Run: bench --site <site> run-tests --module assetcore.tests.hospital_profile.test_report_deadlines
"""
from __future__ import annotations

from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import hospital_profile as hp
from assetcore.services import report_deadline as rd

DT = "IMM Hospital Profile"


def _save(**values) -> None:
    doc = frappe.get_single(DT)
    doc.update({
        "ownership_type": hp.OwnershipType.PUBLIC,
        "accounting_regime": hp.AccountingRegime.TT24,
        "governing_body": "Sở Y tế thử nghiệm",
        "company": "",
        **values,
    })
    doc.save(ignore_permissions=True)


def _row(**kw) -> dict:
    return {"report_code": "BC15_PUBLIC_ASSET", "report_name": "Kê khai tài sản công",
            "frequency": "Năm", "due_month": 1, "due_day": 31, "remind_days_before": 15,
            "is_active": 1, **kw}


class _Base(FrappeTestCase):
    def setUp(self):
        frappe.db.savepoint("report_deadlines")
        hp.invalidate_hospital_profile_cache()

    def tearDown(self):
        frappe.db.rollback(save_point="report_deadlines")
        hp.invalidate_hospital_profile_cache()


class TestReportDeadlineSchema(_Base):
    def test_profile_has_child_table(self):
        f = frappe.get_meta(DT).get_field("report_deadlines")
        self.assertEqual((f.fieldtype, f.options), ("Table", "IMM Report Deadline"))

    def test_frequency_options_match_enum(self):
        opts = frappe.get_meta("IMM Report Deadline").get_field("frequency").options.split("\n")
        self.assertEqual(opts, list(hp.ReportFrequency.ALL))

    def test_saved_rows_in_profile_dict(self):
        _save(report_deadlines=[_row()])
        rows = hp.get_hospital_profile(use_cache=False)["report_deadlines"]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["report_code"], rows[0]["due_month"], rows[0]["due_day"]),
                         ("BC15_PUBLIC_ASSET", 1, 31))


class TestReportDeadlineValidation(_Base):
    def test_day_out_of_range(self):
        with self.assertRaises(frappe.ValidationError):
            _save(report_deadlines=[_row(due_day=32)])

    def test_yearly_needs_month(self):
        with self.assertRaises(frappe.ValidationError):
            _save(report_deadlines=[_row(due_month=0)])

    def test_monthly_does_not_need_month(self):
        _save(report_deadlines=[_row(frequency="Tháng", due_month=0, due_day=10)])

    def test_negative_reminder(self):
        with self.assertRaises(frappe.ValidationError):
            _save(report_deadlines=[_row(remind_days_before=-1)])

    def test_duplicate_code_and_frequency(self):
        with self.assertRaises(frappe.ValidationError):
            _save(report_deadlines=[_row(), _row(report_code=" bc15_public_asset ")])

    def test_same_code_other_frequency_ok(self):
        _save(report_deadlines=[_row(), _row(frequency="Quý", due_day=20)])


class TestNextDueDate(FrappeTestCase):
    def test_yearly_this_year_and_rollover(self):
        r = _row()
        self.assertEqual(rd.next_due_date(r, date(2027, 1, 10)), date(2027, 1, 31))
        self.assertEqual(rd.next_due_date(r, date(2027, 1, 31)), date(2027, 1, 31))
        self.assertEqual(rd.next_due_date(r, date(2027, 2, 1)), date(2028, 1, 31))

    def test_short_month_clamps(self):
        r = _row(due_month=2, due_day=31)
        self.assertEqual(rd.next_due_date(r, date(2027, 1, 1)), date(2027, 2, 28))

    def test_quarterly(self):
        r = _row(frequency="Quý", due_day=20)
        self.assertEqual(rd.next_due_date(r, date(2027, 4, 21)), date(2027, 7, 20))
        self.assertEqual(rd.next_due_date(r, date(2027, 11, 1)), date(2028, 1, 20))

    def test_monthly(self):
        r = _row(frequency="Tháng", due_day=31)
        self.assertEqual(rd.next_due_date(r, date(2027, 4, 5)), date(2027, 4, 30))

    def test_incomplete_row(self):
        self.assertIsNone(rd.next_due_date(_row(due_day=0), date(2027, 1, 1)))


class TestDueReminders(FrappeTestCase):
    def test_inside_window(self):
        out = rd.due_reminders([_row()], date(2027, 1, 16))
        self.assertEqual([d for _r, d in out], [date(2027, 1, 31)])

    def test_outside_window(self):
        self.assertEqual(rd.due_reminders([_row()], date(2027, 1, 15)), [])

    def test_already_reminded_for_this_due(self):
        self.assertEqual(rd.due_reminders([_row(last_reminded_for="2027-01-31")],
                                          date(2027, 1, 20)), [])

    def test_inactive_row_skipped(self):
        self.assertEqual(rd.due_reminders([_row(is_active=0)], date(2027, 1, 20)), [])


class TestRemindJob(_Base):
    def test_empty_table_does_nothing(self):
        _save(report_deadlines=[])
        with patch.object(rd, "_notify") as m:
            self.assertEqual(rd.remind_report_deadlines(), 0)
        m.assert_not_called()

    def test_reminds_once_and_marks_row(self):
        _save(report_deadlines=[_row()])
        with patch.object(rd, "nowdate", return_value="2027-01-20"), \
                patch.object(rd, "_notify", return_value=True) as m:
            self.assertEqual(rd.remind_report_deadlines(), 1)
            self.assertEqual(rd.remind_report_deadlines(), 0)  # cùng hạn ⇒ không nhắc lại
        self.assertEqual(m.call_count, 1)
        row = rd.HospitalProfileRepo.report_deadlines()[0]
        self.assertEqual(str(row["last_reminded_for"]), "2027-01-31")

    def test_no_recipient_is_retried_next_day(self):
        _save(report_deadlines=[_row()])
        with patch.object(rd, "nowdate", return_value="2027-01-20"), \
                patch.object(rd, "_notify", return_value=False):
            self.assertEqual(rd.remind_report_deadlines(), 0)
        self.assertFalse(rd.HospitalProfileRepo.report_deadlines()[0]["last_reminded_for"])

    def test_job_is_scheduled_daily(self):
        self.assertIn("assetcore.services.report_deadline.remind_report_deadlines",
                      frappe.get_hooks("scheduler_events")["daily"])
