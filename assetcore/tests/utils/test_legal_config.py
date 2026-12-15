"""Test helper bảng cấu hình pháp lý — ``services/shared/legal_config``.

Mẫu chung cho 5 DocType cấu hình pháp lý (Inspection Regulation, Disposal Authority
Rule, TT57 Reference Authority, Donation Checklist Template, Report Template): mỗi
dòng có ``legal_reference`` + ``effective_from`` (+ ``effective_to`` tuỳ chọn); chọn
bản ghi hiệu lực theo ngày. Dùng ``IMM TT57 Reference Authority`` (đã có, KHÔNG đổi
schema) làm DocType mẫu. Spec: docs/imm-00/04_Backend_Design.md §VI.2–VI.3.

Run: bench --site <site> run-tests --module assetcore.tests.utils.test_legal_config
"""
from __future__ import annotations

from datetime import date

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services.shared import legal_config as lc
from assetcore.services.shared.errors import ServiceError
from assetcore.utils.messages import MSG

DT = "IMM TT57 Reference Authority"
PFX = "ZTLC-"


def _row(code: str, eff_from: str, eff_to: str | None = None,
         authority_type: str = "Tổ chức chứng nhận") -> str:
    doc = frappe.get_doc({
        "doctype": DT,
        "authority_code": f"{PFX}{code}",
        "authority_name": f"Cơ quan thử {code}",
        "country_or_region": "Thử nghiệm",
        "authority_type": authority_type,
        "legal_reference": "TT thử nghiệm",
        "effective_from": eff_from,
        "effective_to": eff_to,
    }).insert(ignore_permissions=True)
    return doc.name


def _new(eff_from, eff_to=None, legal_reference="TT thử nghiệm", **kw):
    return frappe.get_doc({
        "doctype": DT, "authority_code": f"{PFX}NEW", "authority_name": "Mới",
        "country_or_region": "Thử nghiệm", "authority_type": "Tổ chức chứng nhận",
        "legal_reference": legal_reference, "effective_from": eff_from,
        "effective_to": eff_to, **kw,
    })


class _Case(FrappeTestCase):
    """Savepoint theo TỪNG test — FrappeTestCase v15 chỉ rollback cuối class."""

    def setUp(self):
        frappe.db.savepoint("s3_legal_config")

    def tearDown(self):
        frappe.db.rollback(save_point="s3_legal_config")


class TestPureHelpers(FrappeTestCase):
    def test_is_effective(self):
        row = {"effective_from": "2026-01-01", "effective_to": "2026-12-31"}
        self.assertTrue(lc.is_effective(row, "2026-01-01"))
        self.assertTrue(lc.is_effective(row, date(2026, 12, 31)))
        self.assertFalse(lc.is_effective(row, "2025-12-31"))
        self.assertFalse(lc.is_effective(row, "2027-01-01"))

    def test_open_ended_is_effective_forever(self):
        self.assertTrue(lc.is_effective({"effective_from": "2026-01-01"}, "2099-01-01"))

    def test_missing_effective_from_never_effective(self):
        self.assertFalse(lc.is_effective({"effective_from": None}, "2026-01-01"))

    def test_ranges_overlap(self):
        self.assertTrue(lc.ranges_overlap("2026-01-01", None, "2030-01-01", None))
        self.assertTrue(lc.ranges_overlap("2026-01-01", "2026-06-30", "2026-06-30", None))
        self.assertFalse(lc.ranges_overlap("2026-01-01", "2026-06-29", "2026-06-30", None))
        self.assertFalse(lc.ranges_overlap("2027-01-01", None, "2026-01-01", "2026-12-31"))

    def test_field_contract(self):
        self.assertEqual(lc.LEGAL_FIELDS, ("legal_reference", "effective_from", "effective_to"))

    def test_tt57_reference_authority_follows_contract(self):
        meta = frappe.get_meta(DT)
        for f in lc.LEGAL_FIELDS:
            self.assertTrue(meta.has_field(f), f)
        self.assertEqual(lc.missing_legal_fields(DT), [])


class TestSelectEffective(_Case):
    def setUp(self):
        super().setUp()
        self.old = _row("A", "2020-01-01", "2025-12-31")
        self.cur = _row("B", "2026-01-01")
        self.flt = {"authority_code": ["like", f"{PFX}%"]}

    def test_records_effective_on_date(self):
        names = [r["name"] for r in lc.get_effective_records(DT, "2026-06-01", filters=self.flt)]
        self.assertEqual(names, [self.cur])
        names = [r["name"] for r in lc.get_effective_records(DT, "2025-06-01", filters=self.flt)]
        self.assertEqual(names, [self.old])
        self.assertEqual(lc.get_effective_records(DT, "2019-06-01", filters=self.flt), [])

    def test_boundary_dates_inclusive(self):
        names = [r["name"] for r in lc.get_effective_records(DT, "2025-12-31", filters=self.flt)]
        self.assertEqual(names, [self.old])

    def test_single_record_prefers_latest_effective_from(self):
        newer = _row("C", "2026-07-01")
        rec = lc.get_effective_record(DT, "2026-08-01", filters=self.flt)
        self.assertEqual(rec["name"], newer)
        rec = lc.get_effective_record(DT, "2026-03-01", filters=self.flt)
        self.assertEqual(rec["name"], self.cur)

    def test_default_date_is_today(self):
        rec = lc.get_effective_record(DT, filters=self.flt)
        self.assertEqual(rec["name"], self.cur)

    def test_fields_always_include_legal_fields(self):
        rec = lc.get_effective_record(DT, "2026-03-01", filters=self.flt,
                                      fields=["authority_name"])
        for f in ("name", "authority_name", *lc.LEGAL_FIELDS):
            self.assertIn(f, rec)

    def test_extra_filters_apply(self):
        _row("D", "2026-01-01", authority_type="Cơ quan quản lý")
        flt = dict(self.flt, authority_type="Cơ quan quản lý")
        names = [r["name"] for r in lc.get_effective_records(DT, "2026-06-01", filters=flt)]
        self.assertEqual(names, [f"{PFX}D"])

    def test_require_raises_when_none(self):
        with self.assertRaises(ServiceError) as cm:
            lc.require_effective_record(DT, "2019-01-01", filters=self.flt)
        self.assertEqual(cm.exception.message_code, MSG.IMM00_LEGAL_CONFIG_NOT_FOUND)

    def test_require_returns_record(self):
        self.assertEqual(lc.require_effective_record(DT, "2026-06-01", filters=self.flt)["name"],
                         self.cur)


class TestValidateLegalConfig(_Case):
    def test_valid_row_passes(self):
        lc.validate_legal_config(_new("2026-01-01", "2026-12-31"))

    def test_effective_to_before_from_rejected(self):
        with self.assertRaises(frappe.ValidationError):
            lc.validate_legal_config(_new("2026-12-31", "2026-01-01"))

    def test_legal_reference_required(self):
        with self.assertRaises(frappe.ValidationError):
            lc.validate_legal_config(_new("2026-01-01", legal_reference="   "))

    def test_effective_from_required(self):
        with self.assertRaises(frappe.ValidationError):
            lc.validate_legal_config(_new(None))

    def test_overlap_with_same_key_rejected(self):
        _row("E", "2026-01-01", authority_type="Tổ chức chứng nhận")
        doc = _new("2026-06-01", authority_type="Tổ chức chứng nhận")
        with self.assertRaises(frappe.ValidationError):
            lc.validate_legal_config(doc, key_fields=("authority_type",),
                                     scope_filters={"authority_code": ["like", f"{PFX}%"]})

    def test_adjacent_ranges_allowed(self):
        _row("F", "2026-01-01", "2026-05-31")
        lc.validate_legal_config(_new("2026-06-01"), key_fields=("authority_type",),
                                 scope_filters={"authority_code": ["like", f"{PFX}%"]})

    def test_other_key_does_not_conflict(self):
        _row("G", "2026-01-01", authority_type="Cơ quan quản lý")
        lc.validate_legal_config(_new("2026-06-01"), key_fields=("authority_type",),
                                 scope_filters={"authority_code": ["like", f"{PFX}%"]})

    def test_record_does_not_conflict_with_itself(self):
        name = _row("H", "2026-01-01")
        doc = frappe.get_doc(DT, name)
        doc.effective_to = "2026-12-31"
        lc.validate_legal_config(doc, key_fields=("authority_type",),
                                 scope_filters={"authority_code": ["like", f"{PFX}%"]})
