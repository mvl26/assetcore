"""Test ``IMM Hospital Profile`` (Single) + service đọc có cache.

Spec: docs/imm-00/04_Backend_Design.md §VI.1 (P1 Đợt 0, quyết định D1).
  * Single: AssetCore chạy một bệnh viện mỗi site, không dùng ``Company``.
  * ``company`` là Data (KHÔNG Link): Link tới DocType chưa cài làm hỏng site không
    có ERPNext. Chỉ kiểm tra tồn tại khi ERPNext được cài.
  * ``public_asset_rules_apply`` mặc định bật khi ``ownership_type = Công lập``.

Run: bench --site <site> run-tests --module assetcore.tests.hospital_profile.test_hospital_profile
"""
from __future__ import annotations

from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import hospital_profile as hp
from assetcore.services.shared.errors import ServiceError
from assetcore.services.shared import working_days as wd
from assetcore.utils.messages import MSG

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


class _Base(FrappeTestCase):
    """Savepoint theo TỪNG test (FrappeTestCase v15 chỉ rollback cuối class) + dọn cache."""

    def setUp(self):
        frappe.db.savepoint("s3_hospital_profile")
        hp.invalidate_hospital_profile_cache()

    def tearDown(self):
        frappe.db.rollback(save_point="s3_hospital_profile")
        # Rollback không dọn Redis — xoá cache để test sau đọc lại DB.
        hp.invalidate_hospital_profile_cache()


class TestHospitalProfileDocType(_Base):
    def test_is_single(self):
        meta = frappe.get_meta(DT)
        self.assertTrue(meta.issingle)
        for f in ("ownership_type", "public_asset_rules_apply", "accounting_regime",
                  "governing_body", "company", "holidays"):
            self.assertTrue(meta.has_field(f), f)

    def test_company_is_not_a_link(self):
        """D1: không phụ thuộc ERPNext — Link Company sẽ hỏng site chưa cài ERPNext."""
        self.assertEqual(frappe.get_meta(DT).get_field("company").fieldtype, "Data")

    def test_select_options_match_service_enums(self):
        meta = frappe.get_meta(DT)
        # Option đầu RỖNG: Frappe gán option đầu cho Select không có default
        # (frappe/model/create_new.py) ⇒ không có dòng rỗng thì hồ sơ mới tự thành
        # "Công lập" mà cờ tài sản công vẫn tắt.
        for field, enum in (("ownership_type", hp.OwnershipType.ALL),
                            ("accounting_regime", hp.AccountingRegime.ALL)):
            opts = meta.get_field(field).options.split("\n")
            self.assertEqual(opts[0], "", field)
            self.assertEqual(opts[1:], list(enum), field)

    def test_new_profile_has_no_implicit_ownership(self):
        frappe.db.delete("Singles", {"doctype": DT})
        doc = frappe.get_single(DT)
        self.assertFalse(doc.ownership_type)
        self.assertFalse(doc.accounting_regime)

    def test_first_save_as_public_turns_rules_on(self):
        frappe.db.delete("Singles", {"doctype": DT})
        _save()
        self.assertEqual(frappe.db.get_single_value(DT, "public_asset_rules_apply"), 1)

    def test_public_ownership_defaults_rules_on(self):
        _save(ownership_type=hp.OwnershipType.PRIVATE, public_asset_rules_apply=0)
        _save(ownership_type=hp.OwnershipType.PUBLIC, public_asset_rules_apply=0)
        self.assertEqual(frappe.db.get_single_value(DT, "public_asset_rules_apply"), 1)

    def test_private_ownership_defaults_rules_off(self):
        _save(ownership_type=hp.OwnershipType.PUBLIC, public_asset_rules_apply=1)
        _save(ownership_type=hp.OwnershipType.PRIVATE, public_asset_rules_apply=1)
        self.assertEqual(frappe.db.get_single_value(DT, "public_asset_rules_apply"), 0)

    def test_manual_override_kept_when_ownership_unchanged(self):
        _save(ownership_type=hp.OwnershipType.PRIVATE)
        _save(ownership_type=hp.OwnershipType.PRIVATE, public_asset_rules_apply=1)
        self.assertEqual(frappe.db.get_single_value(DT, "public_asset_rules_apply"), 1)

    def test_company_free_text_without_erpnext(self):
        with patch.object(hp, "_erpnext_installed", return_value=False):
            _save(company="  Bệnh viện Thử nghiệm  ")
        self.assertEqual(frappe.db.get_single_value(DT, "company"), "Bệnh viện Thử nghiệm")

    def test_company_checked_when_erpnext_installed(self):
        with patch.object(hp, "_erpnext_installed", return_value=True), \
                patch.object(hp, "_company_exists", return_value=False):
            with self.assertRaises(frappe.ValidationError):
                _save(company="Không tồn tại")

    def test_company_ok_when_erpnext_company_exists(self):
        with patch.object(hp, "_erpnext_installed", return_value=True), \
                patch.object(hp, "_company_exists", return_value=True):
            _save(company="Công ty có thật")

    def test_duplicate_holidays_collapsed(self):
        _save(holidays=[{"holiday_date": "2027-01-01", "description": "Tết Dương lịch"},
                        {"holiday_date": "2027-01-01", "description": "trùng"}])
        self.assertEqual(len(frappe.get_single(DT).holidays), 1)


class TestHospitalProfileService(_Base):
    def test_profile_shape(self):
        _save(ownership_type=hp.OwnershipType.PRIVATE)
        _save(holidays=[{"holiday_date": "2027-01-01", "description": "Tết Dương lịch"}])
        prof = hp.get_hospital_profile()
        self.assertEqual(prof["ownership_type"], hp.OwnershipType.PUBLIC)
        self.assertIs(prof["public_asset_rules_apply"], True)
        self.assertEqual(prof["accounting_regime"], hp.AccountingRegime.TT24)
        self.assertEqual(prof["governing_body"], "Sở Y tế thử nghiệm")
        self.assertIsNone(prof["company"])
        self.assertEqual(prof["holidays"], ["2027-01-01"])
        self.assertIs(prof["is_complete"], True)

    def test_cached_until_saved(self):
        _save()
        hp.invalidate_hospital_profile_cache()
        with patch.object(hp.HospitalProfileRepo, "load", wraps=hp.HospitalProfileRepo.load) as m:
            hp.get_hospital_profile()
            hp.get_hospital_profile()
            self.assertEqual(m.call_count, 1)

    def test_save_invalidates_cache(self):
        _save(governing_body="Bộ Y tế")
        self.assertEqual(hp.get_hospital_profile()["governing_body"], "Bộ Y tế")
        _save(governing_body="Sở Y tế tỉnh X")
        self.assertEqual(hp.get_hospital_profile()["governing_body"], "Sở Y tế tỉnh X")

    def test_returns_copy_not_cache_reference(self):
        _save()
        hp.get_hospital_profile()["governing_body"] = "bị sửa"
        self.assertEqual(hp.get_hospital_profile()["governing_body"], "Sở Y tế thử nghiệm")

    def test_public_asset_rules_apply_helper(self):
        _save(ownership_type=hp.OwnershipType.PRIVATE)
        self.assertFalse(hp.public_asset_rules_apply())

    def test_incomplete_profile(self):
        with patch.object(hp.HospitalProfileRepo, "load", return_value={}):
            prof = hp.get_hospital_profile(use_cache=False)
            self.assertFalse(prof["is_complete"])
            self.assertFalse(prof["public_asset_rules_apply"])
            with self.assertRaises(ServiceError) as cm:
                hp.require_complete_profile(prof)
            self.assertEqual(cm.exception.message_code, MSG.IMM00_HOSPITAL_PROFILE_INCOMPLETE)

    def test_require_complete_profile_passes(self):
        _save()
        self.assertTrue(hp.require_complete_profile()["is_complete"])

    def test_configured_holidays_feed_working_days(self):
        _save(holidays=[{"holiday_date": "2027-01-15", "description": "Nghỉ bù"}])
        self.assertEqual(hp.get_configured_holidays(), frozenset({date(2027, 1, 15)}))
        # working_days mặc định đọc danh sách ngày lễ đã cấu hình
        self.assertEqual(wd.add_working_days(date(2027, 1, 4), 20), date(2027, 2, 2))
