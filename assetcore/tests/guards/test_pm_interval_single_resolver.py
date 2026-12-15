# Copyright (c) 2026, AssetCore Team
"""STATIC guard — một resolver chu kỳ PM duy nhất (BR-08-25, ADR-IMM08-E1-02).

Trước P1-E1 ba đường tạo ``PM Schedule`` mỗi đường một mặc định cứng (180 / 365 / 365).
Guard này khoá: cả ba hàm phải gọi ``resolve_pm_interval_detail`` và không còn hằng
số 180/365 trong thân hàm. TC-IMM08-E1-15.

Oracle file-driven: phân tích AST ``services/imm08.py``.

Run: bench --site <site> run-tests --module assetcore.tests.guards.test_pm_interval_single_resolver
"""
from __future__ import annotations

import ast
import os
import unittest

from assetcore.tests._helpers.paths import SERVICES_DIR, require_file

_PATHS = (
    "apply_template_to_category_assets",
    "create_pm_schedule_from_asset",
    "create_pm_schedule_from_commissioning",
)
_HARDCODED = {180, 365}


def _functions() -> dict[str, ast.FunctionDef]:
    path = require_file(os.path.join(SERVICES_DIR, "imm08.py"), "imm08.py")
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    return {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}


class TestSinglePmIntervalResolver(unittest.TestCase):

    def test_three_paths_call_resolver(self):
        fns = _functions()
        for name in _PATHS:
            with self.subTest(fn=name):
                self.assertIn(name, fns)
                calls = {
                    (c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", ""))
                    for c in ast.walk(fns[name]) if isinstance(c, ast.Call)
                }
                self.assertIn("resolve_pm_interval_detail", calls)

    def test_no_hardcoded_default_interval(self):
        fns = _functions()
        for name in _PATHS:
            with self.subTest(fn=name):
                consts = {
                    n.value for n in ast.walk(fns[name])
                    if isinstance(n, ast.Constant) and isinstance(n.value, int)
                    and not isinstance(n.value, bool)
                }
                self.assertFalse(consts & _HARDCODED, f"{name} còn hằng số {consts & _HARDCODED}")

    def test_resolver_exists(self):
        self.assertIn("resolve_pm_interval", _functions())
        self.assertIn("resolve_pm_interval_detail", _functions())
