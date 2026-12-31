# Copyright (c) 2026, AssetCore Team
"""IMM-13 — kế hoạch thay máy hằng năm (G1-06, G6-16).

Danh sách gợi ý tính trực tiếp từ dữ liệu thật: tuổi máy, tiền sửa so với nguyên giá,
số lần hỏng. Kế hoạch duyệt xong thì từng máy sinh một đề nghị mua loại «Replacement».
Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md §4.
"""
from __future__ import annotations

import frappe
from frappe.utils import add_months, cint, date_diff, flt, getdate, now_datetime, nowdate

from assetcore.repositories.planning_repo import ReplacementPlanRepo
from assetcore.services.shared import legal_config, rbac
from assetcore.services.shared.records import bad_state, load, move, names_of, need
from assetcore.utils.lifecycle import log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook

LABEL = "kế hoạch thay máy"
DRAFT, APPROVED = "Nháp", "Đã duyệt"
_WINDOW_MONTHS = 24
_MANY_REPAIRS = 6


def score_asset(row: dict, ratio_pct: float, today=None) -> dict:
    """Chấm một máy. ``score`` 0–100; ``reasons`` rỗng ⇒ chưa cần xét thay."""
    age = max(0.0, date_diff(today or nowdate(), row["used_from"]) / 365.25) if row.get("used_from") else None
    life, price = flt(row.get("useful_life_years")), flt(row.get("gross_purchase_amount"))
    cost, n = flt(row.get("repair_cost")), cint(row.get("repairs"))
    ratio = cost / price * 100 if price > 0 else 0.0
    reasons, score = [], 0.0
    if age is not None and life > 0 and age > life:
        reasons.append(f"Quá tuổi thọ {life:.0f} năm")
        score += 30
    if ratio > ratio_pct:
        reasons.append(f"Tiền sửa bằng {ratio:.0f}% giá mua")
        score += 30
    if n >= _MANY_REPAIRS:
        reasons.append(f"Hỏng {n} lần trong 2 năm")
        score += 20
    if reasons and age is not None and life > 0:
        score += min(20.0, age / life * 10)
    return {"age_years": None if age is None else round(age, 1), "life_years": life or None,
            "repair_ratio": round(ratio, 1), "repairs": n, "repair_cost": cost,
            "reasons": reasons, "score": round(score, 1)}


def list_candidates(limit: int = 100) -> dict:
    """Máy nên xem xét thay, điểm cao đứng trước."""
    need(ReplacementPlanRepo.DOCTYPE, "read")
    ratio = legal_config.get_parameter("REPAIR_COST_RATIO_ALERT_PCT", cast=float)
    out, no_age = [], 0
    rows = ReplacementPlanRepo.signals(str(add_months(nowdate(), -_WINDOW_MONTHS)))
    for r in rows:
        s = score_asset(r, ratio)
        no_age += cint(s["age_years"] is None or not s["life_years"])
        if s["reasons"]:
            out.append({"asset": r.asset, "asset_name": r.asset_name or r.asset, "department": r.department,
                        "price": flt(r.gross_purchase_amount), **s})
    out.sort(key=lambda x: (-x["score"], x["asset"]))
    total, out = len(out), out[:max(1, min(cint(limit) or 100, 300))]
    depts = names_of("AC Department", "department_name", [x["department"] for x in out])
    for x in out:
        x["department_name"] = depts.get(x["department"], "")
    return {"items": out, "total": total, "assets": len(rows), "missing_age": no_age, "ratio_pct": ratio}


def validate_plan(doc) -> None:
    """Không trùng máy; cộng tổng; kế hoạch đã duyệt thì khoá danh sách."""
    if not 2000 <= cint(doc.plan_year) <= 2100:
        nthrow_in_hook(MSG.IMM13_PLAN_YEAR_INVALID)
    assets = [i.asset for i in doc.get("items")]
    if len(assets) != len(set(assets)):
        nthrow_in_hook(MSG.IMM13_PLAN_DUPLICATE_ASSET)
    doc.total_cost = sum(flt(i.estimated_cost) for i in doc.get("items"))


def get_plan(year: int) -> dict:
    """Kế hoạch của một năm; chưa lập ⇒ khung rỗng."""
    need(ReplacementPlanRepo.DOCTYPE, "read")
    doc = ReplacementPlanRepo.get(str(cint(year)))
    out = {"year": cint(year), "status": DRAFT, "items": [], "total_cost": 0.0, "exists": 0,
           "approved_by_name": "", "approved_at": ""}
    if doc:
        names = names_of("AC Asset", "asset_name", [i.asset for i in doc.get("items")])
        out.update(status=doc.status, total_cost=flt(doc.total_cost), exists=1,
                   approved_by_name=names_of("User", "full_name", [doc.approved_by]).get(doc.approved_by, ""),
                   approved_at=str(doc.approved_at or ""),
                   items=[{"asset": i.asset, "asset_name": names.get(i.asset, i.asset), "reasons": i.reasons or "",
                           "score": flt(i.score), "estimated_cost": flt(i.estimated_cost),
                           "needs_request": i.needs_request or ""} for i in doc.get("items")])
    draft = out["status"] == DRAFT
    out["can_edit"] = cint(draft and frappe.has_permission(ReplacementPlanRepo.DOCTYPE, "write"))
    out["can_approve"] = cint(draft and out["items"] and rbac.can("needs.submit"))
    out["can_create_needs"] = cint(not draft and rbac.can("needs.create"))
    return out


def save_plan(year: int, items: list[dict]) -> dict:
    """Lưu danh sách máy cần thay của năm (khi còn Nháp)."""
    doc = ReplacementPlanRepo.get(str(cint(year)))
    need(ReplacementPlanRepo.DOCTYPE, "write" if doc else "create")
    if doc and doc.status != DRAFT:
        bad_state(LABEL, doc.status)
    doc = doc or frappe.new_doc(ReplacementPlanRepo.DOCTYPE)
    doc.plan_year = cint(year)
    doc.set("items", [{"asset": i.get("asset"), "reasons": i.get("reasons") or "", "score": flt(i.get("score")),
                       "estimated_cost": flt(i.get("estimated_cost"))} for i in items or []])
    ReplacementPlanRepo.save(doc)
    log_audit_event(asset="", event_type="replacement_plan_saved", ref_doctype=doc.doctype, ref_name=doc.name,
                    change_summary=f"Lưu kế hoạch thay máy {doc.plan_year}: {len(doc.get('items'))} máy")
    return get_plan(doc.plan_year)


def approve_plan(year: int) -> dict:
    """Duyệt kế hoạch."""
    rbac.require("needs.submit")
    doc = load(ReplacementPlanRepo, str(cint(year)), LABEL)
    if doc.status != DRAFT or not doc.get("items"):
        bad_state(LABEL, doc.status)
    if any(flt(i.estimated_cost) <= 0 for i in doc.get("items")):
        nthrow(MSG.IMM13_PLAN_COST_REQUIRED)
    move(ReplacementPlanRepo, doc, APPROVED, approved_by=frappe.session.user, approved_at=now_datetime())
    log_audit_event(asset="", event_type="replacement_plan_approved", ref_doctype=doc.doctype, ref_name=doc.name,
                    from_status=DRAFT, to_status=APPROVED,
                    change_summary=f"Duyệt kế hoạch thay máy {doc.plan_year}")
    return get_plan(doc.plan_year)


def create_needs_request(year: int, asset: str) -> dict:
    """Sinh một đề nghị mua thay cho ``asset`` từ kế hoạch đã duyệt (không sinh hai lần)."""
    rbac.require("needs.create")
    doc = load(ReplacementPlanRepo, str(cint(year)), LABEL)
    if doc.status != APPROVED:
        bad_state(LABEL, doc.status)
    row = next((i for i in doc.get("items") if i.asset == asset), None)
    if not row:
        nthrow(MSG.OPS_NOT_FOUND, label="máy trong kế hoạch", name=asset)
    if row.needs_request:
        return {"name": row.needs_request, "created": 0}
    a = frappe.get_cached_doc("AC Asset", asset)
    nr = frappe.new_doc("IMM Needs Request")
    nr.update({
        "request_type": "Replacement", "request_date": nowdate(), "requesting_department": a.department,
        "device_category": a.asset_category, "device_model_ref": a.device_model, "quantity": 1,
        "target_year": doc.plan_year, "replacement_for_asset": asset,
        "clinical_justification": f"Thay {a.asset_name}, theo kế hoạch thay máy {doc.plan_year}. "
                                  f"Lý do: {row.reasons or 'xem hồ sơ thiết bị'}.",
    })
    nr.insert()
    frappe.db.set_value(row.doctype, row.name, "needs_request", nr.name)
    log_audit_event(asset=asset, event_type="replacement_needs_created", ref_doctype=nr.doctype, ref_name=nr.name,
                    change_summary=f"Tạo đề nghị mua thay máy từ kế hoạch {doc.plan_year}")
    return {"name": nr.name, "created": 1}
