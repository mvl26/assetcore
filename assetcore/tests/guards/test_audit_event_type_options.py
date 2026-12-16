# Copyright (c) 2026, AssetCore Team
"""IMM-16 / Đợt 0 P1 — guard: mọi ``event_type`` ghi vào ``IMM Audit Trail``
phải nằm trong Select options, và ``asset`` không được là mã record khác loại.

Vì sao có guard này
-------------------
``utils.lifecycle.log_audit_event`` insert ``IMM Audit Trail``: ``event_type``
là Select đóng, ``asset`` là Link ``AC Asset``. Gần như mọi nơi gọi đều bọc
``try/except`` best-effort ⇒ một slug lạ (hoặc ``asset=<mã Procurement
Decision>``) làm ``insert()`` ném ValidationError/LinkValidationError, bị NUỐT
⇒ **mất audit âm thầm** (lỗi có sẵn, đo 15/12/2026: ~27 slug ngoài options).

Guard quét AST toàn bộ mã nguồn app (trừ ``tests/``):

1. Lời gọi ``log_audit_event`` (kể cả alias ``from ... import log_audit_event
   as _audit``, và ``svc.log_audit_event``) — ``event_type`` là literal thì phải
   ∈ options; là hằng module thì resolve; là f-string thì tiền tố tĩnh phải khớp
   ít nhất 1 option; là tham số của hàm bao (wrapper) thì truy tiếp mọi lời gọi
   wrapper trong cùng module (1 cấp).
2. ``asset=<biến>.name`` chỉ hợp lệ khi biến chắc chắn là ``AC Asset``
   (allowlist bên dưới). Record không gắn tài sản ⇒ truyền ``asset=""`` và để
   ``ref_doctype``/``ref_name`` mang truy vết (tiền lệ imm06/imm15/imm16).

Run:
    bench --site <site> run-tests --app assetcore \
        --module assetcore.tests.guards.test_audit_event_type_options
"""
from __future__ import annotations

import ast
import json
import os
import unittest

from assetcore.tests._helpers.paths import APP_ROOT, DOCTYPE_DIR, TESTS_DIR, list_files

_AUDIT_JSON = os.path.join(DOCTYPE_DIR, "imm_audit_trail", "imm_audit_trail.json")
_TARGET = "log_audit_event"

# (đường dẫn tương đối APP_ROOT, tên biến) — biến chắc chắn là doc AC Asset.
_ASSET_NAME_ALLOWLIST = {
    ("assetcore/doctype/ac_asset/ac_asset.py", "self"),
    ("services/imm08.py", "asset_doc"),
    ("services/donation.py", "asset_doc"),  # AC Asset.after_insert (P1-E7)
}


def audit_event_options() -> set[str]:
    """Đọc Select options của ``IMM Audit Trail.event_type`` từ JSON DocType."""
    with open(_AUDIT_JSON, encoding="utf-8") as fh:
        meta = json.load(fh)
    field = next(f for f in meta["fields"] if f["fieldname"] == "event_type")
    return {o.strip() for o in field["options"].split("\n") if o.strip()}


def _call_name(node: ast.Call) -> str | None:
    f = node.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return None


def _target_aliases(tree: ast.Module) -> set[str]:
    """Tên cục bộ trỏ tới ``log_audit_event`` (import thường / ``as`` alias)."""
    names = {_TARGET}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for a in node.names:
                if a.name == _TARGET:
                    names.add(a.asname or a.name)
    return names


def _module_constants(tree: ast.Module) -> dict[str, str]:
    out: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            val = node.value
            if isinstance(val, ast.Constant) and isinstance(val.value, str):
                for t in targets:
                    if isinstance(t, ast.Name):
                        out[t.id] = val.value
    return out


def _enclosing_functions(tree: ast.Module) -> dict[int, ast.FunctionDef]:
    """Map id(call) → hàm gần nhất bao lời gọi đó."""
    owner: dict[int, ast.FunctionDef] = {}

    def visit(node: ast.AST, fn: ast.FunctionDef | None) -> None:
        for child in ast.iter_child_nodes(node):
            cur = child if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else fn
            if isinstance(child, ast.Call) and fn is not None:
                owner[id(child)] = fn
            visit(child, cur)

    visit(tree, None)
    return owner


def _kw(node: ast.Call, name: str) -> ast.expr | None:
    for k in node.keywords:
        if k.arg == name:
            return k.value
    return None


def _check_value(expr: ast.expr, consts: dict[str, str], options: set[str],
                 where: str) -> list[str]:
    """Trả danh sách vi phạm cho 1 biểu thức event_type đã resolve được."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return [] if expr.value in options else [f"{where}: '{expr.value}' ∉ options"]
    if isinstance(expr, ast.Name) and expr.id in consts:
        v = consts[expr.id]
        return [] if v in options else [f"{where}: {expr.id}='{v}' ∉ options"]
    if isinstance(expr, ast.JoinedStr):
        prefix = "".join(
            p.value for p in expr.values[:1]
            if isinstance(p, ast.Constant) and isinstance(p.value, str)
        )
        if prefix and any(o.startswith(prefix) for o in options):
            return []
        return [f"{where}: f-string tiền tố '{prefix}' không khớp option nào"]
    return [f"{where}: event_type không resolve được tĩnh ({ast.unparse(expr)})"]


def scan_sources(options: set[str]) -> tuple[list[str], list[str], int]:
    """Quét app ⇒ (vi phạm event_type, vi phạm asset, số lời gọi đã kiểm)."""
    et_bad: list[str] = []
    asset_bad: list[str] = []
    checked = 0
    files = [p for p in list_files(APP_ROOT, ".py", min_count=50)
             if not os.path.abspath(p).startswith(os.path.abspath(TESTS_DIR))
             and not os.path.basename(p).startswith("test_")]
    for path in files:
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        if _TARGET not in src:
            continue
        rel = os.path.relpath(path, APP_ROOT).replace(os.sep, "/")
        tree = ast.parse(src)
        aliases = _target_aliases(tree)
        consts = _module_constants(tree)
        owner = _enclosing_functions(tree)
        wrappers: dict[str, tuple[int, str]] = {}  # fn name → (pos idx, param)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or _call_name(node) not in aliases:
                continue
            fn = owner.get(id(node))
            if fn is not None and fn.name == _TARGET:
                continue  # chính định nghĩa re-export (services/imm00.py)
            where = f"{rel}:{node.lineno}"
            et = _kw(node, "event_type")
            if et is None:
                et_bad.append(f"{where}: thiếu event_type=")
                continue
            checked += 1
            params = [a.arg for a in fn.args.args] + [a.arg for a in fn.args.kwonlyargs] \
                if fn is not None else []
            if isinstance(et, ast.Name) and et.id not in consts and et.id in params:
                pos = [a.arg for a in fn.args.args].index(et.id) \
                    if et.id in [a.arg for a in fn.args.args] else -1
                wrappers[fn.name] = (pos, et.id)
            else:
                et_bad.extend(_check_value(et, consts, options, where))
            asset = _kw(node, "asset")
            if (isinstance(asset, ast.Attribute) and asset.attr == "name"
                    and isinstance(asset.value, ast.Name)
                    and (rel, asset.value.id) not in _ASSET_NAME_ALLOWLIST):
                asset_bad.append(f"{where}: asset={ast.unparse(asset)} (không phải AC Asset?)")
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or _call_name(node) not in wrappers:
                continue
            pos, param = wrappers[_call_name(node)]
            expr = _kw(node, param)
            if expr is None and 0 <= pos < len(node.args):
                expr = node.args[pos]
            if expr is None:
                continue  # dùng giá trị mặc định của wrapper
            checked += 1
            et_bad.extend(_check_value(expr, consts, options, f"{rel}:{node.lineno}"))
    return et_bad, asset_bad, checked


class TestAuditEventTypeOptions(unittest.TestCase):
    """Khoá: không còn lời gọi audit nào bị Frappe từ chối rồi nuốt lỗi."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.options = audit_event_options()
        cls.et_bad, cls.asset_bad, cls.checked = scan_sources(cls.options)

    def test_scanner_is_not_vacuous(self) -> None:
        """Quét phải thấy đủ lời gọi — chặn 'đếm 0 rồi PASS'."""
        self.assertGreaterEqual(self.checked, 60, f"chỉ kiểm {self.checked} lời gọi")

    def test_every_event_type_literal_is_a_select_option(self) -> None:
        self.assertEqual(self.et_bad, [], "\n".join(self.et_bad))

    def test_asset_arg_is_never_a_foreign_record_name(self) -> None:
        self.assertEqual(self.asset_bad, [], "\n".join(self.asset_bad))

    def test_scanner_catches_unknown_literal(self) -> None:
        """Tự kiểm: bộ resolve thật sự bắt được slug lạ."""
        bad = _check_value(ast.parse("'no_such_slug'").body[0].value, {},
                           self.options, "x")
        self.assertEqual(len(bad), 1)
