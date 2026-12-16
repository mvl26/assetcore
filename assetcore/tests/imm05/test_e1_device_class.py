# Copyright (c) 2026, AssetCore Team
"""P1-E1 / NT-05 — phân loại TTBYT A/B/C/D theo NĐ98 (docs/imm-05 §P1-E1).

Mỗi tiêu chí nghiệm thu COO §2.8 (AC-E1-05) và BR-05-26…34 thành một test
service-layer (TC-IMM05-E1-01…04, 07, 09, 11, 13, 14 — 07_Testing_QA §P1-E1.B).

Run: bench --site <site> run-tests --module assetcore.tests.imm05.test_e1_device_class
"""
from __future__ import annotations

import importlib

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.tests._helpers._asset_cleanup import purge_assets_created_after
from assetcore.tests._helpers.device_model import (
    TEST_CLASSIFICATION_BASIS,
    TEST_CLASSIFICATION_DOC,
    ensure_category,
    make_asset_of_model,
    make_device_model,
)

_CAT = "_TestCatE1Class"
_PREFIX = "_Test E1 Model"
_MODULE_START = None


def setUpModule():  # noqa: N802
    global _MODULE_START
    frappe.set_user("Administrator")
    _MODULE_START = frappe.utils.now_datetime()


def tearDownModule():  # noqa: N802
    frappe.set_user("Administrator")
    purge_assets_created_after(_MODULE_START)
    for name in frappe.get_all("IMM Device Model", {"model_name": ["like", f"{_PREFIX}%"]}, pluck="name"):
        frappe.delete_doc("IMM Device Model", name, force=True, ignore_permissions=True)
    frappe.db.sql("DELETE FROM `tabAsset Commissioning` WHERE name LIKE %s", ("_TEST-E1-%",))
    frappe.db.commit()


def _uniq(label: str) -> str:
    return f"{_PREFIX} {label} {frappe.generate_hash(length=6)}"


class TestBytDeviceClassOnModel(FrappeTestCase):
    """BR-05-26, BR-05-32, ADR-IMM05-08 — phân loại trên IMM Device Model."""

    def setUp(self):
        frappe.set_user("Administrator")
        self.cat = ensure_category(_CAT)

    def test_tc01_missing_class_blocked_with_nd98_message(self):
        """TC-IMM05-E1-01: thiếu byt_device_class → ValidationError nêu NĐ98 Đ4–Đ7."""
        doc = frappe.get_doc({
            "doctype": "IMM Device Model",
            "model_name": _uniq("no-class"),
            "manufacturer": "_Test Mfr E1",
            "asset_category": self.cat,
            "classification_basis": TEST_CLASSIFICATION_BASIS,
        })
        with self.assertRaises(frappe.ValidationError) as ctx:
            doc.insert(ignore_permissions=True)
        msg = str(ctx.exception)
        self.assertIn("98/2021", msg)
        self.assertIn("Đ4", msg)

    def test_tc01b_only_a_to_d_accepted(self):
        """BR-05-26: giá trị ngoài A–D (vd 'Class III') bị chặn."""
        doc = frappe.get_doc({
            "doctype": "IMM Device Model",
            "model_name": _uniq("bad-class"),
            "manufacturer": "_Test Mfr E1",
            "asset_category": self.cat,
            "byt_device_class": "Class III",
            "classification_basis": TEST_CLASSIFICATION_BASIS,
        })
        with self.assertRaises(frappe.ValidationError):
            doc.insert(ignore_permissions=True)

    def test_tc07_risk_classification_derived_from_byt_class(self):
        """TC-IMM05-E1-07: A→Low, B→Medium, C→High, D→Critical."""
        expected = {"A": "Low", "B": "Medium", "C": "High", "D": "Critical"}
        for cls, risk in expected.items():
            with self.subTest(cls=cls):
                name = make_device_model(_uniq(f"risk-{cls}"), self.cat, byt_class=cls)
                self.assertEqual(
                    frappe.db.get_value("IMM Device Model", name, "risk_classification"), risk)

    def test_tc14_radiation_does_not_raise_risk(self):
        """TC-IMM05-E1-14: thiết bị bức xạ loại B → Medium (không nâng mức)."""
        name = make_device_model(_uniq("rad-B"), self.cat, byt_class="B", is_radiation_device=1)
        self.assertEqual(frappe.db.get_value("IMM Device Model", name, "risk_classification"), "Medium")

    def test_tc13_classification_basis_required_for_every_class(self):
        """TC-IMM05-E1-13a: thiếu classification_basis (mọi loại) → chặn."""
        for cls in ("A", "B", "C", "D"):
            with self.subTest(cls=cls):
                doc = frappe.get_doc({
                    "doctype": "IMM Device Model",
                    "model_name": _uniq(f"no-basis-{cls}"),
                    "manufacturer": "_Test Mfr E1",
                    "asset_category": self.cat,
                    "byt_device_class": cls,
                    "classification_doc": TEST_CLASSIFICATION_DOC,
                })
                with self.assertRaises(frappe.ValidationError):
                    doc.insert(ignore_permissions=True)

    def test_tc13_classification_doc_required_for_c_d_only(self):
        """TC-IMM05-E1-13b: C/D thiếu classification_doc → chặn; A/B thiếu → lưu được."""
        for cls in ("C", "D"):
            with self.subTest(cls=cls):
                doc = frappe.get_doc({
                    "doctype": "IMM Device Model",
                    "model_name": _uniq(f"no-doc-{cls}"),
                    "manufacturer": "_Test Mfr E1",
                    "asset_category": self.cat,
                    "byt_device_class": cls,
                    "classification_basis": TEST_CLASSIFICATION_BASIS,
                })
                with self.assertRaises(frappe.ValidationError):
                    doc.insert(ignore_permissions=True)
        for cls in ("A", "B"):
            with self.subTest(cls=cls):
                name = make_device_model(_uniq(f"ok-{cls}"), self.cat, byt_class=cls)
                self.assertFalse(frappe.db.get_value("IMM Device Model", name, "classification_doc"))

    def test_legacy_class_field_hidden_and_optional(self):
        """BR-05-30: trường cũ medical_device_class ẩn, bỏ reqd (giữ để đối chiếu)."""
        for dt in ("IMM Device Model", "AC Asset"):
            with self.subTest(dt=dt):
                df = frappe.get_meta(dt).get_field("medical_device_class")
                self.assertIsNotNone(df)
                self.assertEqual(int(df.hidden or 0), 1)
                self.assertEqual(int(df.reqd or 0), 0)
                self.assertFalse(df.fetch_from)


class TestBytDeviceClassOnAsset(FrappeTestCase):
    """BR-05-27, BR-05-33 — tài sản luôn mang loại của model, chỉ đọc."""

    def setUp(self):
        frappe.set_user("Administrator")
        self.cat = ensure_category(_CAT)
        self.model = make_device_model(_uniq("asset-C"), self.cat, byt_class="C")

    def test_tc02_asset_inherits_class_from_model(self):
        """TC-IMM05-E1-02 / AC-E1-05: model C → tài sản C; trường Read Only."""
        asset = make_asset_of_model(self.model, self.cat, "_Test E1 Asset C")
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "byt_device_class"), "C")
        df = frappe.get_meta("AC Asset").get_field("byt_device_class")
        self.assertEqual(int(df.read_only or 0), 1)
        self.assertEqual(df.fetch_from, "device_model.byt_device_class")

    def test_tc02b_insert_with_wrong_class_still_takes_model_value(self):
        """BR-05-27: gửi loại khác khi tạo tài sản → vẫn lấy loại của model."""
        asset = make_asset_of_model(self.model, self.cat, "_Test E1 Asset C2", byt_device_class="A")
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "byt_device_class"), "C")

    def test_tc03_update_asset_api_cannot_override_class(self):
        """TC-IMM05-E1-03: update_asset gửi byt_device_class=A → vẫn C."""
        from assetcore.api import imm00 as api

        asset = make_asset_of_model(self.model, self.cat, "_Test E1 Asset C3")
        frappe.local.form_dict = frappe._dict(byt_device_class="A", asset_name="_Test E1 Asset C3b")
        try:
            res = api.update_asset(asset)
        finally:
            frappe.local.form_dict = frappe._dict()
        self.assertTrue(res.get("success"), res)
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "byt_device_class"), "C")
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "asset_name"), "_Test E1 Asset C3b")

    def test_tc04_model_class_change_propagates_and_audits(self):
        """TC-IMM05-E1-04: model C → D ⇒ tài sản D + 1 dòng IMM Audit Trail (cũ → mới)."""
        asset = make_asset_of_model(self.model, self.cat, "_Test E1 Asset C4")
        before = frappe.db.count("IMM Audit Trail", {"ref_doctype": "IMM Device Model", "ref_name": self.model})
        doc = frappe.get_doc("IMM Device Model", self.model)
        doc.byt_device_class = "D"
        doc.save(ignore_permissions=True)
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "byt_device_class"), "D")
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "risk_classification"), "Critical")
        rows = frappe.get_all(
            "IMM Audit Trail",
            filters={"ref_doctype": "IMM Device Model", "ref_name": self.model},
            fields=["from_status", "to_status", "asset"],
            order_by="creation desc",
        )
        self.assertEqual(len(rows) - before, 1)
        self.assertEqual((rows[0].from_status, rows[0].to_status), ("C", "D"))
        self.assertFalse(rows[0].asset)

    def test_tc04b_unchanged_class_writes_no_audit(self):
        """BR-05-33: lưu model không đổi loại → không ghi audit phân loại."""
        before = frappe.db.count("IMM Audit Trail", {"ref_doctype": "IMM Device Model", "ref_name": self.model})
        doc = frappe.get_doc("IMM Device Model", self.model)
        doc.model_version = "v2"
        doc.save(ignore_permissions=True)
        after = frappe.db.count("IMM Audit Trail", {"ref_doctype": "IMM Device Model", "ref_name": self.model})
        self.assertEqual(after, before)


class TestE1MigrationPatch(FrappeTestCase):
    """TC-IMM05-E1-09 — patch idempotent, không quy đổi Class I–III."""

    def setUp(self):
        frappe.set_user("Administrator")
        self.cat = ensure_category(_CAT)
        self.patch = importlib.import_module("assetcore.patches.v3_3.001_e1_byt_device_class")

    def test_tc09_patch_clears_radiation_and_is_idempotent(self):
        name = f"_TEST-E1-{frappe.generate_hash(length=6)}"
        frappe.db.sql(
            "INSERT INTO `tabAsset Commissioning` (name, risk_class, docstatus, creation, modified, owner, modified_by)"
            " VALUES (%s, 'Radiation', 0, NOW(), NOW(), 'Administrator', 'Administrator')",
            (name,),
        )
        model = make_device_model(_uniq("patch-D"), self.cat, byt_class="D")
        first = self.patch.run()
        self.assertEqual(frappe.db.get_value("Asset Commissioning", name, "risk_class"), "")
        self.assertGreaterEqual(first["radiation_cleared"], 1)
        self.assertEqual(frappe.db.get_value("IMM Device Model", model, "byt_device_class"), "D")
        second = self.patch.run()
        self.assertEqual(second["radiation_cleared"], 0)
        self.assertIn("models_missing_class", second)


class TestDeviceClassRegister(FrappeTestCase):
    """TC-IMM05-E1-11 — báo cáo danh mục thiết bị theo loại A/B/C/D (BR-05-34)."""

    def setUp(self):
        frappe.set_user("Administrator")
        self.cat = ensure_category(_CAT)

    def test_tc11_register_counts_by_class(self):
        from assetcore.services.device_class import get_device_class_register

        tag = frappe.generate_hash(length=6)
        m_c = make_device_model(_uniq("reg-C"), self.cat, byt_class="C",
                                registration_no=f"SLH-{tag}", registration_expiry="2030-12-31")
        m_a = make_device_model(_uniq("reg-A"), self.cat, byt_class="A")
        for i in range(2):
            make_asset_of_model(m_c, self.cat, f"_Test E1 Reg C{i}")
        make_asset_of_model(m_a, self.cat, "_Test E1 Reg A0")

        data = get_device_class_register({"device_model": [m_c, m_a]})
        rows = {(r["byt_device_class"], r["device_model"]): r for r in data["rows"]}
        self.assertEqual(rows[("C", m_c)]["asset_count"], 2)
        self.assertEqual(rows[("A", m_a)]["asset_count"], 1)
        self.assertEqual(rows[("C", m_c)]["registration_no"], f"SLH-{tag}")
        self.assertEqual(rows[("C", m_c)]["registration_source"], "Device Model")
        self.assertEqual(rows[("A", m_a)]["registration_source"], "")
        self.assertEqual(data["totals"].get("C"), 2)

        only_c = get_device_class_register({"device_model": [m_c, m_a], "byt_device_class": "C"})
        self.assertEqual({r["byt_device_class"] for r in only_c["rows"]}, {"C"})

    def test_tc11b_register_filters_group_status_and_counts_all_classes(self):
        """#22 (P1 §3): lọc nhóm + trạng thái; mặc định bỏ tài sản đã thanh lý; đủ A–D."""
        from assetcore.services.device_class import get_device_class_register

        other_cat = ensure_category(f"{_CAT} Other")
        m_d = make_device_model(_uniq("reg-D"), self.cat, byt_class="D")
        kept = make_asset_of_model(m_d, self.cat, "_Test E1 Reg D kept")
        gone = make_asset_of_model(m_d, self.cat, "_Test E1 Reg D gone")
        make_asset_of_model(m_d, other_cat, "_Test E1 Reg D other-cat")
        frappe.db.set_value("AC Asset", gone, "lifecycle_status", "Decommissioned")
        frappe.db.set_value("AC Asset", kept, "lifecycle_status", "Active")

        default = get_device_class_register({"device_model": m_d})
        self.assertEqual(default["totals"].get("D"), 2, "đã thanh lý không vào danh mục mặc định")
        by_class = {r["byt_device_class"]: r for r in default["by_class"]}
        self.assertTrue({"A", "B", "C", "D"} <= set(by_class))
        self.assertEqual(by_class["A"]["asset_count"], 0)
        self.assertEqual(by_class["D"]["asset_count"], 2)
        self.assertEqual(by_class["D"]["model_count"], 1)

        by_cat = get_device_class_register({"device_model": m_d, "asset_category": other_cat})
        self.assertEqual(by_cat["total_assets"], 1)

        only_gone = get_device_class_register(
            {"device_model": m_d, "lifecycle_status": ["Decommissioned"]})
        self.assertEqual(only_gone["total_assets"], 1)
        only_active = get_device_class_register({"device_model": m_d, "lifecycle_status": "Active"})
        self.assertEqual(only_active["total_assets"], 1)
