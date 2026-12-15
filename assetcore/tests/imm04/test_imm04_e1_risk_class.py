# Copyright (c) 2026, AssetCore Team
"""P1-E1 — ``Asset Commissioning.risk_class`` chỉ A/B/C/D, lấy từ model (BR-05-28).

TC-IMM05-E1-05 (fetch loại từ model, bỏ ``Radiation``) và TC-IMM05-E1-06 (bức xạ chỉ đọc
``is_radiation_device``) — docs/imm-05/07_Testing_QA §P1-E1.B.

Run: bench --site <site> run-tests --module assetcore.tests.imm04.test_imm04_e1_risk_class
"""
from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import imm04 as svc
from assetcore.tests._helpers._asset_cleanup import purge_asset
from assetcore.tests._helpers.device_model import ensure_category, make_device_model

_DT = "Asset Commissioning"
_CAT = "_TestCatE1Comm"
_PREFIX = "_Test E1 Comm Model"


def tearDownModule():  # noqa: N802
    frappe.set_user("Administrator")
    # Phiếu trước, model sau: xoá model (force) mà còn phiếu trỏ tới ⇒ Frappe lùi series
    # model ⇒ model mới của module khác trùng tên với phiếu mồ côi ⇒ LinkExistsError.
    for name in frappe.get_all(_DT, {"asset_description": "_Test E1 Commissioning"}, pluck="name"):
        for a in frappe.get_all("AC Asset", {"commissioning_ref": name}, pluck="name"):
            purge_asset(a)
        frappe.delete_doc(_DT, name, force=True, ignore_permissions=True)
    for name in frappe.get_all("IMM Device Model", {"model_name": ["like", f"{_PREFIX}%"]}, pluck="name"):
        frappe.delete_doc("IMM Device Model", name, force=True, ignore_permissions=True)
    frappe.db.commit()


def _comm(model: str) -> frappe.model.document.Document:
    return frappe.get_doc({
        "doctype": _DT,
        "workflow_state": "Draft",
        "master_item": model,
        "asset_description": "_Test E1 Commissioning",
    }).insert(ignore_permissions=True, ignore_mandatory=True, ignore_links=True)


class TestCommissioningRiskClass(FrappeTestCase):

    def setUp(self):
        frappe.set_user("Administrator")
        self.cat = ensure_category(_CAT)
        self._assets: list[str] = []

    def tearDown(self):
        for a in self._assets:
            purge_asset(a)

    def _model(self, cls: str, **extra) -> str:
        return make_device_model(f"{_PREFIX} {cls} {frappe.generate_hash(length=6)}", self.cat,
                                 byt_class=cls, **extra)

    def test_tc05_risk_class_comes_from_model(self):
        """TC-IMM05-E1-05: model B → risk_class B; field chỉ đọc, fetch từ model."""
        doc = _comm(self._model("B"))
        self.assertEqual(doc.risk_class, "B")
        df = frappe.get_meta(_DT).get_field("risk_class")
        self.assertEqual(int(df.read_only or 0), 1)
        self.assertEqual(df.fetch_from, "master_item.byt_device_class")
        self.assertNotIn("Radiation", (df.options or "").split("\n"))

    def test_tc05_radiation_value_rejected(self):
        doc = _comm(self._model("B"))
        doc.risk_class = "Radiation"
        with self.assertRaises(frappe.ValidationError):
            doc.save(ignore_permissions=True)

    def test_tc05_radiation_model_keeps_byt_class(self):
        """Model bức xạ không còn biến risk_class thành 'Radiation'."""
        doc = _comm(self._model("B", is_radiation_device=1))
        self.assertEqual(doc.risk_class, "B")
        self.assertEqual(int(doc.is_radiation_device or 0), 1)

    def test_tc06_radiation_class_b_still_needs_clinical_hold(self):
        """TC-IMM05-E1-06: bức xạ loại B vẫn vào Clinical Hold và vẫn áp cổng G04."""
        doc = _comm(self._model("B", is_radiation_device=1))
        self.assertTrue(svc.check_auto_clinical_hold(doc))
        self.assertTrue(svc.gate_g04_applies(doc))

    def test_tc06_class_c_without_radiation(self):
        doc = _comm(self._model("C"))
        self.assertTrue(svc.check_auto_clinical_hold(doc))
        self.assertFalse(svc.gate_g04_applies(doc))
        doc_a = _comm(self._model("A"))
        self.assertFalse(svc.check_auto_clinical_hold(doc_a))

    def test_mint_asset_takes_class_and_risk_from_model(self):
        """BR-05-27: mint tài sản ghi loại/mức rủi ro theo model, không quy đổi Class I–III."""
        doc = _comm(self._model("D"))
        doc.db_set("workflow_state", svc._STATE_CLINICAL_RELEASE, update_modified=False)
        asset = svc.create_ac_asset(frappe.get_doc(_DT, doc.name))
        self._assets.append(asset)
        row = frappe.db.get_value("AC Asset", asset,
                                  ["byt_device_class", "risk_classification", "medical_device_class"],
                                  as_dict=True)
        self.assertEqual((row.byt_device_class, row.risk_classification), ("D", "Critical"))
        self.assertFalse(row.medical_device_class)
