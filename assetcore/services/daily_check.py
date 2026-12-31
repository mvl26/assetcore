# Copyright (c) 2026, AssetCore Team
"""IMM-07 — kiểm tra máy đầu ca và nhật ký dùng máy (G4-07, PF-04).

Nhóm thiết bị nào có bảng kiểm đang dùng thì máy của nhóm đó phải được kiểm tra mỗi
ca. Một máy, một ngày, một ca chỉ có một phiếu. Có mục không đạt ⇒ phiếu «Không đạt»
và người kiểm tra được mời báo hỏng. Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md §1.
"""
from __future__ import annotations

import frappe
from frappe.utils import cint, flt, getdate, now_datetime, nowdate

from assetcore.repositories.daily_check_repo import DailyCheckRepo, DailyCheckTemplateRepo
from assetcore.services.shared.ac_users import department_scope
from assetcore.services.shared.permissions import rowscoped
from assetcore.services.shared.records import load, names_of, need, page
from assetcore.utils.lifecycle import log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook

LABEL = "phiếu kiểm tra"
PASS, FAIL = "Đạt", "Không đạt"
SHIFTS = ("Sáng", "Chiều", "Đêm")
_DT_ASSET = "AC Asset"


def current_shift() -> str:
    """Ca hiện tại: 6–14 giờ Sáng, 14–22 giờ Chiều, còn lại Đêm."""
    h = now_datetime().hour
    return SHIFTS[0] if 6 <= h < 14 else SHIFTS[1] if 14 <= h < 22 else SHIFTS[2]


# ── Hook DocType ─────────────────────────────────────────────────────────────

def validate_template(doc) -> None:
    """Mỗi nhóm thiết bị chỉ có một bảng kiểm đang dùng."""
    if not doc.items:
        nthrow_in_hook(MSG.IMM07_CHECK_ITEMS_REQUIRED)
    if cint(doc.is_active):
        other = DailyCheckTemplateRepo.active_by_category().get(doc.asset_category)
        if other and other != doc.name:
            nthrow_in_hook(MSG.IMM07_TEMPLATE_DUPLICATE)


def validate_daily_check(doc) -> None:
    """Suy kết quả từ từng mục; chặn ghi hai lần trong một ca và ghi cho ngày mai."""
    if not doc.items:
        nthrow_in_hook(MSG.IMM07_CHECK_ITEMS_REQUIRED)
    if getdate(doc.check_date) > getdate(nowdate()):
        nthrow_in_hook(MSG.IMM07_CHECK_FUTURE)
    if flt(doc.run_hours) < 0 or flt(doc.run_hours) > 24:
        nthrow_in_hook(MSG.IMM07_RUN_HOURS_INVALID)
    dup = DailyCheckRepo.find_one({"asset": doc.asset, "check_date": doc.check_date,
                                   "shift": doc.shift, "name": ["!=", doc.name or ""]})
    if dup:
        nthrow_in_hook(MSG.IMM07_CHECK_DUPLICATE)
    failed = [i for i in doc.items if not cint(i.passed)]
    if any(not (i.note or "").strip() for i in failed):
        nthrow_in_hook(MSG.IMM07_CHECK_NOTE_REQUIRED)
    doc.result = FAIL if failed else PASS


# ── Đọc ──────────────────────────────────────────────────────────────────────

def get_shift_board(check_date: str | None = None, shift: str | None = None) -> dict:
    """Máy phải kiểm tra trong ca, kèm nội dung kiểm và kết quả đã ghi."""
    need(DailyCheckRepo.DOCTYPE, "read")
    day = str(getdate(check_date or nowdate()))
    shift = shift if shift in SHIFTS else current_shift()
    limited, dept = department_scope()
    by_cat = DailyCheckTemplateRepo.active_by_category()
    base = {"date": day, "shift": shift, "shifts": list(SHIFTS), "configured": cint(bool(by_cat)),
            "needs_department": cint(limited and not dept), "items": [], "done": 0, "failed": 0}
    if limited and not dept:
        return base
    assets = DailyCheckRepo.assets_to_check(list(by_cat), dept)
    done = DailyCheckRepo.of_shift(day, shift, [a.name for a in assets])
    labels = DailyCheckTemplateRepo.labels(list(by_cat.values()))
    locs = names_of("AC Location", "location_name", [a.location for a in assets])
    depts = names_of("AC Department", "department_name", [a.department for a in assets])
    for a in assets:
        got = done.get(a.name) or {}
        base["items"].append({
            "asset": a.name, "asset_name": a.asset_name or a.name,
            "location_name": locs.get(a.location, ""), "department_name": depts.get(a.department, ""),
            "checks": labels.get(by_cat[a.asset_category], []),
            "check": got.get("name") or "", "result": got.get("result") or "",
            "run_hours": flt(got.get("run_hours")), "incident_report": got.get("incident_report") or "",
        })
    base["done"] = len(done)
    base["failed"] = sum(1 for r in done.values() if r.result == FAIL)
    return base


@rowscoped
def list_checks(asset: str = "", page_no: int = 1, page_size: int = 20) -> dict:
    """Nhật ký dùng máy, mới nhất trước."""
    need(DailyCheckRepo.DOCTYPE, "read")
    pg, size = page(page_no, page_size)
    limited, dept = department_scope()
    flt_: dict = {"asset": asset} if asset else {}
    if limited:
        flt_["department"] = dept or "__chua_gan_khoa__"
    rows, meta = DailyCheckRepo.list(flt_, fields=["name", "asset", "check_date", "shift", "result",
                                                   "run_hours", "checked_by", "incident_report"],
                                     page=pg, page_size=size, order_by="check_date desc, creation desc")
    assets = names_of(_DT_ASSET, "asset_name", [r.asset for r in rows])
    people = names_of("User", "full_name", [r.checked_by for r in rows])
    for r in rows:
        r["asset_name"] = assets.get(r.asset, r.asset)
        r["checked_by_name"] = people.get(r.checked_by, "")
    return {"items": rows, "pagination": meta}


# ── Ghi ──────────────────────────────────────────────────────────────────────

def record_check(asset: str, items: list[dict], *, check_date: str | None = None, shift: str = "",
                 run_hours: float = 0, note: str = "") -> dict:
    """Ghi phiếu kiểm tra một máy trong ca."""
    need(DailyCheckRepo.DOCTYPE, "create")
    a = frappe.db.get_value(_DT_ASSET, asset, ["name", "department"], as_dict=True)
    if not a:
        nthrow(MSG.OPS_NOT_FOUND, label="thiết bị", name=asset)
    limited, dept = department_scope()
    if limited and (not dept or a.department != dept):
        nthrow(MSG.OPS_FORBIDDEN)
    doc = DailyCheckRepo.create({
        "asset": asset, "department": a.department, "check_date": check_date or nowdate(),
        "shift": shift or current_shift(), "run_hours": flt(run_hours), "note": note,
        "checked_by": frappe.session.user, "checked_at": now_datetime(),
        "items": [{"label": i.get("label"), "passed": cint(i.get("passed")), "note": i.get("note") or ""}
                  for i in items or []],
    })
    log_audit_event(asset=asset, event_type="daily_check_recorded", ref_doctype=doc.doctype,
                    ref_name=doc.name, to_status=doc.result,
                    change_summary=f"Kiểm tra đầu ca {doc.shift} {doc.check_date}: {doc.result}")
    return {"name": doc.name, "result": doc.result}


def link_incident(name: str, incident: str) -> dict:
    """Gắn phiếu báo hỏng vừa gửi vào phiếu kiểm tra không đạt của chính máy đó."""
    doc = load(DailyCheckRepo, name, LABEL, "write")
    limited, dept = department_scope()
    if limited and (not dept or doc.department != dept):
        nthrow(MSG.OPS_FORBIDDEN)
    if frappe.db.get_value("Incident Report", incident, "asset") != doc.asset:
        nthrow(MSG.OPS_NOT_FOUND, label="báo hỏng", name=incident)
    DailyCheckRepo.set_values(name, {"incident_report": incident})
    return {"name": name, "incident_report": incident}


# ── Bảng kiểm ────────────────────────────────────────────────────────────────

@rowscoped
def list_templates() -> list[dict]:
    """Mọi bảng kiểm kèm nội dung."""
    need(DailyCheckTemplateRepo.DOCTYPE, "read")
    rows, _ = DailyCheckTemplateRepo.list(
        {}, fields=["name", "template_name", "asset_category", "is_active"], page_size=100,
        order_by="template_name asc")
    labels = DailyCheckTemplateRepo.labels([r.name for r in rows])
    cats = names_of("AC Asset Category", "category_name", [r.asset_category for r in rows])
    for r in rows:
        r["checks"] = labels.get(r.name, [])
        r["category_name"] = cats.get(r.asset_category, r.asset_category)
    return rows


def save_template(payload: dict) -> dict:
    """Tạo hoặc sửa bảng kiểm."""
    name = payload.get("name")
    if name:
        doc = load(DailyCheckTemplateRepo, name, "bảng kiểm", "write")
    else:
        need(DailyCheckTemplateRepo.DOCTYPE, "create")
        doc = frappe.new_doc(DailyCheckTemplateRepo.DOCTYPE)
    doc.template_name = (payload.get("template_name") or "").strip()
    doc.asset_category = payload.get("asset_category")
    doc.is_active = cint(payload.get("is_active", 1))
    doc.set("items", [{"label": str(c).strip()} for c in payload.get("checks") or [] if str(c).strip()])
    DailyCheckTemplateRepo.save(doc)
    log_audit_event(asset="", event_type="daily_check_template_saved", ref_doctype=doc.doctype,
                    ref_name=doc.name, change_summary=f"Lưu bảng kiểm đầu ca {doc.template_name}")
    return {"name": doc.name}
