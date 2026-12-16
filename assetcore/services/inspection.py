# Copyright (c) 2026, AssetCore Team
"""IMM-11 — Phân hệ KIỂM ĐỊNH (pháp lý) TTBYT — P1-E2 (G5-08, G5-10).

Spec: docs/imm-11/02 §P1-E2 (BR-11-21…38), 04 §P1-E2.3, 05 §P1-E2.
Khác hiệu chuẩn (services/imm11.py): kết luận pháp lý Đạt/Không đạt + giấy chứng nhận
+ lộ trình theo TT 05/2022/TT-BYT Đ5, Đ8 (sửa bởi TT 24/2026/TT-BYT). Hai phân hệ KHÔNG
đọc trạng thái của nhau (BR-11-29); điểm chạm duy nhất là khoá nhiều nguồn BR-00-59.

ADR-IMM11-14: MỌI khoá vì kiểm định là ``AC Asset Service Hold`` nguồn
``IMM Asset Inspection`` (kể cả khoá "trước khi đưa vào sử dụng" lúc tài sản còn
``Commissioned``) — không có cổng riêng; cổng BR-00-59 trong
``imm00.transition_asset_status`` + nút Desk tự chặn với ``reason`` nêu văn bản.

Mọi ngưỡng pháp lý (danh mục, mốc lộ trình, chu kỳ, mốc nhắc) đọc từ
``IMM Inspection Regulation`` (legal_config) — không viết cứng. Mọi hàm ghi nhận
``today`` (mặc định hôm nay) để test giả lập ngày, không sửa đồng hồ máy.

Module KHÔNG có ``@frappe.whitelist`` — endpoint ở ``api/imm11.py``.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import json

import frappe
from frappe.utils import add_days, add_months, cint, flt, get_fullname, getdate, nowdate

from assetcore.repositories.inspection_repo import (
    OPEN_STATES,
    InspectionAssetRepo,
    InspectionRegulationRepo,
    InspectionRepo,
    department_head,
    departments_headed_by,
    users_with_roles,
)
from assetcore.services import asset_hold
from assetcore.services.shared import legal_config, working_days
from assetcore.utils.lifecycle import create_lifecycle_event, log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook

DT_INSPECTION = "IMM Asset Inspection"
DT_REGULATION = "IMM Inspection Regulation"
DT_ASSET = "AC Asset"
HOLD_SOURCE = DT_INSPECTION          # nguồn khoá BR-00-59 (ADR-IMM11-14)
DT_REPAIR = "Asset Repair"

#: 6 trường kiểm định trên ``AC Asset`` (section_inspection, ac_asset.json) chỉ hệ thống
#: ghi — save/API ghi tài sản bị trả về giá trị đang lưu (SEC-03).
COMPUTED_ASSET_FIELDS: tuple[str, ...] = (
    "requires_inspection", "inspection_status", "purchase_date_basis",
    "last_inspection_date", "next_inspection_due", "inspection_legal_deadline",
)

DEADLINE_BEFORE_USE = "Trước khi đưa vào sử dụng"
DEADLINE_FIXED = "Trước ngày cố định"

RESULT_PASS = "Đạt"
RESULT_FAIL = "Không đạt"

TYPE_FIRST = "Lần đầu"
TYPE_PERIODIC = "Định kỳ"
TYPE_AFTER_REPAIR = "Sau sửa chữa"
TYPE_AD_HOC = "Đột xuất"
INSPECTION_TYPES = (TYPE_FIRST, TYPE_PERIODIC, TYPE_AFTER_REPAIR, TYPE_AD_HOC)

REGIME_RADIATION = "Bức xạ (NLNT)"

ROLE_MANAGER = "Inspection Manager"
ROLE_USER = "Inspection User"
ROLE_RSO = "Radiation Safety Officer"
_ADMIN_ROLES = frozenset({"AssetCore Super Admin", "System Manager"})

#: Trạng thái tài sản không chuyển lifecycle khi khoá — chỉ đặt khoá (cổng BR-00-59
#: giữ thiết bị khi phiếu kia đóng). ``Commissioned``: cổng chặn ``→ Active``.
_HOLD_ONLY_STATES = ("Commissioned", "Out of Service", "Under Repair", "Calibrating",
                     "Under Maintenance")
_DEFAULT_REMINDER_DAYS = (60, 30, 7)
_DEFAULT_PLAN_LEAD = 60
_DUE_SOON_DAYS = 30


class InspectionStatus:
    """SSoT literal — cùng options ``AC Asset.inspection_status``."""

    NOT_INSPECTED = "Chưa kiểm định"
    PASSED = "Đạt"
    FAILED = "Không đạt"
    OVERDUE = "Quá hạn"
    NOT_APPLICABLE = "Không áp dụng"


class InspectionState:
    """Trạng thái workflow ``IMM Asset Inspection`` (02 §P1-E2.5)."""

    PLANNED = "Planned"
    SCHEDULED = "Scheduled"
    PERFORMED = "Performed"
    VERIFIED = "Verified"
    REJECTED = "Rejected"
    CANCELLED = "Cancelled"


#: Lý do khoá theo dòng bảng quyết định 04 §P1-E2.3.1.
LOCK_FAILED = "failed"
LOCK_EXPIRED = "expired"
LOCK_FIRST_USE = "first_use"
LOCK_ROADMAP = "roadmap"


# ═══════════════════════════════════════════════════════════════════════════
# Thuần (không DB) — test đơn vị trực tiếp
# ═══════════════════════════════════════════════════════════════════════════

def _d(value: Any) -> date | None:
    return getdate(value) if value else None


def _fmt(value: Any) -> str:
    d = _d(value)
    return d.strftime("%d/%m/%Y") if d else ""


def resolve_deadline_rule(rules: Iterable[dict], basis: Any) -> dict | None:
    """BR-11-22 — dòng lộ trình có ``purchased_from ≤ basis ≤ purchased_to``.

    Đầu trống = không giới hạn. ``basis`` trống (chưa có ngày nghiệm thu) ⇒ ``None``.
    """
    b = _d(basis)
    if b is None:
        return None
    for r in rules or []:
        lo, hi = _d(r.get("purchased_from")), _d(r.get("purchased_to"))
        if (lo is None or lo <= b) and (hi is None or b <= hi):
            return r
    return None


def compute_legal_deadline(rule: dict | None, basis: Any) -> date | None:
    """Mốc lộ trình: ``Trước ngày cố định`` ⇒ ``fixed_deadline``; trước sử dụng ⇒ ngày nghiệm thu."""
    if not rule:
        return None
    if rule.get("deadline_type") == DEADLINE_FIXED:
        return _d(rule.get("fixed_deadline"))
    return _d(basis)


def compute_status(*, applicable: bool, last_result: str | None,
                   last_pass_until: Any, rule: dict | None,
                   required_before_first_use: bool = True,
                   today: Any) -> tuple[str, str | None]:
    """Bảng quyết định 04 §P1-E2.3.1 → ``(inspection_status, lock_kind | None)``."""
    t = getdate(today)
    if not applicable:
        return InspectionStatus.NOT_APPLICABLE, None
    if last_result == RESULT_FAIL:
        return InspectionStatus.FAILED, LOCK_FAILED
    until = _d(last_pass_until)
    if until is not None:
        if until >= t:
            return InspectionStatus.PASSED, None
        return InspectionStatus.OVERDUE, LOCK_EXPIRED
    if rule:
        if rule.get("deadline_type") == DEADLINE_BEFORE_USE:
            if required_before_first_use:
                return InspectionStatus.NOT_INSPECTED, LOCK_FIRST_USE
            return InspectionStatus.NOT_INSPECTED, None
        deadline = _d(rule.get("fixed_deadline"))
        if deadline is not None and t >= deadline:
            return InspectionStatus.OVERDUE, LOCK_ROADMAP
    return InspectionStatus.NOT_INSPECTED, None


def reminder_send_date(due: Any, offset_days: int, holidays: Any = None) -> date:
    """BR-11-33 — ``due − offset`` (ngày lịch); rơi vào ngày nghỉ ⇒ ngày làm việc liền trước."""
    d = getdate(add_days(getdate(due), -int(offset_days)))
    if working_days.is_working_day(d, holidays):
        return d
    return working_days.add_working_days(d, -1, holidays)


def parse_reminder_days(raw: Any) -> list[int]:
    """``"60,30,7"`` → ``[60, 30, 7]`` (giảm dần, bỏ trùng). Sai định dạng ⇒ ``ValueError``."""
    if raw in (None, ""):
        return list(_DEFAULT_REMINDER_DAYS)
    out: set[int] = set()
    for part in str(raw).replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        n = int(part)
        if n <= 0:
            raise ValueError(part)
        out.add(n)
    if not out:
        raise ValueError(raw)
    return sorted(out, reverse=True)


def _ranges_overlap(a: dict, b: dict) -> bool:
    lo_a, hi_a = _d(a.get("purchased_from")) or date.min, _d(a.get("purchased_to")) or date.max
    lo_b, hi_b = _d(b.get("purchased_from")) or date.min, _d(b.get("purchased_to")) or date.max
    return lo_a <= hi_b and lo_b <= hi_a


# ═══════════════════════════════════════════════════════════════════════════
# Đọc cấu hình
# ═══════════════════════════════════════════════════════════════════════════

def effective_regulation(regulation: str | None, on_date: Any = None) -> dict | None:
    """Dòng regulation nếu đang hiệu lực vào ``on_date`` (kèm ``rules``), ngược lại ``None``."""
    if not regulation:
        return None
    rec = legal_config.get_effective_record(
        DT_REGULATION, on_date, filters={"name": regulation},
        fields=InspectionRegulationRepo.FIELDS)
    if not rec:
        return None
    rec = frappe._dict(rec)
    rec.rules = InspectionRegulationRepo.rules(rec.name)
    return rec


def effective_regulation_for_model(model: str | None, on_date: Any = None) -> dict | None:
    """Regulation của model còn hiệu lực ⇒ dict; model không thuộc danh mục ⇒ ``None``."""
    if not model:
        return None
    return effective_regulation(InspectionAssetRepo.model_regulation(model), on_date)


def effective_regulation_for_asset(asset: str, on_date: Any = None) -> dict | None:
    """BR-11-21 — model.inspection_regulation còn hiệu lực ⇒ dict; ngược lại ``None``."""
    model = frappe.db.get_value(DT_ASSET, asset, "device_model")
    return effective_regulation(InspectionAssetRepo.model_regulation(model), on_date)


def _asset_has_fields() -> bool:
    return frappe.get_meta(DT_ASSET).has_field("inspection_status")


# ═══════════════════════════════════════════════════════════════════════════
# Khoá (ADR-IMM11-14)
# ═══════════════════════════════════════════════════════════════════════════

def _active_inspection_holds(asset: str) -> list[dict]:
    return [h for h in asset_hold.active_holds(asset) if h["source_doctype"] == HOLD_SOURCE]


def _is_open_after_repair(source_name: str) -> bool:
    """Khoá BR-11-27 (phiếu Sau sửa chữa chưa xong) không bị gỡ bởi trạng thái cũ."""
    row = frappe.db.get_value(DT_INSPECTION, source_name,
                              ["docstatus", "workflow_state", "inspection_type"], as_dict=True)
    return bool(row and row.docstatus == 0 and row.workflow_state in OPEN_STATES
                and row.inspection_type == TYPE_AFTER_REPAIR)


def place_inspection_hold(asset: str, inspection_name: str, reason: str, *,
                          actor: str | None = None, force_oos: bool = False) -> str:
    """Đặt khoá nguồn kiểm định; tài sản đang dùng (``Active``) ⇒ chuyển ``Out of Service``.

    ``force_oos`` (Không đạt, BR-11-25): mọi trạng thái trừ ``Commissioned`` đều về OoS.
    """
    from assetcore.services.imm00 import transition_asset_status  # noqa: PLC0415

    actor = actor or frappe.session.user
    status = frappe.db.get_value(DT_ASSET, asset, "lifecycle_status") or ""
    hold_only = _HOLD_ONLY_STATES if not force_oos else ("Commissioned", "Out of Service")
    if status in hold_only or status in ("", "Draft", "Decommissioned"):
        if status == "Decommissioned":
            return ""
        return asset_hold.place_hold(asset, HOLD_SOURCE, inspection_name,
                                     reason=reason, actor=actor)
    transition_asset_status(asset, "Out of Service", actor=actor, reason=reason,
                            root_doctype=HOLD_SOURCE, root_record=inspection_name)
    return frappe.db.get_value(asset_hold.DOCTYPE, {
        "asset": asset, "source_doctype": HOLD_SOURCE, "source_name": inspection_name,
        "is_active": 1}, "name") or ""


def release_inspection_holds(asset: str, note: str, *, actor: str | None = None,
                             keep_after_repair: bool = False,
                             source_name: str | None = None) -> int:
    """Gỡ khoá nguồn kiểm định. ``keep_after_repair`` giữ khoá của phiếu Sau sửa chữa còn mở."""
    actor = actor or frappe.session.user
    released = 0
    for h in _active_inspection_holds(asset):
        if source_name and h["source_name"] != source_name:
            continue
        if keep_after_repair and _is_open_after_repair(h["source_name"]):
            continue
        released += asset_hold.release_holds(asset, HOLD_SOURCE, h["source_name"],
                                             actor=actor, note=note)
    return released


def _restore_if_free(asset: str, source_name: str, *, actor: str | None = None) -> str:
    """Đang OoS ⇒ thử về ``Active`` (cổng BR-00-59 giữ OoS nếu còn khoá nguồn khác)."""
    from assetcore.services.imm00 import transition_asset_status  # noqa: PLC0415

    status = frappe.db.get_value(DT_ASSET, asset, "lifecycle_status")
    if status != "Out of Service":
        return status
    return transition_asset_status(asset, "Active", actor=actor or frappe.session.user,
                                   reason="Hết khoá kiểm định",
                                   root_doctype=HOLD_SOURCE, root_record=source_name)


# ═══════════════════════════════════════════════════════════════════════════
# Tính trạng thái tài sản (BR-11-21…28, 32)
# ═══════════════════════════════════════════════════════════════════════════

def _write_asset_fields(asset: str, values: dict, *, actor: str) -> None:
    if not _asset_has_fields():
        return
    cur = frappe.db.get_value(DT_ASSET, asset, list(values), as_dict=True) or {}
    changed = {k: v for k, v in values.items()
               if (str(cur.get(k) or "") if k != "requires_inspection" else cint(cur.get(k)))
               != (str(v or "") if k != "requires_inspection" else cint(v))}
    if not changed:
        return
    frappe.db.set_value(DT_ASSET, asset, changed, update_modified=False)
    if "inspection_status" in changed:
        log_audit_event(
            asset=asset, event_type="System", actor=actor,
            ref_doctype=DT_ASSET, ref_name=asset,
            change_summary=(f"Trạng thái kiểm định: {cur.get('inspection_status') or '—'} → "
                            f"{values['inspection_status']}"),
        )


def _lock_reason(kind: str, reg: dict, rule: dict | None, last: dict | None,
                 last_pass: dict | None) -> str:
    rule_ref = (rule or {}).get("legal_reference") or reg.get("legal_reference")
    if kind == LOCK_FAILED:
        return f"Kiểm định không đạt — {reg.get('legal_reference')}"
    if kind == LOCK_EXPIRED:
        return (f"Quá hạn kiểm định (hết hạn {_fmt((last_pass or {}).get('valid_until'))}) — "
                f"{reg.get('legal_reference')}")
    if kind == LOCK_FIRST_USE:
        return ("Chưa kiểm định lần đầu — phải kiểm định trước khi đưa vào sử dụng "
                f"({rule_ref})")
    return f"Quá hạn lộ trình kiểm định ({_fmt((rule or {}).get('fixed_deadline'))}) — {rule_ref}"


def refresh_asset(asset: str, *, today: Any = None, actor: str | None = None) -> str:
    """Tính lại 6 trường kiểm định + đặt/gỡ khoá theo ``compute_status``. Idempotent.

    Gọi từ: ``AC Asset.after_insert``, đổi ``inspection_regulation`` trên model,
    submit/cancel phiếu kiểm định, ``daily_check``. Returns ``inspection_status``.
    """
    today = getdate(today or nowdate())
    actor = actor or frappe.session.user
    a = frappe.db.get_value(DT_ASSET, asset, ["lifecycle_status", "commissioning_date"],
                            as_dict=True)
    if not a or a.lifecycle_status == "Decommissioned":
        return ""
    basis = a.commissioning_date
    reg = effective_regulation_for_asset(asset, today)

    if not reg:
        _write_asset_fields(asset, {
            "requires_inspection": 0, "inspection_status": InspectionStatus.NOT_APPLICABLE,
            "inspection_legal_deadline": None, "purchase_date_basis": basis,
        }, actor=actor)
        holds = _active_inspection_holds(asset)
        if holds:
            note = _release_note_not_applicable(asset, today)
            release_inspection_holds(asset, note, actor=actor)
            _restore_if_free(asset, holds[-1]["source_name"], actor=actor)
        return InspectionStatus.NOT_APPLICABLE

    rule = resolve_deadline_rule(reg.rules, basis)
    last = InspectionRepo.last_submitted(asset)
    last_pass = InspectionRepo.last_submitted(asset, result=RESULT_PASS)
    status, lock = compute_status(
        applicable=True, last_result=(last or {}).get("result"),
        last_pass_until=(last_pass or {}).get("valid_until") if last_pass else None,
        rule=rule, required_before_first_use=bool(cint(reg.required_before_first_use)),
        today=today,
    )
    _write_asset_fields(asset, {
        "requires_inspection": 1, "inspection_status": status,
        "last_inspection_date": (last or {}).get("inspection_date"),
        "next_inspection_due": (last_pass or {}).get("valid_until"),
        "inspection_legal_deadline": compute_legal_deadline(rule, basis),
        "purchase_date_basis": basis,
    }, actor=actor)

    if lock:
        if lock == LOCK_FAILED:
            source = last.name
        elif lock == LOCK_EXPIRED:
            source = (InspectionRepo.open_for_asset(asset)
                      or ensure_planned(asset, TYPE_PERIODIC, regulation=reg.name, actor=actor))
        else:
            source = (InspectionRepo.open_for_asset(asset, inspection_type=TYPE_FIRST)
                      or ensure_planned(asset, TYPE_FIRST, regulation=reg.name, actor=actor))
        place_inspection_hold(asset, source, _lock_reason(lock, reg, rule, last, last_pass),
                              actor=actor, force_oos=(lock == LOCK_FAILED))
    else:
        holds = _active_inspection_holds(asset)
        if holds and release_inspection_holds(
                asset, f"Hết căn cứ khoá kiểm định — trạng thái {status}",
                actor=actor, keep_after_repair=True):
            _restore_if_free(asset, holds[-1]["source_name"], actor=actor)
    return status


def _release_note_not_applicable(asset: str, today: date) -> str:
    """Ghi chú gỡ khoá BR-11-32 — nêu văn bản/ngày hết hiệu lực của dòng cấu hình."""
    model = frappe.db.get_value(DT_ASSET, asset, "device_model")
    reg = InspectionAssetRepo.model_regulation(model)
    if not reg:
        return "Model không còn thuộc danh mục phải kiểm định"
    row = frappe.db.get_value(DT_REGULATION, reg, ["legal_reference", "effective_to"],
                              as_dict=True) or {}
    if row.get("effective_to") and getdate(row["effective_to"]) < today:
        return (f"Danh mục {reg} hết hiệu lực từ sau {_fmt(row['effective_to'])} "
                f"({row.get('legal_reference')}) — không còn khoá vì kiểm định")
    return f"Danh mục {reg} chưa/không còn hiệu lực ({row.get('legal_reference')})"


def refresh_assets_of_model(model: str, *, today: Any = None) -> int:
    n = 0
    for asset in InspectionAssetRepo.assets_of_models([model]):
        refresh_asset(asset, today=today)
        n += 1
    return n


def protect_computed_fields(doc, method: str | None = None) -> None:
    """``AC Asset.validate`` — SEC-03: 6 trường kiểm định chỉ hệ thống ghi (``db.set_value``).

    Mọi giá trị client gửi qua save/``update_asset`` bị trả về giá trị đang lưu (bản mới ⇒
    rỗng, ``after_insert`` sẽ tính).
    """
    if not doc.meta.has_field("inspection_status"):
        return
    before = None if doc.is_new() else frappe.db.get_value(
        DT_ASSET, doc.name, list(COMPUTED_ASSET_FIELDS), as_dict=True)
    for f in COMPUTED_ASSET_FIELDS:
        doc.set(f, (before or {}).get(f) if before else (0 if f == "requires_inspection" else None))


def refresh_asset_hook(doc, method: str | None = None) -> None:
    """``AC Asset.after_insert`` — BR-11-23: đặt khoá trước-khi-dùng ngay khi tạo tài sản."""
    if not _asset_has_fields():
        return
    model = doc.get("device_model")
    if not InspectionAssetRepo.model_regulation(model):
        return
    refresh_asset(doc.name)


def on_model_update(doc, method: str | None = None) -> None:
    """``IMM Device Model.on_update`` — đổi ``inspection_regulation`` ⇒ tính lại (BR-11-21)."""
    if not doc.meta.has_field("inspection_regulation"):
        return
    before = doc.get_doc_before_save()
    old = before.get("inspection_regulation") if before else None
    new = doc.get("inspection_regulation")
    if (old or None) == (new or None):
        return
    log_audit_event(
        asset="", event_type="System", ref_doctype="IMM Device Model", ref_name=doc.name,
        change_summary=f"Đổi loại thiết bị phải kiểm định: {old or '—'} → {new or '—'}",
    )
    refresh_assets_of_model(doc.name)
    # BR-11-38 (chờ E1): cảnh báo mềm khi model loại A/B được gán danh mục kiểm định.
    if new and doc.meta.has_field("byt_device_class") and doc.get("byt_device_class") in ("A", "B"):
        frappe.msgprint(
            "6 loại thiết bị phải kiểm định theo TT05 Đ5 thường là loại C hoặc D theo NĐ98 "
            "Đ4–Đ7; kiểm tra lại phân loại.", indicator="orange", alert=True)


# ═══════════════════════════════════════════════════════════════════════════
# Phiếu kiểm định
# ═══════════════════════════════════════════════════════════════════════════

def ensure_planned(asset: str, inspection_type: str, *, regulation: str | None = None,
                   linked_repair: str | None = None, actor: str | None = None,
                   auto: bool = True) -> str:
    """BR-11-34 — phiếu Planned idempotent theo (tài sản, loại[, phiếu sửa]) chưa xong."""
    existing = InspectionRepo.open_for_asset(asset, inspection_type=inspection_type,
                                             linked_repair=linked_repair)
    if existing:
        return existing
    if not regulation:
        reg = effective_regulation_for_asset(asset)
        regulation = reg.name if reg else None
    if not regulation:
        nthrow(MSG.IMM11_INSP_NOT_APPLICABLE, asset=asset)
    doc = frappe.get_doc({
        "doctype": DT_INSPECTION, "asset": asset, "regulation": regulation,
        "inspection_type": inspection_type, "workflow_state": InspectionState.PLANNED,
        "linked_repair": linked_repair, "auto_generated": 1 if auto else 0,
    })
    doc.flags.ignore_links = True
    doc.insert(ignore_permissions=True)
    log_audit_event(
        asset=asset, event_type="State Change", actor=actor or frappe.session.user,
        ref_doctype=DT_INSPECTION, ref_name=doc.name, to_status=InspectionState.PLANNED,
        change_summary=f"Lập phiếu kiểm định {inspection_type} ({'tự sinh' if auto else 'thủ công'})",
    )
    return doc.name


#: Trường bắt buộc theo trạng thái ĐÍCH (02 §P1-E2.5).
_STATE_REQUIRED: dict[str, tuple[tuple[str, str], ...]] = {
    InspectionState.SCHEDULED: (("inspection_org", "tổ chức kiểm định"),
                                ("planned_date", "ngày dự kiến")),
    InspectionState.PERFORMED: (("inspection_org", "tổ chức kiểm định"),
                                ("result", "kết quả"),
                                ("inspection_date", "ngày kiểm định")),
    InspectionState.REJECTED: (("rejection_reason", "lý do trả lại"),),
    InspectionState.CANCELLED: (("cancel_reason", "lý do huỷ"),),
}
_STATE_ORDER = {InspectionState.PLANNED: 0, InspectionState.SCHEDULED: 1,
                InspectionState.PERFORMED: 2, InspectionState.VERIFIED: 3}


def missing_for_state(doc, state: str) -> dict[str, str]:
    """{fieldname: nhãn VI} còn thiếu để ở trạng thái ``state``."""
    need: list[tuple[str, str]] = []
    if state in (InspectionState.PERFORMED, InspectionState.VERIFIED):
        need += list(_STATE_REQUIRED[InspectionState.PERFORMED])
    elif state in _STATE_REQUIRED:
        need += list(_STATE_REQUIRED[state])
    return {f: label for f, label in need if not (str(doc.get(f) or "").strip())}


def _pass_missing(doc) -> tuple[dict[str, str], dict[str, str]]:
    """BR-11-31 → (thiếu giấy chứng nhận, thiếu hạn)."""
    cert = {f: label for f, label in (("certificate_no", "Số giấy chứng nhận"),
                                      ("certificate_file", "File giấy chứng nhận"))
            if not (doc.get(f) or "").strip()}
    until = {} if doc.get("valid_until") else {"valid_until": "Hạn kiểm định"}
    return cert, until


def suggested_valid_until(doc) -> date | None:
    """``inspection_date + cycle_months`` nếu cấu hình có chu kỳ (OQ-E2-04)."""
    if not doc.get("inspection_date") or not doc.get("regulation"):
        return None
    months = cint(frappe.db.get_value(DT_REGULATION, doc.regulation, "cycle_months"))
    return getdate(add_months(doc.inspection_date, months)) if months > 0 else None


#: Trường KẾT QUẢ — ai sửa chúng khi phiếu đã ở «Đã có kết quả» thì thành người nhập kết quả
#: (``result_by``) ⇒ không tự xác nhận được nữa (BR tách nhiệm vụ, IMM11_INSP_SELF_APPROVAL).
_RESULT_FIELDS = ("inspection_org", "org_registration_no", "inspection_date", "result",
                  "certificate_no", "certificate_file", "stamp_no", "valid_until")
_FINDING_FIELDS = ("item", "measured_value", "limit_value", "unit", "passed", "note")


def _findings_key(rows) -> list[tuple]:
    return [tuple(str(r.get(k) or "") for k in _FINDING_FIELDS) for r in (rows or [])]


def _stamp_result_editor(doc) -> None:
    """Sửa kết quả khi đang ``Performed`` ⇒ người sửa thành ``result_by``.

    Chặn lối vòng tách nhiệm vụ: người xác nhận sửa kết quả (qua lưu nháp hoặc gửi kèm
    ``data`` lúc «Xác nhận») rồi tự xác nhận chính kết quả đó.
    """
    if doc.is_new() or doc.workflow_state != InspectionState.PERFORMED:
        return
    before = doc.get_doc_before_save()
    if not before or before.workflow_state != InspectionState.PERFORMED:
        return
    changed = any(str(before.get(f) or "") != str(doc.get(f) or "") for f in _RESULT_FIELDS)
    if changed or _findings_key(before.get("findings")) != _findings_key(doc.get("findings")):
        doc.result_by = frappe.session.user


def validate_inspection(doc) -> None:
    """Controller ``validate`` — bắt buộc theo trạng thái, gợi ý hạn, audit transition."""
    _stamp_result_editor(doc)
    if not doc.regulation and doc.asset:
        reg = effective_regulation_for_asset(doc.asset)
        if reg:
            doc.regulation = reg.name
    if doc.inspection_type == TYPE_AFTER_REPAIR and not doc.linked_repair:
        nthrow_in_hook(MSG.IMM11_INSP_REPAIR_REQUIRED)
    state = doc.workflow_state or InspectionState.PLANNED
    missing = missing_for_state(doc, state)
    if missing:
        nthrow_in_hook(MSG.IMM11_INSP_STATE_FIELDS_REQUIRED,
                       missing=", ".join(missing.values()), state=state)
    if doc.inspection_date and getdate(doc.inspection_date) > getdate(nowdate()):
        nthrow_in_hook(MSG.IMM11_INSP_DATE_IN_FUTURE, inspection_date=_fmt(doc.inspection_date))
    if doc.result == RESULT_PASS and not doc.valid_until:
        sug = suggested_valid_until(doc)
        if sug:
            doc.valid_until = sug
    if (doc.valid_until and doc.inspection_date
            and getdate(doc.valid_until) <= getdate(doc.inspection_date)):
        nthrow_in_hook(MSG.IMM11_INSP_VALID_UNTIL_INVALID,
                       valid_until=_fmt(doc.valid_until),
                       inspection_date=_fmt(doc.inspection_date))
    _track_transition(doc)


def _track_transition(doc) -> None:
    """BR-11-37 — 1 dòng ``IMM Audit Trail`` cho mỗi lần đổi ``workflow_state``."""
    if doc.is_new():
        return
    prev = frappe.db.get_value(DT_INSPECTION, doc.name, "workflow_state")
    if not prev or prev == doc.workflow_state:
        return
    if doc.workflow_state == InspectionState.PERFORMED:
        doc.result_by = frappe.session.user
    log_audit_event(
        asset=doc.asset, event_type="State Change", actor=frappe.session.user,
        ref_doctype=DT_INSPECTION, ref_name=doc.name,
        from_status=prev, to_status=doc.workflow_state,
        change_summary=f"Phiếu kiểm định {doc.name}: {prev} → {doc.workflow_state}",
    )


def _user_roles(user: str | None = None) -> set[str]:
    return set(frappe.get_roles(user or frappe.session.user))


def before_inspection_submit(doc) -> None:
    """BR-11-31 + tự xác nhận + RSO chỉ xác nhận regime bức xạ (OQ-E2-08)."""
    user = frappe.session.user
    if doc.result == RESULT_PASS:
        cert, until = _pass_missing(doc)
        if cert:
            nthrow_in_hook(MSG.IMM11_INSP_CERT_REQUIRED)
        if until:
            nthrow_in_hook(MSG.IMM11_INSP_VALID_UNTIL_REQUIRED)
    if doc.inspection_type == TYPE_AFTER_REPAIR and not doc.linked_repair:
        nthrow_in_hook(MSG.IMM11_INSP_REPAIR_REQUIRED)
    if user != "Administrator" and doc.result_by and doc.result_by == user:
        nthrow_in_hook(MSG.IMM11_INSP_SELF_APPROVAL)
    roles = _user_roles(user)
    if (ROLE_RSO in roles and not roles & ({ROLE_MANAGER} | _ADMIN_ROLES)
            and user != "Administrator" and doc.regime != REGIME_RADIATION):
        nthrow_in_hook(MSG.IMM11_INSP_RSO_ONLY_RADIATION)


def on_inspection_submit(doc) -> None:
    """BR-11-25 (Không đạt) / BR-11-26 (Đạt) — cùng transaction với submit."""
    actor = frappe.session.user
    status = frappe.db.get_value(DT_ASSET, doc.asset, "lifecycle_status")
    if doc.result == RESULT_PASS:
        create_lifecycle_event(
            asset=doc.asset, event_type="inspection_passed", actor=actor,
            from_status=status, to_status=status, root_doctype=DT_INSPECTION,
            root_record=doc.name,
            notes=f"Kiểm định đạt — GCN {doc.certificate_no}, hạn {_fmt(doc.valid_until)}",
        )
        release_inspection_holds(doc.asset, f"Kiểm định đạt — {doc.name}", actor=actor)
        refresh_asset(doc.asset, actor=actor)
        _restore_if_free(doc.asset, doc.name, actor=actor)
        return

    create_lifecycle_event(
        asset=doc.asset, event_type="inspection_failed", actor=actor,
        from_status=status, to_status="Out of Service" if status != "Commissioned" else status,
        root_doctype=DT_INSPECTION, root_record=doc.name,
        notes=f"Kiểm định không đạt — {doc.name}",
    )
    reg_ref = frappe.db.get_value(DT_REGULATION, doc.regulation, "legal_reference") or ""
    place_inspection_hold(doc.asset, doc.name, f"Kiểm định không đạt — {reg_ref}",
                          actor=actor, force_oos=True)
    repair = _create_suggested_repair(doc, actor=actor)
    if repair:
        doc.db_set("suggested_repair", repair, update_modified=False)
        asset_hold.place_hold(doc.asset, DT_REPAIR, repair,
                              reason="Sửa sau kiểm định không đạt", actor=actor)
    refresh_asset(doc.asset, actor=actor)


def _failed_items(doc) -> str:
    rows = [f"{r.item} ({r.measured_value or '—'}/{r.limit_value or '—'} {r.unit or ''})".strip()
            for r in (doc.get("findings") or []) if not cint(r.passed)]
    return "; ".join(rows)


def _create_suggested_repair(doc, *, actor: str) -> str | None:
    """BR-11-25 / OQ-E2-14 — phiếu ``Asset Repair`` THẬT trạng thái ``Open``.

    TẠM: tạo trực tiếp (không qua ``imm09.create_work_order`` vì hàm đó đòi quyền
    ``repair.create`` của người gọi). Khi E1 gộp: chuyển về
    ``imm09._create_work_order_internal`` + ``source_type = Inspection`` /
    ``source_inspection`` (G-E2-05, G-E2-07). Tài sản đã có phiếu sửa mở ⇒ dùng lại.
    """
    from assetcore.services.imm09 import (  # noqa: PLC0415
        _standard_repair_checklist_rows,
        get_sla_target,
    )

    open_wo = frappe.get_all(DT_REPAIR, filters={
        "asset_ref": doc.asset, "docstatus": ("!=", 2),
        "status": ("not in", ["Completed", "Cancelled", "Cannot Repair"])},
        pluck="name", limit=1)
    if open_wo:
        return open_wo[0]
    asset = frappe.db.get_value(DT_ASSET, doc.asset, ["asset_name", "risk_classification"],
                                as_dict=True) or {}
    risk_map = {"Low": "Class I", "Medium": "Class II", "High": "Class III",
                "Critical": "Class III"}
    risk_class = risk_map.get(asset.get("risk_classification") or "", "Class II")
    priority = "Urgent"
    items = _failed_items(doc)
    rep = frappe.get_doc({
        "doctype": DT_REPAIR, "asset_ref": doc.asset, "asset_name": asset.get("asset_name") or "",
        "repair_type": "Corrective", "priority": priority,
        "failure_description": (f"Từ kiểm định {doc.name}: kết quả Không đạt"
                                + (f" — hạng mục: {items}" if items else "")),
        "requested_by": actor, "status": "Open",
        "sla_target_hours": get_sla_target(risk_class, priority),
        "risk_class": risk_class, "open_datetime": frappe.utils.now_datetime(),
    })
    for row in _standard_repair_checklist_rows():
        rep.append("repair_checklist", row)
    rep.flags.ignore_links = True
    rep.insert(ignore_permissions=True)
    log_audit_event(
        asset=doc.asset, event_type="State Change", actor=actor,
        ref_doctype=DT_REPAIR, ref_name=rep.name,
        change_summary=f"Tạo phiếu sửa gợi ý {rep.name} từ kiểm định không đạt {doc.name}",
    )
    return rep.name


def before_inspection_cancel(doc) -> None:
    """BR-11-30 — không huỷ khi đã có bản xác nhận mới hơn."""
    newer = InspectionRepo.newer_submitted(doc.asset, doc.name, doc.inspection_date,
                                           doc.creation)
    if newer:
        nthrow_in_hook(MSG.IMM11_INSP_CANCEL_NEWER_EXISTS, newer=newer)


def on_inspection_cancel(doc) -> None:
    """BR-11-30 — tính lại trạng thái tài sản từ bản liền trước (có thể đặt lại khoá)."""
    log_audit_event(
        asset=doc.asset, event_type="State Change", actor=frappe.session.user,
        ref_doctype=DT_INSPECTION, ref_name=doc.name, from_status=InspectionState.VERIFIED,
        to_status="Cancelled",
        change_summary=f"Huỷ kết quả kiểm định {doc.name}. {doc.cancel_reason or ''}".strip(),
    )
    release_inspection_holds(doc.asset, f"Huỷ kết quả kiểm định {doc.name}",
                             source_name=doc.name)
    refresh_asset(doc.asset)


# ═══════════════════════════════════════════════════════════════════════════
# Sửa chữa lớn (BR-11-27) — chờ cờ major_repair trên Asset Repair (E1/imm09)
# ═══════════════════════════════════════════════════════════════════════════

def _system_cancel(name: str, reason: str) -> None:
    """Huỷ phiếu chưa xong qua workflow engine (action ``Huỷ``) — hành động HỆ THỐNG.

    Người kích hoạt (bỏ tích sửa chữa lớn) thường không có vai trò được ``Huỷ`` trên
    workflow kiểm định ⇒ chạy dưới danh tính hệ thống, khôi phục người dùng ngay sau đó.
    Audit trail vẫn ghi người kích hoạt (``log_audit_event`` của bên gọi).
    """
    from assetcore.services.shared import state  # noqa: PLC0415

    doc = frappe.get_doc(DT_INSPECTION, name)
    doc.cancel_reason = reason
    doc.save(ignore_permissions=True)
    user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        state.transition(doc, "Huỷ")
    finally:
        frappe.set_user(user)


def on_repair_major_flag(doc, method: str | None = None) -> None:
    """``Asset Repair.on_update`` — tích/bỏ ``major_repair``. No-op khi field chưa có."""
    if not doc.meta.has_field("major_repair"):
        return
    before = doc.get_doc_before_save()
    old = cint(before.get("major_repair")) if before else 0
    new = cint(doc.get("major_repair"))
    if old == new:
        return
    asset = doc.asset_ref
    if new:
        reg = effective_regulation_for_asset(asset)
        if not reg or not cint(reg.required_after_major_repair):
            return
        # C8: tài sản đã có phiếu kiểm định CHƯA XONG (định kỳ/lần đầu/sau sửa chữa khác)
        # ⇒ dùng lại phiếu đó (một lần kiểm định xác nhận cả sau sửa chữa) thay vì mở
        # phiếu thứ hai; gắn phiếu sửa để truy vết nếu phiếu chưa gắn.
        name = InspectionRepo.open_for_asset(asset)
        if name:
            if not frappe.db.get_value(DT_INSPECTION, name, "linked_repair"):
                frappe.db.set_value(DT_INSPECTION, name, "linked_repair", doc.name)
            log_audit_event(
                asset=asset, event_type="State Change", ref_doctype=DT_INSPECTION, ref_name=name,
                change_summary=f"Sửa chữa lớn {doc.name}: dùng lại phiếu kiểm định đang mở {name}")
        else:
            name = ensure_planned(asset, TYPE_AFTER_REPAIR, regulation=reg.name,
                                  linked_repair=doc.name)
        place_inspection_hold(asset, name, (
            f"Sửa chữa lớn ({doc.name}) — phải kiểm định lại trước khi sử dụng "
            f"({reg.legal_reference})"))
        return
    if doc.status in ("Completed", "Cancelled", "Cannot Repair"):
        nthrow_in_hook(MSG.IMM11_INSP_MAJOR_REPAIR_LOCKED)
    pending = InspectionRepo.open_for_asset(asset, inspection_type=TYPE_AFTER_REPAIR,
                                            linked_repair=doc.name)
    if pending:
        _system_cancel(pending, "Bỏ đánh dấu sửa chữa lớn")
        log_audit_event(
            asset=asset, event_type="State Change", ref_doctype=DT_INSPECTION, ref_name=pending,
            to_status=InspectionState.CANCELLED,
            change_summary=f"Huỷ phiếu kiểm định {pending}: bỏ đánh dấu sửa chữa lớn {doc.name}")
        release_inspection_holds(asset, "Bỏ đánh dấu sửa chữa lớn", source_name=pending)
        return
    # C8: phiếu khác loại được dùng lại cho sửa chữa lớn này ⇒ gỡ gắn + gỡ khoá đã đặt, rồi
    # tính lại trạng thái kiểm định (khoá vốn có của phiếu đó, nếu còn hiệu lực, được đặt lại).
    reused = frappe.db.get_value(DT_INSPECTION, {
        "asset": asset, "linked_repair": doc.name, "docstatus": 0,
        "workflow_state": ("in", list(OPEN_STATES))}, "name")
    if reused:
        frappe.db.set_value(DT_INSPECTION, reused, "linked_repair", None)
        release_inspection_holds(asset, "Bỏ đánh dấu sửa chữa lớn", source_name=reused)
        refresh_asset(asset)


# ═══════════════════════════════════════════════════════════════════════════
# Cấu hình regulation (UC-11-E2-01)
# ═══════════════════════════════════════════════════════════════════════════

def validate_regulation(doc) -> None:
    """Hợp đồng ``legal_config`` + chu kỳ + mốc nhắc + lộ trình không giao nhau."""
    legal_config.validate_legal_config(doc, key_fields=("device_type_name", "regime"))
    if doc.cycle_months not in (None, "", 0) and (
            cint(doc.cycle_months) < 1 or not (doc.cycle_source or "").strip()):
        nthrow_in_hook(MSG.IMM11_INSP_CYCLE_INVALID)
    try:
        doc.reminder_days = ",".join(str(n) for n in parse_reminder_days(doc.reminder_days))
    except ValueError:
        nthrow_in_hook(MSG.IMM11_INSP_REMINDER_DAYS_INVALID)
    if doc.plan_lead_days in (None, ""):
        doc.plan_lead_days = _DEFAULT_PLAN_LEAD
    rules = list(doc.get("deadline_rule") or [])
    for r in rules:
        if r.deadline_type == DEADLINE_FIXED and not r.fixed_deadline:
            nthrow_in_hook(MSG.IMM11_INSP_DEADLINE_RULE_FIXED_DATE, row=r.idx)
    for i, a in enumerate(rules):
        for b in rules[i + 1:]:
            if _ranges_overlap(a.as_dict(), b.as_dict()):
                nthrow_in_hook(MSG.IMM11_INSP_DEADLINE_RULE_OVERLAP)


#: Trường chu kỳ do bệnh viện / HTM nhập trên SPA (Q3 — chờ quyết định Bộ Y tế). Fixture
#: 6 loại TT05 Đ5 để trống hai trường này; nạp lại fixture khi migrate KHÔNG được xoá giá trị
#: site đã nhập (fixture import kiểu force = xoá + chèn lại).
SITE_CYCLE_FIELDS = ("cycle_months", "cycle_source")


def keep_site_cycle_on_import(doc) -> None:
    """``before_import``: giữ ``cycle_months`` / ``cycle_source`` đang lưu trên site.

    Giá trị site (nhập qua màn cấu hình, có vết ``Version``) luôn thắng giá trị trong fixture;
    fixture chỉ điền khi site còn trống.
    """
    cur = InspectionRegulationRepo.current_values(doc.get("name") or doc.get("code"),
                                                  SITE_CYCLE_FIELDS)
    if cint(cur.get("cycle_months")) > 0:
        doc.cycle_months = cur.get("cycle_months")
        doc.cycle_source = cur.get("cycle_source")


def _cycle_value(field: str, value: Any) -> Any:
    """``Version`` lưu số dạng chuỗi ⇒ ``cycle_months`` về int (0/rỗng = chưa cấu hình ⇒ None)."""
    if field == "cycle_months":
        return cint(value) or None
    return value or None


def regulation_cycle_history(regulation: str, limit: int = 5) -> list[dict]:
    """Các lần đổi chu kỳ (từ ``Version``): ``[{at, by, field, old, new}]``, mới nhất trước."""
    out: list[dict] = []
    for v in InspectionRegulationRepo.versions(regulation):
        try:
            changed = (json.loads(v.get("data") or "{}") or {}).get("changed") or []
        except ValueError:
            continue
        for row in changed:
            if len(row) >= 3 and row[0] in SITE_CYCLE_FIELDS:
                out.append({"at": v.get("creation"), "by": v.get("owner"),
                            "by_name": get_fullname(v.get("owner")), "field": row[0],
                            "old": _cycle_value(row[0], row[1]),
                            "new": _cycle_value(row[0], row[2])})
        if len(out) >= limit:
            break
    return out[:limit]


def on_regulation_update(doc) -> None:
    """Đổi cấu hình ⇒ tính lại tài sản của các model dùng dòng này (không chờ daily_check)."""
    if frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_import:
        return
    log_audit_event(asset="", event_type="System", ref_doctype=DT_REGULATION, ref_name=doc.name,
                    change_summary=(f"Cập nhật danh mục kiểm định {doc.name} "
                                    f"(hiệu lực {_fmt(doc.effective_from)}–"
                                    f"{_fmt(doc.effective_to) or '…'})"))
    if not InspectionRegulationRepo.models_using(doc.name):
        return
    frappe.enqueue("assetcore.services.inspection.refresh_by_regulation",
                   regulation=doc.name, queue="long",
                   now=bool(frappe.flags.in_test), enqueue_after_commit=not frappe.flags.in_test)


def refresh_by_regulation(regulation: str) -> int:
    assets = InspectionAssetRepo.assets_of_models(InspectionRegulationRepo.models_using(regulation))
    for asset in assets:
        refresh_asset(asset)
    return len(assets)


# ═══════════════════════════════════════════════════════════════════════════
# Scheduler (UC-11-E2-07)
# ═══════════════════════════════════════════════════════════════════════════

def _send(users: list[str], subject: str, message: str, asset: str) -> int:
    """Gửi + chống gửi lặp (cache 2 ngày + Notification Log cùng tiêu đề)."""
    from assetcore.services.notifications import _dispatch  # noqa: PLC0415

    users = [u for u in dict.fromkeys(users) if u]
    todo = []
    for u in users:
        key = f"insp_remind:{u}:{subject}"
        if frappe.cache().get_value(key):
            continue
        if frappe.db.exists("Notification Log", {"for_user": u, "subject": subject,
                                                 "document_name": asset}):
            continue
        frappe.cache().set_value(key, 1, expires_in_sec=2 * 86400)
        todo.append(u)
    if todo:
        _dispatch(todo, subject, message, frappe._dict(doctype=DT_ASSET, name=asset))
    return len(todo)


def _send_reminders(asset: str, status: str, today: date) -> int:
    """BR-11-33 — nhắc 60/30/7 ngày lịch (lùi về ngày làm việc), ngày quá hạn thêm Manager."""
    row = frappe.db.get_value(DT_ASSET, asset, [
        "asset_name", "department", "next_inspection_due", "inspection_legal_deadline",
        "device_model"], as_dict=True)
    if not row:
        return 0
    if status == InspectionStatus.PASSED:
        due, what = row.next_inspection_due, "hạn kiểm định"
    elif status == InspectionStatus.NOT_INSPECTED:
        due, what = row.inspection_legal_deadline, "mốc lộ trình kiểm định"
    elif status == InspectionStatus.OVERDUE:
        due, what = row.next_inspection_due or row.inspection_legal_deadline, "hạn kiểm định"
    else:
        return 0
    if not due:
        return 0
    due = getdate(due)
    reg = effective_regulation(InspectionAssetRepo.model_regulation(row.device_model), today)
    if not reg:
        return 0
    base = users_with_roles([ROLE_USER])
    head = department_head(row.department)
    if head:
        base.append(head)
    label = f"{row.asset_name or asset} ({asset})"
    sent = 0
    for offset in parse_reminder_days(reg.reminder_days):
        if reminder_send_date(due, offset) == today:
            sent += _send(base, f"Nhắc kiểm định: {label} — còn {offset} ngày tới {_fmt(due)}",
                          (f"Thiết bị <b>{label}</b>, khoa {row.department or '—'}: {what} "
                           f"{_fmt(due)} ({reg.legal_reference})."), asset)
    overdue_day = due if status != InspectionStatus.PASSED else getdate(add_days(due, 1))
    if status == InspectionStatus.OVERDUE and today == overdue_day:
        sent += _send(base + users_with_roles([ROLE_MANAGER]),
                      f"Quá hạn kiểm định: {label} — {_fmt(due)}",
                      (f"Thiết bị <b>{label}</b>, khoa {row.department or '—'} đã quá {what} "
                       f"{_fmt(due)} và bị khoá sử dụng ({reg.legal_reference})."), asset)
    return sent


def _plan_if_due(asset: str, status: str, today: date) -> bool:
    """BR-11-34 — Planned Định kỳ khi tới ``valid_until − plan_lead_days``; Lần đầu nếu chưa kiểm."""
    if InspectionRepo.open_for_asset(asset):
        return False
    if status == InspectionStatus.NOT_INSPECTED:
        ensure_planned(asset, TYPE_FIRST)
        return True
    if status != InspectionStatus.PASSED:
        return False
    due = frappe.db.get_value(DT_ASSET, asset, "next_inspection_due")
    reg = effective_regulation_for_asset(asset, today)
    lead = cint(reg.plan_lead_days) if reg and reg.plan_lead_days not in (None, "") else _DEFAULT_PLAN_LEAD
    if due and today >= getdate(add_days(due, -lead)):
        ensure_planned(asset, TYPE_PERIODIC, regulation=reg.name if reg else None)
        return True
    return False


def daily_check(today: Any = None) -> dict:
    """Scheduler daily (COO §3.6) — trạng thái, khoá/gỡ, sinh kế hoạch, nhắc hạn.

    Lỗi một tài sản ⇒ rollback savepoint + ``log_error`` rồi chạy tiếp.
    """
    today = getdate(today or nowdate())
    stats = {"checked": 0, "locked": 0, "released": 0, "planned": 0, "reminded": 0, "errors": 0}
    if not _asset_has_fields():
        return stats
    assets = InspectionAssetRepo.candidate_assets()
    for i, asset in enumerate(assets):
        sp = f"insp_{i}"
        frappe.db.savepoint(sp)
        try:
            held = asset_hold.has_active_hold(asset, HOLD_SOURCE)
            status = refresh_asset(asset, today=today, actor="Administrator")
            now_held = asset_hold.has_active_hold(asset, HOLD_SOURCE)
            stats["locked"] += int(now_held and not held)
            stats["released"] += int(held and not now_held)
            if status not in ("", InspectionStatus.NOT_APPLICABLE):
                stats["planned"] += int(_plan_if_due(asset, status, today))
                stats["reminded"] += _send_reminders(asset, status, today)
            stats["checked"] += 1
        except Exception:
            frappe.db.rollback(save_point=sp)
            stats["errors"] += 1
            frappe.log_error(frappe.get_traceback(), f"inspection.daily_check {asset}")
        if (i + 1) % 200 == 0 and not frappe.flags.in_test:
            frappe.db.commit()
    if not frappe.flags.in_test:
        frappe.db.commit()
    return stats


def _roadmap_window(today: date) -> tuple[date | None, date | None]:
    """Cửa sổ BR-11-35: từ ngày bắt đầu dòng trước-khi-dùng tới ``fixed_deadline`` (cấu hình)."""
    starts, ends = [], []
    for reg in legal_config.get_effective_records(DT_REGULATION, today):
        for r in InspectionRegulationRepo.rules(reg["name"]):
            if r.deadline_type == DEADLINE_BEFORE_USE and r.purchased_from:
                starts.append(getdate(r.purchased_from))
            if r.deadline_type == DEADLINE_FIXED and r.fixed_deadline:
                ends.append(getdate(r.fixed_deadline))
    return (min(starts) if starts else None, max(ends) if ends else None)


def monthly_roadmap_digest(today: Any = None) -> dict:
    """BR-11-35 — ngày 01 hằng tháng trong cửa sổ lộ trình: số thiết bị còn phải kiểm định."""
    today = getdate(today or nowdate())
    start, end = _roadmap_window(today)
    if not start or not end or not (start <= today <= end):
        return {"sent": False, "window": [start, end], "rows": []}
    progress = get_roadmap_progress(as_of=today)
    rows = [r for r in progress["by_department"] if r["remaining"]]
    managers = users_with_roles([ROLE_MANAGER])
    if managers:
        from assetcore.services.notifications import _dispatch  # noqa: PLC0415
        lines = "".join(f"<li>{r['department'] or '—'}: {r['remaining']}</li>" for r in rows)
        _dispatch(managers, f"Lộ trình kiểm định tháng {today.strftime('%m/%Y')}: "
                            f"còn {progress['total']['remaining']} thiết bị",
                  f"Mốc {_fmt(end)}. Còn phải kiểm định theo khoa:<ul>{lines}</ul>",
                  frappe._dict(doctype=DT_REGULATION, name=None))
    return {"sent": True, "window": [start, end], "rows": rows}


# ═══════════════════════════════════════════════════════════════════════════
# Đọc cho API (I-01…I-12)
# ═══════════════════════════════════════════════════════════════════════════

_LIST_FILTER_KEYS = ("asset", "department", "regulation", "workflow_state", "result",
                     "inspection_type")


def list_inspections(filters: dict | None = None, *, scope: str = "all", page: int = 1,
                     page_size: int = 20) -> dict:
    """I-01 — ``frappe.get_list`` (tôn trọng quyền + lọc theo khoa của trưởng khoa)."""
    f = filters or {}
    flt: list = [[DT_INSPECTION, k, "=", f[k]] for k in _LIST_FILTER_KEYS if f.get(k)]
    if f.get("from_date"):
        flt.append([DT_INSPECTION, "modified", ">=", f["from_date"]])
    if f.get("to_date"):
        flt.append([DT_INSPECTION, "modified", "<=", f["to_date"]])
    if f.get("status") == "overdue":
        flt.append([DT_INSPECTION, "docstatus", "=", 0])
        flt.append([DT_INSPECTION, "planned_date", "<", nowdate()])
    if scope == "mine":
        flt.append([DT_INSPECTION, "owner", "=", frappe.session.user])
    page = max(cint(page), 1)
    page_size = min(max(cint(page_size) or 20, 1), 100)
    items = frappe.get_list(DT_INSPECTION, filters=flt, fields=InspectionRepo.LIST_FIELDS,
                            order_by="modified desc", start=(page - 1) * page_size,
                            page_length=page_size)
    total = len(frappe.get_list(DT_INSPECTION, filters=flt, pluck="name", limit_page_length=0))
    names = {r.regulation for r in items if r.regulation}
    dtn = dict(frappe.get_all(DT_REGULATION, filters={"name": ("in", list(names))},
                              fields=["name", "device_type_name"], as_list=True)) if names else {}
    today = getdate(nowdate())
    for r in items:
        r["device_type_name"] = dtn.get(r.regulation)
        r["is_overdue_plan"] = bool(r.docstatus == 0 and r.planned_date
                                    and getdate(r.planned_date) < today)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def _load_readable(name: str):
    if not frappe.db.exists(DT_INSPECTION, name):
        nthrow(MSG.IMM11_INSP_NOT_FOUND, name=name)
    doc = frappe.get_doc(DT_INSPECTION, name)
    if not frappe.has_permission(DT_INSPECTION, "read", doc=doc):
        nthrow(MSG.IMM11_INSP_FORBIDDEN)
    return doc


def allowed_transitions(doc) -> list[dict]:
    """Action workflow người gọi được làm (server-driven, FE không tự suy)."""
    from frappe.model.workflow import get_transitions  # noqa: PLC0415

    if doc.docstatus != 0:
        return []
    out, seen = [], set()
    try:
        transitions = get_transitions(doc)
    except Exception:
        return []
    for t in transitions:
        key = (t.get("action"), t.get("next_state"))
        if key in seen:
            continue
        seen.add(key)
        out.append({"action": t.get("action"), "next_state": t.get("next_state")})
    return out


def _can_cancel_submitted(doc) -> bool:
    return bool(doc.docstatus == 1
                and not InspectionRepo.newer_submitted(doc.asset, doc.name, doc.inspection_date,
                                                       doc.creation)
                and frappe.has_permission(DT_INSPECTION, "cancel", doc=doc))


def get_inspection(name: str) -> dict:
    """I-02 — chi tiết + ``allowed_transitions[]`` + cờ đọc."""
    doc = _load_readable(name)
    data = doc.as_dict(no_default_fields=False)
    reg = frappe.db.get_value(DT_REGULATION, doc.regulation,
                              ["legal_reference", "device_type_name"], as_dict=True) or {}
    sug = suggested_valid_until(doc)
    out = {k: data.get(k) for k in (
        "name", "asset", "asset_name", "department", "device_model", "regulation", "regime",
        "inspection_type", "workflow_state", "docstatus", "inspection_org",
        "org_registration_no", "planned_date", "inspection_date", "result", "result_by",
        "certificate_no", "certificate_file", "stamp_no", "valid_until", "linked_repair",
        "suggested_repair", "cost", "rejection_reason", "cancel_reason", "auto_generated",
        "owner", "creation", "modified")}
    out.update({
        "legal_reference": reg.get("legal_reference"),
        "device_type_name": reg.get("device_type_name"),
        "valid_until_suggested": sug,
        "cycle_configured": bool(doc.regulation and cint(frappe.db.get_value(
            DT_REGULATION, doc.regulation, "cycle_months")) > 0),
        "findings": [{k: r.get(k) for k in ("name", "item", "measured_value", "limit_value",
                                            "unit", "passed", "note")}
                     for r in doc.get("findings") or []],
        "allowed_transitions": allowed_transitions(doc),
        "can_cancel_submitted": _can_cancel_submitted(doc),
        "can_edit": bool(doc.docstatus == 0
                         and doc.workflow_state not in (InspectionState.CANCELLED,)
                         and frappe.has_permission(DT_INSPECTION, "write", doc=doc)),
    })
    return out


def create_inspection(*, asset: str, inspection_type: str, planned_date: str | None = None,
                      inspection_org: str | None = None,
                      linked_repair: str | None = None) -> dict:
    """I-03 — tạo phiếu Planned (tay). Idempotent theo (tài sản, loại) chưa xong."""
    if inspection_type not in INSPECTION_TYPES:
        nthrow(MSG.VAL_INVALID_PARAMS, field="inspection_type")
    if not frappe.db.exists(DT_ASSET, asset):
        nthrow(MSG.IMM11_INSP_NOT_APPLICABLE, asset=asset)
    reg = effective_regulation_for_asset(asset)
    if not reg:
        nthrow(MSG.IMM11_INSP_NOT_APPLICABLE, asset=asset)
    if inspection_type == TYPE_AFTER_REPAIR and not linked_repair:
        nthrow(MSG.IMM11_INSP_REPAIR_REQUIRED, fields={"linked_repair": "Chọn phiếu sửa chữa"})
    existing = InspectionRepo.open_for_asset(asset, inspection_type=inspection_type)
    if existing:
        return {"name": existing, "duplicated": True}
    doc = frappe.get_doc({
        "doctype": DT_INSPECTION, "asset": asset, "regulation": reg.name,
        "inspection_type": inspection_type, "workflow_state": InspectionState.PLANNED,
        "planned_date": planned_date or None, "inspection_org": inspection_org or None,
        "linked_repair": linked_repair or None,
    })
    doc.insert()
    log_audit_event(asset=asset, event_type="State Change", ref_doctype=DT_INSPECTION,
                    ref_name=doc.name, to_status=InspectionState.PLANNED,
                    change_summary=f"Lập phiếu kiểm định {inspection_type}")
    return {"name": doc.name, "duplicated": False}


_EDITABLE = ("inspection_org", "org_registration_no", "planned_date", "inspection_date",
             "result", "certificate_no", "certificate_file", "stamp_no", "valid_until", "cost",
             "linked_repair", "rejection_reason", "cancel_reason")


def _apply_fields(doc, data: dict) -> None:
    for k in _EDITABLE:
        if k in data:
            v = data[k]
            doc.set(k, v if v not in ("",) else None)
    if "findings" in data and isinstance(data["findings"], list):
        doc.set("findings", [])
        for r in data["findings"]:
            if isinstance(r, dict) and (r.get("item") or "").strip():
                doc.append("findings", {k: r.get(k) for k in (
                    "item", "measured_value", "limit_value", "unit", "passed", "note")})


def update_inspection(name: str, data: dict) -> dict:
    """I-04 — sửa trường cho phép khi phiếu còn nháp (``findings`` thay toàn bộ)."""
    doc = _load_readable(name)
    if doc.docstatus != 0 or doc.workflow_state == InspectionState.CANCELLED:
        nthrow(MSG.IMM11_INSP_NOT_EDITABLE, name=name)
    if not frappe.has_permission(DT_INSPECTION, "write", doc=doc):
        nthrow(MSG.IMM11_INSP_FORBIDDEN)
    _apply_fields(doc, data or {})
    doc.save()
    return get_inspection(name)


def transition_inspection(name: str, action: str, data: dict | None = None) -> dict:
    """I-05 — thực hiện action workflow. ``Xác nhận`` submit ⇒ BR-11-25/26 cùng transaction."""
    from frappe.model.workflow import apply_workflow  # noqa: PLC0415

    doc = _load_readable(name)
    match = next((t for t in allowed_transitions(doc) if t["action"] == action), None)
    if not match:
        nthrow(MSG.IMM11_INSP_INVALID_ACTION, action=action)
    data = data or {}
    if data:
        _apply_fields(doc, data)
    target = match["next_state"]
    if target in (InspectionState.REJECTED, InspectionState.CANCELLED):
        field = "rejection_reason" if target == InspectionState.REJECTED else "cancel_reason"
        if len((doc.get(field) or "").strip()) < 5:
            nthrow(MSG.IMM11_INSP_REASON_REQUIRED, action=action.lower(),
                   fields={field: "Nhập lý do (≥ 5 ký tự)"})
    missing = missing_for_state(doc, target)
    if missing:
        nthrow(MSG.IMM11_INSP_STATE_FIELDS_REQUIRED, missing=", ".join(missing.values()),
               state=target, fields={k: f"Bắt buộc: {v}" for k, v in missing.items()})
    if target == InspectionState.VERIFIED and doc.result == RESULT_PASS:
        cert, until = _pass_missing(doc)
        if cert:
            nthrow(MSG.IMM11_INSP_CERT_REQUIRED, fields={k: f"Bắt buộc khi Đạt: {v}"
                                                         for k, v in cert.items()})
        if until:
            nthrow(MSG.IMM11_INSP_VALID_UNTIL_REQUIRED,
                   fields={"valid_until": "Bắt buộc khi Đạt: Hạn kiểm định"})
    if data:
        # Lưu TRƯỚC kiểm tra tự xác nhận: validate gán ``result_by`` cho người vừa sửa kết quả.
        doc.save()
        doc.reload()
    if target == InspectionState.VERIFIED:
        user = frappe.session.user
        if user != "Administrator" and doc.result_by == user:
            nthrow(MSG.IMM11_INSP_SELF_APPROVAL)
    apply_workflow(doc.as_dict(), action)
    asset = frappe.db.get_value(DT_ASSET, doc.asset, ["lifecycle_status"], as_dict=True) or {}
    fresh = frappe.db.get_value(DT_INSPECTION, name, ["workflow_state", "docstatus",
                                                      "suggested_repair"], as_dict=True)
    return {
        "name": name, "workflow_state": fresh.workflow_state, "docstatus": fresh.docstatus,
        "asset_lifecycle_status": asset.get("lifecycle_status"),
        "inspection_status": frappe.db.get_value(DT_ASSET, doc.asset, "inspection_status")
        if _asset_has_fields() else None,
        "suggested_repair": fresh.suggested_repair,
        "holds": [asset_hold.format_reason([h]) for h in asset_hold.active_holds(doc.asset)],
    }


def cancel_inspection(name: str, reason: str) -> dict:
    """I-06 — huỷ bản đã xác nhận (docstatus 2). BR-11-30."""
    doc = _load_readable(name)
    if len((reason or "").strip()) < 5:
        nthrow(MSG.IMM11_INSP_REASON_REQUIRED, action="huỷ kết quả",
               fields={"reason": "Nhập lý do (≥ 5 ký tự)"})
    if doc.docstatus != 1:
        nthrow(MSG.IMM11_INSP_INVALID_ACTION, action="Huỷ kết quả")
    newer = InspectionRepo.newer_submitted(doc.asset, doc.name, doc.inspection_date, doc.creation)
    if newer:
        nthrow(MSG.IMM11_INSP_CANCEL_NEWER_EXISTS, newer=newer)
    if not frappe.has_permission(DT_INSPECTION, "cancel", doc=doc):
        nthrow(MSG.IMM11_INSP_FORBIDDEN)
    doc.cancel_reason = reason.strip()
    doc.db_set("cancel_reason", doc.cancel_reason, update_modified=False)
    doc.flags.ignore_validate_update_after_submit = True
    doc.cancel()
    return {"name": name, "docstatus": 2,
            "inspection_status": frappe.db.get_value(DT_ASSET, doc.asset, "inspection_status")
            if _asset_has_fields() else None}


def get_asset_inspection_status(asset: str, *, today: Any = None) -> dict:
    """I-07 — trạng thái kiểm định 1 tài sản (khối trên chi tiết tài sản, mobile badge)."""
    today = getdate(today or nowdate())
    fields = ["name", "lifecycle_status", "device_model"]
    if _asset_has_fields():
        fields += ["requires_inspection", "inspection_status", "inspection_legal_deadline",
                   "last_inspection_date", "next_inspection_due", "purchase_date_basis",
                   "commissioning_date"]
    row = frappe.db.get_value(DT_ASSET, asset, fields, as_dict=True)
    if not row:
        nthrow(MSG.IMM11_INSP_NOT_APPLICABLE, asset=asset)
    reg = effective_regulation(InspectionAssetRepo.model_regulation(row.device_model), today)
    rule = resolve_deadline_rule(reg.rules, row.get("commissioning_date")) if reg else None
    holds = [asset_hold.format_reason([h]) for h in _active_inspection_holds(asset)]
    status = row.get("inspection_status")
    warning = None
    if holds:
        warning = "red"
    elif status == InspectionStatus.NOT_INSPECTED and rule:
        warning = "yellow"
    elif status == InspectionStatus.PASSED and row.get("next_inspection_due") and (
            getdate(row.next_inspection_due) - today).days <= _DUE_SOON_DAYS:
        warning = "yellow"
    return {
        "asset": asset, "requires_inspection": bool(cint(row.get("requires_inspection"))),
        "inspection_status": status,
        "inspection_legal_deadline": row.get("inspection_legal_deadline"),
        "deadline_type": (rule or {}).get("deadline_type"),
        "legal_reference": (rule or {}).get("legal_reference") or (reg or {}).get("legal_reference"),
        "regulation": (reg or {}).get("name"),
        "device_type_name": (reg or {}).get("device_type_name"),
        "last_inspection_date": row.get("last_inspection_date"),
        "next_inspection_due": row.get("next_inspection_due"),
        "purchase_date_basis": row.get("purchase_date_basis"),
        "warning": warning, "is_locked": bool(holds), "lock_reasons": holds,
        "open_inspection": InspectionRepo.open_for_asset(asset),
    }


def list_regulations(*, today: Any = None) -> list[dict]:
    """I-08 — danh mục + cờ ``is_effective`` hôm nay + số model/thiết bị đang gán."""
    today = getdate(today or nowdate())
    out = []
    for r in InspectionRegulationRepo.list_all():
        models = InspectionRegulationRepo.models_using(r["name"])
        r = dict(r)
        r["is_effective"] = legal_config.is_effective(r, today)
        r["deadline_rule"] = InspectionRegulationRepo.rules(r["name"])
        r["cycle_configured"] = cint(r.get("cycle_months")) > 0
        r["cycle_history"] = regulation_cycle_history(r["name"])
        r["model_count"] = len(models)
        r["asset_count"] = len(InspectionAssetRepo.assets_of_models(models))
        out.append(r)
    return out


_REG_FIELDS = ("code", "device_type_name", "regime", "legal_reference",
               "inspection_procedure_ref", "cycle_months", "cycle_source",
               "required_before_first_use", "required_after_major_repair", "reminder_days",
               "plan_lead_days", "effective_from", "effective_to")


def save_regulation(data: dict) -> dict:
    """I-09 — tạo/sửa regulation + lộ trình (chỉ người có quyền ghi DocType cấu hình)."""
    if not frappe.has_permission(DT_REGULATION, "write"):
        nthrow(MSG.IMM11_INSP_REGULATION_FORBIDDEN)
    name = (data or {}).get("name") or (data or {}).get("code")
    if name and frappe.db.exists(DT_REGULATION, name):
        doc = frappe.get_doc(DT_REGULATION, name)
    else:
        doc = frappe.new_doc(DT_REGULATION)
    for k in _REG_FIELDS:
        if k in data:
            doc.set(k, data[k] if data[k] != "" else None)
    if isinstance(data.get("deadline_rule"), list):
        doc.set("deadline_rule", [])
        for r in data["deadline_rule"]:
            doc.append("deadline_rule", {k: (r.get(k) or None) for k in (
                "purchased_from", "purchased_to", "deadline_type", "fixed_deadline",
                "legal_reference")})
    before = {f: doc.get_db_value(f) if not doc.is_new() else None for f in SITE_CYCLE_FIELDS}
    # P1 #9 — chu kỳ là cấu hình chờ Bộ Y tế: luôn giữ vết Version (kể cả khi Frappe tắt mặc định).
    doc.save(ignore_version=False)
    changed = [f for f in SITE_CYCLE_FIELDS if (before[f] or None) != (doc.get(f) or None)]
    if changed:
        log_audit_event(
            asset="", event_type="legal_parameter_changed", ref_doctype=DT_REGULATION,
            ref_name=doc.name,
            change_summary=f"Chu kỳ kiểm định {doc.code}: "
                           + "; ".join(f"{f} {before[f] or '—'} → {doc.get(f) or '—'}" for f in changed))
    return {"name": doc.name,
            "recompute_enqueued": bool(InspectionRegulationRepo.models_using(doc.name))}


def _assets_in_scope(department: str | None = None, regulation: str | None = None,
                     *, today: date) -> list[dict]:
    """Tài sản thuộc danh mục (requires_inspection = 1), chưa thanh lý.

    Trưởng khoa (OQ-E2-06) chỉ thấy tài sản các khoa mình phụ trách — báo cáo/KPI dùng
    chung phạm vi đọc với danh sách phiếu (``department_scope``), không lộ khoa khác.
    """
    if not _asset_has_fields():
        return []
    flt: dict[str, Any] = {"requires_inspection": 1, "lifecycle_status": ("!=", "Decommissioned")}
    scope = department_scope()
    if scope is not None:
        if department and department not in scope:
            return []
        flt["department"] = department or ("in", scope or [""])
    elif department:
        flt["department"] = department
    rows = frappe.get_list(DT_ASSET, filters=flt, fields=[
        "name", "asset_name", "department", "device_model", "inspection_status",
        "next_inspection_due", "inspection_legal_deadline", "lifecycle_status"],
        limit_page_length=0)
    models = {r.device_model for r in rows if r.device_model}
    reg_of = {m: InspectionAssetRepo.model_regulation(m) for m in models}
    for r in rows:
        r["regulation"] = reg_of.get(r.device_model)
    if regulation:
        rows = [r for r in rows if r["regulation"] == regulation]
    return rows


def get_inspection_plan(*, year: int, department: str | None = None,
                        regulation: str | None = None) -> dict:
    """I-10 — "Kế hoạch kiểm định năm": hạn rơi trong năm + tổ chức + chi phí dự kiến."""
    year = cint(year)
    lo, hi = date(year, 1, 1), date(year, 12, 31)
    rows = []
    reg_names = dict(frappe.get_all(DT_REGULATION, fields=["name", "device_type_name"],
                                    as_list=True))
    for a in _assets_in_scope(department, regulation, today=getdate(nowdate())):
        due = a.next_inspection_due or a.inspection_legal_deadline
        if not due or not (lo <= getdate(due) <= hi):
            continue
        open_name = InspectionRepo.open_for_asset(a.name)
        org = (frappe.db.get_value(DT_INSPECTION, open_name, "inspection_org") if open_name
               else None) or InspectionRepo.last_org(a.name)
        cost = InspectionRepo.last_pass_cost(a.regulation, org) if a.regulation else None
        rows.append({"asset": a.name, "asset_name": a.asset_name, "department": a.department,
                     "regulation": a.regulation, "device_type_name": reg_names.get(a.regulation),
                     "due_date": due, "inspection_status": a.inspection_status,
                     "planned_org": org, "estimated_cost": flt(cost) if cost is not None else None,
                     "open_inspection": open_name})
    rows.sort(key=lambda r: (str(r["due_date"]), r["asset"]))
    by_dept: dict[str, float] = {}
    for r in rows:
        by_dept[r["department"] or ""] = by_dept.get(r["department"] or "", 0.0) + flt(
            r["estimated_cost"])
    return {"year": year, "items": rows,
            "cost_by_department": [{"department": k, "estimated_cost": v}
                                   for k, v in sorted(by_dept.items())],
            "total_estimated_cost": sum(by_dept.values())}


def get_roadmap_progress(*, as_of: Any = None, department: str | None = None) -> dict:
    """I-11 — "Tiến độ lộ trình TT 24/2026" theo khoa + tổng; mốc đọc từ cấu hình."""
    today = getdate(as_of or nowdate())
    _start, deadline = _roadmap_window(today)
    counts: dict[str, dict] = {}
    for a in _assets_in_scope(department, None, today=today):
        d = counts.setdefault(a.department or "", {
            "department": a.department or "", "total": 0, "passed": 0, "not_inspected": 0,
            "failed": 0, "overdue": 0})
        d["total"] += 1
        key = {InspectionStatus.PASSED: "passed", InspectionStatus.FAILED: "failed",
               InspectionStatus.OVERDUE: "overdue"}.get(a.inspection_status, "not_inspected")
        d[key] += 1
    total = {"department": None, "total": 0, "passed": 0, "not_inspected": 0, "failed": 0,
             "overdue": 0}
    names = {r.name: r.department_name for r in frappe.get_all(
        "AC Department", filters={"name": ["in", [k for k in counts if k] or [""]]},
        fields=["name", "department_name"])}
    rows = []
    for d in sorted(counts.values(), key=lambda x: x["department"]):
        for k in ("total", "passed", "not_inspected", "failed", "overdue"):
            total[k] += d[k]
        d["department_name"] = names.get(d["department"]) or None  # hiển thị, mã vẫn để lọc
        rows.append(d)
    for d in rows + [total]:
        d["remaining"] = d["total"] - d["passed"]
        d["completion_pct"] = round(d["passed"] * 100.0 / d["total"], 1) if d["total"] else 100.0
    return {"as_of": today, "deadline": deadline,
            "days_left": (deadline - today).days if deadline else None,
            "by_department": rows, "total": total}


def get_inspection_kpis(*, today: Any = None) -> dict:
    """I-12 — thẻ dashboard (+ INSP-001 hiện tại nếu rule đã có)."""
    today = getdate(today or nowdate())
    rows = _assets_in_scope(None, None, today=today)
    k = {"passed": 0, "due_soon": 0, "overdue": 0, "failed": 0, "not_inspected": 0,
         "total": len(rows)}
    for a in rows:
        s = a.inspection_status
        if s == InspectionStatus.PASSED:
            k["passed"] += 1
            if a.next_inspection_due and (getdate(a.next_inspection_due) - today).days <= _DUE_SOON_DAYS:
                k["due_soon"] += 1
        elif s == InspectionStatus.OVERDUE:
            k["overdue"] += 1
        elif s == InspectionStatus.FAILED:
            k["failed"] += 1
        else:
            k["not_inspected"] += 1
    k["insp001_pct"] = round(k["passed"] * 100.0 / k["total"], 1) if k["total"] else None
    k["due_60_days"] = sorted(
        [{"asset": a.name, "asset_name": a.asset_name, "department": a.department,
          "due_date": a.next_inspection_due or a.inspection_legal_deadline}
         for a in rows if (a.next_inspection_due or a.inspection_legal_deadline)
         and 0 <= (getdate(a.next_inspection_due or a.inspection_legal_deadline) - today).days <= 60],
        key=lambda r: str(r["due_date"]))
    return k


# ═══════════════════════════════════════════════════════════════════════════
# Quyền đọc theo khoa (OQ-E2-06) — dùng bởi permissions.py
# ═══════════════════════════════════════════════════════════════════════════

_FULL_READ_ROLES = frozenset({ROLE_MANAGER, ROLE_USER, ROLE_RSO, "AssetCore Auditor",
                              "AssetCore Super Admin", "System Manager"})


def department_scope(user: str | None = None) -> list[str] | None:
    """``None`` = đọc toàn bộ; list = chỉ các khoa người dùng làm trưởng khoa."""
    user = user or frappe.session.user
    if user == "Administrator" or _user_roles(user) & _FULL_READ_ROLES:
        return None
    return departments_headed_by(user)


# ═════════════════════════════════════════════════════════════════════════════
# #19 — Bản in "Sổ theo dõi kiểm định" theo thiết bị (cơ chế mẫu in chung)
# ═════════════════════════════════════════════════════════════════════════════

def get_inspection_log_print(asset: str) -> dict:
    """Sổ theo dõi kiểm định của 1 thiết bị: mọi lần kiểm định ĐÃ XÁC NHẬN, cũ → mới.

    Mẫu + cột lấy từ ``IMM Report Template`` mã ``INSPECTION_LOG`` (đổi mẫu = thêm phiên bản).
    Đọc qua ``frappe.get_list`` ⇒ tôn trọng quyền (trưởng khoa chỉ thấy khoa mình).
    """
    from assetcore.services.shared import report_print  # noqa: PLC0415 — tránh vòng nạp

    if not frappe.db.exists(DT_ASSET, asset):
        nthrow(MSG.IMM11_INSP_NOT_APPLICABLE, asset=asset)
    if not frappe.has_permission(DT_ASSET, "read", doc=asset):
        nthrow(MSG.IMM11_INSP_FORBIDDEN)
    a = frappe.db.get_value(DT_ASSET, asset, ["name", "asset_name", "device_model",
                                              "manufacturer_sn", "department"], as_dict=True)
    status = get_asset_inspection_status(asset)
    items = frappe.get_list(
        DT_INSPECTION, filters={"asset": asset, "docstatus": 1},
        fields=["name", "inspection_type", "inspection_date", "inspection_org", "result",
                "certificate_no", "stamp_no", "valid_until", "cost_bearer"],
        order_by="inspection_date asc, creation asc", limit_page_length=0)
    orgs = {r.inspection_org for r in items if r.inspection_org}
    org_names = dict(frappe.get_all("AC Supplier", filters={"name": ("in", list(orgs))},
                                    fields=["name", "supplier_name"], as_list=True)) if orgs else {}
    rows = [{**r, "inspection_date": report_print.fmt_date(r.inspection_date),
             "valid_until": report_print.fmt_date(r.valid_until),
             "inspection_org": org_names.get(r.inspection_org) or r.inspection_org or ""}
            for r in items]
    dept = frappe.db.get_value("AC Department", a.department, "department_name") \
        if a.department else ""
    model = frappe.db.get_value("IMM Device Model", a.device_model, "model_name") \
        if a.device_model else ""
    out = report_print.render(report_print.ReportCode.INSPECTION_LOG, {
        "asset": a, "department_name": dept or "", "model_name": model or "", "status": status,
        "next_due": report_print.fmt_date(status.get("next_inspection_due")),
        "legal_deadline": report_print.fmt_date(status.get("inspection_legal_deadline")),
    }, rows=rows)
    out["filename"] = f"so-theo-doi-kiem-dinh-{asset}"
    return out
