# Copyright (c) 2026, AssetCore Team
"""P1 #18 — mẫu in E4 (01/TSC-XLTS, 02/TSC-BBGN, báo cáo ngừng sử dụng) theo IMM Report Template.

Số hiệu, tên mẫu, cột và phiên bản là dữ liệu cấu hình (như BC-15/E3); tệp mẫu luôn autoescape;
xuất PDF cùng nội dung.

Run:
  bench --site <site> run-tests --module assetcore.tests.imm14.test_disposal_e4_print
"""
from __future__ import annotations

import frappe
from frappe.utils import add_days, nowdate

from assetcore.services import imm14_disposal as d
from assetcore.tests._helpers.e4_disposal import DT, DisposalTestBase, uid
from assetcore.utils.errors import ServiceError

_DT_TPL = "IMM Report Template"


class TestDossierPrintTemplates(DisposalTestBase):

    def _template(self, code: str) -> str:
        name = frappe.db.get_value(_DT_TPL, {"report_code": code, "applies_to_regime": "Tất cả"},
                                   "name")
        self.assertTrue(name, f"thiếu bản ghi mẫu {code} (fixture)")
        return name

    def _new_version(self, code: str, *, form_no: str, label: str) -> str:
        """Đóng phiên bản đang hiệu lực hôm qua, thêm phiên bản mới từ hôm nay (đổi số hiệu + cột)."""
        old = frappe.get_doc(_DT_TPL, self._template(code))
        frappe.db.set_value(_DT_TPL, old.name, "effective_to", add_days(nowdate(), -1))
        new = frappe.copy_doc(old)
        new.update({"form_no": form_no, "version": f"test-{uid()}", "effective_from": nowdate(),
                    "effective_to": None})
        new.columns[0].column_label = label
        new.insert(ignore_permissions=True)
        return new.name

    def test_fixture_templates_marked_pending_confirmation(self):
        for code in d.PRINT_REPORT_CODES.values():
            tpl = frappe.get_doc(_DT_TPL, self._template(code))
            self.assertIn("chờ xác nhận", tpl.version, f"{code}: phiên bản phải ghi chờ xác nhận")
            self.assertTrue(tpl.columns, f"{code}: cột mẫu là dữ liệu")

    def test_report_uses_template_record_and_version(self):
        name = self.record(self.asset())
        out = d.get_dossier_print(template=d.TEMPLATE_REPORT, name=name)
        self.assertEqual(out["template_info"]["name"], self._template("DECOMMISSION_REPORT"))
        self.assertIn(out["template_info"]["version"], out["html"])
        self.assertIn("BÁO CÁO NGỪNG SỬ DỤNG THIẾT BỊ", out["html"])

    def test_new_version_changes_form_no_and_columns_without_code(self):
        dossier = f"HS-E4P-{uid()}"
        self.record(self.asset(), dossier_no=dossier)
        new = self._new_version("DISPOSAL_PROPOSAL", form_no="01/TSC-XLTS-MỚI", label="Số TT")
        out = d.get_dossier_print(template=d.TEMPLATE_PROPOSAL, dossier_no=dossier)
        self.assertEqual(out["template_info"]["name"], new)
        self.assertIn("01/TSC-XLTS-MỚI", out["html"])
        self.assertIn("<th>Số TT</th>", out["html"])

    def test_missing_template_raises_instead_of_falling_back(self):
        name = self.record(self.asset())
        frappe.db.set_value(_DT_TPL, self._template("DECOMMISSION_REPORT"), "effective_to",
                            add_days(nowdate(), -1))
        with self.assertRaises(ServiceError):
            d.get_dossier_print(template=d.TEMPLATE_REPORT, name=name)

    def test_handover_escapes_receiver(self):
        name = self.record(self.asset(), disposal_type=d.TYPE_SALE)
        frappe.db.set_value(DT, name, "buyer", '<img src=x onerror="alert(1)">Công ty A')
        out = d.get_dossier_print(template=d.TEMPLATE_HANDOVER, name=name)
        self.assertNotIn("<img", out["html"])
        self.assertIn("&lt;img", out["html"])
        self.assertIn("02/TSC-BBGN", out["html"])

    def test_pdf_export(self):
        name = self.record(self.asset())
        filename, content = d.get_dossier_pdf(template=d.TEMPLATE_REPORT, name=name)
        self.assertEqual(filename, f"W-DECOM-{name}.pdf")
        self.assertTrue(content.startswith(b"%PDF-"))
