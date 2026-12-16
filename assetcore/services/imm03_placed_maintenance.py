# Copyright (c) 2026, AssetCore Team
"""P1-E6b QT6 (#24) — bảo trì, hiệu chuẩn, kiểm định thiết bị ĐẶT, MƯỢN theo hợp đồng.

Thiết bị bên thứ ba vẫn đi PM / hiệu chuẩn / kiểm định như thiết bị bệnh viện (COO §7.4
quy tắc 5). Khi hợp đồng đặt ghi trách nhiệm ``Nhà cung cấp`` (quy tắc 6):

* phiếu mới được giao cho ``Vendor Engineer`` của NCC đó (ưu tiên KTV phụ trách tài sản nếu
  người đó là KTV uỷ quyền của NCC), nếu phiếu chưa có người nhận;
* ``cost_bearer`` mặc định ``Nhà cung cấp`` ⇒ sổ chi phí bệnh viện không ghi dòng
  (``cost_ledger.record`` bỏ qua bên chịu ≠ bệnh viện).

Trách nhiệm ``Chia sẻ`` / ``Bệnh viện``: không đổi gì (người lập phiếu tự quyết).
Hook ``validate`` chỉ tác động phiếu MỚI — không ghi đè lựa chọn trên phiếu đã lưu.
"""
from __future__ import annotations

from typing import Any

import frappe

from assetcore.repositories.placed_agreement_repo import PlacedAgreementRepo as Repo
from assetcore.services.imm03_placed import Responsibility, is_third_party

#: doctype phiếu → (trường tài sản, trường trách nhiệm trên hợp đồng, trường người nhận).
WORK_DOCTYPES: dict[str, tuple[str, str, str | None]] = {
    "PM Work Order": ("asset_ref", "maintenance_responsibility", "assigned_to"),
    "IMM Asset Calibration": ("asset", "calibration_inspection_responsibility", "technician"),
    "IMM Asset Inspection": ("asset", "calibration_inspection_responsibility", None),
}

COST_BEARER_VENDOR = "Nhà cung cấp"
COST_BEARER_HOSPITAL = "Bệnh viện"


def supplier_responsibility(doctype: str, asset: str | None) -> dict[str, Any] | None:
    """Hợp đồng đặt giao trách nhiệm cho NCC với loại phiếu này ⇒ ``{supplier, engineer}``.

    ``None`` khi: loại phiếu không áp dụng, tài sản không phải bên thứ ba, không gắn hợp
    đồng còn hiệu lực, hoặc trách nhiệm không phải ``Nhà cung cấp``.
    """
    spec = WORK_DOCTYPES.get(doctype)
    if not spec or not asset or not is_third_party(asset):
        return None
    pea = Repo.responsibility_of_asset(asset)
    if not pea or pea.get(spec[1]) != Responsibility.SUPPLIER or not pea.get("supplier"):
        return None
    engineers = Repo.supplier_engineers(pea.supplier)
    tech = pea.get("responsible_technician")
    engineer = tech if tech in engineers else (engineers[0] if engineers else None)
    return {"supplier": pea.supplier, "agreement": pea.name, "engineer": engineer}


def apply_vendor_defaults(doc, method: str | None = None) -> None:
    """``validate`` của PM / hiệu chuẩn / kiểm định: giao KTV NCC + bên chịu chi phí = NCC."""
    if not doc.is_new():
        return
    spec = WORK_DOCTYPES.get(doc.doctype)
    if not spec:
        return
    try:
        resp = supplier_responsibility(doc.doctype, doc.get(spec[0]))
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1-E6 placed defaults {doc.doctype}")
        return
    if not resp:
        return
    meta = frappe.get_meta(doc.doctype)
    if meta.has_field("cost_bearer") and doc.get("cost_bearer") in (None, "", COST_BEARER_HOSPITAL):
        doc.cost_bearer = COST_BEARER_VENDOR
    assignee = spec[2]
    if assignee and resp["engineer"] and meta.has_field(assignee) and not doc.get(assignee):
        doc.set(assignee, resp["engineer"])
    if doc.doctype == "IMM Asset Calibration" and meta.has_field("lab_supplier") \
            and not doc.get("lab_supplier"):
        doc.lab_supplier = resp["supplier"]


def is_supplier_borne(doc) -> bool:
    """Dùng cho ``cost_ledger.default_cost_bearer``: phiếu của thiết bị đặt do NCC chịu."""
    spec = WORK_DOCTYPES.get(doc.doctype)
    if not spec:
        return False
    try:
        return bool(supplier_responsibility(doc.doctype, doc.get(spec[0])))
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1-E6 placed cost bearer {doc.doctype}")
        return False
