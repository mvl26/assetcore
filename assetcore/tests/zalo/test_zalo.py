# Copyright (c) 2026, AssetCore Team
"""Kênh Zalo của thông báo — SPEC_nghiep_vu_moi_dot_5.md §8."""
from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import zalo as svc
from assetcore.services.shared.errors import ServiceError
from assetcore.utils import zalo as client

FULL = {"enabled": 1, "app_id": "1", "template_id": "2", "secret_key": "bi-mat-1", "access_token": "bi-mat-2",
        "refresh_token": "bi-mat-3", "events": ["Asset Repair"],
        "recipients": [{"user": "Administrator", "phone": "0912 345 678"}]}


class TestZalo(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        # Không bao giờ gọi máy chủ Zalo thật khi chạy test.
        p = patch.object(client.requests, "post", side_effect=AssertionError("gọi mạng thật"))
        p.start()
        self.addCleanup(p.stop)

    def test_phone(self):
        self.assertEqual(client.normalize_phone("0912 345 678"), "84912345678")
        self.assertEqual(client.normalize_phone("123"), "")

    def test_off_by_default_sends_nothing(self):
        with patch.object(svc.ZaloSettingsRepo, "is_enabled", return_value=False), patch.object(frappe, "enqueue") as q:
            svc.dispatch(["Administrator"], "x", "Asset Repair", "WO")
        q.assert_not_called()

    def test_cannot_enable_without_keys(self):
        with self.assertRaises(ServiceError):
            svc.save_settings({"enabled": 1, "app_id": ""})

    def test_settings_never_return_secrets(self):
        got = svc.save_settings(FULL)
        self.assertNotIn("bi-mat", frappe.as_json(got))
        self.assertEqual(got["has"], {"secret_key": 1, "access_token": 1, "refresh_token": 1})

    def test_only_opted_in_people_and_chosen_events(self):
        svc.save_settings(FULL)
        with patch.object(client, "send_template") as s:
            self.assertEqual(svc.send_job(["Administrator", "Guest"], "Tin", "Asset Repair", "WO-1"), 1)
            self.assertEqual(svc.send_job(["Administrator"], "Tin", "Incident Report", "IR-1"), 0)
        self.assertEqual(s.call_args.args[1], "84912345678")

    def test_expired_token_is_refreshed_and_saved(self):
        svc.save_settings(FULL)
        frappe.db.set_single_value("IMM Zalo Settings", "token_expires_at", "2020-01-01 00:00:00")
        new = {"access_token": "moi-1", "refresh_token": "moi-2", "expires_in": "3600"}
        with patch.object(client, "refresh_access_token", return_value=new) as r, \
                patch.object(client, "send_template") as s, \
                patch.object(svc.ZaloSettingsRepo, "save_tokens") as save:
            self.assertEqual(svc.send_job(["Administrator"], "Tin", "Asset Repair", "WO-1"), 1)
        self.assertEqual((r.call_count, s.call_args.args[0], save.call_args.args[:2]), (1, "moi-1", ("moi-1", "moi-2")))

    def test_failure_is_recorded_not_raised(self):
        svc.save_settings(FULL)
        with patch.object(client, "send_template", side_effect=client.ZaloError("hỏng")):
            self.assertEqual(svc.send_job(["Administrator"], "Tin", "Asset Repair", "WO-1"), 0)
