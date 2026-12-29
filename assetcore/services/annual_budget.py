# Copyright (c) 2026, AssetCore Team
"""IMM-01 — ngân sách thiết bị hằng năm (G1-08).

Khoản mục dùng đúng ``cost_type`` của sổ chi phí nên «đã chi» luôn truy về từng chứng
từ. Người lập gửi; kế toán duyệt hoặc trả lại; người gửi không tự duyệt.
Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md §5.
"""
from __future__ import annotations

import frappe
from frappe.utils import cint, flt, getdate, now_datetime, nowdate

from assetcore.repositories.planning_repo import AnnualBudgetRepo
from assetcore.services.shared import rbac
from assetcore.services.shared.records import bad_state, load, move, names_of, need
from assetcore.utils.lifecycle import log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook

LABEL = "ngân sách năm"
DRAFT, SENT, APPROVED = "Nháp", "Đã gửi", "Đã duyệt"
RESERVE = "Dự phòng"
#: Người giữ quyền cấu hình kế toán duyệt ngân sách.
APPROVE_CAP = "accounting.configure"


def categories() -> list[str]:
    """Các khoản của ngân sách, theo thứ tự khai trong DocType."""
    return frappe.get_meta("IMM Annual Budget Line").get_field("category").options.split("\n")


def validate_budget(doc) -> None:
    """Mỗi khoản một dòng; cộng tổng."""
    if not 2000 <= cint(doc.budget_year) <= 2100:
        nthrow_in_hook(MSG.IMM13_PLAN_YEAR_INVALID)
    cats = [r.category for r in doc.lines]
    if len(cats) != len(set(cats)):
        nthrow_in_hook(MSG.IMM01_BUDGET_DUPLICATE_LINE)
    doc.total_amount = sum(flt(r.planned_amount) for r in doc.lines)


def get_budget(year: int) -> dict:
    """Dự toán một năm, đặt cạnh kế hoạch và số đã chi của năm trước, năm đó."""
    need(AnnualBudgetRepo.DOCTYPE, "read")
    year = cint(year) or getdate(nowdate()).year
    doc, prev = AnnualBudgetRepo.get(str(year)), AnnualBudgetRepo.get(str(year - 1))
    plan = {r.category: r for r in doc.lines} if doc else {}
    prev_plan = {r.category: flt(r.planned_amount) for r in prev.lines} if prev else {}
    spent, prev_spent = AnnualBudgetRepo.spent(year), AnnualBudgetRepo.spent(year - 1)
    lines = [{
        "category": c, "planned": flt(plan[c].planned_amount) if c in plan else 0.0,
        "note": (plan[c].note or "") if c in plan else "", "spent": spent.get(c, 0.0),
        "prev_planned": prev_plan.get(c, 0.0), "prev_spent": prev_spent.get(c, 0.0),
    } for c in categories()]
    status = doc.status if doc else DRAFT
    me = frappe.session.user
    people = names_of("User", "full_name", [doc.submitted_by, doc.decided_by]) if doc else {}
    return {
        "year": year, "status": status, "exists": cint(bool(doc)), "lines": lines,
        "total": sum(x["planned"] for x in lines), "spent": sum(x["spent"] for x in lines),
        "prev_total": sum(x["prev_planned"] for x in lines), "prev_spent": sum(x["prev_spent"] for x in lines),
        "quarters": AnnualBudgetRepo.spent_by_quarter(year),
        "return_reason": (doc.return_reason or "") if doc else "",
        "submitted_by_name": people.get(doc.submitted_by, "") if doc else "",
        "decided_by_name": people.get(doc.decided_by, "") if doc else "",
        "can_edit": cint(status == DRAFT and rbac.can("budget.write")),
        "can_submit": cint(bool(doc) and status == DRAFT and flt(doc.total_amount) > 0 and rbac.can("budget.write")),
        "can_decide": cint(status == SENT and rbac.can(APPROVE_CAP) and doc.submitted_by != me),
    }


def save_budget(year: int, lines: list[dict]) -> dict:
    """Lưu dự toán khi còn Nháp."""
    rbac.require("budget.write")
    year = cint(year)
    doc = AnnualBudgetRepo.get(str(year))
    if doc and doc.status != DRAFT:
        bad_state(LABEL, doc.status)
    allowed = set(categories())
    rows = []
    for x in lines or []:
        amount = flt(x.get("planned"))
        if x.get("category") not in allowed or amount < 0:
            nthrow(MSG.IMM01_BUDGET_LINE_INVALID, category=x.get("category") or "")
        if amount or (x.get("note") or "").strip():
            rows.append({"category": x["category"], "planned_amount": amount, "note": x.get("note") or ""})
    doc = doc or frappe.new_doc(AnnualBudgetRepo.DOCTYPE)
    doc.budget_year = year
    doc.set("lines", rows)
    AnnualBudgetRepo.save(doc)
    log_audit_event(asset="", event_type="annual_budget_saved", ref_doctype=doc.doctype, ref_name=doc.name,
                    change_summary=f"Lưu dự toán {year}: {flt(doc.total_amount):,.0f} đồng")
    return get_budget(year)


def submit_budget(year: int) -> dict:
    """Gửi kế toán xem."""
    rbac.require("budget.write")
    doc = load(AnnualBudgetRepo, str(cint(year)), LABEL)
    if doc.status != DRAFT or flt(doc.total_amount) <= 0:
        bad_state(LABEL, doc.status)
    move(AnnualBudgetRepo, doc, SENT, submitted_by=frappe.session.user, submitted_at=now_datetime(), return_reason="")
    log_audit_event(asset="", event_type="annual_budget_submitted", ref_doctype=doc.doctype, ref_name=doc.name,
                    from_status=DRAFT, to_status=SENT, change_summary=f"Gửi duyệt dự toán {year}")
    return get_budget(year)


def decide_budget(year: int, approve: int, reason: str = "") -> dict:
    """Kế toán duyệt, hoặc trả lại kèm lý do."""
    rbac.require(APPROVE_CAP)
    doc = load(AnnualBudgetRepo, str(cint(year)), LABEL)
    if doc.status != SENT:
        bad_state(LABEL, doc.status)
    if doc.submitted_by == frappe.session.user:
        nthrow(MSG.OPS_SELF_APPROVE)
    if not cint(approve) and not (reason or "").strip():
        nthrow(MSG.OPS_REASON_REQUIRED)
    move(AnnualBudgetRepo, doc, APPROVED if cint(approve) else DRAFT, decided_by=frappe.session.user,
         decided_at=now_datetime(), return_reason="" if cint(approve) else reason.strip())
    if cint(approve):
        log_audit_event(asset="", event_type="annual_budget_approved", ref_doctype=doc.doctype, ref_name=doc.name,
                        from_status=SENT, to_status=APPROVED, change_summary=f"Duyệt dự toán {year}")
    else:
        log_audit_event(asset="", event_type="annual_budget_returned", ref_doctype=doc.doctype, ref_name=doc.name,
                        from_status=SENT, to_status=DRAFT, change_summary=f"Trả lại dự toán {year}: {reason.strip()}")
    return get_budget(year)
