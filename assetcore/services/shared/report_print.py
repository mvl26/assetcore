# Copyright (c) 2026, AssetCore Team
"""Cơ chế mẫu in chung qua ``IMM Report Template`` (#19, COO §11.3).

Mỗi bản in = 1 ``report_code`` → dòng ``IMM Report Template`` có hiệu lực (đổi mẫu = thêm
phiên bản, không sửa code). Trả về CÙNG LÚC:

- ``html`` — dựng từ tệp Jinja của app (``template_path``), dùng cho «In» (FE hiện trong
  ``<iframe sandbox>`` KHÔNG ``allow-scripts``);
- ``columns`` + ``rows`` — cột lấy từ bảng ``columns`` của mẫu, dùng cho «Xuất tệp» (CSV).

An toàn (bài học commit 2b8d637 — XSS lưu trữ ở bản in giải nhiệm):

1. ``template_path`` chỉ được trỏ tệp trong ``assetcore/templates/reports/`` (chặn SSTI qua
   cấu hình) — cùng luật với ``imm05_stocktake.safe_template_path``.
2. Tệp mẫu PHẢI tự bọc ``{% autoescape true %}`` (Jinja không truyền autoescape qua
   ``include``) — thiếu ⇒ từ chối render, không âm thầm in HTML chưa escape.
"""
from __future__ import annotations

import re
from typing import Any

import frappe
from frappe.utils import flt, formatdate, getdate, nowdate

from assetcore.services.shared import legal_config

DT_TEMPLATE = "IMM Report Template"
REGIME_ALL = "Tất cả"
TEMPLATE_DIR = "assetcore/templates/reports/"
AUTOESCAPE_MARK = "{% autoescape true %}"
_PATH_RE = re.compile(r"^assetcore/templates/reports/[a-z0-9_]+\.html$")


class ReportCode:
    """Mã báo cáo dùng cơ chế in chung (giá trị Select ``IMM Report Template.report_code``)."""

    INSPECTION_LOG = "INSPECTION_LOG"                      # E2 — Sổ theo dõi kiểm định
    RECALL_AFFECTED_BY_DEPT = "RECALL_AFFECTED_BY_DEPT"    # E8 — DS thiết bị bị ảnh hưởng theo khoa
    RECALL_RESULT = "RECALL_RESULT"                        # E8 — Báo cáo kết quả thu hồi


def is_safe_template_path(path: str | None) -> bool:
    """``True`` khi ``path`` là tệp mẫu của app trong ``assetcore/templates/reports/``."""
    return bool(_PATH_RE.match((path or "").strip()))


def resolve_template(report_code: str, on_date: Any = None, *,
                     regime: str | None = None) -> dict:
    """Phiên bản mẫu hiệu lực của ``report_code`` (ưu tiên chế độ kế toán, rồi «Tất cả»)."""
    fields = ["report_code", "report_name", "form_no", "version", "template_path",
              "applies_to_regime"]
    for r in ((regime or "").strip(), REGIME_ALL):
        if not r:
            continue
        rec = legal_config.get_effective_record(
            DT_TEMPLATE, on_date, filters={"report_code": report_code, "applies_to_regime": r},
            fields=fields)
        if rec:
            return rec
    return legal_config.require_effective_record(
        DT_TEMPLATE, on_date, filters={"report_code": report_code}, fields=fields)


def template_columns(name: str) -> list[dict]:
    """Cột báo cáo của 1 phiên bản mẫu (thứ tự theo bảng con)."""
    rows = frappe.get_all("IMM Report Template Column", filters={"parent": name,
                          "parenttype": DT_TEMPLATE},
                          fields=["column_key", "column_label", "source_field", "fmt"],
                          order_by="idx asc")
    return [{"key": c.column_key, "label": c.column_label,
             "source": c.source_field or c.column_key, "fmt": c.fmt or "Text"} for c in rows]


def fmt_date(v: Any) -> str:
    """Ngày dd/mm/yyyy (rỗng ⇒ "")."""
    return formatdate(getdate(v), "dd/MM/yyyy") if v else ""


def fmt_money(v: Any) -> str:
    """Tiền VND dấu chấm phân nghìn."""
    return f"{flt(v):,.0f}".replace(",", ".")


def _load_source(path: str) -> str:
    jenv = frappe.get_jenv()
    source, _f, _u = jenv.loader.get_source(jenv, path)
    return source


def render(report_code: str, context: dict, *, rows: list[dict] | None = None,
           on_date: Any = None, regime: str | None = None) -> dict:
    """Dựng bản in + dữ liệu xuất tệp cho ``report_code`` từ mẫu hiệu lực."""
    tpl = resolve_template(report_code, on_date, regime=regime)
    path = (tpl.get("template_path") or "").strip()
    if not is_safe_template_path(path):
        frappe.throw(frappe._("Mẫu {0} trỏ tệp in không hợp lệ: {1}").format(tpl["name"], path))
    if AUTOESCAPE_MARK not in _load_source(path):
        frappe.throw(frappe._("Tệp mẫu {0} thiếu {1} — từ chối in.").format(path, AUTOESCAPE_MARK))
    columns = template_columns(tpl["name"])
    rows = [{"stt": i, **r} for i, r in enumerate(rows or [], start=1)]
    meta = {"name": tpl["name"], "report_code": report_code, "report_name": tpl["report_name"],
            "form_no": tpl.get("form_no") or "", "version": tpl["version"],
            "legal_reference": tpl.get("legal_reference") or ""}
    ctx = {**context, "template": meta, "columns": columns, "rows": rows,
           "today": fmt_date(nowdate()), "fmt_date": fmt_date, "fmt_money": fmt_money}
    html = frappe.get_jenv().get_template(path).render(ctx)
    return {"html": html, "template": meta, "columns": columns,
            "rows": [{c["key"]: r.get(c["source"]) for c in columns} for r in rows]}
