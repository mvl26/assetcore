# Copyright (c) 2026, AssetCore Team
"""IMM-00 / P1-E5 §11.2 — Adapter kế toán ERPNext TUỲ CHỌN (D1, ADR-IMM00-E5-03).

AssetCore vẫn tự tính hao mòn; mọi phát sinh có giá trị ghi một dòng hàng đợi
``IMM Accounting Posting`` (idempotent theo loại + nguồn + kỳ). Worker đọc hàng đợi,
tạo ``Journal Entry`` **Draft** trên ERPNext để kế toán soát và submit.

Chỉ bật khi đủ điều kiện (BR-00-78): ERPNext có cài, hồ sơ bệnh viện có ``company`` và
Company tồn tại, ``erpnext_posting_enabled = 1``; mỗi bút toán còn cần
``IMM Accounting Mapping`` khớp nhóm tài sản (+ nguồn vốn). Thiếu ⇒ posting ``Skipped``
kèm lý do, nghiệp vụ thiết bị vẫn hoàn tất. KHÔNG import ``erpnext`` ở cấp module;
mọi lỗi adapter bắt lại, ghi ``Failed`` + ``log_error``, không raise vào giao dịch.

Quy tắc: BR-00-78…84. Spec: docs/imm-00/04 §P1-E5.3.
"""
from __future__ import annotations

from typing import Any

import frappe
from frappe.utils import cint, flt, get_last_day, getdate, nowdate

from assetcore.repositories.finance_repo import (
    DT_MAPPING,
    DT_POSTING,
    AccountingMappingRepo,
    AccountingPostingRepo,
    DepreciationRepo,
)
from assetcore.services import hospital_profile
from assetcore.services.shared import rbac
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook

DT_ASSET = "AC Asset"
DT_PROFILE = "IMM Hospital Profile"
DT_JE = "Journal Entry"
DT_DECOM = "Asset Decommission"
DT_LOSS = "IMM Asset Loss Case"
#: Chứng từ ghi giảm (§11.2c) → trường ngày ghi giảm dùng làm ngày hạch toán.
DECREASE_SOURCES: dict[str, str] = {DT_DECOM: "writeoff_date", DT_LOSS: "book_writeoff_date"}
#: ``Asset Decommission.proceeds_handling`` → TK ánh xạ bên Có của bút toán thu thanh lý.
PROCEEDS_CREDIT_FIELD: dict[str, str] = {
    "Nộp NSNN": "proceeds_payable_account",
    "Bổ sung quỹ phát triển hoạt động sự nghiệp": "disposal_income_account",
}
FUNDING_DIMENSION_LABEL = "Nguồn kinh phí"
OWNERSHIP_HOSPITAL = "Sở hữu của bệnh viện"
#: Custom field liên kết ngược JE → chứng từ AssetCore (OQ-E5-18).
REF_FIELDS = ("assetcore_ref_doctype", "assetcore_ref_name")


class PostingStatus:
    PENDING = "Pending"
    DRAFTED = "Drafted"
    SUBMITTED = "Submitted"
    CANCELLED = "Cancelled"
    SKIPPED = "Skipped"
    FAILED = "Failed"
    RETRYABLE = (SKIPPED, FAILED)


class PostingEvent:
    INCREASE = "Ghi tăng"
    WEAR = "Hao mòn"
    DECREASE = "Ghi giảm"
    PROCEEDS = "Thu thanh lý"
    STOCKTAKE = "Điều chỉnh kiểm kê"


# ── Điều kiện bật (BR-00-78) ─────────────────────────────────────────────────

def erpnext_installed() -> bool:
    return "erpnext" in frappe.get_installed_apps()


def is_enabled(profile: dict | None = None) -> tuple[bool, str]:
    """(bật?, lý do khi tắt) — 3 điều kiện cấp hệ thống; ánh xạ xét theo từng bút toán."""
    if not erpnext_installed():
        return False, "ERPNext chưa cài"
    prof = profile or hospital_profile.get_hospital_profile()
    company = prof.get("company")
    if not company:
        return False, "Hồ sơ bệnh viện chưa khai báo company"
    if not frappe.db.exists("Company", company):
        return False, f"Company «{company}» không tồn tại trên ERPNext"
    if not prof.get("erpnext_posting_enabled"):
        return False, "Hồ sơ bệnh viện chưa bật bút toán sang ERPNext"
    return True, ""


def get_status() -> dict:
    """F-07 — trạng thái adapter cho FE (dải trạng thái + ẩn/hiện menu)."""
    rbac.require("accounting.read")
    prof = hospital_profile.get_hospital_profile()
    enabled, reason = is_enabled(prof)
    return {"enabled": enabled, "reason": reason or None, "company": prof.get("company"),
            "erpnext_installed": erpnext_installed(),
            "mapping_count": frappe.db.count(DT_MAPPING, {"is_active": 1}),
            "can_configure": rbac.can("accounting.configure")}


# ── Ánh xạ ───────────────────────────────────────────────────────────────────

ACCOUNT_FIELDS = ("asset_account", "accumulated_wear_account", "wear_expense_account",
                  "offset_account_on_increase", "donation_offset_account",
                  "disposal_loss_account", "disposal_income_account", "proceeds_payable_account",
                  "proceeds_receivable_account", "surplus_offset_account")
#: Nhãn tiếng Việt (thông báo "thiếu TK" cho kế toán — không lộ fieldname).
ACCOUNT_LABELS: dict[str, str] = {
    "asset_account": "TK nguyên giá", "accumulated_wear_account": "TK hao mòn luỹ kế",
    "wear_expense_account": "TK chi phí hao mòn",
    "offset_account_on_increase": "TK đối ứng khi ghi tăng",
    "donation_offset_account": "TK đối ứng nguồn tài trợ",
    "disposal_loss_account": "TK chi phí thanh lý", "disposal_income_account": "TK thu thanh lý",
    "proceeds_payable_account": "TK phải nộp tiền thu thanh lý",
    "proceeds_receivable_account": "TK tiền / phải thu tiền thanh lý",
    "surplus_offset_account": "TK đối ứng tài sản thừa khi kiểm kê",
    "proceeds_handling": "cách xử lý tiền thu (hồ sơ chọn «Khác theo quyết định» — "
                         "kế toán hạch toán tay)",
}


def validate_mapping(doc) -> None:
    """``validate`` của ``IMM Accounting Mapping``: cắt khoảng trắng; ERPNext có cài thì
    kiểm Company/Account tồn tại (OQ-E5-17)."""
    doc.company = (doc.company or "").strip()
    if not doc.company or not doc.asset_category:
        nthrow_in_hook(MSG.ACC_MAPPING_REQUIRED)
    for f in ACCOUNT_FIELDS:
        doc.set(f, (doc.get(f) or "").strip() or None)
    errors = account_errors(doc)
    if errors:
        doc.flags.account_errors = errors


def account_errors(doc) -> list[dict]:
    """TK khai báo nhưng không có trên ERPNext (khi ERPNext có cài)."""
    if not erpnext_installed():
        return []
    out = []
    if doc.get("company") and not frappe.db.exists("Company", doc.get("company")):
        out.append({"field": "company", "value": doc.get("company")})
    for f in ACCOUNT_FIELDS:
        v = doc.get(f)
        if v and not frappe.db.exists("Account", {"name": v, "company": doc.get("company")}):
            out.append({"field": f, "value": v})
    return out


def resolve_mapping(mappings: list[dict], asset_category: str | None,
                    funding_source: str | None) -> dict | None:
    """Ưu tiên dòng khớp cả nguồn vốn; sau đó dòng nguồn vốn trống (mọi nguồn)."""
    exact = [m for m in mappings if m.get("asset_category") == asset_category
             and (m.get("funding_source") or "") == (funding_source or "")]
    if exact:
        return exact[0]
    generic = [m for m in mappings if m.get("asset_category") == asset_category
               and not m.get("funding_source")]
    return generic[0] if generic else None


# ── Hàng đợi ─────────────────────────────────────────────────────────────────

def enqueue_posting(event_type: str, source_doctype: str, source_name: str, amount: float,
                    *, period: str | None = None) -> str | None:
    """Ghi 1 dòng hàng đợi (idempotent). Adapter tắt ⇒ ghi ``Skipped`` để giữ lịch sử."""
    if not flt(amount):
        return None
    asset = _source_asset(source_doctype, source_name)
    if asset and _is_third_party(asset):
        return None  # BR-00-81
    existing = AccountingPostingRepo.find_key(event_type, source_doctype, source_name, period)
    if existing:
        return existing
    prof = hospital_profile.get_hospital_profile()
    enabled, reason = is_enabled(prof)
    doc = frappe.get_doc({
        "doctype": DT_POSTING, "event_type": event_type, "source_doctype": source_doctype,
        "source_name": source_name, "period": period or "", "amount": round(flt(amount), 2),
        "company": prof.get("company") or "",
        "status": PostingStatus.PENDING if enabled else PostingStatus.SKIPPED,
        "message": "" if enabled else reason,
    })
    doc.insert(ignore_permissions=True)
    if not enabled:
        _audit(doc, "accounting_posting_skipped", reason)
    return doc.name


def enqueue_wear_posting(period: str, cutoff: Any) -> str | None:
    """Bút toán hao mòn kỳ (OQ-E5-19: một JE/kỳ/company), số = hao mòn đã thực thi chưa
    gắn JE tới ``cutoff`` (BR-00-83)."""
    rows = DepreciationRepo.unjournaled_until(getdate(cutoff))
    amount = round(sum(flt(r.amount) for r in rows), 2)
    return enqueue_posting(PostingEvent.WEAR, DT_PROFILE, DT_PROFILE, amount, period=period)


def previous_wear_draft_count() -> int:
    """BR-00-82: số bút toán hao mòn còn ``Drafted`` (JE chưa submit) — chỉ khi bật."""
    enabled, _ = is_enabled()
    if not enabled:
        return 0
    sync_journal_status()
    company = hospital_profile.get_hospital_profile().get("company")
    return len(AccountingPostingRepo.drafted_wear(company))


def process_pending(limit: int = 200) -> dict:
    """Worker (cron 15 phút): tạo JE Draft cho các posting ``Pending``."""
    return _process_names(AccountingPostingRepo.pending(cint(limit) or 200))


def _claim(name: str) -> bool:
    """Khoá dòng posting tới lúc commit; chỉ xử lý khi vẫn ``Pending``.

    Worker cron và «Thử lại» chạy cùng lúc ⇒ bên tới sau chờ khoá, thấy trạng thái đã
    đổi thì bỏ qua — không tạo hai Journal Entry cho cùng một phát sinh.
    """
    row = frappe.db.sql(f"SELECT status, journal_entry FROM `tab{DT_POSTING}` "
                        "WHERE name = %s FOR UPDATE", (name,), as_dict=True)
    if not row or row[0].status != PostingStatus.PENDING:
        return False
    je = row[0].journal_entry
    return not (je and frappe.db.exists(DT_JE, {"name": je, "docstatus": ("<", 2)}))


def _process_names(names: list[str]) -> dict:
    enabled, reason = is_enabled()
    stats = {"drafted": 0, "skipped": 0, "failed": 0}
    for name in names:
        if not _claim(name):
            frappe.db.commit()   # nhả khoá
            continue
        doc = frappe.get_doc(DT_POSTING, name)
        if not enabled:
            _finish(doc, PostingStatus.SKIPPED, reason)
            stats["skipped"] += 1
            frappe.db.commit()
            continue
        try:
            status = _process(doc)
        except Exception:
            frappe.db.rollback()
            frappe.log_error(frappe.get_traceback(), f"P1-E5 accounting posting {name}")
            doc.reload()
            status = PostingStatus.FAILED
            _finish(doc, status, "Lỗi khi tạo Journal Entry — xem Error Log")
        stats[{"Drafted": "drafted", "Skipped": "skipped"}.get(status, "failed")] += 1
        frappe.db.commit()
    return stats


def _process(doc) -> str:
    company = doc.company or hospital_profile.get_hospital_profile().get("company")
    mappings = AccountingMappingRepo.active(company)
    if doc.event_type == PostingEvent.INCREASE and doc.source_doctype == DT_ASSET:
        asset = frappe.db.get_value(DT_ASSET, doc.source_name,
                                    ["name", "asset_category", "department", "asset_origin",
                                     "funding_source", "commissioning_date"], as_dict=True)
        mapping = asset and resolve_mapping(mappings, asset.asset_category, asset.funding_source)
        if not mapping:
            return _skip_unmapped(doc, [asset.asset_category if asset else doc.source_name])
        lines = build_increase_lines(mapping, flt(doc.amount), _cost_center(asset.department, company),
                                     asset.funding_source, asset.asset_origin)
        je = _make_je(company, asset.commissioning_date or nowdate(), lines, doc,
                      f"AssetCore — Ghi tăng tài sản {asset.name}")
        _finish(doc, PostingStatus.DRAFTED, "", je)
        return PostingStatus.DRAFTED
    if doc.event_type == PostingEvent.WEAR:
        end = _period_end(doc.period)
        rows = DepreciationRepo.unjournaled_until(end)
        total = round(sum(flt(r.amount) for r in rows), 2)
        if round(total - flt(doc.amount), 2) != 0:
            _finish(doc, PostingStatus.FAILED,
                    f"Lệch số: AssetCore {flt(doc.amount):,.0f} ≠ dòng hao mòn {total:,.0f} (BR-00-83)")
            return PostingStatus.FAILED
        cc = {d: _cost_center(d, company) for d in {r.department for r in rows}}
        lines, unmapped = build_wear_lines(rows, mappings, cc)
        if unmapped:
            return _skip_unmapped(doc, sorted(unmapped))
        if round(sum(flt(x["debit"]) for x in lines) - total, 2) != 0:
            _finish(doc, PostingStatus.FAILED, "Tổng bút toán ≠ tổng hao mòn kỳ (BR-00-83)")
            return PostingStatus.FAILED
        je = _make_je(company, end, lines, doc, f"AssetCore — Hao mòn kỳ {doc.period}")
        for r in rows:
            frappe.db.set_value("AC Asset Depreciation Schedule", r.name, "journal_entry", je,
                                update_modified=False)
        _finish(doc, PostingStatus.DRAFTED, "", je)
        return PostingStatus.DRAFTED
    if doc.event_type == PostingEvent.STOCKTAKE and doc.source_doctype == DT_ASSET:
        return _process_surplus(doc, company, mappings)
    if doc.event_type in (PostingEvent.DECREASE, PostingEvent.STOCKTAKE) \
            and doc.source_doctype in DECREASE_SOURCES:
        return _process_decrease(doc, company, mappings)
    if doc.event_type == PostingEvent.PROCEEDS and doc.source_doctype == DT_DECOM:
        return _process_proceeds(doc, company, mappings)
    _finish(doc, PostingStatus.SKIPPED, f"Chưa hỗ trợ loại phát sinh «{doc.event_type}»")
    return PostingStatus.SKIPPED


def _source_context(doc, company: str, mappings: list[dict]):
    """Tài sản của chứng từ nguồn + ánh xạ TK + Cost Center (``None`` nếu không có)."""
    asset_name = _source_asset(doc.source_doctype, doc.source_name)
    asset = asset_name and frappe.db.get_value(
        DT_ASSET, asset_name, ["name", "asset_category", "department", "funding_source",
                               "gross_purchase_amount", "accumulated_depreciation"], as_dict=True)
    if not asset:
        return None, None, None
    mapping = resolve_mapping(mappings, asset.asset_category, asset.funding_source)
    return asset, mapping, _cost_center(asset.department, company)


def _process_decrease(doc, company: str, mappings: list[dict]) -> str:
    """§11.2c ghi giảm (thanh lý, tiêu hủy, mất): số = nguyên giá trên sổ AssetCore."""
    asset, mapping, cc = _source_context(doc, company, mappings)
    if not asset:
        _finish(doc, PostingStatus.FAILED, f"Không tìm thấy tài sản của {doc.source_name}")
        return PostingStatus.FAILED
    if not mapping:
        return _skip_unmapped(doc, [asset.asset_category])
    gross = round(flt(asset.gross_purchase_amount), 2)
    if round(gross - flt(doc.amount), 2) != 0:
        _finish(doc, PostingStatus.FAILED,
                f"Lệch số: hàng đợi {flt(doc.amount):,.0f} ≠ nguyên giá trên sổ {gross:,.0f}")
        return PostingStatus.FAILED
    lines, missing = build_decrease_lines(mapping, gross, flt(asset.accumulated_depreciation),
                                          cc, asset.funding_source)
    if missing:
        return _skip_missing_accounts(doc, missing)
    date_field = DECREASE_SOURCES[doc.source_doctype]
    posting_date = frappe.db.get_value(doc.source_doctype, doc.source_name, date_field)
    je = _make_je(company, posting_date or nowdate(), lines, doc,
                  f"AssetCore — {doc.event_type} tài sản {asset.name} ({doc.source_name})")
    _finish(doc, PostingStatus.DRAFTED, "", je)
    return PostingStatus.DRAFTED


def _process_surplus(doc, company: str, mappings: list[dict]) -> str:
    """E3 ghi tăng tài sản phát hiện thừa: Nợ TK nguyên giá / Có TK đối ứng tài sản thừa.

    Số = nguyên giá đang ghi trên tài sản (kế toán đã duyệt dòng kiểm kê); lệch với hàng
    đợi ⇒ ``Failed``. TK đối ứng chỉ lấy từ ánh xạ — thiếu ⇒ ``Skipped`` + báo kế toán.
    """
    asset, mapping, cc = _source_context(doc, company, mappings)
    if not asset:
        _finish(doc, PostingStatus.FAILED, f"Không tìm thấy tài sản {doc.source_name}")
        return PostingStatus.FAILED
    if not mapping:
        return _skip_unmapped(doc, [asset.asset_category])
    gross = round(flt(asset.gross_purchase_amount), 2)
    if round(gross - flt(doc.amount), 2) != 0:
        _finish(doc, PostingStatus.FAILED,
                f"Lệch số: hàng đợi {flt(doc.amount):,.0f} ≠ nguyên giá trên sổ {gross:,.0f}")
        return PostingStatus.FAILED
    lines, missing = build_surplus_lines(mapping, gross, cc, asset.funding_source)
    if missing:
        return _skip_missing_accounts(doc, missing)
    je = _make_je(company, getdate(doc.creation) if doc.get("creation") else nowdate(), lines,
                  doc, f"AssetCore — Ghi tăng tài sản thừa khi kiểm kê {asset.name}")
    _finish(doc, PostingStatus.DRAFTED, "", je)
    return PostingStatus.DRAFTED


def _process_proceeds(doc, company: str, mappings: list[dict]) -> str:
    """§11.2c thu thanh lý: TK đối ứng theo ``proceeds_handling`` của hồ sơ."""
    asset, mapping, cc = _source_context(doc, company, mappings)
    if not asset:
        _finish(doc, PostingStatus.FAILED, f"Không tìm thấy tài sản của {doc.source_name}")
        return PostingStatus.FAILED
    if not mapping:
        return _skip_unmapped(doc, [asset.asset_category])
    src = frappe.db.get_value(DT_DECOM, doc.source_name, ["proceeds_handling", "writeoff_date"],
                              as_dict=True) or {}
    lines, missing = build_proceeds_lines(mapping, flt(doc.amount), src.get("proceeds_handling"),
                                          cc, asset.funding_source)
    if missing:
        return _skip_missing_accounts(doc, missing)
    je = _make_je(company, src.get("writeoff_date") or nowdate(), lines, doc,
                  f"AssetCore — Thu thanh lý tài sản {asset.name} ({doc.source_name})")
    _finish(doc, PostingStatus.DRAFTED, "", je)
    return PostingStatus.DRAFTED


def build_increase_lines(mapping: dict, amount: float, cost_center: str | None,
                         funding_source: str | None, asset_origin: str | None = None) -> list[dict]:
    """Nợ TK nguyên giá / Có TK đối ứng (tài trợ ⇒ TK nguồn tài trợ) — thuần, không DB."""
    offset = mapping.get("offset_account_on_increase")
    if asset_origin == "Tài trợ, viện trợ, tặng cho" and mapping.get("donation_offset_account"):
        offset = mapping.get("donation_offset_account")
    amt = round(flt(amount), 2)
    return [
        {"account": mapping.get("asset_account"), "debit": amt, "credit": 0,
         "cost_center": cost_center, "funding_source": funding_source},
        {"account": offset, "debit": 0, "credit": amt,
         "cost_center": cost_center, "funding_source": funding_source},
    ]


def build_surplus_lines(mapping: dict, amount: float, cost_center: str | None,
                        funding_source: str | None) -> tuple[list[dict], list[str]]:
    """Tài sản thừa khi kiểm kê — Nợ TK nguyên giá / Có TK đối ứng tài sản thừa.

    Trả (dòng JE, trường TK ánh xạ còn thiếu). Không dùng TK đối ứng ghi tăng thông thường
    thay thế: hạch toán tài sản thừa do kế toán khai báo. Thuần, không DB.
    """
    missing = [f for f in ("asset_account", "surplus_offset_account") if not mapping.get(f)]
    if missing:
        return [], missing
    amt = round(flt(amount), 2)
    base = {"cost_center": cost_center, "funding_source": funding_source}
    return [
        {"account": mapping["asset_account"], "debit": amt, "credit": 0, **base},
        {"account": mapping["surplus_offset_account"], "debit": 0, "credit": amt, **base},
    ], []


def build_wear_lines(rows: list[dict], mappings: list[dict],
                     cost_centers: dict[str, str | None]) -> tuple[list[dict], set[str]]:
    """Gộp hao mòn theo (TK chi phí, TK hao mòn, Cost Center, nguồn vốn) — OQ-E5-19.

    Trả (dòng JE, tập nhóm tài sản chưa có ánh xạ). Thuần, không DB.
    """
    groups: dict[tuple, float] = {}
    unmapped: set[str] = set()
    for r in rows:
        m = resolve_mapping(mappings, r.get("asset_category"), r.get("funding_source"))
        if not m:
            unmapped.add(r.get("asset_category") or "")
            continue
        key = (m.get("wear_expense_account"), m.get("accumulated_wear_account"),
               cost_centers.get(r.get("department") or ""), r.get("funding_source") or "")
        groups[key] = round(groups.get(key, 0) + flt(r.get("amount")), 2)
    lines: list[dict] = []
    for (exp, acc, cc, fs), amt in sorted(groups.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        lines.append({"account": exp, "debit": amt, "credit": 0, "cost_center": cc, "funding_source": fs})
        lines.append({"account": acc, "debit": 0, "credit": amt, "cost_center": cc, "funding_source": fs})
    return lines, unmapped


def build_decrease_lines(mapping: dict, gross: float, accumulated: float,
                         cost_center: str | None,
                         funding_source: str | None) -> tuple[list[dict], list[str]]:
    """§11.2c ghi giảm — Nợ TK hao mòn luỹ kế, Nợ TK chi phí thanh lý (phần còn lại) /
    Có TK nguyên giá. Trả (dòng JE, trường TK ánh xạ còn thiếu). Thuần, không DB."""
    gross = round(flt(gross), 2)
    wear = round(min(max(flt(accumulated), 0), gross), 2)
    residual = round(gross - wear, 2)
    need = ["asset_account"]
    if wear:
        need.append("accumulated_wear_account")
    if residual:
        need.append("disposal_loss_account")
    missing = [f for f in need if not mapping.get(f)]
    if missing:
        return [], missing
    base = {"cost_center": cost_center, "funding_source": funding_source}
    lines = []
    if wear:
        lines.append({"account": mapping["accumulated_wear_account"], "debit": wear,
                      "credit": 0, **base})
    if residual:
        lines.append({"account": mapping["disposal_loss_account"], "debit": residual,
                      "credit": 0, **base})
    lines.append({"account": mapping["asset_account"], "debit": 0, "credit": gross, **base})
    return lines, []


def build_proceeds_lines(mapping: dict, amount: float, handling: str | None,
                         cost_center: str | None,
                         funding_source: str | None) -> tuple[list[dict], list[str]]:
    """§11.2c thu thanh lý — Nợ TK tiền/phải thu / Có TK phải nộp NSNN (``Nộp NSNN``) hoặc
    TK thu thanh lý (bổ sung quỹ). ``Khác theo quyết định`` không suy được TK đối ứng ⇒
    trả thiếu ``proceeds_handling`` để kế toán hạch toán tay. Thuần, không DB."""
    credit_field = PROCEEDS_CREDIT_FIELD.get(handling or "")
    need = ["proceeds_receivable_account"]
    if credit_field:
        need.append(credit_field)
    missing = [f for f in need if not mapping.get(f)]
    if not credit_field:
        missing.append("proceeds_handling")
    if missing:
        return [], missing
    amt = round(flt(amount), 2)
    base = {"cost_center": cost_center, "funding_source": funding_source}
    return [
        {"account": mapping["proceeds_receivable_account"], "debit": amt, "credit": 0, **base},
        {"account": mapping[credit_field], "debit": 0, "credit": amt, **base},
    ], []


def _make_je(company: str, posting_date: Any, lines: list[dict], posting, remark: str) -> str:
    dim_field = _funding_dimension_field()
    accounts = []
    for x in lines:
        row = {"account": x["account"], "debit_in_account_currency": x["debit"],
               "credit_in_account_currency": x["credit"]}
        if x.get("cost_center"):
            row["cost_center"] = x["cost_center"]
        if dim_field and x.get("funding_source"):
            row[dim_field] = x["funding_source"]
        accounts.append(row)
    je = frappe.get_doc({
        "doctype": DT_JE, "voucher_type": "Journal Entry", "company": company,
        "posting_date": getdate(posting_date), "user_remark": remark, "accounts": accounts,
        "assetcore_ref_doctype": posting.source_doctype, "assetcore_ref_name": posting.source_name,
    })
    je.flags.ignore_permissions = True
    je.insert()  # luôn Draft (BR-00-79) — kế toán submit trên ERPNext
    return je.name


def _skip_unmapped(doc, categories: list[str]) -> str:
    reason = "Chưa khai báo ánh xạ tài khoản cho nhóm tài sản: " + ", ".join(c for c in categories if c)
    _finish(doc, PostingStatus.SKIPPED, reason)
    _notify_accountant(f"Bút toán {doc.event_type} bị bỏ qua", reason)
    return PostingStatus.SKIPPED


def _skip_missing_accounts(doc, fields: list[str]) -> str:
    """Ánh xạ có nhưng thiếu TK cho loại bút toán này ⇒ ``Skipped`` + báo kế toán."""
    labels = [ACCOUNT_LABELS.get(f, f) for f in fields]
    reason = "Chưa đủ thông tin để lập bút toán: " + ", ".join(labels)
    _finish(doc, PostingStatus.SKIPPED, reason)
    _notify_accountant(f"Bút toán {doc.event_type} bị bỏ qua", reason)
    return PostingStatus.SKIPPED


def _finish(doc, status: str, message: str, journal_entry: str | None = None) -> None:
    patch = {"status": status, "message": message, "attempts": cint(doc.attempts) + 1}
    if journal_entry:
        patch["journal_entry"] = journal_entry
    frappe.db.set_value(DT_POSTING, doc.name, patch)
    doc.update(patch)
    summary = message or journal_entry or ""
    # event_type viết LITERAL từng nhánh — guard test_audit_event_type_options đối chiếu tĩnh.
    if status == PostingStatus.DRAFTED:
        _audit(doc, "accounting_posting_drafted", summary)
    elif status == PostingStatus.SKIPPED:
        _audit(doc, "accounting_posting_skipped", summary)
    elif status == PostingStatus.FAILED:
        _audit(doc, "accounting_posting_failed", summary)
    elif status == PostingStatus.CANCELLED:
        _audit(doc, "accounting_posting_cancelled", summary)


def _audit(doc, event_type: str, summary: str) -> None:
    from assetcore.utils.lifecycle import log_audit_event
    asset = _source_asset(doc.source_doctype, doc.source_name) or ""
    try:
        log_audit_event(asset=asset, event_type=event_type, ref_doctype=DT_POSTING,
                        ref_name=doc.name,
                        change_summary=f"{doc.event_type} {flt(doc.amount):,.0f} VND"
                                       f"{' kỳ ' + doc.period if doc.period else ''}: {summary}")
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1-E5 accounting audit {doc.name}")


def _notify_accountant(subject: str, message: str) -> None:
    try:
        from assetcore.services import notifications
        from assetcore.services.shared.ac_users import ac_user_names
        users = sorted(ac_user_names(role="Asset Accountant"))
        if users:
            notifications._dispatch(users, subject, message, frappe.get_single(DT_PROFILE))
    except Exception:
        frappe.log_error(frappe.get_traceback(), "P1-E5 notify accountant")


def _cost_center(department: str | None, company: str) -> str | None:
    cc = department and frappe.db.get_value("AC Department", department, "cost_center")
    if cc:
        return cc
    try:
        return frappe.get_cached_value("Company", company, "cost_center")
    except Exception:
        return None


def _funding_dimension_field() -> str | None:
    """Fieldname của Accounting Dimension «Nguồn kinh phí» trên ERPNext (nếu kế toán đã tạo)."""
    if not frappe.db.exists("DocType", "Accounting Dimension"):
        return None
    return frappe.db.get_value("Accounting Dimension", {"label": FUNDING_DIMENSION_LABEL},
                               "fieldname") or None


def _period_end(period: str | None):
    p = (period or "").strip()
    if len(p) == 4:
        return getdate(f"{p}-12-31")
    if len(p) == 7:
        return get_last_day(getdate(f"{p}-01"))
    return getdate(nowdate())


def _source_asset(source_doctype: str, source_name: str) -> str | None:
    """Tài sản của chứng từ nguồn: chính nó (AC Asset) hoặc trường ``asset`` (E3/E4)."""
    if source_doctype == DT_ASSET:
        return source_name
    if source_doctype in DECREASE_SOURCES:
        return frappe.db.get_value(source_doctype, source_name, "asset")
    return None


def _is_third_party(asset: str) -> bool:
    from assetcore.services.imm03_placed import is_third_party
    return is_third_party(asset)


# ── Cancel, đồng bộ trạng thái JE ────────────────────────────────────────────

def on_source_cancel(source_doctype: str, source_name: str) -> int:
    """BR-00-80: chứng từ AssetCore bị cancel ⇒ JE Draft xoá / đã submit thì cancel."""
    n = 0
    for p in AccountingPostingRepo.for_source(source_doctype, source_name):
        if p.status == PostingStatus.CANCELLED:
            continue
        try:
            if p.journal_entry and erpnext_installed() and frappe.db.exists(DT_JE, p.journal_entry):
                je = frappe.get_doc(DT_JE, p.journal_entry)
                if je.docstatus == 0:
                    frappe.delete_doc(DT_JE, je.name, ignore_permissions=True)
                elif je.docstatus == 1:
                    je.flags.ignore_permissions = True
                    je.cancel()
            _finish(frappe.get_doc(DT_POSTING, p.name), PostingStatus.CANCELLED,
                    f"Huỷ theo chứng từ nguồn {source_doctype} {source_name}")
            n += 1
        except Exception:
            frappe.log_error(frappe.get_traceback(), f"P1-E5 cancel posting {p.name}")
    return n


def sync_journal_status() -> int:
    """Cron ngày: ``Drafted`` → ``Submitted``/``Cancelled`` theo docstatus JE."""
    if not erpnext_installed():
        return 0
    changed = 0
    for p in AccountingPostingRepo.by_status(PostingStatus.DRAFTED):
        if not p.journal_entry:
            continue
        ds = frappe.db.get_value(DT_JE, p.journal_entry, "docstatus")
        new = {1: PostingStatus.SUBMITTED, 2: PostingStatus.CANCELLED}.get(cint(ds)) if ds is not None \
            else PostingStatus.CANCELLED
        if new:
            frappe.db.set_value(DT_POSTING, p.name, "status", new)
            changed += 1
    return changed


# ── Đối chiếu (BR-00-84) ─────────────────────────────────────────────────────

def reconcile(period: str | None = None) -> dict:
    """So tổng nguyên giá, hao mòn luỹ kế AssetCore với số dư TK ánh xạ trên ERPNext."""
    enabled, reason = is_enabled()
    if not enabled:
        nthrow(MSG.ACC_ADAPTER_DISABLED, reason=reason)
    company = hospital_profile.get_hospital_profile().get("company")
    end = _period_end(period)
    mappings = AccountingMappingRepo.active(company)
    assets = frappe.get_all(DT_ASSET, filters={"docstatus": ("!=", 2),
                                               "lifecycle_status": ("!=", "Decommissioned")},
                            fields=["asset_category", "funding_source", "ownership",
                                    "gross_purchase_amount", "accumulated_depreciation"])
    expected: dict[tuple[str, str], float] = {}
    for a in assets:
        if (a.get("ownership") or OWNERSHIP_HOSPITAL) != OWNERSHIP_HOSPITAL:
            continue
        m = resolve_mapping(mappings, a.asset_category, a.funding_source)
        if not m:
            continue
        fs = a.funding_source or ""
        if m.get("asset_account"):
            k = (m["asset_account"], fs)
            expected[k] = expected.get(k, 0) + flt(a.gross_purchase_amount)
        if m.get("accumulated_wear_account"):
            k = (m["accumulated_wear_account"], fs)
            expected[k] = expected.get(k, 0) + flt(a.accumulated_depreciation)
    rows = []
    for (account, fs), amt in sorted(expected.items()):
        if not _reconcilable(company, account):
            continue
        gl = _gl_balance(company, account, end)
        bal = abs(gl)
        rows.append({"account": account, "funding_source": fs, "assetcore_amount": round(amt, 2),
                     "gl_balance": round(bal, 2), "diff": round(amt - bal, 2)})
    return {"company": company, "period": period or end.strftime("%Y-%m"), "rows": rows,
            "has_diff": any(abs(r["diff"]) >= 1 for r in rows)}


#: Loại TK được đối chiếu (OQ-E5-17): chỉ TK tài sản cố định / hao mòn luỹ kế — ánh xạ
#: trỏ nhầm sang TK tiền, công nợ… không làm lộ số dư của chúng qua màn đối chiếu.
_RECONCILE_ACCOUNT_TYPES: frozenset[str] = frozenset({"Fixed Asset", "Accumulated Depreciation", ""})


def _reconcilable(company: str, account: str) -> bool:
    acc = frappe.db.get_value("Account", {"name": account, "company": company},
                              ["root_type", "account_type"], as_dict=True)
    return bool(acc) and acc.root_type == "Asset" \
        and (acc.account_type or "") in _RECONCILE_ACCOUNT_TYPES


def _gl_balance(company: str, account: str, end) -> float:
    r = frappe.db.sql("""SELECT SUM(debit) - SUM(credit) FROM `tabGL Entry`
                         WHERE company = %s AND account = %s AND posting_date <= %s
                           AND is_cancelled = 0""", (company, account, end))
    return flt(r[0][0]) if r else 0.0


def reconcile_all() -> None:
    """Monthly: đối chiếu; lệch ⇒ thông báo kế toán (chỉ khi adapter bật)."""
    enabled, _ = is_enabled()
    if not enabled:
        return
    try:
        res = reconcile()
    except Exception:
        frappe.log_error(frappe.get_traceback(), "P1-E5 reconcile_all")
        return
    if res["has_diff"]:
        lech = [r for r in res["rows"] if abs(r["diff"]) >= 1]
        _notify_accountant("Đối chiếu AssetCore – ERPNext có chênh lệch",
                           "; ".join(f"{r['account']} ({r['funding_source'] or 'mọi nguồn'}): "
                                     f"lệch {r['diff']:,.0f}" for r in lech))


# ── Cài đặt phía ERPNext (after_migrate) ─────────────────────────────────────

def ensure_erpnext_setup() -> None:
    """Custom field ``assetcore_ref_doctype/name`` trên Journal Entry (OQ-E5-18).

    Accounting Dimension «Nguồn kinh phí» do kế toán tạo trên ERPNext (cần DocType giá
    trị chiều); adapter tự nhận fieldname khi có. UNVERIFIED trên site có ERPNext thật.
    """
    if not erpnext_installed():
        return
    try:
        from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
        create_custom_fields({DT_JE: [
            {"fieldname": REF_FIELDS[0], "label": "AssetCore — loại chứng từ", "fieldtype": "Link",
             "options": "DocType", "insert_after": "user_remark", "read_only": 1},
            {"fieldname": REF_FIELDS[1], "label": "AssetCore — chứng từ", "fieldtype": "Dynamic Link",
             "options": REF_FIELDS[0], "insert_after": REF_FIELDS[0], "read_only": 1},
        ]}, update=True)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "P1-E5 ensure_erpnext_setup")


# ── Điểm nối E4/E3 ───────────────────────────────────────────────────────────

def post_disposal(decommission: str) -> list[str]:
    """E4 gọi khi hồ sơ sang ``Written Off``: ghi giảm (số = nguyên giá trên sổ) + thu
    thanh lý (``proceeds_amount``). Worker lập JE Draft sau; idempotent theo hồ sơ."""
    row = frappe.db.get_value(DT_DECOM, decommission, ["asset", "proceeds_amount"], as_dict=True)
    if not row:
        return []
    gross = flt(frappe.db.get_value(DT_ASSET, row.asset, "gross_purchase_amount"))
    out = [enqueue_posting(PostingEvent.DECREASE, DT_DECOM, decommission, gross)]
    if flt(row.proceeds_amount) > 0:
        out.append(enqueue_posting(PostingEvent.PROCEEDS, DT_DECOM, decommission,
                                   flt(row.proceeds_amount)))
    return [x for x in out if x]


def post_stocktake_surplus(asset: str) -> str | None:
    """E3 gọi khi kế toán duyệt dòng thừa đã «Ghi tăng tài sản»: hàng đợi ghi tăng (số =
    nguyên giá đang ghi trên tài sản). Nguyên giá chưa có ⇒ không ghi hàng đợi. Tài sản đã
    có bút toán ghi tăng thông thường (IMM-04) ⇒ bỏ qua, tránh ghi tăng hai lần."""
    if AccountingPostingRepo.find_key(PostingEvent.INCREASE, DT_ASSET, asset, None):
        return None
    gross = flt(frappe.db.get_value(DT_ASSET, asset, "gross_purchase_amount"))
    return enqueue_posting(PostingEvent.STOCKTAKE, DT_ASSET, asset, gross)


def post_stocktake_adjustment(loss_case: str) -> str | None:
    """E3 gọi khi hồ sơ tài sản bị mất sang ``Written Off``: điều chỉnh sau kiểm kê
    (ghi giảm, số = nguyên giá trên sổ). Kết quả kiểm kê không tự sửa giá trị kế toán —
    JE chỉ ở Draft, kế toán duyệt (COO E3, quy tắc 7)."""
    asset = frappe.db.get_value(DT_LOSS, loss_case, "asset")
    if not asset:
        return None
    gross = flt(frappe.db.get_value(DT_ASSET, asset, "gross_purchase_amount"))
    return enqueue_posting(PostingEvent.STOCKTAKE, DT_LOSS, loss_case, gross)


# ── Entrypoint API ───────────────────────────────────────────────────────────

_POSTING_FIELDS = ["name", "event_type", "status", "period", "amount", "source_doctype",
                   "source_name", "company", "journal_entry", "message", "attempts", "creation"]


def list_postings(filters: dict, page: int = 1, page_size: int = 20) -> dict:
    rbac.require("accounting.read")
    flt_ = {k: filters[k] for k in ("status", "event_type", "period") if filters.get(k)}
    rows, pg = AccountingPostingRepo.list(flt_, fields=_POSTING_FIELDS, page=page,
                                          page_size=page_size, order_by="creation desc, name desc")
    can = rbac.can("accounting.configure")
    for r in rows:
        r["can_retry"] = bool(can and r["status"] in PostingStatus.RETRYABLE)
    return {"rows": rows, "pagination": pg}


def retry_posting(name: str) -> dict:
    rbac.require("accounting.configure")
    if not frappe.db.exists(DT_POSTING, name):
        nthrow(MSG.ACC_POSTING_NOT_FOUND, name=name)
    doc = frappe.get_doc(DT_POSTING, name)
    if doc.status not in PostingStatus.RETRYABLE:
        nthrow(MSG.ACC_POSTING_NOT_RETRYABLE, name=name, status=doc.status)
    enabled, reason = is_enabled()
    if not enabled:
        nthrow(MSG.ACC_ADAPTER_DISABLED, reason=reason)
    frappe.db.set_value(DT_POSTING, name, {"status": PostingStatus.PENDING, "message": ""})
    _process_names([name])   # chỉ đúng posting được yêu cầu, không chạy cả hàng đợi
    return {k: frappe.db.get_value(DT_POSTING, name, k) for k in _POSTING_FIELDS}


_MAPPING_FIELDS = ["name", "company", "accounting_regime", "asset_category", "funding_source",
                   "is_active", *ACCOUNT_FIELDS]


def list_mappings() -> dict:
    rbac.require("accounting.read")
    rows = frappe.get_list(DT_MAPPING, fields=_MAPPING_FIELDS, order_by="asset_category asc",
                           limit_page_length=0)
    return {"rows": rows, "can_configure": rbac.can("accounting.configure"),
            "erpnext_installed": erpnext_installed()}


def save_mapping(payload: dict) -> dict:
    rbac.require("accounting.configure")
    # §11.1: chặn khi Hồ sơ bệnh viện chưa đủ (loại hình, chế độ kế toán, cơ quan chủ quản).
    hospital_profile.require_complete_profile()
    data = {k: payload.get(k) for k in _MAPPING_FIELDS if k in payload and k != "name"}
    name = payload.get("name")
    if name:
        if not frappe.db.exists(DT_MAPPING, name):
            nthrow(MSG.ACC_MAPPING_NOT_FOUND, name=name)
        doc = frappe.get_doc(DT_MAPPING, name)
        doc.update(data)
        doc.save()
    else:
        doc = frappe.get_doc({"doctype": DT_MAPPING, **data})
        doc.insert()
    out = {k: doc.get(k) for k in _MAPPING_FIELDS}
    out["account_errors"] = doc.flags.get("account_errors") or []
    return out


def get_reconciliation(period: str | None = None) -> dict:
    rbac.require("accounting.read")
    return reconcile(period)
