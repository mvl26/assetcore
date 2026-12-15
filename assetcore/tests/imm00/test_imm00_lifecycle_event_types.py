# Copyright (c) 2026, AssetCore Team
"""IMM-00 / Đợt 0 P1 — 8 loại sự kiện vòng đời mới (BA 16 yêu cầu §10.1 mục 4).

`Asset Lifecycle Event.event_type` phải có đủ 8 slug cho các epic E2/E3/E4/E7/E8
(chưa có nơi phát — chỉ khoá schema để các epic không phải migrate enum lại).
Slug theo quy ước snake_case sẵn có của DocType (``pm_completed``, ``decommissioned``…).

Run:
    bench --site <site> run-tests --app assetcore \
        --module assetcore.tests.imm00.test_imm00_lifecycle_event_types
"""
from __future__ import annotations

import json
import os

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.tests._helpers.paths import DOCTYPE_DIR

P1_EVENT_TYPES = (
    "inspection_passed",   # E2 — kiểm định đạt
    "inspection_failed",   # E2 — kiểm định không đạt
    "stocktake_found",     # E3 — kiểm kê: có mặt
    "stocktake_missing",   # E3 — kiểm kê: thiếu
    "recall_blocked",      # E8 — khoá sử dụng do thu hồi
    "recall_cleared",      # E8 — gỡ khoá thu hồi
    "donation_received",   # E7 — tiếp nhận tài trợ
    "disposal_decided",    # E4 — có quyết định thanh lý
)
_JSON = os.path.join(DOCTYPE_DIR, "asset_lifecycle_event", "asset_lifecycle_event.json")


def _json_options() -> list[str]:
    with open(_JSON, encoding="utf-8") as fh:
        meta = json.load(fh)
    field = next(f for f in meta["fields"] if f["fieldname"] == "event_type")
    return [o for o in field["options"].split("\n") if o]


class TestLifecycleEventTypesP1(FrappeTestCase):
    def test_json_has_all_p1_event_types(self) -> None:
        opts = _json_options()
        missing = [e for e in P1_EVENT_TYPES if e not in opts]
        self.assertEqual(missing, [])

    def test_existing_30_types_kept_and_no_duplicates(self) -> None:
        opts = _json_options()
        self.assertEqual(len(opts), len(set(opts)))
        self.assertGreaterEqual(len(opts), 38)
        for legacy in ("commissioned", "decommissioned", "out_of_service", "restored"):
            self.assertIn(legacy, opts)

    def test_migrated_meta_accepts_p1_event_types(self) -> None:
        """Sau ``bench migrate``, meta trên site phải nhận đủ 8 slug."""
        field = frappe.get_meta("Asset Lifecycle Event").get_field("event_type")
        site_opts = set((field.options or "").split("\n"))
        self.assertEqual([e for e in P1_EVENT_TYPES if e not in site_opts], [])
