# Copyright (c) 2026, AssetCore Team
"""Trang «Hôm nay» — việc đang chờ người đăng nhập (FE_Persona_Dashboards §10).

Run:
    bench --site <site> run-tests --module assetcore.tests.dashboard.test_today
"""
from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import today as svc


class TestTodaySources(FrappeTestCase):
    """Khai báo nguồn phải khớp DocType và Workflow thật."""

    def test_every_field_and_state_exists(self):
        for src in svc.SOURCES:
            with self.subTest(doctype=src.doctype):
                meta = frappe.get_meta(src.doctype)
                for f in (src.state_field, src.asset_field, src.title_field, src.due_field,
                          src.assignee_field, src.dept_field, *src.due_by_state.values(), *src.urgent):
                    if f:
                        self.assertTrue(meta.has_field(f), f"{src.doctype}.{f}")
                self.assertIn(src.group, svc.GROUPS)
                workflow = frappe.db.get_value(
                    "Workflow", {"document_type": src.doctype, "is_active": 1}, "name")
                if src.cap:
                    known = set((meta.get_field(src.state_field).options or "").split("\n"))
                else:
                    self.assertTrue(workflow, f"{src.doctype} không có Workflow, cần khai cap")
                    known = set(frappe.get_all("Workflow Document State", {"parent": workflow}, pluck="state"))
                self.assertFalse(set(src.steps) - known, src.doctype)

    def test_urgent_values_exist(self):
        for src in svc.SOURCES:
            for f, values in src.urgent.items():
                options = set((frappe.get_meta(src.doctype).get_field(f).options or "").split("\n"))
                self.assertFalse(set(values) - options, f"{src.doctype}.{f}")


class TestMyDay(FrappeTestCase):
    """Phạm vi và cách sắp xếp."""

    def tearDown(self):
        frappe.set_user("Administrator")

    def test_counts_match_items(self):
        day = svc.get_my_day()
        self.assertEqual(day["total"], len(day["items"]))
        self.assertEqual(day["total"], sum(g["count"] for g in day["groups"]))
        self.assertEqual(day["late"], sum(1 for i in day["items"] if i["late_days"]))

    def test_user_without_domain_role_gets_nothing(self):
        email = "_test_today_norole@example.com"
        if not frappe.db.exists("User", email):
            frappe.get_doc({"doctype": "User", "email": email, "first_name": "T",
                            "send_welcome_email": 0,
                            "roles": [{"role": "AssetCore System User"}]}).insert(ignore_permissions=True)
        frappe.set_user(email)
        self.assertEqual(svc.get_my_day()["items"], [])

    def test_clinical_head_without_department_sees_nothing(self):
        with patch.object(svc, "_ADMIN_ROLES", frozenset()), \
             patch("assetcore.services.shared.ac_users.user_department", return_value=None), \
             patch.object(svc.frappe.db, "get_value", side_effect=self._as_clinical), \
             patch.object(svc, "_low_stock_item", return_value=None):
            self.assertEqual(svc.get_my_day()["items"], [])

    @staticmethod
    def _as_clinical(*args, **kwargs):
        if args and args[0] == "User" and "role_profile_name" in args:
            return svc._CLINICAL_PROFILE
        return _REAL_GET_VALUE(*args, **kwargs)


_REAL_GET_VALUE = frappe.db.get_value if getattr(frappe.local, "db", None) else None
