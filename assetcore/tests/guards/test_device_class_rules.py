# Copyright (c) 2026, AssetCore Team
"""STATIC guard — phân loại pháp lý chỉ một trục A/B/C/D (BR-05-29, P1-E1).

Không quy tắc nghiệp vụ nào trong ``services/`` (SLA, PM, gate, báo cáo) được đọc
``intl_class`` (chỉ tham khảo khi nhập khẩu) hay trường cũ ``medical_device_class``
(Class I–III, ẩn chờ xoá — BR-05-30). TC-IMM05-E1-12.

Oracle file-driven: quét text ``services/**/*.py``, không import, không DB.

Run: bench --site <site> run-tests --module assetcore.tests.guards.test_device_class_rules
"""
from __future__ import annotations

import os
import re
import unittest

from assetcore.tests._helpers.paths import SERVICES_DIR, list_files

#: Tên trường cấm đọc trong nghiệp vụ.
_FORBIDDEN = re.compile(r"\b(intl_class|medical_device_class)\b")


class TestNoRuleReadsReferenceClass(unittest.TestCase):

    def test_services_never_reference_intl_or_legacy_class(self):
        files = list_files(SERVICES_DIR, ".py", min_count=25)
        hits: list[str] = []
        for path in files:
            with open(path, encoding="utf-8") as fh:
                for lineno, line in enumerate(fh, 1):
                    code = line.split("#", 1)[0]
                    if _FORBIDDEN.search(code):
                        hits.append(f"{os.path.relpath(path, SERVICES_DIR)}:{lineno}: {line.strip()}")
        self.assertEqual(
            hits, [],
            "services/ không được đọc intl_class / medical_device_class (BR-05-29, BR-05-30):\n"
            + "\n".join(hits),
        )
