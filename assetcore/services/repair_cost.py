# Copyright (c) 2026, AssetCore Team
"""IMM-09 — hạn mức duyệt chi sửa chữa (G6-15).

Hạn mức gắn với VAI TRÒ và có thời gian hiệu lực. Chưa khai hạn mức nào ⇒ tính năng
tắt, phiếu sửa chạy như cũ. Đã khai: phiếu có tiền bệnh viện phải trả vượt mức mà
người đóng phiếu tự quyết được thì phải có phiếu duyệt chi đủ số tiền trước khi đóng.
Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md §6.
"""
from __future__ import annotations

import frappe
from frappe.utils import cint, flt, now_datetime

from assetcore.repositories.approval_repo import ApprovalLimitRepo, RepairCostApprovalRepo
from assetcore.services.shared import legal_config
from assetcore.services.shared.permissions import rowscoped
from assetcore.services.shared.records import bad_state, load, move, names_of, need, page
from assetcore.utils.lifecycle import log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook

LABEL = "phiếu xin duyệt chi"
WAITING, APPROVED, REJECTED = "Chờ duyệt", "Đã duyệt", "Từ chối"
UNLIMITED = float("inf")
_DT_REPAIR = "Asset Repair"
_CLOSED = ("Completed", "Cannot Repair", "Cancelled")
_BEARER_HOSPITAL = "Bệnh viện"


# ── Hạn mức ──────────────────────────────────────────────────────────────────

def validate_limit(doc) -> None:
    """Số tiền hợp lệ; một vai trò không có hai hạn mức trùng thời gian."""
    if not cint(doc.unlimited) and flt(doc.max_amount) <= 0:
        nthrow_in_hook(MSG.IMM09_LIMIT_AMOUNT_REQUIRED)
    if cint(doc.unlimited):
        doc.max_amount = 0
    legal_config.validate_legal_config(doc, key_fields=("role",))


def _active_limits() -> dict[str, float]:
    """``{vai trò: mức tối đa}`` đang hiệu lực."""
    rows = legal_config.get_effective_records(
        ApprovalLimitRepo.DOCTYPE, fields=["role", "unlimited", "max_amount"])
    return {r["role"]: UNLIMITED if cint(r["unlimited"]) else flt(r["max_amount"]) for r in rows}


def limit_of(user: str, limits: dict[str, float] | None = None) -> float:
    """Mức cao nhất ``user`` tự quyết được (0 = không được)."""
    limits = _active_limits() if limits is None else limits
    if user == "Administrator":
        return UNLIMITED
    return max((limits[r] for r in frappe.get_roles(user) if r in limits), default=0.0)


def approver_roles() -> list[str]:
    """Vai trò có quyền quyết định phiếu xin duyệt chi — đọc từ DocPerm."""
    return [p.role for p in frappe.get_meta(RepairCostApprovalRepo.DOCTYPE).permissions if p.write]


@rowscoped
def list_limits() -> dict:
    """Mọi hạn mức, kể cả đã hết hiệu lực, và các vai trò khai được."""
    need(ApprovalLimitRepo.DOCTYPE, "read")
    rows, _ = ApprovalLimitRepo.list({}, fields=["name", "role", "unlimited", "max_amount", "legal_reference",
                                                 "effective_from", "effective_to"],
                                     page_size=100, order_by="unlimited asc, max_amount asc")
    return {"items": rows, "roles": approver_roles()}


def save_limit(payload: dict) -> dict:
    """Thêm hoặc sửa một hạn mức."""
    name = payload.get("name")
    if name:
        doc = load(ApprovalLimitRepo, name, "hạn mức", "write")
    else:
        need(ApprovalLimitRepo.DOCTYPE, "create")
        doc = frappe.new_doc(ApprovalLimitRepo.DOCTYPE)
    for f in ("role", "unlimited", "max_amount", "legal_reference", "effective_from", "effective_to"):
        if f in payload:
            doc.set(f, payload[f] or None)
    ApprovalLimitRepo.save(doc)
    log_audit_event(asset="", event_type="approval_limit_changed", ref_doctype=doc.doctype, ref_name=doc.name,
                    change_summary=f"Hạn mức duyệt chi của {doc.role}: "
                                   + ("không giới hạn" if cint(doc.unlimited) else f"{flt(doc.max_amount):,.0f} đồng"))
    return {"name": doc.name}


# ── Cổng chặn khi đóng phiếu sửa ─────────────────────────────────────────────

def hospital_cost(repair) -> float:
    """Tiền bệnh viện phải trả cho phiếu sửa (nhà cung cấp hoặc hợp đồng trả ⇒ 0)."""
    if (repair.get("cost_bearer") or _BEARER_HOSPITAL) != _BEARER_HOSPITAL:
        return 0.0
    parts = sum(flt(p.get("total_cost")) or flt(p.get("qty")) * flt(p.get("unit_cost"))
                for p in repair.get("spare_parts_used") or [])
    return flt(max(parts, flt(repair.get("total_parts_cost"))) + flt(repair.get("labor_cost"))
               + flt(repair.get("external_service_cost")), 2)


def approved_amount(repair: str) -> float:
    """Mức chi lớn nhất đã được duyệt cho phiếu sửa."""
    row = frappe.get_all(RepairCostApprovalRepo.DOCTYPE, filters={"repair": repair, "status": APPROVED},
                         fields=["max(amount) as m"])
    return flt(row[0].m) if row else 0.0


def assert_cost_approved(repair) -> None:
    """Chặn đóng phiếu khi chi vượt mức tự quyết mà chưa được duyệt đủ."""
    limits = _active_limits()
    if not limits:
        return
    cost = hospital_cost(repair)
    if cost <= 0 or cost <= limit_of(frappe.session.user, limits) or cost <= approved_amount(repair.name):
        return
    nthrow(MSG.IMM09_COST_APPROVAL_REQUIRED, amount=f"{cost:,.0f}".replace(",", "."))


# ── Phiếu xin duyệt chi ──────────────────────────────────────────────────────

def validate_request(doc) -> None:
    """Số tiền dương."""
    if flt(doc.amount) <= 0:
        nthrow_in_hook(MSG.IMM09_LIMIT_AMOUNT_REQUIRED)


def get_repair_cost_status(repair: str) -> dict:
    """Tình hình duyệt chi của một phiếu sửa, để màn phiếu sửa hiển thị."""
    need(_DT_REPAIR, "read")
    doc = frappe.get_doc(_DT_REPAIR, repair) if frappe.db.exists(_DT_REPAIR, repair) else None
    if not doc:
        nthrow(MSG.OPS_NOT_FOUND, label="phiếu sửa chữa", name=repair)
    need(_DT_REPAIR, "read", doc)
    limits = _active_limits()
    mine = limit_of(frappe.session.user, limits) if limits else UNLIMITED
    cost = hospital_cost(doc)
    readable = frappe.has_permission(RepairCostApprovalRepo.DOCTYPE, "read")
    reqs = _rows({"repair": repair}, limits)[0] if limits and readable else []
    ok = approved_amount(repair)
    return {"enabled": cint(bool(limits)), "cost": cost, "my_limit": None if mine == UNLIMITED else mine,
            "approved_amount": ok, "needs_approval": cint(bool(limits) and cost > max(mine, ok)), "requests": reqs,
            "can_request": cint(bool(limits) and doc.status not in _CLOSED
                                and not any(r["status"] == WAITING for r in reqs)
                                and frappe.has_permission(RepairCostApprovalRepo.DOCTYPE, "create"))}


def _rows(filters: dict, limits: dict, page_no: int = 1, size: int = 50) -> tuple[list[dict], dict]:
    rows, meta = RepairCostApprovalRepo.list(
        filters, fields=["name", "repair", "asset", "amount", "reason", "quotation", "status", "requested_by",
                         "decided_by", "decided_at", "decision_note", "creation"],
        page=page_no, page_size=size, order_by="creation desc")
    me = frappe.session.user
    mine = limit_of(me, limits)
    writable = frappe.has_permission(RepairCostApprovalRepo.DOCTYPE, "write")
    assets = names_of("AC Asset", "asset_name", [r.asset for r in rows])
    people = names_of("User", "full_name", [x for r in rows for x in (r.requested_by, r.decided_by)])
    for r in rows:
        r["asset_name"] = assets.get(r.asset, r.asset)
        r["requested_by_name"] = people.get(r.requested_by, "")
        r["decided_by_name"] = people.get(r.decided_by, "")
        r["can_decide"] = cint(r.status == WAITING and writable and r.requested_by != me and flt(r.amount) <= mine)
        r["over_my_limit"] = cint(r.status == WAITING and flt(r.amount) > mine)
    return rows, meta


def list_requests(status: str = "", page_no: int = 1, page_size: int = 20) -> dict:
    """Danh sách phiếu xin duyệt chi."""
    need(RepairCostApprovalRepo.DOCTYPE, "read")
    pg, size = page(page_no, page_size)
    limits = _active_limits()
    rows, meta = _rows({"status": status} if status else {}, limits, pg, size)
    return {"items": rows, "pagination": meta, "enabled": cint(bool(limits))}


def request_approval(repair: str, amount: float, reason: str, quotation: str = "") -> dict:
    """Xin duyệt chi cho một phiếu sửa đang mở."""
    need(RepairCostApprovalRepo.DOCTYPE, "create")
    row = frappe.db.get_value(_DT_REPAIR, repair, ["status", "asset_ref"], as_dict=True)
    if not row:
        nthrow(MSG.OPS_NOT_FOUND, label="phiếu sửa chữa", name=repair)
    if row.status in _CLOSED:
        bad_state("phiếu sửa chữa", row.status)
    if not _active_limits():
        nthrow(MSG.IMM09_LIMIT_NOT_CONFIGURED)
    if not (reason or "").strip():
        nthrow(MSG.OPS_REASON_REQUIRED)
    if RepairCostApprovalRepo.find_one({"repair": repair, "status": WAITING}):
        nthrow(MSG.IMM09_COST_REQUEST_PENDING)
    doc = RepairCostApprovalRepo.create({
        "repair": repair, "asset": row.asset_ref, "amount": flt(amount), "reason": reason.strip(),
        "quotation": quotation or None, "status": WAITING, "requested_by": frappe.session.user})
    log_audit_event(asset=row.asset_ref, event_type="repair_cost_requested", ref_doctype=doc.doctype,
                    ref_name=doc.name, to_status=WAITING,
                    change_summary=f"Xin duyệt chi {flt(amount):,.0f} đồng cho {repair}")
    _notify(doc, _approvers(flt(amount)), f"Xin duyệt chi {flt(amount):,.0f} đồng", reason.strip())
    return {"name": doc.name}


def decide(name: str, approve: int, note: str = "") -> dict:
    """Duyệt hoặc từ chối. Người xin không tự duyệt; số tiền không vượt hạn mức của mình."""
    doc = load(RepairCostApprovalRepo, name, LABEL, "write")
    if doc.status != WAITING:
        bad_state(LABEL, doc.status)
    if doc.requested_by == frappe.session.user:
        nthrow(MSG.OPS_SELF_APPROVE)
    if flt(doc.amount) > limit_of(frappe.session.user):
        nthrow(MSG.IMM09_OVER_MY_LIMIT)
    if not cint(approve) and not (note or "").strip():
        nthrow(MSG.OPS_REASON_REQUIRED)
    doc = move(RepairCostApprovalRepo, doc, APPROVED if cint(approve) else REJECTED, decided_by=frappe.session.user,
               decided_at=now_datetime(), decision_note=(note or "").strip())
    if cint(approve):
        log_audit_event(asset=doc.asset, event_type="repair_cost_approved", ref_doctype=doc.doctype,
                        ref_name=doc.name, from_status=WAITING, to_status=APPROVED,
                        change_summary=f"Duyệt chi {flt(doc.amount):,.0f} đồng cho {doc.repair}")
    else:
        log_audit_event(asset=doc.asset, event_type="repair_cost_rejected", ref_doctype=doc.doctype,
                        ref_name=doc.name, from_status=WAITING, to_status=REJECTED,
                        change_summary=f"Từ chối chi {flt(doc.amount):,.0f} đồng cho {doc.repair}")
    _notify(doc, [doc.requested_by], f"{doc.status}: chi {flt(doc.amount):,.0f} đồng", doc.decision_note or doc.reason)
    return {"name": doc.name, "status": doc.status}


def _approvers(amount: float) -> list[str]:
    """Người đủ hạn mức duyệt ``amount``, trừ người đang đăng nhập."""
    from assetcore.services.shared.ac_users import ac_user_names

    roles = [r for r, m in _active_limits().items() if m >= amount]
    users: list[str] = []
    for r in roles:
        users += sorted(ac_user_names(role=r))
    return [u for u in dict.fromkeys(users) if u != frappe.session.user]


def _notify(doc, users: list[str], subject: str, body: str) -> None:
    from assetcore.services.notifications import _dispatch

    _dispatch(users, subject, frappe.utils.escape_html(body or ""), doc)
