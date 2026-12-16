# Copyright (c) 2026, AssetCore Team
"""IMM-00 / P1-E5 — Hao mòn TSCĐ theo TT 141/2025/TT-BTC (ADR-IMM00-E5-02).

Bệnh viện chế độ kế toán TT 24/2024 (hành chính, sự nghiệp) dùng luật
``IMM Wear Rate Rule`` (số năm + tỷ lệ hao mòn theo Phụ lục 1, do kế toán nhập từ văn
bản gốc — không viết cứng ở đây). Chế độ khác giữ luật trên ``AC Asset Category``
(OQ-E5-14). Kỳ ghi sổ theo ``IMM Hospital Profile.wear_posting_frequency``.

Quy tắc: BR-00-72 (luật, residual = 0), BR-00-73 (mốc = tháng nghiệm thu), BR-00-74
(kỳ ghi sổ), BR-00-75 (Out of Service theo cờ), BR-00-76 (đổi luật giữ kỳ Executed).
Spec: docs/imm-00/02 §P1-E5.4, 04 §P1-E5.3.
"""
from __future__ import annotations

from datetime import date
from typing import Any

import frappe
from frappe.utils import add_days, add_months, cint, flt, get_first_day, getdate

from assetcore.repositories.finance_repo import DT_RULE, WearRateRuleRepo
from assetcore.services import hospital_profile
from assetcore.services.hospital_profile import AccountingRegime, WearPostingFrequency
from assetcore.services.shared import legal_config, rbac
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook

DT_ASSET = "AC Asset"
DT_CATEGORY = "AC Asset Category"
DT_SCHED = "AC Asset Depreciation Schedule"

#: P1 #11 — thiếu tỷ lệ cho loại tài sản ⇒ báo rõ, KHÔNG áp tỷ lệ mặc định (chờ kế toán nhập
#: Phụ lục 1 TT 141/2025).
REASON_RULE_MISSING = ("Chưa cấu hình tỷ lệ hao mòn TT 141/2025 cho loại tài sản này — "
                       "không áp tỷ lệ mặc định")
#: Khoá phiên bản: cùng loại tài sản + chế độ kế toán ⇒ các dòng là phiên bản nối tiếp theo
#: ``effective_from`` (không được trùng khoảng hiệu lực).
VERSION_KEY = ("asset_class_name", "applies_to_regime")
STRAIGHT_LINE = "Straight Line"


# ── Cấu hình hồ sơ bệnh viện ─────────────────────────────────────────────────

def is_tt141_regime(profile: dict | None = None) -> bool:
    """True ⇔ chế độ kế toán TT 24/2024 ⇒ hao mòn theo TT 141/2025 (BR-00-72)."""
    prof = profile or hospital_profile.get_hospital_profile()
    return prof.get("accounting_regime") == AccountingRegime.TT24


def posting_frequency(profile: dict | None = None) -> str:
    prof = profile or hospital_profile.get_hospital_profile()
    return prof.get("wear_posting_frequency") or WearPostingFrequency.MONTHLY


def pause_when_out_of_service(profile: dict | None = None) -> bool:
    """OQ-E5-12 — tài sản Out of Service có dừng hao mòn không."""
    prof = profile or hospital_profile.get_hospital_profile()
    return bool(prof.get("pause_wear_when_out_of_service", True))


def effective_cutoff(cutoff: Any, frequency: str) -> date | None:
    """Mốc thực thi theo kỳ ghi sổ (BR-00-74).

    ``Tháng`` ⇒ giữ ``cutoff``. ``Năm`` ⇒ ngày 31/12 gần nhất ≤ ``cutoff`` (chạy vào ngày
    31/12 thì gồm cả năm đó) — mỗi năm một kỳ ghi sổ tháng 12.
    """
    d = getdate(cutoff)
    if frequency != WearPostingFrequency.YEARLY:
        return d
    year = d.year if (d.month, d.day) == (12, 31) else d.year - 1
    return date(year, 12, 31)


def period_label(cutoff: date, frequency: str) -> str:
    return str(cutoff.year) if frequency == WearPostingFrequency.YEARLY else cutoff.strftime("%Y-%m")


# ── Luật hao mòn ─────────────────────────────────────────────────────────────

def validate_wear_rate_rule(doc) -> None:
    """``validate`` của ``IMM Wear Rate Rule`` (BR-00-86): hợp đồng legal_config + số liệu."""
    doc.rule_code = (doc.rule_code or "").strip().upper()
    legal_config.validate_legal_config(doc, key_fields=VERSION_KEY)
    years = cint(doc.useful_life_years)
    if not flt(doc.annual_wear_rate) and years > 0:
        doc.annual_wear_rate = round(100.0 / years, 4)
    rate = flt(doc.annual_wear_rate)
    if years <= 0 or rate <= 0 or rate > 100:
        nthrow_in_hook(MSG.DEP_WEAR_RULE_INVALID, years=years, rate=rate)


def resolve_wear_rule(asset, on_date: Any = None, profile: dict | None = None) -> dict | None:
    """Luật còn hiệu lực ở ``on_date`` cho tài sản: trường trên tài sản → nhóm tài sản."""
    name = (asset.get("wear_rate_rule") or "").strip()
    if not name and asset.get("asset_category"):
        name = frappe.db.get_value(DT_CATEGORY, asset.get("asset_category"), "wear_rate_rule") or ""
    if not name:
        return None
    rule = WearRateRuleRepo.fetch(name)
    if not rule:
        return None
    regime = (profile or hospital_profile.get_hospital_profile()).get("accounting_regime")
    if rule.applies_to_regime and regime and rule.applies_to_regime != regime:
        return None
    on = getdate(on_date or getdate())
    if legal_config.is_effective(rule, on):
        return rule
    # Luật gán là một phiên bản ⇒ lấy phiên bản cùng loại tài sản còn hiệu lực ở ngày đó.
    for v in WearRateRuleRepo.versions_of(rule.asset_class_name, rule.applies_to_regime):
        if legal_config.is_effective(v, on):
            return v
    return None


def supersede_previous_version(doc) -> str | None:
    """Phiên bản mới (``effective_from`` sau) ⇒ đóng phiên bản đang mở ngày hôm trước.

    Trả mã phiên bản vừa đóng (để ghi vết) hoặc ``None``. Phiên bản cũ có ngày bắt đầu
    ≥ ngày của dòng mới thì không đụng — validate sẽ báo trùng khoảng hiệu lực.
    """
    if not doc.get("effective_from") or not doc.get("asset_class_name"):
        return None
    start = getdate(doc.effective_from)
    for v in WearRateRuleRepo.versions_of(doc.asset_class_name, doc.get("applies_to_regime")):
        if v.name == doc.get("name") or v.effective_to or getdate(v.effective_from) >= start:
            continue
        frappe.db.set_value(DT_RULE, v.name, "effective_to", add_days(start, -1))
        return v.name
    return None


def _with_versions(rows: list[dict]) -> list[dict]:
    """Gắn ``version_no`` / ``version_count`` theo nhóm (loại tài sản, chế độ kế toán)."""
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        groups.setdefault((r.get("asset_class_name"), r.get("applies_to_regime") or ""), []).append(r)
    for grp in groups.values():
        grp.sort(key=lambda r: getdate(r.get("effective_from")))
        for i, r in enumerate(grp, start=1):
            r["version_no"], r["version_count"] = i, len(grp)
    return rows


def start_date_for(asset) -> date | None:
    """BR-00-73 / OQ-E5-11: ngày đầu tháng có ngày nghiệm thu (→ đưa vào SD → mua)."""
    base = (asset.get("commissioning_date") or asset.get("in_service_date")
            or asset.get("purchase_date") or asset.get("depreciation_start_date"))
    return get_first_day(getdate(base)) if base else None


def apply_to_asset(asset, profile: dict | None = None) -> dict | None:
    """Gắn luật TT 141 vào tài sản (trong bộ nhớ). Trả luật hoặc ``None`` khi thiếu."""
    start = start_date_for(asset)
    rule = resolve_wear_rule(asset, start, profile)
    if not rule:
        return None
    years = cint(rule.useful_life_years)
    asset.wear_rate_rule = rule.name
    asset.annual_wear_rate = flt(rule.annual_wear_rate) or round(100.0 / years, 4)
    asset.useful_life_years = years
    asset.total_depreciation_months = years * 12
    asset.residual_value = 0  # OQ-E5-13
    asset.depreciation_method = STRAIGHT_LINE
    asset.depreciation_frequency = "Monthly"
    if start:
        asset.depreciation_start_date = start
    return rule


def monthly_amounts(base: float, gross: float, annual_rate: float, max_periods: int) -> list[float]:
    """Hao mòn tháng = nguyên giá × tỷ lệ năm / 12; kỳ cuối lấy phần còn lại (≤ ``base``)."""
    base = round(flt(base), 2)
    per = round(flt(gross) * flt(annual_rate) / 1200.0, 2)
    if base <= 0 or per <= 0:
        return []
    amounts: list[float] = []
    acc = 0.0
    while round(base - acc, 2) > 0 and len(amounts) < max_periods:
        amt = min(per, round(base - acc, 2))
        if len(amounts) == max_periods - 1:
            amt = round(base - acc, 2)
        amounts.append(amt)
        acc = round(acc + amt, 2)
    return amounts


# ── Đổi luật hao mòn (BR-00-76) ─────────────────────────────────────────────

def change_asset_wear_rule(asset: str, wear_rate_rule: str, reason: str = "") -> dict:
    """Đổi luật của 1 tài sản: giữ kỳ ``Executed``, sinh lại kỳ ``Pending``, audit có lý do."""
    rbac.require("accounting.configure")
    # §11.1: chặn khi Hồ sơ bệnh viện chưa đủ (loại hình, chế độ kế toán, cơ quan chủ quản).
    hospital_profile.require_complete_profile()
    if not frappe.db.exists(DT_ASSET, asset):
        nthrow(MSG.COST_ASSET_NOT_FOUND, asset=asset)
    rule = WearRateRuleRepo.fetch(wear_rate_rule)
    if not rule:
        nthrow(MSG.DEP_WEAR_RULE_NOT_FOUND, rule=wear_rate_rule)
    doc = frappe.get_doc(DT_ASSET, asset)
    executed = [r for r in doc.depreciation_schedule if r.status == "Executed"]
    if executed and not (reason or "").strip():
        nthrow(MSG.DEP_WEAR_REASON_REQUIRED)
    old_rule = doc.get("wear_rate_rule") or ""

    years = cint(rule.useful_life_years)
    rate = flt(rule.annual_wear_rate) or round(100.0 / years, 4)
    gross = flt(doc.gross_purchase_amount)
    acc = round(sum(flt(r.depreciation_amount) for r in executed), 2)
    keep = [r for r in doc.depreciation_schedule if r.status != "Pending"]
    remaining_periods = max(years * 12 - len(executed), 1)
    amounts = monthly_amounts(gross - acc, gross, rate, remaining_periods)

    start = start_date_for(doc)
    last_exec = max((getdate(r.scheduled_date) for r in executed), default=None)
    first = add_days(last_exec, 1) if last_exec else start
    doc.set("depreciation_schedule", keep)
    running = acc
    n0 = max((cint(r.period_number) for r in keep), default=0)
    for i, amt in enumerate(amounts):
        running = round(running + amt, 2)
        doc.append("depreciation_schedule", {
            "period_number": n0 + i + 1,
            "scheduled_date": add_days(add_months(first, i + 1), -1),
            "depreciation_amount": amt,
            "accumulated_amount": running,
            "remaining_value": max(round(gross - running, 2), 0),
            "status": "Pending",
        })
    doc.wear_rate_rule = rule.name
    doc.annual_wear_rate = rate
    doc.useful_life_years = years
    doc.total_depreciation_months = years * 12
    doc.residual_value = 0
    doc.flags.ignore_links = True
    doc.flags.ignore_mandatory = True
    doc.save(ignore_permissions=True)

    summary = (f"Đổi luật hao mòn {old_rule or '(chưa có)'} → {rule.name} "
               f"({years} năm, {rate:g}%/năm); giữ {len(executed)} kỳ đã ghi, sinh lại "
               f"{len(amounts)} kỳ. Lý do: {reason or '(không có kỳ đã ghi)'}")
    from assetcore.utils.lifecycle import create_lifecycle_event, log_audit_event
    log_audit_event(asset=asset, event_type="wear_rule_changed", ref_doctype=DT_RULE,
                    ref_name=rule.name, change_summary=summary)
    try:
        create_lifecycle_event(asset=asset, event_type="wear_rule_changed",
                               actor=frappe.session.user, from_status="", to_status="",
                               root_doctype=DT_RULE, root_record=rule.name, notes=summary)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1-E5 wear_rule_changed ALE {asset}")
    return {"asset": asset, "wear_rate_rule": rule.name, "regenerated_periods": len(amounts),
            "kept_executed": len(executed)}


# ── Danh mục luật (API F-05) ─────────────────────────────────────────────────

_RULE_FIELDS = ["name", "rule_code", "asset_class_name", "applies_to_regime",
                "useful_life_years", "annual_wear_rate", "legal_reference", "effective_from",
                "effective_to", "description"]


def list_wear_rate_rules(include_expired: bool = False) -> dict:
    rbac.require("asset.read")
    rows = frappe.get_all(DT_RULE, fields=_RULE_FIELDS,
                          order_by="asset_class_name asc, effective_from desc")
    today = getdate()
    for r in rows:
        r["is_effective"] = legal_config.is_effective(r, today)
        r["category_count"] = frappe.db.count(DT_CATEGORY, {"wear_rate_rule": r.name})
    rows = _with_versions(rows)
    if not include_expired:
        rows = [r for r in rows if r["is_effective"] or getdate(r.effective_from) > today]
    missing_total, missing = WearRateRuleRepo.categories_without_rule()
    return {"rows": rows, "can_configure": rbac.can("accounting.configure"),
            "regime": hospital_profile.get_hospital_profile().get("accounting_regime"),
            "applies": is_tt141_regime(),
            "unconfigured_category_count": missing_total,
            "unconfigured_categories": missing}


def save_wear_rate_rule(payload: dict) -> dict:
    rbac.require("accounting.configure")
    # §11.1: chặn khi Hồ sơ bệnh viện chưa đủ (loại hình, chế độ kế toán, cơ quan chủ quản).
    hospital_profile.require_complete_profile()
    allowed = ("rule_code", "asset_class_name", "applies_to_regime", "useful_life_years",
               "annual_wear_rate", "legal_reference", "effective_from", "effective_to",
               "description")
    data = {k: payload.get(k) for k in allowed if k in payload}
    name = payload.get("name")
    if name and frappe.db.exists(DT_RULE, name):
        doc = frappe.get_doc(DT_RULE, name)
        data.pop("rule_code", None)
        doc.update(data)
        doc.save()
    else:
        doc = frappe.get_doc({"doctype": DT_RULE, **data})
        closed = supersede_previous_version(doc)
        doc.insert()
        if closed:
            _log_rule_event(doc.name, f"Phiên bản mới {doc.rule_code} thay {closed} từ "
                                      f"{getdate(doc.effective_from).strftime('%d/%m/%Y')}")
    cats = payload.get("categories")
    if isinstance(cats, list):
        for c in cats:
            if frappe.db.exists(DT_CATEGORY, c):
                frappe.db.set_value(DT_CATEGORY, c, "wear_rate_rule", doc.name)
    _log_rule_event(doc.name, f"Luật hao mòn {doc.rule_code}: {doc.useful_life_years} năm, "
                              f"{flt(doc.annual_wear_rate):g}%/năm, căn cứ {doc.legal_reference}")
    return {k: doc.get(k) for k in _RULE_FIELDS}


def _log_rule_event(rule: str, summary: str) -> None:
    from assetcore.utils.lifecycle import log_audit_event
    log_audit_event(asset="", event_type="legal_parameter_changed", ref_doctype=DT_RULE,
                    ref_name=rule, change_summary=summary)
