# Copyright (c) 2026, AssetCore Team
"""IMM-03 — hỏi giá và cổng nhà cung cấp (G2-04, G6-13, G6-14, PF-01).

Nhà cung cấp nhận ra qua email kỹ thuật viên được ủy quyền trên hồ sơ nhà cung cấp.
Chỉ trả đúng việc được giao cho họ và hợp đồng, phiếu hỏi giá của công ty họ; không
khớp nhà cung cấp nào ⇒ không thấy gì. Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md §7.
"""
from __future__ import annotations

import frappe
from frappe.utils import cint, date_diff, flt, getdate, now_datetime, nowdate

from assetcore.repositories.supplier_quote_repo import QuotationRequestRepo, SupplierPortalRepo
from assetcore.services.imm03_placed import vendor_supplier_scope
from assetcore.services.shared.permissions import rowscoped
from assetcore.services.shared.records import bad_state, load, move, names_of, need, page
from assetcore.utils.lifecycle import log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook

LABEL = "phiếu hỏi giá"
WAITING, QUOTED, CLOSED = "Chờ báo giá", "Đã báo giá", "Đã đóng"


# ── Phạm vi theo nhà cung cấp (hooks: permission_query_conditions / has_permission) ──

def quotation_query(user: str | None = None) -> str:
    """Nhà cung cấp chỉ liệt kê được phiếu hỏi giá của công ty mình."""
    scope = vendor_supplier_scope(user)
    if scope is None:
        return ""
    if not scope:
        return "1=0"
    ids = ", ".join(frappe.db.escape(s) for s in scope)
    return f"`tabIMM Quotation Request`.supplier IN ({ids})"


def quotation_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
    """Chặn mở phiếu hỏi giá của công ty khác qua đường dẫn trực tiếp."""
    scope = vendor_supplier_scope(user)
    return scope is None or doc.supplier in scope


def validate_quotation_request(doc) -> None:
    """Có hàng, số lượng dương; cộng tổng báo giá."""
    if not doc.get("items") or any(flt(i.qty) <= 0 for i in doc.get("items")):
        nthrow_in_hook(MSG.IMM03_QUOTE_ITEMS_REQUIRED)
    doc.total_amount = sum(flt(i.qty) * flt(i.unit_price) for i in doc.get("items"))


# ── Bệnh viện hỏi giá ────────────────────────────────────────────────────────

@rowscoped
def list_quotations(status: str = "", page_no: int = 1, page_size: int = 20) -> dict:
    """Danh sách phiếu hỏi giá (nhà cung cấp chỉ thấy của mình)."""
    need(QuotationRequestRepo.DOCTYPE, "read")
    pg, size = page(page_no, page_size)
    rows, meta = QuotationRequestRepo.list(
        {"status": status} if status else {},
        fields=["name", "title", "supplier", "reply_by", "status", "total_amount", "quoted_at", "creation"],
        page=pg, page_size=size, order_by="creation desc")
    sup = names_of("AC Supplier", "supplier_name", [r.supplier for r in rows])
    for r in rows:
        r["supplier_name"] = sup.get(r.supplier, r.supplier)
        r["late"] = cint(r.status == WAITING and getdate(r.reply_by) < getdate(nowdate()))
    return {"items": rows, "pagination": meta}


def get_quotation(name: str) -> dict:
    """Chi tiết một phiếu hỏi giá."""
    doc = load(QuotationRequestRepo, name, LABEL)
    vendor = vendor_supplier_scope() is not None
    can_write = frappe.has_permission(doc.doctype, "write", doc=doc)
    return {
        "name": doc.name, "title": doc.title, "supplier": doc.supplier,
        "supplier_name": names_of("AC Supplier", "supplier_name", [doc.supplier]).get(doc.supplier, doc.supplier),
        "reply_by": str(doc.reply_by or ""), "status": doc.status, "repair": "" if vendor else doc.repair or "",
        "items": [{"row": i.name, "item_name": i.item_name, "qty": flt(i.qty), "uom": i.uom or "",
                   "unit_price": flt(i.unit_price), "delivery_days": cint(i.delivery_days)} for i in doc.get("items")],
        "total_amount": flt(doc.total_amount), "supplier_note": doc.supplier_note or "",
        "quoted_at": str(doc.quoted_at or ""),
        "can_quote": cint(vendor and doc.status in (WAITING, QUOTED) and getdate(doc.reply_by) >= getdate(nowdate())),
        "can_close": cint(can_write and not vendor and doc.status != CLOSED),
    }


def create_quotation(payload: dict) -> dict:
    """Gửi một yêu cầu báo giá cho một nhà cung cấp."""
    need(QuotationRequestRepo.DOCTYPE, "create")
    if not payload.get("reply_by") or getdate(payload["reply_by"]) < getdate(nowdate()):
        nthrow(MSG.IMM03_QUOTE_REPLY_BY_INVALID)
    doc = QuotationRequestRepo.create({
        "supplier": payload.get("supplier"), "title": (payload.get("title") or "").strip(),
        "reply_by": payload["reply_by"], "repair": payload.get("repair") or None, "status": WAITING,
        "items": [{"item_name": (i.get("item_name") or "").strip(), "qty": flt(i.get("qty")),
                   "uom": i.get("uom") or ""} for i in payload.get("items") or []]})
    log_audit_event(asset="", event_type="quotation_requested", ref_doctype=doc.doctype, ref_name=doc.name,
                    to_status=WAITING, change_summary=f"Hỏi giá {doc.supplier}: {doc.title}")
    _notify(doc, _supplier_users(doc.supplier), "Bệnh viện hỏi giá",
            f"{doc.title}. Hạn trả lời {getdate(doc.reply_by).strftime('%d/%m/%Y')}.")
    return {"name": doc.name}


def submit_quotation(name: str, items: list[dict], note: str = "") -> dict:
    """Nhà cung cấp gửi, hoặc sửa, báo giá khi còn hạn."""
    scope = vendor_supplier_scope()
    doc = load(QuotationRequestRepo, name, LABEL)
    if scope is None:
        nthrow(MSG.OPS_FORBIDDEN)
    if doc.status == CLOSED:
        bad_state(LABEL, doc.status)
    if getdate(doc.reply_by) < getdate(nowdate()):
        nthrow(MSG.IMM03_QUOTE_EXPIRED)
    given = {i.get("row"): i for i in items or []}
    for row in doc.get("items"):
        g = given.get(row.name) or {}
        if flt(g.get("unit_price")) <= 0 or cint(g.get("delivery_days")) < 0:
            nthrow(MSG.IMM03_QUOTE_PRICE_REQUIRED, item=row.item_name)
        row.unit_price, row.delivery_days = flt(g["unit_price"]), cint(g.get("delivery_days"))
    old = doc.status
    quote = {"supplier_note": (note or "").strip(), "quoted_by": frappe.session.user, "quoted_at": now_datetime()}
    if old == QUOTED:
        doc.update(quote)
        QuotationRequestRepo.save(doc)
    else:
        doc = move(QuotationRequestRepo, doc, QUOTED, **quote)
    log_audit_event(asset="", event_type="quotation_submitted", ref_doctype=doc.doctype, ref_name=doc.name,
                    from_status=old, to_status=QUOTED,
                    change_summary=f"Nhà cung cấp báo giá {flt(doc.total_amount):,.0f} đồng")
    _notify(doc, [doc.owner], "Đã có báo giá", f"{doc.title}: {flt(doc.total_amount):,.0f} đồng.")
    return get_quotation(name)


def close_quotation(name: str) -> dict:
    """Bệnh viện đóng phiếu, không nhận báo giá nữa."""
    doc = load(QuotationRequestRepo, name, LABEL, "write")
    if vendor_supplier_scope() is not None:
        nthrow(MSG.OPS_FORBIDDEN)
    if doc.status == CLOSED:
        bad_state(LABEL, doc.status)
    old = doc.status
    move(QuotationRequestRepo, doc, CLOSED)
    log_audit_event(asset="", event_type="quotation_closed", ref_doctype=doc.doctype, ref_name=doc.name,
                    from_status=old, to_status=CLOSED, change_summary=f"Đóng phiếu hỏi giá {doc.title}")
    return get_quotation(name)


# ── Trang chính của nhà cung cấp ─────────────────────────────────────────────

def get_portal() -> dict:
    """Việc được giao, hỏi giá đang chờ, hợp đồng và điểm đánh giá của công ty mình."""
    suppliers = vendor_supplier_scope()
    if suppliers is None:
        nthrow(MSG.OPS_FORBIDDEN)
    me, today = frappe.session.user, nowdate()
    out: dict = {"linked": cint(bool(suppliers)), "supplier_names": [], "jobs": [], "quotations": [],
                 "contracts": [], "scorecard": None}
    if not suppliers:
        return out
    repairs, pms = SupplierPortalRepo.open_repairs(me), SupplierPortalRepo.open_pms(me)
    assets = names_of("AC Asset", "asset_name", [r.asset for r in (*repairs, *pms)])
    out["supplier_names"] = sorted(names_of("AC Supplier", "supplier_name", suppliers).values())
    out["jobs"] = [
        {"kind": "repair", "name": r.name, "asset": r.asset, "asset_name": assets.get(r.asset, r.asset),
         "status": r.status, "urgent": cint(r.priority in ("Urgent", "Emergency")), "due": "", "late": 0,
         "detail": r.failure_description or "", "route": f"/cm/work-orders/{r.name}"} for r in repairs
    ] + [
        {"kind": "pm", "name": r.name, "asset": r.asset, "asset_name": assets.get(r.asset, r.asset),
         "status": r.status, "urgent": 0, "due": str(r.due_date or ""),
         "late": cint(bool(r.due_date) and date_diff(today, r.due_date) > 0),
         "detail": "Bảo trì định kỳ", "route": f"/pm/work-orders/{r.name}"} for r in pms]
    out["quotations"] = [q for q in list_quotations(WAITING, 1, 100)["items"] if not q["late"]]
    out["contracts"] = [{**c, "ended": cint(bool(c.contract_end) and getdate(c.contract_end) < getdate(today))}
                        for c in SupplierPortalRepo.contracts(suppliers)]
    out["scorecard"] = SupplierPortalRepo.latest_scorecard(suppliers)
    return out


def _supplier_users(supplier: str) -> list[str]:
    emails = frappe.get_all("AC Authorized Technician", pluck="email",
                            filters={"parent": supplier, "parenttype": "AC Supplier", "email": ["is", "set"]})
    return frappe.get_all("User", filters={"name": ["in", emails], "enabled": 1}, pluck="name") if emails else []


def _notify(doc, users: list[str], subject: str, body: str) -> None:
    from assetcore.services.notifications import _dispatch

    _dispatch([u for u in users if u and u != frappe.session.user], subject,
              frappe.utils.escape_html(body or ""), doc)
