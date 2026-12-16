# Copyright (c) 2026, AssetCore Team
"""IMM-00 / P1 #11 — nhập bảng tỷ lệ hao mòn TT 141/2025 Phụ lục 1 từ Excel.

Kế toán chép Phụ lục 1 vào file mẫu rồi nhập: mỗi dòng = một phiên bản luật
``IMM Wear Rate Rule`` (loại tài sản + chế độ kế toán + hiệu lực từ ngày). Hệ thống KHÔNG
có sẵn tỷ lệ nào — file mẫu chỉ có hướng dẫn, không có số.

* ``dry_run`` (mặc định) — kiểm tra từng dòng, không ghi gì.
* Ghi thật — tất cả hoặc không: một dòng lỗi ⇒ huỷ cả lần nhập.
* Mã luật đã có ⇒ sửa dòng đó; mã mới ⇒ tạo phiên bản, đóng phiên bản đang mở của cùng loại
  tài sản ngày hôm trước (``supersede_previous_version``).
* Mỗi lần ghi thật để lại một dòng ``IMM Audit Trail`` + ``Version`` của từng luật.
"""
from __future__ import annotations

import base64
import binascii
import csv
import io
from datetime import date, datetime
from typing import Any

import frappe
from frappe.utils import cint, flt, getdate

from assetcore.repositories.finance_repo import DT_RULE
from assetcore.services import depreciation_tt141, hospital_profile
from assetcore.services.shared import rbac
from assetcore.utils import import_helpers
from assetcore.utils.messages import MSG, format_message
from assetcore.utils.notify import nthrow

MAX_BYTES = 2 * 1024 * 1024
SAVEPOINT = "wear_rate_import"

#: (fieldname, nhãn, bắt buộc, hướng dẫn) — thứ tự cột của file mẫu.
COLUMNS: tuple[tuple[str, str, bool, str], ...] = (
    ("rule_code", "Mã luật", True, "Mã do bệnh viện đặt; mã đã có = sửa dòng đó, mã mới = phiên bản mới"),
    ("asset_class_name", "Loại tài sản (theo Phụ lục 1)", True, "Chép đúng tên loại tài sản trong Phụ lục 1"),
    ("applies_to_regime", "Chế độ kế toán", True, "Một trong các giá trị của ô «Chế độ kế toán» trên màn hình"),
    ("useful_life_years", "Thời gian sử dụng (năm)", True, "Số nguyên > 0, theo Phụ lục 1"),
    ("annual_wear_rate", "Tỷ lệ hao mòn (%/năm)", False, "Theo Phụ lục 1; để trống = 100 / số năm"),
    ("legal_reference", "Căn cứ pháp lý", True, "Số hiệu văn bản, phụ lục, mục"),
    ("effective_from", "Hiệu lực từ", True, "Ngày dd/mm/yyyy"),
    ("effective_to", "Hiệu lực đến", False, "Ngày dd/mm/yyyy; để trống = còn hiệu lực"),
    ("description", "Ghi chú", False, ""),
)
_LABEL = {f: label for f, label, _r, _h in COLUMNS}


def _regimes() -> list[str]:
    df = frappe.get_meta(DT_RULE).get_field("applies_to_regime")
    return [o for o in (df.options or "").split("\n") if o.strip()] if df else []


def template_bytes() -> bytes:
    """File mẫu 5 hàng khung (banner · fieldname · nhãn · hướng dẫn · trống) — KHÔNG có số."""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Tỷ lệ hao mòn TT 141"
    ws.append([f"{import_helpers.TEMPLATE_BANNER_PREFIX} — Tỷ lệ hao mòn TT 141/2025 Phụ lục 1. "
               "Dữ liệu bắt đầu từ dòng 6. Chép số từ văn bản gốc; hệ thống không có tỷ lệ mặc định."])
    ws.append([c[0] for c in COLUMNS])
    ws.append([f"{label} (*)" if req else label for _f, label, req, _h in COLUMNS])
    ws.append([hint for *_x, hint in COLUMNS])
    ws.append(["", "", " | ".join(_regimes())])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _read_rows(filename: str, content: bytes) -> list[dict]:
    """Bảng → ``[{fieldname: giá trị, __source_row__: n}]`` (bố cục file mẫu)."""
    name = (filename or "").lower()
    if name.endswith(".xlsx"):
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(content), data_only=True).active
        raw = list(ws.iter_rows(values_only=True))
    elif name.endswith(".csv"):
        raw = [tuple(r) for r in csv.reader(io.StringIO(content.decode("utf-8-sig")))]
    else:
        raise ValueError("chỉ nhận .xlsx hoặc .csv")
    if len(raw) < 2:
        raise ValueError("thiếu dòng tên cột (dòng 2)")
    fields = [str(c).strip() if c is not None else "" for c in raw[1]]
    missing = [f for f, _l, req, _h in COLUMNS if req and f not in fields]
    if missing:
        raise ValueError("thiếu cột " + ", ".join(missing))
    first = import_helpers.detect_first_data_row(raw, fields)
    label_row = [str(c or "").strip() for c in (raw[2] if len(raw) > 2 else ())]
    if _LABEL["rule_code"] in " ".join(label_row[:1]):  # người dùng xoá banner, giữ hàng nhãn
        first = import_helpers.FIRST_DATA_ROW
    return import_helpers._rows_to_dicts(fields, raw[first - 1:], first)


def _as_date(value: Any) -> date | None:
    if value in ("", None):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(text)


def _msg(code: str, **ctx: Any) -> str:
    return format_message(code, ctx)[1]


def _clean_row(row: dict, regimes: list[str]) -> tuple[dict, list[str]]:
    """Chuẩn hoá một dòng; trả (dữ liệu, lỗi). Không tự điền số nào."""
    data: dict[str, Any] = {}
    errors: list[str] = []
    for field, label, required, _h in COLUMNS:
        value = row.get(field, "")
        if value in ("", None):
            if required:
                errors.append(_msg(MSG.DEP_WEAR_IMPORT_ROW_REQUIRED, field=label))
            data[field] = None
            continue
        try:
            if field in ("effective_from", "effective_to"):
                data[field] = _as_date(value)
            elif field == "useful_life_years":
                if flt(value) != cint(value) or cint(value) <= 0:
                    raise ValueError(value)
                data[field] = cint(value)
            elif field == "annual_wear_rate":
                data[field] = flt(str(value).replace(",", ".").rstrip("%"))
            elif field == "applies_to_regime":
                if str(value).strip() not in regimes:
                    raise ValueError(value)
                data[field] = str(value).strip()
            else:
                data[field] = str(value).strip()
        except (TypeError, ValueError):
            errors.append(_msg(MSG.DEP_WEAR_IMPORT_ROW_INVALID, field=label, value=value))
    return data, errors


def _error_text(exc: Exception) -> str:
    text = getattr(exc, "message", None) or str(exc) or exc.__class__.__name__
    frappe.clear_messages()
    return frappe.utils.strip_html(str(text))


def _apply(data: dict) -> tuple[str, str | None]:
    """Ghi một dòng ⇒ (``created`` | ``updated``, phiên bản bị đóng)."""
    code = (data.get("rule_code") or "").strip().upper()
    if frappe.db.exists(DT_RULE, code):
        doc = frappe.get_doc(DT_RULE, code)
        doc.update({k: v for k, v in data.items() if k != "rule_code"})
        doc.save()
        return "updated", None
    doc = frappe.get_doc({"doctype": DT_RULE, **data, "rule_code": code})
    closed = depreciation_tt141.supersede_previous_version(doc)
    doc.insert()
    return "created", closed


def import_wear_rate_rules(filename: str, content_b64: str, dry_run: bool = True) -> dict:
    """Kiểm tra (``dry_run``) hoặc nhập bảng tỷ lệ — tất cả hoặc không."""
    rbac.require("accounting.configure")
    hospital_profile.require_complete_profile()
    try:
        content = base64.b64decode(content_b64 or "", validate=True)
    except (binascii.Error, ValueError):
        nthrow(MSG.DEP_WEAR_IMPORT_FILE_INVALID, filename=filename, reason="nội dung hỏng")
    if not content or len(content) > MAX_BYTES:
        nthrow(MSG.DEP_WEAR_IMPORT_FILE_INVALID, filename=filename, reason="rỗng hoặc quá 2 MB")
    try:
        rows = _read_rows(filename, content)
    except Exception as exc:  # file hỏng / sai định dạng — báo cho người dùng, không 500
        nthrow(MSG.DEP_WEAR_IMPORT_FILE_INVALID, filename=filename, reason=str(exc)[:200])

    regimes = _regimes()
    results: list[dict] = []
    frappe.db.savepoint(SAVEPOINT)
    for row in rows:
        data, errors = _clean_row(row, regimes)
        out = {"row": row.get(import_helpers.SOURCE_ROW_KEY), "rule_code": data.get("rule_code"),
               "asset_class_name": data.get("asset_class_name"), "action": None,
               "superseded": None, "errors": errors}
        if not errors:
            try:
                out["action"], out["superseded"] = _apply(data)
            except Exception as exc:  # lỗi validate của DocType (trùng hiệu lực, số sai…)
                out["errors"] = [_error_text(exc)]
        results.append(out)
    error_count = sum(1 for r in results if r["errors"])
    committed = bool(results) and not error_count and not dry_run
    if not committed:
        frappe.db.rollback(save_point=SAVEPOINT)
    else:
        depreciation_tt141._log_rule_event(
            results[0]["rule_code"], f"Nhập file {filename}: {len(results)} dòng tỷ lệ hao mòn TT 141 "
                f"({sum(r['action'] == 'created' for r in results)} mới, "
                f"{sum(r['action'] == 'updated' for r in results)} sửa)")
    return {"rows": results, "total": len(results), "error_count": error_count,
            "dry_run": bool(dry_run), "committed": committed}
