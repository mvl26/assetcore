# Copyright (c) 2026, AssetCore Team
"""IMM-02 §P1-E5 / §P1-E6b — đối chiếu định mức và điều kiện đặt máy ở bước đặc tả.

Tier 2. Gọi từ ``services/imm02.py`` (validate + before_submit = Lock Spec).

* BR-02-11 — Tech Spec hiển thị dòng định mức của NR nguồn (tính lại khi lưu/mở).
* BR-02-12 — ``quantity`` Tech Spec ≤ ``quantity`` NR nguồn.
* BR-02-13 — cổng G05 khi khoá: vượt định mức mà NR thiếu ngoại lệ ⇒ chặn
  (chỉ khi ``norm_check_enabled``).
* BR-02-14 — trung vị giá benchmark > đơn giá tối đa ⇒ phải xác nhận
  ``price_over_norm_ack`` trước khi khoá; audit ghi xác nhận.
* BR-02-15/16 — ``intended_contract_model`` ≠ Mua đứt ⇒ đủ yêu cầu nhóm ``Placement``
  (cổng G06); hợp đồng theo khối lượng dịch vụ thêm khối lượng cam kết + thời hạn
  (≤ ``SERVICE_VOLUME_CONTRACT_MAX_YEARS``).
* BR-02-17 — ``get_placement_terms`` cho IMM-03 điền sẵn hợp đồng.
"""
from __future__ import annotations

import re
from statistics import median

import frappe
from frappe.utils import cint, flt

from assetcore.repositories.norm_repo import DT_NR, DT_TS, NormRepo
from assetcore.services import hospital_profile, imm01_norm
from assetcore.services.shared import legal_config
from assetcore.utils.lifecycle import log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow


class ContractModel:
    """``IMM Tech Spec.intended_contract_model`` = ``IMM Procurement Item.contract_model``."""

    OUTRIGHT = "Mua đứt"
    PLACEMENT = "Đặt thiết bị"
    SERVICE_VOLUME = "Hợp đồng theo khối lượng dịch vụ"
    LEASE = "Thuê"
    ALL = (OUTRIGHT, PLACEMENT, SERVICE_VOLUME, LEASE)


PLACEMENT_GROUP = "Placement"

#: 4 trách nhiệm/điều kiện bắt buộc khi không mua đứt (BR-02-16) — (khoá, nhãn chuẩn).
PLACEMENT_TERMS: tuple[tuple[str, str], ...] = (
    ("maintenance_responsibility", "Trách nhiệm bảo trì"),
    ("calibration_inspection_responsibility", "Trách nhiệm hiệu chuẩn, kiểm định"),
    ("insurance_responsibility", "Trách nhiệm bảo hiểm"),
    ("end_of_term_action", "Xử lý khi hết hạn"),
)
#: Thêm cho hợp đồng theo khối lượng dịch vụ.
SERVICE_VOLUME_TERMS: tuple[tuple[str, str], ...] = (
    ("committed_volume", "Khối lượng cam kết"),
    ("max_term_years", "Thời hạn hợp đồng"),
)

_NORM_FIELDS = ("norm_ref", "norm_line", "norm_max_qty", "remaining_norm", "max_unit_price",
                "benchmark_median_price")


def _norm_key(text: str | None) -> str:
    return re.sub(r"[\W_]+", "", (text or "").lower())


_TERM_LOOKUP = {
    _norm_key(alias): key
    for key, label in PLACEMENT_TERMS + SERVICE_VOLUME_TERMS
    for alias in (key, label)
}


def _has_e5_fields(doc) -> bool:
    return doc.meta.has_field("norm_max_qty")


# ─── Định mức ─────────────────────────────────────────────────────────────────

def _source_nr(doc):
    if not doc.get("source_needs_request"):
        return None
    if not frappe.db.exists(DT_NR, doc.source_needs_request):
        return None
    return frappe.get_doc(DT_NR, doc.source_needs_request)


def evaluate_tech_spec(doc, nr=None) -> dict:
    """Đánh giá định mức cho Tech Spec theo NR nguồn (không ghi NR)."""
    nr = nr if nr is not None else _source_nr(doc)
    etype = None
    dept = None
    if nr is not None:
        etype = nr.get("equipment_type") or imm01_norm.resolve_equipment_type(
            nr.get("device_model_ref"), nr.get("device_category"))
        dept = nr.get("requesting_department")
    if not etype:
        etype = imm01_norm.resolve_equipment_type(doc.get("device_model_ref"),
                                                  doc.get("device_category"))
    res = imm01_norm.evaluate(etype, dept, doc.get("quantity") or 0,
                              exclude_nr=nr.name if nr is not None else None)
    prices = NormRepo.benchmark_prices(doc.get("benchmark_ref"))
    res["benchmark_median_price"] = flt(median(prices)) if prices else None
    mx = res.get("max_unit_price")
    res["price_over_norm"] = bool(mx and res["benchmark_median_price"]
                                  and res["benchmark_median_price"] > flt(mx))
    return res


def fill_norm_fields(doc) -> dict | None:
    """``validate`` Tech Spec: BR-02-12 + điền trường định mức (BR-02-11)."""
    nr = _source_nr(doc)
    if nr is not None and cint(doc.get("quantity")) > cint(nr.quantity) > 0:
        nthrow(MSG.IMM02_QTY_OVER_NR, quantity=cint(doc.quantity), needs_request=nr.name,
               nr_quantity=cint(nr.quantity))
    if not _has_e5_fields(doc) or cint(doc.docstatus) != 0:
        return None
    res = evaluate_tech_spec(doc, nr)
    for f in _NORM_FIELDS:
        doc.set(f, res.get(f))
    return res


def gate_g05_norm(doc) -> None:
    """Cổng G05 khi khoá (BR-02-13, 14) — tính lại ngay trước khoá."""
    if not _has_e5_fields(doc):
        return
    nr = _source_nr(doc)
    res = evaluate_tech_spec(doc, nr)
    for f in _NORM_FIELDS:
        doc.set(f, res.get(f))
    if res["exceeds_norm"] and hospital_profile.norm_check_enabled():
        has_exception = nr is not None and (nr.get("norm_exception_reason") or "").strip() \
            and nr.get("norm_adjustment_file")
        if not has_exception:
            nthrow(MSG.IMM02_NORM_EXCEEDED, needs_request=nr.name if nr is not None else "—",
                   norm_max_qty=res["norm_max_qty"], current_qty=res["current_qty"],
                   in_procurement_qty=res["in_procurement_qty"], quantity=cint(doc.quantity))
    if res["price_over_norm"] and not cint(doc.get("price_over_norm_ack")):
        nthrow(MSG.IMM02_PRICE_OVER_NORM_ACK,
               benchmark_median_price=_money(res["benchmark_median_price"]),
               max_unit_price=_money(res["max_unit_price"]))
    _audit("tech_spec_norm_checked", doc.name,
           f"Đối chiếu định mức khi khoá: định mức {res['norm_max_qty']}, hiện có "
           f"{res['current_qty']}, đang mua {res['in_procurement_qty']}, đặc tả "
           f"{cint(doc.quantity)}, vượt={res['exceeds_norm']}")
    if res["price_over_norm"]:
        _audit("tech_spec_price_over_norm_ack", doc.name,
               f"Đã xác nhận giá khảo sát {_money(res['benchmark_median_price'])} vượt đơn giá "
               f"tối đa {_money(res['max_unit_price'])}")


def _money(v) -> str:
    return f"{flt(v):,.0f}".replace(",", ".") if v else "—"


# ─── Điều kiện đặt máy (E6b) ──────────────────────────────────────────────────

def _placement_rows(doc) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in doc.get("requirements") or []:
        if r.get("group") != PLACEMENT_GROUP:
            continue
        key = _TERM_LOOKUP.get(_norm_key(r.get("parameter")))
        if key and (r.get("value_or_range") or "").strip() and key not in out:
            out[key] = {"value": r.value_or_range.strip(), "unit": r.get("unit") or None}
    return out


def required_placement_terms(contract_model: str | None) -> list[tuple[str, str]]:
    model = contract_model or ContractModel.OUTRIGHT
    if model == ContractModel.OUTRIGHT:
        return []
    terms = list(PLACEMENT_TERMS)
    if model == ContractModel.SERVICE_VOLUME:
        terms += list(SERVICE_VOLUME_TERMS)
    return terms


def missing_placement_terms(doc) -> list[str]:
    have = _placement_rows(doc)
    return [label for key, label in required_placement_terms(doc.get("intended_contract_model"))
            if key not in have]


def gate_g06_placement(doc) -> None:
    """Cổng G06 khi khoá (BR-02-16)."""
    if not doc.meta.has_field("intended_contract_model"):
        return
    model = doc.get("intended_contract_model") or ContractModel.OUTRIGHT
    if model == ContractModel.OUTRIGHT:
        return
    missing = missing_placement_terms(doc)
    if missing:
        nthrow(MSG.IMM02_PLACEMENT_TERMS_MISSING, contract_model=model,
               missing=", ".join(missing))
    if model == ContractModel.SERVICE_VOLUME:
        years = _years(_placement_rows(doc)["max_term_years"]["value"])
        max_years = legal_config.get_parameter("SERVICE_VOLUME_CONTRACT_MAX_YEARS", cast=float)
        if years is None or years > max_years:
            nthrow(MSG.IMM02_PLACEMENT_TERM_TOO_LONG, years=years if years is not None else "?",
                   max_years=_fmt_num(max_years))
    _audit("tech_spec_placement_terms_checked", doc.name,
           f"Hình thức {model}: đủ điều kiện đặt máy")


def _years(text: str) -> float | None:
    m = re.search(r"\d+(?:[.,]\d+)?", text or "")
    return float(m.group(0).replace(",", ".")) if m else None


def _fmt_num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else str(v)


def placement_terms_complete(doc) -> bool:
    return not missing_placement_terms(doc)


def get_placement_terms(spec_name: str) -> dict:
    """BR-02-17 — trách nhiệm/điều kiện từ yêu cầu nhóm ``Placement`` của đặc tả."""
    doc = frappe.get_doc(DT_TS, spec_name)
    doc.check_permission("read")
    rows = _placement_rows(doc)
    out: dict = {"contract_model": doc.get("intended_contract_model") or ContractModel.OUTRIGHT}
    for key, _label in PLACEMENT_TERMS + SERVICE_VOLUME_TERMS:
        out[key] = rows[key]["value"] if key in rows else None
    out["volume_uom"] = rows["committed_volume"]["unit"] if "committed_volume" in rows else None
    years = _years(out["max_term_years"]) if out["max_term_years"] else None
    out["max_term_years"] = years
    out["complete"] = placement_terms_complete(doc)
    return out


def norm_payload(doc) -> dict:
    """Khoá ``norm`` cho ``imm02.get_tech_spec`` — tính lại tại thời điểm mở (BR-02-11)."""
    if not _has_e5_fields(doc):
        return {}
    res = evaluate_tech_spec(doc)
    return {k: res.get(k) for k in (
        "norm_ref", "norm_line", "norm_max_qty", "remaining_norm", "max_unit_price",
        "benchmark_median_price", "price_over_norm", "exceeds_norm", "current_qty",
        "in_procurement_qty", "scope", "has_norm", "check_enabled", "message",
        "message_code", "equipment_type")}


def _audit(event_type: str, ref_name: str, summary: str) -> None:
    log_audit_event(asset="", event_type=event_type, ref_doctype=DT_TS, ref_name=ref_name,
                    change_summary=summary[:1000])
