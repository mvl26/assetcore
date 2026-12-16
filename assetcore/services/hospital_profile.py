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

Không có endpoint ``@frappe.whitelist`` (chưa cần cho SPA ở Đợt 0).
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
    prof["is_complete"] = all(prof[f] for f in _REQUIRED_FOR_COMPLETE)
    return prof


def get_hospital_profile(*, use_cache: bool = True) -> dict[str, Any]:
    """Hồ sơ bệnh viện dạng dict (bản sao — sửa không ảnh hưởng cache).

    Khoá: ownership_type, public_asset_rules_apply (bool), accounting_regime,
    governing_body, company (None nếu trống), holidays (list ISO date),
    norm_check_enabled (bool, P1-E5), is_complete.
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
