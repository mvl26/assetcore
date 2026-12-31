# Copyright (c) 2026, AssetCore Team
"""Hỏi giá và cổng nhà cung cấp — SPEC_nghiep_vu_moi_dot_5.md §7."""
from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from assetcore.services import supplier_portal as svc
from assetcore.services.shared.errors import ServiceError


class TestSupplierPortal(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.s1, self.s2 = frappe.get_all("AC Supplier", pluck="name", limit=2)
        self.q = svc.create_quotation({"supplier": self.s1, "title": "TEST hỏi giá", "reply_by": add_days(nowdate(), 3),
                                       "items": [{"item_name": "Bo mạch", "qty": 2, "uom": "cái"}]})["name"]

    def _as(self, scope):
        return patch.object(svc, "vendor_supplier_scope", return_value=scope)

    def _items(self, price=100):
        return [{"row": i["row"], "unit_price": price, "delivery_days": 5} for i in svc.get_quotation(self.q)["items"]]

    def test_supplier_quotes_own_request(self):
        items = self._items()
        with self._as([self.s1]):
            got = svc.submit_quotation(self.q, items, "Có hàng")
        self.assertEqual((got["status"], got["total_amount"]), ("Đã báo giá", 200))

    def test_hospital_user_cannot_quote(self):
        with self.assertRaises(ServiceError):
            svc.submit_quotation(self.q, self._items())

    def test_price_required(self):
        items = self._items(0)
        with self._as([self.s1]), self.assertRaises(ServiceError):
            svc.submit_quotation(self.q, items)

    def test_closed_or_expired_rejected(self):
        items = self._items()
        frappe.db.set_value("IMM Quotation Request", self.q, "reply_by", add_days(nowdate(), -1))
        with self._as([self.s1]), self.assertRaises(ServiceError):
            svc.submit_quotation(self.q, items)
        svc.close_quotation(self.q)
        with self._as([self.s1]), self.assertRaises(ServiceError):
            svc.submit_quotation(self.q, items)

    def test_scope_other_supplier_sees_nothing(self):
        doc = frappe.get_doc("IMM Quotation Request", self.q)
        with self._as([self.s2]):
            self.assertFalse(svc.quotation_has_permission(doc))
            self.assertIn(self.s2, svc.quotation_query())
        with self._as([]):
            self.assertEqual(svc.quotation_query(), "1=0")
            self.assertEqual(svc.get_portal()["linked"], 0)

    def test_portal_only_for_suppliers(self):
        with self.assertRaises(ServiceError):
            svc.get_portal()
        with self._as([self.s1]):
            self.assertEqual(svc.get_portal()["linked"], 1)
