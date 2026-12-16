# Copyright (c) 2026, AssetCore Team
"""#19 — mọi tệp mẫu in ``assetcore/templates/reports/*.html`` phải tự bọc autoescape.

Jinja KHÔNG truyền ``{% autoescape %}`` qua ``include`` ⇒ mỗi tệp (kể cả phần thân dùng chung)
phải tự bọc. ``services/shared/report_print.render`` cũng từ chối tệp thiếu dấu này; guard tĩnh
bắt sớm ở CI (bài học XSS lưu trữ commit 2b8d637). Mọi mẫu được fixture ``IMM Report Template``
trỏ tới phải tồn tại.
"""
from __future__ import annotations

import json
import os
import re
import unittest

from assetcore.tests._helpers.paths import APP_ROOT, REPO_ROOT, list_files

_REPORTS_DIR = os.path.join(APP_ROOT, "templates", "reports")
_MARK = "{% autoescape true %}"
_END = "{% endautoescape %}"


class TestReportTemplateAutoescape(unittest.TestCase):
    def test_every_report_template_wraps_autoescape(self) -> None:
        files = list_files(_REPORTS_DIR, ".html", min_count=7)
        bad = []
        for f in files:
            with open(f, encoding="utf-8") as fh:
                src = fh.read()
            if _MARK not in src or _END not in src or src.index(_MARK) > src.index(_END):
                bad.append(os.path.basename(f))
        self.assertEqual(bad, [], f"Thiếu {_MARK}…{_END}: {bad}")

    def test_no_safe_filter_on_report_templates(self) -> None:
        """``|safe`` tắt escape từng biến ⇒ cấm trong mẫu in (dữ liệu người dùng nhập)."""
        offenders = []
        for f in list_files(_REPORTS_DIR, ".html", min_count=7):
            with open(f, encoding="utf-8") as fh:
                if re.search(r"\|\s*safe\b", fh.read()):
                    offenders.append(os.path.basename(f))
        self.assertEqual(offenders, [])

    def test_fixture_template_paths_exist_and_are_app_files(self) -> None:
        path = os.path.join(APP_ROOT, "fixtures", "imm_report_template.json")
        with open(path, encoding="utf-8") as fh:
            records = json.load(fh)
        self.assertGreaterEqual(len(records), 7)
        for r in records:
            tp = r.get("template_path")
            if not tp:
                continue
            self.assertRegex(tp, r"^assetcore/templates/reports/[a-z0-9_]+\.html$", r["name"])
            self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, tp)), f"{r['name']}: thiếu {tp}")
        codes = {r["report_code"] for r in records}
        for code in ("INSPECTION_LOG", "RECALL_AFFECTED_BY_DEPT", "RECALL_RESULT"):
            self.assertIn(code, codes)
