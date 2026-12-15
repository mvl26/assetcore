# Copyright (c) 2026, AssetCore Team
"""Mẫu chung cho BẢNG CẤU HÌNH PHÁP LÝ (P1 Đợt 0, điểm 4 của kế hoạch 16 yêu cầu).

Áp cho 5 DocType: ``IMM Inspection Regulation`` (E2), ``IMM Disposal Authority Rule``
(E4), ``IMM TT57 Reference Authority`` (E6a — đã có), ``IMM Donation Checklist
Template`` (E7), ``IMM Report Template`` (E5). Spec: docs/imm-00/04_Backend_Design.md §VI.2–VI.3.

Hợp đồng dữ liệu — mỗi DocType cấu hình pháp lý PHẢI có 3 field:
  * ``legal_reference`` (Data, bắt buộc) — văn bản + điều khoản làm căn cứ; thông báo
    lỗi nghiệp vụ nêu lại giá trị này để người dùng hiểu vì sao bị chặn.
  * ``effective_from`` (Date, bắt buộc) — ngày bắt đầu hiệu lực.
  * ``effective_to`` (Date, tuỳ chọn) — trống = còn hiệu lực.
Văn bản đổi ⇒ đóng dòng cũ (``effective_to``) + thêm dòng mới; KHÔNG sửa code.

Cách dùng trong controller DocType mới:

    def validate(self):
        legal_config.validate_legal_config(self, key_fields=("regulation_code",))

và trong service: ``legal_config.get_effective_record(DT, on_date, filters={...})``.
"""
from __future__ import annotations

from typing import Any

import frappe
from frappe.utils import getdate, nowdate

from assetcore.repositories.config_repo import LegalConfigRepo
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook

LEGAL_FIELDS: tuple[str, str, str] = ("legal_reference", "effective_from", "effective_to")

#: Bản ghi mới nhất (effective_from lớn nhất) đứng đầu; hoà thì theo name để ổn định.
DEFAULT_ORDER = "effective_from desc, name asc"


# ── Thuần (không DB) ─────────────────────────────────────────────────────────

def is_effective(row: Any, on_date: Any) -> bool:
    """True nếu ``effective_from <= on_date <= effective_to`` (``effective_to`` trống = mở)."""
    eff_from = _get(row, "effective_from")
    if not eff_from:
        return False
    d = getdate(on_date)
    if getdate(eff_from) > d:
        return False
    eff_to = _get(row, "effective_to")
    return not eff_to or getdate(eff_to) >= d


def ranges_overlap(a_from: Any, a_to: Any, b_from: Any, b_to: Any) -> bool:
    """Hai khoảng hiệu lực (đóng hai đầu; ``*_to`` trống = vô hạn) có giao nhau không."""
    a_end_ok = not a_to or getdate(a_to) >= getdate(b_from)
    b_end_ok = not b_to or getdate(b_to) >= getdate(a_from)
    return a_end_ok and b_end_ok


def missing_legal_fields(doctype: str) -> list[str]:
    """Field hợp đồng còn thiếu trên DocType (guard cho DocType cấu hình mới)."""
    meta = frappe.get_meta(doctype)
    return [f for f in LEGAL_FIELDS if not meta.has_field(f)]


# ── Chọn bản ghi hiệu lực ────────────────────────────────────────────────────

def get_effective_records(doctype: str, on_date: Any = None, *, filters: dict | None = None,
                          fields: list[str] | None = None,
                          order_by: str = DEFAULT_ORDER) -> list[dict]:
    """Mọi dòng của ``doctype`` có hiệu lực vào ``on_date`` (mặc định hôm nay)."""
    d = getdate(on_date or nowdate())
    cols = list(dict.fromkeys(["name", *(fields or []), *LEGAL_FIELDS]))
    return LegalConfigRepo.list_effective(doctype, d, filters=filters, fields=cols,
                                          order_by=order_by)


def get_effective_record(doctype: str, on_date: Any = None, *, filters: dict | None = None,
                         fields: list[str] | None = None) -> dict | None:
    """Dòng hiệu lực MỚI NHẤT (``effective_from`` lớn nhất) hoặc ``None``."""
    rows = get_effective_records(doctype, on_date, filters=filters, fields=fields)
    return rows[0] if rows else None


def require_effective_record(doctype: str, on_date: Any = None, *,
                             filters: dict | None = None,
                             fields: list[str] | None = None) -> dict:
    """Như ``get_effective_record`` nhưng ``nthrow`` khi không có dòng nào hiệu lực."""
    rec = get_effective_record(doctype, on_date, filters=filters, fields=fields)
    if rec is None:
        nthrow(MSG.IMM00_LEGAL_CONFIG_NOT_FOUND, doctype=doctype,
               on_date=getdate(on_date or nowdate()).strftime("%d/%m/%Y"))
    return rec


# ── Hook validate dùng chung ─────────────────────────────────────────────────

def validate_legal_config(doc, *, key_fields: tuple[str, ...] = (),
                          scope_filters: dict | None = None) -> None:
    """Kiểm tra 3 field hợp đồng; nếu có ``key_fields`` thì cấm trùng khoảng hiệu lực
    với dòng khác cùng giá trị khoá (``scope_filters`` thu hẹp tập so sánh)."""
    if not (doc.get("legal_reference") or "").strip():
        nthrow_in_hook(MSG.IMM00_LEGAL_CONFIG_REFERENCE_REQUIRED)
    if not doc.get("effective_from"):
        nthrow_in_hook(MSG.IMM00_LEGAL_CONFIG_EFFECTIVE_FROM_REQUIRED)
    eff_from, eff_to = getdate(doc.effective_from), doc.get("effective_to")
    if eff_to and getdate(eff_to) < eff_from:
        nthrow_in_hook(MSG.IMM00_LEGAL_CONFIG_RANGE_INVALID,
                       effective_from=eff_from.strftime("%d/%m/%Y"),
                       effective_to=getdate(eff_to).strftime("%d/%m/%Y"))
    if not key_fields:
        return
    key_values = {k: doc.get(k) for k in key_fields}
    others = LegalConfigRepo.list_same_key(
        doc.doctype, key_values,
        exclude_name=None if doc.is_new() else doc.name,
        scope_filters=scope_filters,
    )
    for o in others:
        if ranges_overlap(eff_from, eff_to, o.effective_from, o.effective_to):
            nthrow_in_hook(MSG.IMM00_LEGAL_CONFIG_OVERLAP, other=o.name)


def _get(row: Any, key: str) -> Any:
    return row.get(key) if hasattr(row, "get") else getattr(row, key, None)


# ── Tham số pháp lý chung — IMM Legal Parameter (ADR-IMM00-E5-04) ────────────

LEGAL_PARAMETER_DOCTYPE = "IMM Legal Parameter"


class LegalParamType:
    """``IMM Legal Parameter.value_type`` — đồng bộ Select options."""

    NUMBER = "Số"
    PERCENT = "Phần trăm"
    DATE = "Ngày"
    DAYS = "Số ngày"
    ALL = (NUMBER, PERCENT, DATE, DAYS)


def cast_parameter_value(value: Any, value_type: str) -> Any:
    """Đổi chuỗi ``value`` sang kiểu theo ``value_type``.

    * ``Ngày`` → ``datetime.date``.
    * ``Số``/``Phần trăm``/``Số ngày`` → ``int`` nếu là số nguyên, ngược lại ``float``;
      chuỗi có dấu phẩy (``"90,30"``) → ``list`` các số (ví dụ các mốc nhắc hạn).

    Raises:
        ValueError: giá trị không đúng kiểu.
    """
    raw = str(value if value is not None else "").strip()
    if not raw:
        raise ValueError("empty")
    if value_type == LegalParamType.DATE:
        return getdate(raw)
    if value_type not in LegalParamType.ALL:
        raise ValueError(f"value_type {value_type!r}")
    parts = [p.strip() for p in raw.split(",")]
    nums = [_to_number(p) for p in parts]
    return nums if len(nums) > 1 else nums[0]


def _to_number(text: str) -> int | float:
    num = float(text)
    return int(num) if num.is_integer() else num


def validate_legal_parameter(doc) -> None:
    """``validate`` của ``IMM Legal Parameter``: hợp đồng legal_config + không trùng hiệu
    lực theo ``param_code`` + giá trị đúng kiểu."""
    doc.param_code = (doc.param_code or "").strip().upper()
    validate_legal_config(doc, key_fields=("param_code",))
    try:
        cast_parameter_value(doc.value, doc.value_type)
    except (ValueError, TypeError):
        nthrow_in_hook(MSG.CFG_LEGAL_PARAM_INVALID, code=doc.param_code,
                       value=doc.value, value_type=doc.value_type)


def get_parameter(code: str, on_date: Any = None, *, cast: Any = None) -> Any:
    """Giá trị tham số pháp lý ``code`` có hiệu lực vào ``on_date`` (mặc định hôm nay).

    Không fallback số cứng: thiếu dòng hiệu lực ⇒ ``ServiceError``
    ``CFG-LEGAL-PARAM-MISSING`` nêu mã tham số.

    Args:
        code: mã tham số (ví dụ ``NORM_DEFAULT_VALIDITY_YEARS``).
        on_date: ngày áp dụng.
        cast: hàm đổi kiểu tuỳ chọn (``int``, ``float``…) áp lên giá trị đã đổi theo
            ``value_type``.
    """
    d = getdate(on_date or nowdate())
    rec = get_effective_record(LEGAL_PARAMETER_DOCTYPE, d, filters={"param_code": code},
                               fields=["param_code", "value", "value_type"])
    if rec is None:
        nthrow(MSG.CFG_LEGAL_PARAM_MISSING, code=code, on_date=d.strftime("%d/%m/%Y"))
    try:
        val = cast_parameter_value(rec["value"], rec["value_type"])
        return cast(val) if cast else val
    except (ValueError, TypeError):
        nthrow(MSG.CFG_LEGAL_PARAM_INVALID, code=code, value=rec["value"],
               value_type=rec["value_type"])


def on_update_legal_parameter(doc) -> None:
    """Ghi ``IMM Audit Trail`` ``legal_parameter_changed`` (BR-00-86).

    Không gắn tài sản ⇒ ``asset=""``; truy vết qua ``ref_doctype``/``ref_name``.
    """
    from assetcore.utils.lifecycle import log_audit_event

    if getattr(frappe.flags, "in_install", False) or getattr(frappe.flags, "in_import", False):
        return
    log_audit_event(
        asset="",
        event_type="legal_parameter_changed",
        ref_doctype=doc.doctype,
        ref_name=doc.name,
        change_summary=f"Tham số {doc.param_code} = {doc.value} "
                       f"(hiệu lực từ {doc.effective_from}; căn cứ {doc.legal_reference})",
    )
