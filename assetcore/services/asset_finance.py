# Copyright (c) 2026, AssetCore Team
"""IMM-00 / P1-E5 — Trường kê khai trên ``AC Asset`` + điểm nối lúc mint + báo cáo kê khai.

* ``is_public_asset`` = hồ sơ BV áp quy định tài sản công ∧ sở hữu của bệnh viện
  (BR-00-71, OQ-E5-22) — tính, chỉ đọc; tính lại khi đổi hồ sơ (job nền).
* Mint từ ``Asset Commissioning`` (IMM-04): ``asset_origin``, ``funding_source`` (từ
  Decision, OQ-E5-16), dòng chi phí ``Mua sắm`` (BR-00-70), bút toán ``Ghi tăng``.
* Báo cáo kê khai tài sản công (BC-15, BR-00-85): danh sách tài sản công với nguyên giá,
  hao mòn luỹ kế, giá trị còn lại theo nguồn vốn. Mẫu xuất theo ``IMM Report Template``
  thuộc Đợt 5 (OQ-E5-21) — ở đây trả dữ liệu cột cố định.
Spec: docs/imm-00/02 §P1-E5.3c, 04 §P1-E5.2.
"""
from __future__ import annotations

from typing import Any

import frappe
from frappe.utils import cint, flt, getdate

from assetcore.services import hospital_profile
from assetcore.services.shared import rbac
from assetcore.utils.messages import MSG

DT_ASSET = "AC Asset"
OWNERSHIP_HOSPITAL = "Sở hữu của bệnh viện"


class AssetOrigin:
    """``AC Asset.asset_origin`` — nguyên văn COO §6.3d (đồng bộ Select)."""

    PURCHASE = "Mua sắm"
    TRANSFER_IN = "Điều chuyển đến"
    DONATION = "Tài trợ, viện trợ, tặng cho"
    STOCKTAKE_SURPLUS = "Phát hiện thừa khi kiểm kê"
    PLACED = "Thiết bị đặt, mượn (không phải tài sản đơn vị)"
    PLACED_HANDOVER = "Chuyển giao khi hết hợp đồng đặt, thuê"


def _has(field: str) -> bool:
    return bool(frappe.get_meta(DT_ASSET).has_field(field))


def compute_is_public(ownership: str | None, profile: dict | None = None) -> int:
    prof = profile or hospital_profile.get_hospital_profile()
    return int(bool(prof.get("public_asset_rules_apply"))
               and (ownership or OWNERSHIP_HOSPITAL) == OWNERSHIP_HOSPITAL)


def apply_asset_finance_fields(doc, method: str | None = None) -> None:
    """``validate`` của ``AC Asset``: tính ``is_public_asset``; TB bên thứ ba ⇒ nguồn = đặt."""
    if not _has("is_public_asset"):
        return
    doc.is_public_asset = compute_is_public(doc.get("ownership"))
    if (doc.get("ownership") or OWNERSHIP_HOSPITAL) != OWNERSHIP_HOSPITAL and not doc.get("asset_origin"):
        doc.asset_origin = AssetOrigin.PLACED


def on_hospital_profile_update(profile_doc) -> None:
    """Hồ sơ đổi cờ tài sản công ⇒ tính lại cờ trên toàn bộ tài sản (nền)."""
    before = profile_doc.get_doc_before_save()
    if before and cint(before.public_asset_rules_apply) == cint(profile_doc.public_asset_rules_apply):
        return
    if frappe.flags.in_test or frappe.flags.in_migrate or frappe.flags.in_install:
        recompute_public_asset_flags()
    else:
        frappe.enqueue("assetcore.services.asset_finance.recompute_public_asset_flags",
                       queue="long", enqueue_after_commit=True)


def recompute_public_asset_flags() -> int:
    """Tính lại ``is_public_asset`` cho mọi tài sản (SQL 2 lệnh, không lưu từng doc)."""
    if not _has("is_public_asset"):
        return 0
    hospital_profile.invalidate_hospital_profile_cache()
    applies = bool(hospital_profile.get_hospital_profile().get("public_asset_rules_apply"))
    own = "IFNULL(ownership, %(h)s) = %(h)s" if _has("ownership") else "1=1"
    frappe.db.sql(f"UPDATE `tab{DT_ASSET}` SET is_public_asset = 0")
    if applies:
        frappe.db.sql(f"UPDATE `tab{DT_ASSET}` SET is_public_asset = 1 WHERE {own}",
                      {"h": OWNERSHIP_HOSPITAL})
    return frappe.db.count(DT_ASSET, {"is_public_asset": 1})


# ── Mint (IMM-04) ────────────────────────────────────────────────────────────

def on_asset_minted(asset: str, commissioning_doc) -> None:
    """Gọi từ ``imm04.create_ac_asset`` sau khi insert tài sản (best-effort)."""
    try:
        patch: dict[str, Any] = {}
        third_party = (commissioning_doc.get("ownership") or OWNERSHIP_HOSPITAL) != OWNERSHIP_HOSPITAL
        donated = is_donation_asset(asset, commissioning_doc)
        if _has("asset_origin") and not frappe.db.get_value(DT_ASSET, asset, "asset_origin"):
            patch["asset_origin"] = (AssetOrigin.PLACED if third_party
                                     else AssetOrigin.DONATION if donated else AssetOrigin.PURCHASE)
        if _has("funding_source") and not third_party:
            fs = funding_source_for(commissioning_doc)
            if fs:
                patch["funding_source"] = fs
        if patch:
            frappe.db.set_value(DT_ASSET, asset, patch, update_modified=False)
        if third_party:
            return  # BR-00-70/81: không dòng Mua sắm, không bút toán ghi tăng.
        if not donated:
            # COO §8.4 R7 / E7 BR-04-44: thiết bị tài trợ ⇒ dòng «Mua sắm» = 0 + chi phí bệnh
            # viện tự chi do `donation.record_donation_costs` ghi (qua `asset_cost.record`).
            from assetcore.services import cost_ledger
            cost_ledger.record_purchase(asset, commissioning_doc)
        from assetcore.services.accounting import erpnext_adapter
        gross = flt(frappe.db.get_value(DT_ASSET, asset, "gross_purchase_amount"))
        if gross:
            erpnext_adapter.enqueue_posting("Ghi tăng", DT_ASSET, asset, gross)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1-E5 on_asset_minted {asset}")


def is_donation_asset(asset: str, commissioning_doc=None) -> bool:
    """Tài sản tiếp nhận từ hồ sơ tài trợ (E7) — ``donation_offer`` trên nghiệm thu hoặc tài sản.

    Cột ``donation_offer`` chỉ có khi E7 đã gộp ⇒ đọc phòng thủ.
    """
    if commissioning_doc is not None and commissioning_doc.get("donation_offer"):
        return True
    if frappe.db.has_column(DT_ASSET, "donation_offer"):
        return bool(frappe.db.get_value(DT_ASSET, asset, "donation_offer"))
    return False


def funding_source_for(commissioning_doc) -> str | None:
    """Nguồn vốn từ ``IMM Procurement Decision`` qua ``AC Purchase`` (OQ-E5-16)."""
    po = commissioning_doc.get("po_reference")
    dec = po and frappe.db.get_value("AC Purchase", po, "procurement_decision_ref")
    return (dec and frappe.db.get_value("IMM Procurement Decision", dec, "funding_source")) or None


# ── Báo cáo kê khai tài sản công (BC-15, BR-00-85) ───────────────────────────

_DECL_FIELDS = ["name", "asset_name", "asset_code", "asset_category", "department",
                "device_model", "asset_origin", "funding_source", "commissioning_date",
                "gross_purchase_amount", "accumulated_depreciation", "current_book_value",
                "national_db_code", "national_db_synced_on", "lifecycle_status",
                "wear_rate_rule", "annual_wear_rate", "useful_life_years"]


def get_public_asset_declaration(year: int | None = None, filters: dict | None = None) -> dict:
    """Danh sách kê khai tài sản công: chỉ ``is_public_asset = 1`` (BR-00-85).

    Hồ sơ không áp quy định tài sản công ⇒ ``applicable = False`` + rỗng (TC-IMM00-E5-07).
    """
    rbac.require("asset.read")
    prof = hospital_profile.get_hospital_profile()
    if not prof.get("public_asset_rules_apply"):
        return {"applicable": False, "rows": [], "totals": {}, "by_funding_source": [],
                "message_code": MSG.PUBLIC_ASSET_NOT_APPLICABLE}
    filters = filters or {}
    meta = frappe.get_meta(DT_ASSET)
    fields = [f for f in _DECL_FIELDS if f == "name" or meta.has_field(f)]
    flt_: dict[str, Any] = {"is_public_asset": 1, "docstatus": ("!=", 2)}
    for k in ("department", "asset_category", "funding_source", "asset_origin"):
        if filters.get(k):
            flt_[k] = filters[k]
    if year:
        flt_["commissioning_date"] = ["<=", f"{cint(year)}-12-31"]
    rows = frappe.get_list(DT_ASSET, filters=flt_, fields=fields, order_by="asset_category asc, name asc",
                           limit_page_length=0)
    by_fs: dict[str, dict[str, float]] = {}
    totals = {"count": 0, "gross": 0.0, "accumulated": 0.0, "book": 0.0}
    from assetcore.services.depreciation import effective_book_value
    for r in rows:
        r["current_book_value"] = effective_book_value(r)
        key = r.get("funding_source") or ""
        b = by_fs.setdefault(key, {"funding_source": key, "count": 0, "gross": 0.0,
                                   "accumulated": 0.0, "book": 0.0})
        for tgt in (b, totals):
            tgt["count"] += 1
            tgt["gross"] += flt(r.get("gross_purchase_amount"))
            tgt["accumulated"] += flt(r.get("accumulated_depreciation"))
            tgt["book"] += flt(r.get("current_book_value"))
    return {"applicable": True, "year": cint(year) or getdate().year, "rows": rows,
            "totals": totals, "by_funding_source": sorted(by_fs.values(),
                                                          key=lambda x: x["funding_source"])}
