# Copyright (c) 2026, AssetCore Team
"""IMM-00 — Hồ sơ bệnh viện (``IMM Hospital Profile``), P1 Đợt 0, quyết định D1.

Mọi epic (E3, E4, E5, E7…) đọc cấu hình loại hình bệnh viện từ đây thay vì giả định
"bệnh viện công". Spec: docs/imm-00/04_Backend_Design.md §VI.1.

Thiết kế:
  * **DocType Single** — AssetCore chạy một bệnh viện mỗi site và không dùng
    ``Company`` (khác giả định "một bản ghi mỗi Company" của tài liệu BA 11.1). Single
    cho sẵn tính duy nhất, không cần khoá unique, không cần chọn "bản ghi nào".
  * ``company`` là **Data**, KHÔNG Link: Frappe kiểm tra ``options`` của Link phải là
    DocType tồn tại (``check_link_table_options``) ⇒ site không cài ERPNext sẽ không
    cài/sửa được DocType. Chỉ kiểm tra Company tồn tại khi ERPNext đã cài.
  * Đọc có cache Redis (``get_hospital_profile``); ``on_update`` xoá cache.

Endpoint SPA: ``assetcore.api.imm00.{get,update}_hospital_profile`` (đọc/sửa, gate ``hospital_profile.*``).
"""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

import frappe
from frappe.utils import cint, getdate

from assetcore.repositories.config_repo import HospitalProfileRepo
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook

CACHE_KEY = "ac_hospital_profile"
CACHE_TTL_SEC = 3600


class OwnershipType:
    """``IMM Hospital Profile.ownership_type`` — đồng bộ Select options."""

    PUBLIC = "Công lập"
    PRIVATE = "Ngoài công lập"
    PUBLIC_JV = "Công lập liên doanh liên kết"
    ALL = (PUBLIC, PRIVATE, PUBLIC_JV)


class AccountingRegime:
    """``IMM Hospital Profile.accounting_regime`` — đồng bộ Select options."""

    TT24 = "TT 24/2024/TT-BTC (hành chính, sự nghiệp)"
    TT99 = "TT 99/2025/TT-BTC (doanh nghiệp)"
    OTHER = "Khác"
    ALL = (TT24, TT99, OTHER)


class WearPostingFrequency:
    """``IMM Hospital Profile.wear_posting_frequency`` (BR-00-74) — đồng bộ Select."""

    MONTHLY = "Tháng"
    YEARLY = "Năm"


_REQUIRED_FOR_COMPLETE = ("ownership_type", "accounting_regime", "governing_body")


# ── Hook (gọi từ controller) ─────────────────────────────────────────────────

def validate_hospital_profile(doc) -> None:
    """``validate`` của ``IMM Hospital Profile``.

    * Đổi ``ownership_type`` ⇒ đặt mặc định ``public_asset_rules_apply`` (bật khi Công
      lập, tắt khi khác); không đổi loại hình thì giữ lựa chọn tay của người dùng.
    * ``company``: cắt khoảng trắng; khi ERPNext đã cài thì phải là Company có thật.
    * Bỏ dòng ngày lễ trùng ngày (giữ dòng đầu).
    """
    before = doc.get_doc_before_save()
    prev_type = before.ownership_type if before else None
    if doc.ownership_type and doc.ownership_type != prev_type:
        doc.public_asset_rules_apply = 1 if doc.ownership_type == OwnershipType.PUBLIC else 0
    # OQ-E5-03: `norm_check_enabled` mặc định theo `public_asset_rules_apply` — chỉ đồng
    # bộ lại khi cờ tài sản công vừa đổi (hoặc hồ sơ mới); không đổi thì giữ chỉnh tay.
    prev_public = before.public_asset_rules_apply if before else None
    if before is None or cint(doc.public_asset_rules_apply) != cint(prev_public):
        doc.norm_check_enabled = cint(doc.public_asset_rules_apply)
    # OQ-E5-12: `pause_wear_when_out_of_service` mặc định theo chế độ kế toán (TT 24/2024 ⇒
    # tắt; khác HOẶC chưa khai ⇒ bật = giữ hành vi cũ BR-00-25) — chỉ đặt lại khi chế độ
    # vừa đổi (hoặc hồ sơ mới). Hồ sơ lưu lúc chưa khai chế độ KHÔNG được tắt cờ.
    prev_regime = before.accounting_regime if before else None
    if before is None or (doc.accounting_regime or "") != (prev_regime or ""):
        doc.pause_wear_when_out_of_service = 0 if doc.accounting_regime == AccountingRegime.TT24 else 1

    company = (doc.company or "").strip()
    doc.company = company
    if company and _erpnext_installed() and not _company_exists(company):
        nthrow_in_hook(MSG.IMM00_HOSPITAL_PROFILE_COMPANY_NOT_FOUND, company=company)

    seen: set[date] = set()
    kept = []
    for row in doc.get("holidays") or []:
        if not row.holiday_date:
            continue
        d = getdate(row.holiday_date)
        if d in seen:
            continue
        seen.add(d)
        kept.append(row)
    if len(kept) != len(doc.get("holidays") or []):
        doc.set("holidays", kept)
    validate_report_deadlines(doc.get("report_deadlines") or [])


class ReportFrequency:
    """``IMM Report Deadline.frequency`` — đồng bộ Select options."""

    YEARLY = "Năm"
    QUARTERLY = "Quý"
    MONTHLY = "Tháng"
    ALL = (YEARLY, QUARTERLY, MONTHLY)


def validate_report_deadlines(rows: list) -> None:
    """Bảng ``report_deadlines`` (Q6).

    Ngày 1–31; kỳ Năm cần tháng 1–12; nhắc trước ≥ 0; mỗi cặp (mã báo cáo, kỳ) một dòng.
    Hạn cụ thể do kế toán/cơ quan chủ quản xác nhận — hệ thống KHÔNG có giá trị mặc định.
    """
    seen: set[tuple[str, str]] = set()
    for row in rows:
        code = (row.get("report_code") or "").strip()
        row.report_code = code
        label = row.get("report_name") or code
        freq = row.get("frequency") or ReportFrequency.YEARLY
        if freq not in ReportFrequency.ALL:
            nthrow_in_hook(MSG.IMM00_REPORT_DEADLINE_INVALID, report=label,
                           detail=f"kỳ nộp «{freq}» không hợp lệ")
        if not 1 <= cint(row.get("due_day")) <= 31:
            nthrow_in_hook(MSG.IMM00_REPORT_DEADLINE_INVALID, report=label,
                           detail="ngày hạn nộp phải từ 1 đến 31")
        if freq == ReportFrequency.YEARLY and not 1 <= cint(row.get("due_month")) <= 12:
            nthrow_in_hook(MSG.IMM00_REPORT_DEADLINE_INVALID, report=label,
                           detail="kỳ Năm cần tháng hạn nộp từ 1 đến 12")
        if cint(row.get("remind_days_before")) < 0:
            nthrow_in_hook(MSG.IMM00_REPORT_DEADLINE_INVALID, report=label,
                           detail="số ngày nhắc trước không được âm")
        key = (code.upper(), freq)
        if key in seen:
            nthrow_in_hook(MSG.IMM00_REPORT_DEADLINE_DUPLICATE, report=label, frequency=freq)
        seen.add(key)


def _erpnext_installed() -> bool:
    return "erpnext" in frappe.get_installed_apps()


def _company_exists(company: str) -> bool:
    return bool(frappe.db.exists("Company", company))


# ── Đọc ──────────────────────────────────────────────────────────────────────

def _build(raw: dict[str, Any]) -> dict[str, Any]:
    prof = {
        "ownership_type": raw.get("ownership_type") or None,
        "public_asset_rules_apply": bool(cint(raw.get("public_asset_rules_apply"))),
        "accounting_regime": raw.get("accounting_regime") or None,
        "governing_body": raw.get("governing_body") or None,
        "company": (raw.get("company") or "").strip() or None,
        "holidays": sorted({getdate(d).isoformat() for d in raw.get("holidays") or [] if d}),
        # P1-E5 (OQ-E5-03): chưa từng lưu trường ⇒ theo `public_asset_rules_apply`.
        "norm_check_enabled": bool(cint(
            raw["norm_check_enabled"] if raw.get("norm_check_enabled") is not None
            else raw.get("public_asset_rules_apply"))),
    }
    # P1-E5 (§P1-E5.3e). Chưa từng lưu ⇒ mặc định theo chế độ kế toán (COO §11.1, OQ-E5-12).
    is_tt24 = prof["accounting_regime"] == AccountingRegime.TT24
    prof["wear_posting_frequency"] = (raw.get("wear_posting_frequency")
                                      or (WearPostingFrequency.YEARLY if is_tt24
                                          else WearPostingFrequency.MONTHLY))
    raw_pause = raw.get("pause_wear_when_out_of_service")
    prof["pause_wear_when_out_of_service"] = bool(cint(raw_pause) if raw_pause is not None
                                                  else not is_tt24)
    prof["erpnext_posting_enabled"] = bool(cint(raw.get("erpnext_posting_enabled")))
    prof["report_deadlines"] = [dict(r) for r in raw.get("report_deadlines") or []]
    prof["is_complete"] = all(prof[f] for f in _REQUIRED_FOR_COMPLETE)
    return prof


def get_hospital_profile(*, use_cache: bool = True) -> dict[str, Any]:
    """Hồ sơ bệnh viện dạng dict (bản sao — sửa không ảnh hưởng cache).

    Khoá: ownership_type, public_asset_rules_apply (bool), accounting_regime,
    governing_body, company (None nếu trống), holidays (list ISO date),
    norm_check_enabled (bool, P1-E5), report_deadlines (list dict, Q6), is_complete.
    """
    if use_cache:
        # expires=True: khoá có TTL (setex) không được lưu vào frappe.local.cache —
        # thiếu cờ này, lần miss đầu ghi None vào local cache và mọi lần đọc sau trong
        # cùng request đều miss (đọc DB lại).
        cached = frappe.cache().get_value(CACHE_KEY, expires=True)
        if cached is not None:
            return copy.deepcopy(cached)
    prof = _build(HospitalProfileRepo.load())
    if use_cache:
        frappe.cache().set_value(CACHE_KEY, prof, expires_in_sec=CACHE_TTL_SEC)
    return copy.deepcopy(prof)


def invalidate_hospital_profile_cache() -> None:
    """Xoá cache — gọi từ ``on_update`` và từ test."""
    frappe.cache().delete_value(CACHE_KEY)


def public_asset_rules_apply() -> bool:
    """True ⇒ áp thủ tục tài sản công (NĐ 186/2025) cho E4/E5/E7."""
    return get_hospital_profile()["public_asset_rules_apply"]


def norm_check_enabled(profile: dict | None = None) -> bool:
    """True ⇒ định mức TT 10/2026 CHẶN (BR-01-17/16, BR-02-13); False ⇒ chỉ cảnh báo."""
    return bool((profile or get_hospital_profile()).get("norm_check_enabled"))


def is_profile_complete(profile: dict | None = None) -> bool:
    return bool((profile or get_hospital_profile())["is_complete"])


def require_complete_profile(profile: dict | None = None) -> dict[str, Any]:
    """Chặn nghiệp vụ E3/E4/E5/E7 khi hồ sơ chưa đủ (tài liệu BA 11.1)."""
    prof = profile if profile is not None else get_hospital_profile()
    if not prof.get("is_complete"):
        nthrow(MSG.IMM00_HOSPITAL_PROFILE_INCOMPLETE)
    return prof


def get_configured_holidays() -> frozenset[date]:
    """Ngày nghỉ lễ đã cấu hình — nguồn mặc định của ``services/shared/working_days``."""
    return frozenset(getdate(d) for d in get_hospital_profile()["holidays"])


# ── Màn SPA «Hồ sơ bệnh viện» (việc #7 bản đối chiếu P1) ─────────────────────
# Gate capability ở tầng API (``hospital_profile.read`` / ``.write`` ⇒ DocPerm của
# ``IMM Hospital Profile``). Lưu qua ``doc.save()`` ⇒ chạy đủ ``validate`` + ``on_update``
# (xoá cache, tính lại cờ tài sản công) và ``track_changes`` ghi ``Version`` (audit trail).

EDITABLE_FIELDS: tuple[str, ...] = (
    "ownership_type", "public_asset_rules_apply", "governing_body", "accounting_regime",
    "company", "norm_check_enabled", "wear_posting_frequency",
    "pause_wear_when_out_of_service", "erpnext_posting_enabled", "governing_level",
    "autonomy_level", "default_proceeds_handling",
)
# Bảng con: fieldname → cột được ghi từ SPA (``last_reminded_for`` do job ghi, chỉ đọc).
EDITABLE_TABLES: dict[str, tuple[str, ...]] = {
    "holidays": ("holiday_date", "description", "legal_reference"),
    "report_deadlines": ("report_code", "report_name", "frequency", "due_month", "due_day",
                         "remind_days_before", "notify_role", "legal_reference", "is_active"),
    "disposal_authority_rules": ("disposal_type", "min_original_cost", "max_original_cost",
                                 "min_revalued", "max_revalued", "authority_level",
                                 "legal_reference", "effective_from", "effective_to",
                                 "decision_file"),
    "donation_authority_rules": ("donation_form", "min_value", "max_value", "authority_level",
                                 "legal_reference", "effective_from", "effective_to",
                                 "decision_file"),
}
_READONLY_TABLE_COLS: dict[str, tuple[str, ...]] = {"report_deadlines": ("last_reminded_for",)}
_PROFILE_DT = "IMM Hospital Profile"


def _select_options(meta, fieldname: str) -> list[str]:
    f = meta.get_field(fieldname)
    if not f or f.fieldtype != "Select":
        return []
    return [o for o in (f.options or "").split("\n") if o]


def _options() -> dict[str, list[str]]:
    """Giá trị Select đọc từ meta (SSoT là DocType JSON — FE không chép lại)."""
    meta = frappe.get_meta(_PROFILE_DT)
    out = {f: _select_options(meta, f) for f in EDITABLE_FIELDS if _select_options(meta, f)}
    for table in EDITABLE_TABLES:
        tf = meta.get_field(table)
        if not tf:
            continue
        child = frappe.get_meta(tf.options)
        for col in EDITABLE_TABLES[table]:
            opts = _select_options(child, col)
            if opts:
                out[f"{table}.{col}"] = opts
    return out


def get_profile_for_edit(*, can_edit: bool = False) -> dict[str, Any]:
    """Toàn bộ hồ sơ cho màn SPA: trường, bảng con, lựa chọn Select, cờ đủ/sửa được."""
    doc = frappe.get_single(_PROFILE_DT)
    meta = frappe.get_meta(_PROFILE_DT)
    values = {f: doc.get(f) for f in EDITABLE_FIELDS if meta.has_field(f)}
    tables: dict[str, list[dict]] = {}
    for table, cols in EDITABLE_TABLES.items():
        if not meta.has_field(table):
            continue
        keep = ("name", *cols, *_READONLY_TABLE_COLS.get(table, ()))
        tables[table] = [{k: r.get(k) for k in keep} for r in doc.get(table) or []]
    prof = get_hospital_profile(use_cache=False)
    return {
        "values": values,
        "tables": tables,
        "options": _options(),
        "is_complete": prof["is_complete"],
        "missing": [f for f in _REQUIRED_FOR_COMPLETE if not prof.get(f)],
        "can_edit": bool(can_edit),
        "modified": str(doc.modified) if doc.modified else None,
    }


def update_profile(payload: dict[str, Any]) -> dict[str, Any]:
    """Ghi hồ sơ từ SPA. Chỉ nhận trường/bảng trong whitelist; bảng gửi lên thay TOÀN BỘ
    bảng hiện có (dòng cùng ``name`` giữ cột không gửi lên và ``last_reminded_for``). ``modified`` gửi lên
    lệch bản đang lưu ⇒ ``BIZ_CONFLICT`` (chặn ghi đè khi hai người cùng sửa)."""
    doc = frappe.get_single(_PROFILE_DT)
    if payload.get("modified") and doc.modified and str(doc.modified) != str(payload["modified"]):
        nthrow(MSG.BIZ_CONFLICT)
    meta = frappe.get_meta(_PROFILE_DT)
    values = payload.get("values") or {}
    for f in EDITABLE_FIELDS:
        if f in values and meta.has_field(f):
            doc.set(f, values[f])
    tables = payload.get("tables") or {}
    for table, cols in EDITABLE_TABLES.items():
        if table not in tables or not meta.has_field(table):
            continue
        old = {r.name: r for r in doc.get(table) or []}
        rows = []
        for raw in tables[table] or []:
            prev = old.get(raw.get("name") or "")
            # Dòng cũ: giữ cột không gửi lên (vd tệp quyết định) + cột chỉ đọc.
            keep = (*cols, *_READONLY_TABLE_COLS.get(table, ()))
            row = {k: prev.get(k) for k in keep} if prev is not None else {}
            row.update({k: raw.get(k) for k in cols if k in raw})
            rows.append(row)
        doc.set(table, rows)
    doc.save()
    return get_profile_for_edit(can_edit=True)
