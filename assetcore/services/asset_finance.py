# Copyright (c) 2026, AssetCore Team
"""IMM-00 / P1-E5 — Trường kê khai trên ``AC Asset`` + điểm nối lúc mint + báo cáo kê khai.

* ``is_public_asset`` = hồ sơ BV áp quy định tài sản công ∧ sở hữu của bệnh viện
  (BR-00-71, OQ-E5-22) — tính, chỉ đọc; tính lại khi đổi hồ sơ (job nền).
* Mint từ ``Asset Commissioning`` (IMM-04): ``asset_origin``, ``funding_source`` (từ
  Decision, OQ-E5-16), dòng chi phí ``Mua sắm`` (BR-00-70), bút toán ``Ghi tăng``.
* Báo cáo kê khai tài sản công (BC-15, BR-00-85): MỘT bản duy nhất ở
  ``services/imm05_public_asset.py`` (đọc các trường trên, mẫu theo ``IMM Report Template``).
Spec: docs/imm-00/02 §P1-E5.3c, 04 §P1-E5.2.
"""
from __future__ import annotations

from typing import Any

import frappe
from frappe.utils import cint, flt

from assetcore.services import hospital_profile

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
            cost_ledger.record_commissioning_extras(asset, commissioning_doc)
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
