# Copyright (c) 2026, AssetCore Team
"""P1-E6 #14 — giấy phép lưu hành của hàng trúng thầu (TT 57/2025/TT-BYT) trên ``AC Purchase``.

* ``awarded_group``: mặc định lấy từ dòng hàng hoá của quyết định mua sắm khi chỉ có một nhóm.
* ``meets_group`` (chỉ đọc): tính theo giấy phép lưu hành — COO §7.4 quy tắc 2: nhóm lẻ
  (1, 3, 5) cần ít nhất một giấy phép của cơ quan thuộc Phụ lục; nhóm chẵn (2, 4, 6) cần ít
  nhất một giấy phép bất kỳ. Điều kiện phân biệt cặp 1–2, 3–4, 5–6 theo tiêu chuẩn kỹ thuật
  **chờ pháp chế xác nhận** ⇒ chưa kiểm.
* Chặn nghiệm thu (``Asset Commissioning.before_submit``) với gói thuộc diện TT 57:
  - hàng trúng thầu chưa khai giấy phép lưu hành nào ⇒ chặn;
  - ``meets_group = 0`` và tổ thẩm định chưa xác nhận ⇒ chặn CHỈ khi bật cấu hình
    ``assetcore_tt57_enforce_meets_group`` (site_config) — mặc định tắt, chờ pháp chế.
"""
from __future__ import annotations

from typing import Any

import frappe
from frappe.utils import cint

from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow_in_hook

DT_PURCHASE = "AC Purchase"
DT_DECISION = "IMM Procurement Decision"
UNGROUPED = "Không phân nhóm"
ODD_GROUPS = ("Nhóm 1", "Nhóm 3", "Nhóm 5")
EVEN_GROUPS = ("Nhóm 2", "Nhóm 4", "Nhóm 6")
ENFORCE_FLAG = "assetcore_tt57_enforce_meets_group"


def compute_meets_group(group: str | None, licences: list) -> bool:
    """Điều kiện giấy phép lưu hành của nhóm (quy tắc 2). Không nhóm / không phân nhóm ⇒ True."""
    if not group or group == UNGROUPED:
        return True
    rows = [r for r in licences or [] if (r.get("licence_no") or "").strip()]
    if group in ODD_GROUPS:
        return any(cint(r.get("in_appendix")) for r in rows)
    if group in EVEN_GROUPS:
        return bool(rows)
    return False


def default_awarded_group(decision: str | None) -> str | None:
    """Nhóm duy nhất trên dòng hàng hoá của quyết định; nhiều nhóm / không có ⇒ ``None``."""
    if not decision:
        return None
    groups = {g for g in frappe.get_all(
        "IMM Procurement Item", filters={"parenttype": DT_DECISION, "parent": decision},
        pluck="tt57_group") if g}
    return groups.pop() if len(groups) == 1 else None


def apply_award_fields(doc, method: str | None = None) -> None:
    """``validate`` / ``before_update_after_submit`` của ``AC Purchase``."""
    meta = frappe.get_meta(DT_PURCHASE)
    if not meta.has_field("meets_group"):
        return
    if not doc.get("awarded_group"):
        group = default_awarded_group(doc.get("procurement_decision_ref"))
        if group:
            doc.awarded_group = group
    _fill_in_appendix(doc.get("marketing_authorisations") or [])
    doc.meets_group = 1 if compute_meets_group(doc.get("awarded_group"),
                                               doc.get("marketing_authorisations")) else 0


def _fill_in_appendix(rows: list) -> None:
    """``fetch_from`` không chạy trên đường ``update_after_submit`` ⇒ tự lấy cờ Phụ lục."""
    for r in rows:
        if r.get("authority"):
            r.in_appendix = cint(frappe.db.get_value("IMM TT57 Reference Authority",
                                                     r.authority, "in_appendix"))
        else:
            r.in_appendix = 0


def tt57_applies_to_purchase(purchase: dict) -> bool:
    """Gói của đơn hàng thuộc diện TT 57 (kế hoạch LCNT duyệt từ ngày áp dụng)."""
    decision = purchase.get("procurement_decision_ref")
    if not decision or not frappe.db.exists(DT_DECISION, decision):
        return False
    from assetcore.services.imm03 import tt57_grouping_applies
    return tt57_grouping_applies(frappe.get_doc(DT_DECISION, decision))


def enforce_meets_group() -> bool:
    return bool(cint(frappe.conf.get(ENFORCE_FLAG)))


def gate_commissioning(doc, method: str | None = None) -> None:
    """``Asset Commissioning.before_submit`` (nghiệm thu) — COO §7.4 quy tắc 3, §7.6."""
    po = doc.get("po_reference")
    if not po or not frappe.get_meta(DT_PURCHASE).has_field("meets_group"):
        return
    purchase = _purchase(po)
    if not purchase or not tt57_applies_to_purchase(purchase):
        return
    group = purchase.get("awarded_group")
    if group == UNGROUPED:
        return
    licences = frappe.get_all("IMM Marketing Authorisation",
                              filters={"parenttype": DT_PURCHASE, "parent": po},
                              fields=["licence_no", "in_appendix"])
    if not [r for r in licences if (r.licence_no or "").strip()]:
        nthrow_in_hook(MSG.IMM03_TT57_LICENCE_MISSING, purchase=po)
    if enforce_meets_group() and not cint(purchase.get("meets_group")) \
            and not cint(purchase.get("appraisal_confirmed")):
        nthrow_in_hook(MSG.IMM03_TT57_GROUP_NOT_MET, purchase=po, group=group or "—")


def _purchase(name: str) -> dict[str, Any] | None:
    return frappe.db.get_value(
        DT_PURCHASE, name,
        ["name", "procurement_decision_ref", "awarded_group", "meets_group",
         "appraisal_confirmed"], as_dict=True)
