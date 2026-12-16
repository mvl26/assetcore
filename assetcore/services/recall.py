# Copyright (c) 2026, AssetCore Team
"""IMM-10 — Thu hồi TBYT đến từng thiết bị (P1-E8, G7-05).

Spec: docs/imm-10/02 §P1-E8 (BR-10-09…28, ADR-IMM10-01/02/03), 04 §P1-E8, 05 §P1-E8.

Mô hình:
  * ``IMM Recall Notice`` — thông báo thu hồi/FSN; trạng thái do Workflow
    ``IMM-10 Recall Workflow`` điều khiển trên ``workflow_state``; ``status``
    (Draft/Active/Closed) chỉ là trường tổng hợp cho API mobile (ADR-IMM10-03).
  * ``IMM Recall Asset Action`` — 1 dòng / thiết bị bị ảnh hưởng (ADR-IMM10-02),
    khoá duy nhất (``recall_notice``, ``asset``).
  * Khoá sử dụng = ``AC Asset Service Hold`` nguồn ``IMM Recall Asset Action`` (BR-00-59):
    mở khoá thu hồi chỉ gỡ nguồn của chính dòng — còn khoá nguồn khác (kiểm định, hỏng)
    thì thiết bị vẫn ``Out of Service`` (BR-10-13). Mọi đổi trạng thái tài sản đi qua
    ``imm00.transition_asset_status`` (không ghi thẳng ``lifecycle_status``).

Luật chạy ở 2 lối vào cùng một hàm: endpoint (``api/imm10.py`` → hàm ``*_notice`` /
``*_action`` dưới đây, raise ``nthrow``) và Desk (controller ``validate``/``on_update``
→ ``validate_notice``/``on_notice_update``…, raise ``nthrow_in_hook``).

Module KHÔNG có ``@frappe.whitelist`` — endpoint ở ``api/imm10.py``.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date
from typing import Any, Callable

import frappe
from frappe.utils import add_days, cint, getdate, now_datetime, nowdate

from assetcore.repositories.recall_repo import (
    DT_ACTION,
    DT_ASSET,
    DT_NOTICE,
    RecallActionRepo,
    RecallAssetRepo,
    RecallNoticeRepo,
)
from assetcore.services import asset_hold
from assetcore.utils.lifecycle import create_lifecycle_event, log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook, render

WORKFLOW = "IMM-10 Recall Workflow"
HOLD_SOURCE = DT_ACTION  # nguồn khoá BR-00-59

ROLE_MANAGER = "Recall Manager"
ROLE_USER = "Recall User"
_FULL_SCOPE_ROLES = frozenset({ROLE_MANAGER, "AssetCore Auditor", "AssetCore Super Admin",
                               "System Manager"})
_MANAGER_ROLES = frozenset({ROLE_MANAGER, "AssetCore Super Admin", "System Manager"})

#: Giới hạn tệp CSV serial nạp vào (byte).
CSV_MAX_BYTES = 1_000_000
#: Giới hạn số dòng trả về trong chi tiết thông báo.
DETAIL_ROW_LIMIT = 1000


class RecallState:
    """``workflow_state`` của ``IMM Recall Notice`` (02 §P1-E8.5)."""

    DRAFT = "Draft"
    UNDER_REVIEW = "Under Review"
    ACTIVE = "Active"
    REPORTING = "Reporting"
    CLOSED = "Closed"
    NOT_APPLICABLE = "Not Applicable"


#: ``status`` tổng hợp cho mobile (ADR-IMM10-03).
_STATUS_ROLLUP = {
    RecallState.DRAFT: "Draft", RecallState.UNDER_REVIEW: "Draft",
    RecallState.ACTIVE: "Active", RecallState.REPORTING: "Active",
    RecallState.CLOSED: "Closed", RecallState.NOT_APPLICABLE: "Closed",
}

#: action API → (nhãn Workflow Action, trạng thái nguồn, trạng thái đích).
TRANSITIONS: dict[str, tuple[str, str, str]] = {
    "submit": ("Gửi duyệt", RecallState.DRAFT, RecallState.UNDER_REVIEW),
    "return": ("Trả lại", RecallState.UNDER_REVIEW, RecallState.DRAFT),
    "activate": ("Kích hoạt", RecallState.UNDER_REVIEW, RecallState.ACTIVE),
    "not_applicable": ("Không áp dụng", RecallState.UNDER_REVIEW, RecallState.NOT_APPLICABLE),
    "start_reporting": ("Lập báo cáo", RecallState.ACTIVE, RecallState.REPORTING),
    "close": ("Đóng", RecallState.REPORTING, RecallState.CLOSED),
}

#: Thông báo còn nhận đối chiếu / thêm dòng / cập nhật dòng.
_MATCHABLE_STATES = (RecallState.DRAFT, RecallState.UNDER_REVIEW, RecallState.ACTIVE)
#: Thông báo đang hiệu lực với thiết bị (cờ ``open_recall``, API mobile).
_LIVE_STATES = (RecallState.ACTIVE, RecallState.REPORTING)


class ActionStatus:
    """``action_status`` của ``IMM Recall Asset Action``."""

    PENDING = "Chờ xử lý"
    ISOLATED = "Đã cách ly"
    FIXING = "Đang khắc phục"
    FIXED = "Đã khắc phục"
    RETURNED = "Đã trả lại"
    NOT_AFFECTED = "Không bị ảnh hưởng (đã kiểm tra)"


OPEN_STATUSES = (ActionStatus.PENDING, ActionStatus.ISOLATED, ActionStatus.FIXING)
CLOSED_STATUSES = (ActionStatus.FIXED, ActionStatus.RETURNED, ActionStatus.NOT_AFFECTED)
#: Trạng thái đóng được phép mở khoá thiết bị (BR-10-13) — bắt buộc ``evidence``.
CLEARING_STATUSES = (ActionStatus.FIXED, ActionStatus.NOT_AFFECTED)
_STATUS_RANK = {ActionStatus.PENDING: 0, ActionStatus.ISOLATED: 1, ActionStatus.FIXING: 2,
                ActionStatus.FIXED: 3, ActionStatus.RETURNED: 3, ActionStatus.NOT_AFFECTED: 3}


class MatchBasis:
    SERIAL = "Serial"
    LOT = "Lô"
    MFG_DATE = "Khoảng ngày sản xuất"
    SOFTWARE = "Phiên bản phần mềm"
    MODEL = "Model (chưa đủ dữ liệu xác định)"
    MANUAL = "Thêm tay"


class RequiredAction:
    STOP_AND_RETURN = "Ngừng sử dụng và trả lại"
    QUARANTINE = "Cách ly chờ khắc phục"
    FIX_ON_SITE = "Khắc phục tại chỗ"
    USE_WITH_CAUTION = "Tiếp tục sử dụng có lưu ý"
    CHECK_AND_REPORT = "Kiểm tra và báo cáo"


#: BR-10-12: chỉ 2 hành động tự khoá khi Active; còn lại khoá tay (BR-10-24).
BLOCKING_ACTIONS = (RequiredAction.STOP_AND_RETURN, RequiredAction.QUARANTINE)

DEADLINE_IN_TIME = "Trong hạn"
DEADLINE_ON_TIME = "Đúng hạn"
DEADLINE_LATE = "Trễ hạn"
DEADLINE_OVERDUE = "Quá hạn"

#: Trường phạm vi bị khoá sau khi thông báo Active.
_SCOPE_FIELDS = ("serial_list", "lot_list", "mfg_date_from", "mfg_date_to",
                 "software_versions", "required_action")
#: Trường người dùng sửa được qua API khi tạo/sửa thông báo.
NOTICE_WRITABLE = (
    "title", "source", "severity", "published_date", "reference_no", "action_required",
    "scope_note", "notice_type", "recall_level", "required_action", "action_deadline",
    "byt_decision_no", "byt_decision_file", "report_due_date", "report_file",
    "serial_list", "lot_list", "mfg_date_from", "mfg_date_to", "software_versions",
    "not_applicable_evidence", "not_applicable_file",
)
#: Trường dòng xử lý sửa được qua API.
ACTION_WRITABLE = ("action_taken", "evidence", "linked_repair", "patient_impact_reported",
                   "incident_report")
#: Trường chỉ hệ thống đặt khi tạo dòng — không đổi qua form/API.
_ACTION_IMMUTABLE = ("recall_notice", "asset", "department", "location", "match_basis",
                     "is_blocked", "linked_transfer", "action_deadline", "deadline_status")
#: Chỉ đổi cùng lúc với ``action_status`` (validate tự đóng dấu) — ngoài ra giữ nguyên.
_ACTION_STAMPED = ("performed_by", "performed_on", "closed_on")
#: Nhãn tiếng Việt cho trường định danh nghiệm thu (BR-10-17).
_IDENTITY_LABELS = {
    "vendor_serial_no": "Số serial", "lot_no": "Số lô",
    "manufacturing_date": "Ngày sản xuất", "software_version": "Phiên bản phần mềm",
}
_HIGH_RISK_CLASSES = ("C", "D")
_COMMISSIONING_RELEASE_STATE = "Clinical Release"


# ═══════════════════════════════════════════════════════════════════════════
# Thuần (không DB)
# ═══════════════════════════════════════════════════════════════════════════

def parse_list(text: Any, *, upper: bool = False) -> list[str]:
    """Tách chuỗi nhiều giá trị (xuống dòng, dấu phẩy, chấm phẩy, tab) → list đã trim,
    bỏ rỗng, bỏ trùng không phân biệt hoa thường (giữ thứ tự xuất hiện)."""
    if not text:
        return []
    out: dict[str, str] = {}
    for part in re.split(r"[\r\n,;\t]+", str(text)):
        v = part.strip()
        if not v:
            continue
        key = v.upper()
        if key not in out:
            out[key] = key if upper else v
    return list(out.values())


def _norm(value: Any) -> str:
    return str(value or "").strip().upper()


def criteria_of(doc: Any) -> dict:
    """Tiêu chí đối chiếu của thông báo (dict/Document) — chuẩn hoá để so khớp."""
    get = doc.get if hasattr(doc, "get") else lambda k: getattr(doc, k, None)
    return {
        "serials": set(parse_list(get("serial_list"), upper=True)),
        "lots": set(parse_list(get("lot_list"), upper=True)),
        "mfg_from": getdate(get("mfg_date_from")) if get("mfg_date_from") else None,
        "mfg_to": getdate(get("mfg_date_to")) if get("mfg_date_to") else None,
        "softwares": {s.upper() for s in parse_list(get("software_versions"))},
    }


def match_basis_for(asset: dict, crit: dict) -> str | None:
    """BR-09/10: tiêu chí cụ thể nhất đã khớp; ``None`` = tài sản có dữ liệu nhưng không khớp.

    Thứ tự: serial → lô → khoảng ngày SX → phần mềm. Thông báo không nhập tiêu chí nào,
    hoặc tài sản thiếu dữ liệu ở MỌI tiêu chí đã nhập ⇒ ``Model (chưa đủ dữ liệu xác định)``
    để kỹ sư kiểm tra tay (BR-10-10).
    """
    has_mfg = bool(crit.get("mfg_from") or crit.get("mfg_to"))
    if not (crit.get("serials") or crit.get("lots") or has_mfg or crit.get("softwares")):
        return MatchBasis.MODEL
    has_data = False
    if crit.get("serials"):
        sn = _norm(asset.get("manufacturer_sn"))
        if sn:
            has_data = True
            if sn in crit["serials"]:
                return MatchBasis.SERIAL
    if crit.get("lots"):
        lot = _norm(asset.get("lot_no"))
        if lot:
            has_data = True
            if lot in crit["lots"]:
                return MatchBasis.LOT
    if has_mfg:
        mfg = asset.get("manufacturing_date")
        if mfg:
            has_data = True
            d = getdate(mfg)
            if ((not crit.get("mfg_from") or d >= crit["mfg_from"])
                    and (not crit.get("mfg_to") or d <= crit["mfg_to"])):
                return MatchBasis.MFG_DATE
    if crit.get("softwares"):
        sw = _norm(asset.get("software_version"))
        if sw:
            has_data = True
            if sw in crit["softwares"]:
                return MatchBasis.SOFTWARE
    return None if has_data else MatchBasis.MODEL


def deadline_status_for(closed_on: Any, deadline: Any) -> str:
    """Đúng hạn / Trễ hạn khi đóng dòng (không có hạn ⇒ đúng hạn)."""
    if not deadline or not closed_on:
        return DEADLINE_ON_TIME
    return DEADLINE_ON_TIME if getdate(closed_on) <= getdate(deadline) else DEADLINE_LATE


def rollup_status(workflow_state: str | None) -> str:
    return _STATUS_ROLLUP.get(workflow_state or RecallState.DRAFT, "Draft")


def parse_serial_csv(content: str | bytes) -> list[str]:
    """Cột đầu của CSV (bỏ dòng tiêu đề không giống serial "serial"/"số serial")."""
    if isinstance(content, bytes):
        content = content.decode("utf-8-sig", errors="replace")
    out: list[str] = []
    for row in csv.reader(io.StringIO(content)):
        if not row:
            continue
        v = (row[0] or "").strip()
        if not v or v.lower() in ("serial", "serial_no", "số serial", "so serial", "sn"):
            continue
        out.append(v)
    return parse_list("\n".join(out), upper=True)


# ═══════════════════════════════════════════════════════════════════════════
# Tiện ích DB
# ═══════════════════════════════════════════════════════════════════════════

def _roles(user: str | None = None) -> set[str]:
    return set(frappe.get_roles(user or frappe.session.user))


def _is_manager(user: str | None = None) -> bool:
    user = user or frappe.session.user
    return user == "Administrator" or bool(_roles(user) & _MANAGER_ROLES)


def _audit(asset: str, ref_doctype: str, ref_name: str, summary: str, *,
           from_status: str | None = None, to_status: str | None = None,
           actor: str | None = None) -> None:
    log_audit_event(asset=asset or "", event_type="State Change",
                    actor=actor or frappe.session.user, ref_doctype=ref_doctype,
                    ref_name=ref_name, change_summary=summary[:1000],
                    from_status=from_status, to_status=to_status)


def _notice_state(notice: str) -> str:
    return frappe.db.get_value(DT_NOTICE, notice, "workflow_state") or RecallState.DRAFT


def _notice_or_throw(name: str):
    if not name or not frappe.db.exists(DT_NOTICE, name):
        nthrow(MSG.IMM10_RECALL_NOT_FOUND, name=name or "")
    return frappe.get_doc(DT_NOTICE, name)


def _action_or_throw(name: str):
    if not name or not frappe.db.exists(DT_ACTION, name):
        nthrow(MSG.IMM10_RECALL_ACTION_NOT_FOUND, name=name or "")
    return frappe.get_doc(DT_ACTION, name)


def _open_assets(notice: str) -> list[str]:
    rows = frappe.get_all(DT_ACTION, filters={"recall_notice": notice,
                                              "action_status": ("in", list(OPEN_STATUSES))},
                          pluck="asset", order_by="asset asc")
    return rows


def recount(notice: str) -> dict:
    """Cập nhật ``matched_count``/``closed_count`` (ADR-IMM10-02)."""
    counts = RecallActionRepo.count_by_status(notice)
    matched = sum(counts.values())
    closed = sum(counts.get(s, 0) for s in CLOSED_STATUSES)
    frappe.db.set_value(DT_NOTICE, notice, {"matched_count": matched, "closed_count": closed},
                        update_modified=False)
    return {"matched": matched, "closed": closed}


def refresh_asset_flags(asset: str) -> dict:
    """``open_recall`` = còn dòng mở thuộc thông báo đang hiệu lực; ``recall_block_use`` =
    còn khoá nguồn thu hồi (BR-10-12/13)."""
    if not asset or not frappe.get_meta(DT_ASSET).has_field("open_recall"):
        return {}
    open_rows = RecallActionRepo.open_for_asset(asset, OPEN_STATUSES)
    live = [r for r in open_rows if _notice_state(r.recall_notice) in _LIVE_STATES]
    flags = {"open_recall": 1 if live else 0,
             "recall_block_use": 1 if asset_hold.has_active_hold(asset, HOLD_SOURCE) else 0}
    cur = frappe.db.get_value(DT_ASSET, asset, list(flags), as_dict=True) or {}
    if any(cint(cur.get(k)) != v for k, v in flags.items()):
        frappe.db.set_value(DT_ASSET, asset, flags, update_modified=False)
    return flags


# ═══════════════════════════════════════════════════════════════════════════
# Phạm vi quyền (OQ-E8-03, cô lập nhà cung cấp)
# ═══════════════════════════════════════════════════════════════════════════

def action_scope(user: str | None = None) -> tuple[str, list[str]] | None:
    """``None`` = toàn bộ dòng; ``(field, values)`` = chỉ dòng có ``field`` thuộc ``values``.

    * Recall Manager / Auditor / quản trị ⇒ toàn bộ.
    * Vendor Engineer ⇒ tài sản được giao qua phiếu PM/CM (``services/shared/scope``).
    * Người làm trưởng khoa (``AC Department.dept_head``) ⇒ khoa của mình.
    * Còn lại (kỹ sư thiết bị có ``Recall User``) ⇒ toàn bộ.
    """
    from assetcore.services.shared import scope as _scope  # noqa: PLC0415

    user = user or frappe.session.user
    if not user or user == "Administrator":
        return None
    roles = _roles(user)
    if roles & _FULL_SCOPE_ROLES:
        return None
    if _scope._VENDOR_ROLE in roles:
        return ("asset", _scope._resolve_vendor_assigned_assets(user))
    depts = frappe.get_all("AC Department", filters={"dept_head": user}, pluck="name")
    if depts:
        return ("department", depts)
    return None


# ═══════════════════════════════════════════════════════════════════════════
# Khoá / mở khoá thiết bị (BR-10-12/13/20/24)
# ═══════════════════════════════════════════════════════════════════════════

def _block_row(row: str, *, reason: str, actor: str | None = None) -> bool:
    """Khoá sử dụng thiết bị của 1 dòng. Đang ``Active`` ⇒ ``Out of Service`` (sự kiện
    vòng đời); trạng thái khác ⇒ chỉ đặt khoá (cổng BR-00-59 giữ thiết bị)."""
    from assetcore.services.imm00 import transition_asset_status  # noqa: PLC0415

    actor = actor or frappe.session.user
    r = frappe.db.get_value(DT_ACTION, row, ["asset", "is_blocked", "recall_notice"],
                            as_dict=True)
    if not r or cint(r.is_blocked):
        return False
    status = frappe.db.get_value(DT_ASSET, r.asset, "lifecycle_status") or ""
    if status == "Decommissioned":
        return False
    note = f"Thu hồi {r.recall_notice}: {reason}".strip()
    if status == "Active":
        transition_asset_status(r.asset, "Out of Service", actor=actor, reason=note,
                                root_doctype=HOLD_SOURCE, root_record=row)
    else:
        asset_hold.place_hold(r.asset, HOLD_SOURCE, row, reason=note, actor=actor)
    frappe.db.set_value(DT_ACTION, row, "is_blocked", 1, update_modified=False)
    create_lifecycle_event(asset=r.asset, event_type="recall_blocked", actor=actor,
                           from_status=status, to_status=frappe.db.get_value(
                               DT_ASSET, r.asset, "lifecycle_status"),
                           root_doctype=HOLD_SOURCE, root_record=row, notes=note)
    refresh_asset_flags(r.asset)
    return True


def _clear_row(row: str, *, actor: str | None = None, note: str = "") -> str:
    """Gỡ khoá thu hồi của 1 dòng; thiết bị về ``Active`` nếu không còn khoá nguồn khác."""
    from assetcore.services.imm00 import transition_asset_status  # noqa: PLC0415

    actor = actor or frappe.session.user
    r = frappe.db.get_value(DT_ACTION, row, ["asset", "is_blocked", "recall_notice"],
                            as_dict=True)
    if not r:
        return ""
    status = frappe.db.get_value(DT_ASSET, r.asset, "lifecycle_status") or ""
    if not cint(r.is_blocked):
        refresh_asset_flags(r.asset)
        return status
    msg = f"Hết khoá thu hồi {r.recall_notice}. {note}".strip()
    asset_hold.release_holds(r.asset, HOLD_SOURCE, row, actor=actor, note=msg)
    if status == "Out of Service":
        status = transition_asset_status(r.asset, "Active", actor=actor, reason=msg,
                                         root_doctype=HOLD_SOURCE, root_record=row)
    frappe.db.set_value(DT_ACTION, row, "is_blocked", 0, update_modified=False)
    create_lifecycle_event(asset=r.asset, event_type="recall_cleared", actor=actor,
                           from_status="Out of Service", to_status=status,
                           root_doctype=HOLD_SOURCE, root_record=row, notes=msg)
    refresh_asset_flags(r.asset)
    return status


def apply_block(notice: str, *, actor: str | None = None) -> int:
    """BR-10-12: khi Active với hành động tự khoá ⇒ khoá mọi dòng mở. Returns số dòng khoá."""
    doc = frappe.get_doc(DT_NOTICE, notice)
    rows = frappe.get_all(DT_ACTION, filters={"recall_notice": notice,
                                              "action_status": ("in", list(OPEN_STATUSES))},
                          fields=["name", "asset"])
    blocked = 0
    if doc.required_action in BLOCKING_ACTIONS:
        for r in rows:
            blocked += 1 if _block_row(r.name, reason=doc.required_action, actor=actor) else 0
    for r in rows:
        refresh_asset_flags(r.asset)
    return blocked


def block_action(action: str, reason: str) -> dict:
    """BR-10-24: Recall Manager khoá tay 1 dòng khi hành động không tự khoá."""
    if not _is_manager():
        nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    reason = (reason or "").strip()
    if not reason:
        nthrow(MSG.IMM10_RECALL_REASON_REQUIRED)
    doc = _action_or_throw(action)
    notice = frappe.get_doc(DT_NOTICE, doc.recall_notice)
    if notice.workflow_state != RecallState.ACTIVE or doc.action_status not in OPEN_STATUSES:
        nthrow(MSG.IMM10_RECALL_BLOCK_NOT_ALLOWED, name=action)
    if cint(doc.is_blocked):
        nthrow(MSG.IMM10_RECALL_BLOCK_NOT_ALLOWED, name=action)
    _block_row(action, reason=reason)
    _audit(doc.asset, DT_ACTION, action, f"Khoá tay sử dụng thiết bị do thu hồi: {reason}")
    return action_payload(action)


# ═══════════════════════════════════════════════════════════════════════════
# Đối chiếu (BR-10-09/10/11/26)
# ═══════════════════════════════════════════════════════════════════════════

def _new_action(notice_doc, asset: dict, basis: str, *, actor: str | None = None) -> str:
    row = frappe.get_doc({
        "doctype": DT_ACTION, "recall_notice": notice_doc.name, "asset": asset["name"],
        "match_basis": basis, "action_status": ActionStatus.PENDING,
        "department": asset.get("department"), "location": asset.get("location"),
        "action_deadline": notice_doc.get("action_deadline"),
    })
    row.flags.ignore_links = True
    row.insert(ignore_permissions=True)
    return row.name


def match_assets(notice: str, *, actor: str | None = None) -> dict:
    """BR-10-09/10/11: đối chiếu tài sản với thông báo, upsert dòng xử lý.

    Chạy lại không tạo dòng trùng và không đổi dòng đã có; ở Draft/Under Review dòng
    ``Chờ xử lý`` (không phải thêm tay) không còn khớp phạm vi mới thì bị gỡ. Thông báo
    đang Active ⇒ dòng mới được khoá ngay nếu hành động tự khoá.

    Returns: ``{matched, created, skipped, removed, unmatched_serials}``.
    """
    actor = actor or frappe.session.user
    doc = _notice_or_throw(notice)
    state = doc.workflow_state or RecallState.DRAFT
    if state not in _MATCHABLE_STATES:
        nthrow(MSG.IMM10_RECALL_BAD_STATE, name=notice, state=state)
    models = RecallNoticeRepo.affected_models(notice)
    if not models:
        nthrow(MSG.IMM10_RECALL_MODELS_REQUIRED)
    crit = criteria_of(doc)
    existing = RecallActionRepo.existing_assets(notice)
    matched_assets: set[str] = set()
    created: list[str] = []
    skipped = 0
    for a in RecallAssetRepo.candidates(models):
        basis = match_basis_for(a, crit)
        if basis is None:
            continue
        matched_assets.add(a.name)
        if a.name in existing:
            skipped += 1
            continue
        created.append(_new_action(doc, a, basis, actor=actor))
    removed = 0
    if state in (RecallState.DRAFT, RecallState.UNDER_REVIEW):
        for asset, r in existing.items():
            if asset in matched_assets or r.action_status != ActionStatus.PENDING:
                continue
            if frappe.db.get_value(DT_ACTION, r.name, "match_basis") == MatchBasis.MANUAL:
                continue
            frappe.delete_doc(DT_ACTION, r.name, ignore_permissions=True, force=True)
            _audit(asset, DT_NOTICE, notice, "Gỡ dòng xử lý: không còn khớp phạm vi thu hồi")
            removed += 1
    serials = sorted(crit["serials"])
    unmatched = sorted(set(serials) - RecallAssetRepo.serial_owners(serials))
    frappe.db.set_value(DT_NOTICE, notice, {
        "match_run_on": now_datetime(), "match_run_by": actor,
        "unmatched_serials": "\n".join(unmatched),
    }, update_modified=False)
    counts = recount(notice)
    if state == RecallState.ACTIVE:
        for row in created:
            if doc.required_action in BLOCKING_ACTIONS:
                _block_row(row, reason=doc.required_action, actor=actor)
            refresh_asset_flags(frappe.db.get_value(DT_ACTION, row, "asset"))
    _audit("", DT_NOTICE, notice,
           f"Đối chiếu thiết bị: khớp {len(matched_assets)}, tạo mới {len(created)}, "
           f"đã có {skipped}, gỡ {removed}; serial không tìm thấy {len(unmatched)}",
           actor=actor)
    return {"matched": len(matched_assets), "created": len(created), "skipped": skipped,
            "removed": removed, "unmatched_serials": unmatched, "matched_count": counts["matched"]}


def check_new_asset(asset: str, *, actor: str | None = None) -> list[str]:
    """BR-10-15: tài sản mới khớp thông báo đang Active ⇒ thêm dòng (và khoá nếu tự khoá).

    Returns: tên các thông báo đã thêm dòng.
    """
    a = RecallAssetRepo.get(asset)
    if not a or not a.device_model or a.lifecycle_status == "Decommissioned":
        return []
    hits: list[str] = []
    for notice in RecallNoticeRepo.notices_for_model(a.device_model, (RecallState.ACTIVE,)):
        if frappe.db.exists(DT_ACTION, {"recall_notice": notice, "asset": asset}):
            continue
        doc = frappe.get_doc(DT_NOTICE, notice)
        basis = match_basis_for(a, criteria_of(doc))
        if basis is None:
            continue
        row = _new_action(doc, a, basis, actor=actor)
        if doc.required_action in BLOCKING_ACTIONS:
            _block_row(row, reason=doc.required_action, actor=actor)
        recount(notice)
        hits.append(notice)
    if hits:
        refresh_asset_flags(asset)
    return hits


def check_new_asset_hook(doc, method: str | None = None) -> None:
    """``AC Asset.after_insert`` — BR-10-15 + cảnh báo người thao tác (MATCH_ON_INTAKE)."""
    try:
        hits = check_new_asset(doc.name)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "P1-E8 check_new_asset")
        return
    if not hits:
        return
    title, message, _e = render(MSG.IMM10_RECALL_MATCH_ON_INTAKE, asset=doc.name,
                                notices=", ".join(hits))
    frappe.msgprint(message, title=title, indicator="orange")
    users = [u for u in _users_with_roles([ROLE_USER, ROLE_MANAGER]) if u != frappe.session.user]
    _notify(users, MSG.IMM10_RECALL_MATCH_ON_INTAKE, doc, asset=doc.name,
            notices=", ".join(hits))


def commissioning_recall_warnings(doc) -> list[dict]:
    """BR-10-15: phiếu nghiệm thu khớp thông báo Active (theo model + serial/lô/ngày/phần mềm)."""
    model = doc.get("master_item")
    if not model:
        return []
    pseudo = {"manufacturer_sn": doc.get("vendor_serial_no"), "lot_no": doc.get("lot_no"),
              "manufacturing_date": doc.get("manufacturing_date"),
              "software_version": doc.get("software_version")}
    out = []
    for notice in RecallNoticeRepo.notices_for_model(model, (RecallState.ACTIVE,)):
        n = frappe.get_doc(DT_NOTICE, notice)
        basis = match_basis_for(pseudo, criteria_of(n))
        if basis:
            out.append({"notice": notice, "title": n.title, "match_basis": basis,
                        "required_action": n.required_action})
    return out


def validate_commissioning_identity(doc, method: str | None = None) -> None:
    """``Asset Commissioning.validate`` — BR-10-17 (loại C, D bắt buộc định danh khi phát
    hành lâm sàng) + BR-10-15 (cảnh báo khớp thu hồi Active, không chặn)."""
    if (doc.get("workflow_state") == _COMMISSIONING_RELEASE_STATE
            and (doc.get("risk_class") or "") in _HIGH_RISK_CLASSES):
        missing = [label for f, label in _IDENTITY_LABELS.items() if not doc.get(f)]
        if missing:
            nthrow_in_hook(MSG.IMM10_RECALL_IDENTITY_REQUIRED, risk_class=doc.risk_class,
                           missing=", ".join(missing))
    warnings = commissioning_recall_warnings(doc)
    doc.flags.recall_warnings = warnings
    if warnings:
        title, message, _e = render(MSG.IMM10_RECALL_MATCH_ON_INTAKE,
                                    asset=doc.get("vendor_serial_no") or doc.name,
                                    notices=", ".join(w["notice"] for w in warnings))
        frappe.msgprint(message, title=title, indicator="orange")


def protect_recall_fields(doc, method: str | None = None) -> None:
    """``AC Asset.validate`` — ``open_recall``/``recall_block_use``/``internal_tag_qr`` chỉ
    hệ thống ghi (qua ``db.set_value``); save/API trả về giá trị đang lưu."""
    if not frappe.get_meta(DT_ASSET).has_field("open_recall"):
        return
    if doc.is_new():
        doc.open_recall = 0
        doc.recall_block_use = 0
        return
    cur = frappe.db.get_value(DT_ASSET, doc.name,
                              ["open_recall", "recall_block_use", "internal_tag_qr"], as_dict=True)
    if cur:
        doc.open_recall = cint(cur.open_recall)
        doc.recall_block_use = cint(cur.recall_block_use)
        doc.internal_tag_qr = cur.internal_tag_qr


def on_firmware_deployed(fcr: str) -> None:
    """BR-10-27: FCR triển khai ⇒ ``AC Asset.software_version`` = ``version_after``."""
    row = frappe.db.get_value("Firmware Change Request", fcr, ["asset_ref", "version_after"],
                              as_dict=True)
    if not row or not row.asset_ref or not row.version_after:
        return
    if not frappe.get_meta(DT_ASSET).has_field("software_version"):
        return
    old = frappe.db.get_value(DT_ASSET, row.asset_ref, "software_version") or ""
    if old == row.version_after:
        return
    frappe.db.set_value(DT_ASSET, row.asset_ref, "software_version", row.version_after,
                        update_modified=False)
    _audit(row.asset_ref, "Firmware Change Request", fcr,
           f"Cập nhật phiên bản phần mềm: {old or '—'} → {row.version_after}")


def linked_repair_names() -> set[str]:
    """OQ-E1-10: phiếu sửa chữa sinh từ thu hồi (không đếm vào tiền sử hỏng hóc)."""
    if not frappe.db.table_exists(DT_ACTION):
        return set()
    return RecallActionRepo.linked_repairs()


# ═══════════════════════════════════════════════════════════════════════════
# IMM Recall Notice — controller hooks
# ═══════════════════════════════════════════════════════════════════════════

def _sync_models(doc) -> None:
    """``device_model`` cũ ⇄ bảng ``affected_models`` (giữ cho API mobile cũ)."""
    if not doc.get("affected_models") and doc.get("device_model"):
        doc.append("affected_models", {"device_model": doc.device_model})
    seen: set[str] = set()
    rows = []
    for r in doc.get("affected_models") or []:
        if r.device_model and r.device_model not in seen:
            seen.add(r.device_model)
            rows.append(r)
    doc.set("affected_models", rows)
    doc.device_model = rows[0].device_model if rows else None


def _check_transition(doc, frm: str, to: str, raise_fn: Callable[..., None]) -> None:
    """Điều kiện chuyển trạng thái (04 §P1-E8.2) — dùng chung endpoint và Desk."""
    name = doc.name
    if frm == RecallState.DRAFT and to == RecallState.UNDER_REVIEW:
        if not doc.get("match_run_on") and not frappe.db.get_value(DT_NOTICE, name,
                                                                    "match_run_on"):
            raise_fn(MSG.IMM10_RECALL_MATCH_REQUIRED)
        if not doc.get("required_action"):
            raise_fn(MSG.IMM10_RECALL_REQUIRED_ACTION_MISSING)
    elif to == RecallState.ACTIVE:
        if not RecallActionRepo.count({"recall_notice": name}):
            raise_fn(MSG.IMM10_RECALL_NO_MATCH)
    elif to == RecallState.NOT_APPLICABLE:
        if RecallActionRepo.count({"recall_notice": name}):
            raise_fn(MSG.IMM10_RECALL_NA_HAS_MATCH)
        if not (doc.get("not_applicable_evidence") or doc.get("not_applicable_file")):
            raise_fn(MSG.IMM10_RECALL_NA_EVIDENCE_REQUIRED)
    elif to in (RecallState.REPORTING, RecallState.CLOSED):
        open_assets = _open_assets(name)
        if open_assets:
            shown = ", ".join(open_assets[:20]) + (" …" if len(open_assets) > 20 else "")
            raise_fn(MSG.IMM10_RECALL_OPEN_ACTIONS, count=len(open_assets), assets=shown)
        if to == RecallState.CLOSED and doc.get("report_due_date") and not doc.get("report_file"):
            raise_fn(MSG.IMM10_RECALL_REPORT_FILE_REQUIRED)


def validate_notice(doc, method: str | None = None) -> None:
    """``IMM Recall Notice.validate`` — chuẩn hoá + BR-10-16/21/25 + khoá phạm vi sau Active."""
    doc.serial_list = "\n".join(parse_list(doc.get("serial_list"), upper=True)) or None
    doc.lot_list = "\n".join(parse_list(doc.get("lot_list"), upper=True)) or None
    doc.software_versions = "\n".join(parse_list(doc.get("software_versions"))) or None
    _sync_models(doc)
    if (doc.get("mfg_date_from") and doc.get("mfg_date_to")
            and getdate(doc.mfg_date_from) > getdate(doc.mfg_date_to)):
        nthrow_in_hook(MSG.IMM10_RECALL_MFG_RANGE_INVALID)
    # ``status`` (rollup cho mobile, ADR-IMM10-03) do Workflow ghi qua ``update_field`` của
    # từng state — KHÔNG gán tay (ADR-CORE-01). Dữ liệu trước E8: patch v3_3/001 backfill.
    before = None if doc.is_new() else doc.get_doc_before_save()
    if before is None:
        return
    frm = before.get("workflow_state") or RecallState.DRAFT
    if frm not in (RecallState.DRAFT, RecallState.UNDER_REVIEW):
        changed = [f for f in _SCOPE_FIELDS if (before.get(f) or None) != (doc.get(f) or None)]
        if [r.device_model for r in before.get("affected_models") or []] != [
                r.device_model for r in doc.get("affected_models") or []]:
            changed.append("affected_models")
        if changed:
            nthrow_in_hook(MSG.IMM10_RECALL_NOT_EDITABLE, state=frm)
    if frm != doc.workflow_state:
        _check_transition(doc, frm, doc.workflow_state, nthrow_in_hook)


def on_notice_update(doc, method: str | None = None) -> None:
    """``IMM Recall Notice.on_update`` — audit + tác dụng phụ khi đổi ``workflow_state``."""
    before = doc.get_doc_before_save()
    if before is None:
        _audit("", DT_NOTICE, doc.name, f"Tạo thông báo thu hồi: {doc.title}",
               to_status=doc.workflow_state)
        return
    frm = before.get("workflow_state") or RecallState.DRAFT
    to = doc.workflow_state
    if frm == to:
        return
    _audit("", DT_NOTICE, doc.name, f"Thông báo thu hồi: {frm} → {to}",
           from_status=frm, to_status=to)
    if to == RecallState.ACTIVE:
        apply_block(doc.name)
        notify_activation(doc)
    elif to in (RecallState.CLOSED, RecallState.NOT_APPLICABLE, RecallState.REPORTING):
        for asset in {r.asset for r in RecallActionRepo.for_notice(doc.name)}:
            refresh_asset_flags(asset)


def on_notice_trash(doc, method: str | None = None) -> None:
    """Chỉ xoá thông báo nháp (Administrator xoá được mọi trạng thái — dọn dữ liệu); xoá kèm
    dòng xử lý và gỡ khoá thu hồi còn lại."""
    if ((doc.get("workflow_state") or RecallState.DRAFT) != RecallState.DRAFT
            and frappe.session.user != "Administrator"):
        nthrow_in_hook(MSG.IMM10_RECALL_DELETE_FORBIDDEN)
    for r in RecallActionRepo.for_notice(doc.name):
        asset_hold.release_holds(r.asset, HOLD_SOURCE, r.name, note="Xoá thông báo thu hồi")
        frappe.delete_doc(DT_ACTION, r.name, ignore_permissions=True, force=True)
        refresh_asset_flags(r.asset)


# ═══════════════════════════════════════════════════════════════════════════
# IMM Recall Asset Action — controller hooks
# ═══════════════════════════════════════════════════════════════════════════

def validate_action(doc, method: str | None = None) -> None:
    """``IMM Recall Asset Action.validate`` — BR-10-11/13/22/23 + chuyển trạng thái hợp lệ."""
    if doc.is_new():
        dup = frappe.db.get_value(DT_ACTION, {"recall_notice": doc.recall_notice,
                                              "asset": doc.asset}, "name")
        if dup:
            nthrow_in_hook(MSG.IMM10_RECALL_ACTION_DUPLICATE, asset=doc.asset, name=dup)
        a = RecallAssetRepo.get(doc.asset) or {}
        doc.department = doc.department or a.get("department")
        doc.location = doc.location or a.get("location")
        if not doc.get("action_deadline"):
            doc.action_deadline = frappe.db.get_value(DT_NOTICE, doc.recall_notice,
                                                      "action_deadline")
        doc.action_status = doc.action_status or ActionStatus.PENDING
        doc.deadline_status = DEADLINE_IN_TIME
        return
    before = doc.get_doc_before_save()
    # SEC: khoá phạm vi dòng (thông báo/thiết bị/khoa/vị trí/khoá/căn cứ) — chỉ hệ thống đặt
    # khi tạo; đổi các trường này = lách phạm vi has_permission theo khoa/thiết bị.
    if before:
        for f in _ACTION_IMMUTABLE:
            if (before.get(f) or None) != (doc.get(f) or None):
                nthrow_in_hook(MSG.AUTH_FORBIDDEN)
    # SEC: phiếu sửa chữa gắn vào dòng phải là phiếu CỦA CHÍNH thiết bị này.
    if doc.get("linked_repair") and doc.linked_repair != (before.get("linked_repair") if before else None):
        if frappe.db.get_value("Asset Repair", doc.linked_repair, "asset_ref") != doc.asset:
            nthrow_in_hook(MSG.IMM10_RECALL_REPAIR_REQUIRED)
    frm = (before.get("action_status") if before else None) or ActionStatus.PENDING
    to = doc.action_status
    if before and frm == to:
        for f in _ACTION_STAMPED:
            doc.set(f, before.get(f))
    if frm != to:
        if frm in CLOSED_STATUSES or _STATUS_RANK.get(to, -1) <= _STATUS_RANK.get(frm, 0):
            nthrow_in_hook(MSG.IMM10_RECALL_ACTION_STATUS_INVALID, from_status=frm,
                           to_status=to)
        doc.performed_by = frappe.session.user
        doc.performed_on = nowdate()
        if to in CLOSED_STATUSES:
            doc.closed_on = nowdate()
            doc.deadline_status = deadline_status_for(doc.closed_on, doc.action_deadline)
    if to in CLEARING_STATUSES and not doc.get("evidence"):
        nthrow_in_hook(MSG.IMM10_RECALL_EVIDENCE_REQUIRED, status=to)
    if cint(doc.get("patient_impact_reported")) and not doc.get("incident_report"):
        nthrow_in_hook(MSG.IMM10_RECALL_INCIDENT_REQUIRED)
    if to == ActionStatus.FIXING and not doc.get("linked_repair"):
        if frappe.db.get_value(DT_NOTICE, doc.recall_notice,
                               "required_action") == RequiredAction.FIX_ON_SITE:
            nthrow_in_hook(MSG.IMM10_RECALL_REPAIR_REQUIRED)


def _create_return_transfer(doc) -> str:
    """BR-10-14: phiếu ``Asset Transfer`` loại ``Return`` (nháp) — không xoá tài sản khỏi sổ."""
    a = RecallAssetRepo.get(doc.asset) or {}
    t = frappe.get_doc({
        "doctype": "Asset Transfer", "naming_series": "AT-.YYYY.-.####", "asset": doc.asset,
        "transfer_date": nowdate(), "transfer_type": "Return",
        "to_department": a.get("department"), "to_location": a.get("location"),
        "reason": f"Trả thiết bị theo thông báo thu hồi {doc.recall_notice} ({doc.name})",
    })
    t.flags.ignore_mandatory = True
    t.flags.ignore_links = True
    t.insert(ignore_permissions=True)
    return t.name


def on_action_update(doc, method: str | None = None) -> None:
    """``IMM Recall Asset Action.on_update`` — audit + mở khoá / trả thiết bị + số đếm."""
    before = doc.get_doc_before_save()
    if before is None:
        _audit(doc.asset, DT_ACTION, doc.name,
               f"Thêm dòng xử lý thu hồi {doc.recall_notice} — căn cứ: {doc.match_basis}",
               to_status=doc.action_status)
    else:
        frm = before.get("action_status")
        to = doc.action_status
        if frm != to:
            _audit(doc.asset, DT_ACTION, doc.name,
                   f"Dòng xử lý thu hồi {doc.recall_notice}: {frm} → {to}. "
                   f"{doc.get('action_taken') or ''}", from_status=frm, to_status=to)
            if to in CLEARING_STATUSES:
                _clear_row(doc.name, note=to)
            elif to == ActionStatus.RETURNED and not doc.get("linked_transfer"):
                transfer = _create_return_transfer(doc)
                frappe.db.set_value(DT_ACTION, doc.name, "linked_transfer", transfer,
                                    update_modified=False)
                doc.linked_transfer = transfer
    recount(doc.recall_notice)
    refresh_asset_flags(doc.asset)


# ═══════════════════════════════════════════════════════════════════════════
# Thông báo (BR-10-18)
# ═══════════════════════════════════════════════════════════════════════════

def _users_with_roles(roles: list[str]) -> list[str]:
    users = frappe.get_all("Has Role", filters={"role": ("in", roles), "parenttype": "User"},
                           pluck="parent", distinct=True)
    users = [u for u in users if u not in ("Administrator", "Guest")]
    if not users:
        return []
    return frappe.get_all("User", filters={"name": ("in", users), "enabled": 1}, pluck="name")


def _notify(users: list[str], code: str, doc, **ctx) -> list[str]:
    from assetcore.services.notifications import _dispatch  # noqa: PLC0415

    users = [u for u in dict.fromkeys(users) if u]
    if not users:
        return []
    title, message, _e = render(code, **ctx)
    try:
        _dispatch(users, title, message, doc)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "P1-E8 recall notification")
    return users


def notify_activation(doc) -> list[str]:
    """Trưởng khoa có thiết bị bị ảnh hưởng nhận danh sách + việc phải làm."""
    rows = frappe.get_all(DT_ACTION, filters={"recall_notice": doc.name},
                          fields=["asset", "department"])
    by_dept: dict[str, list[str]] = {}
    for r in rows:
        if r.department:
            by_dept.setdefault(r.department, []).append(r.asset)
    sent: list[str] = []
    for dept, assets in by_dept.items():
        head = frappe.db.get_value("AC Department", dept, "dept_head")
        if not head or head == frappe.session.user:
            continue
        sent += _notify([head], MSG.IMM10_RECALL_ACTIVATED, doc, notice=doc.name,
                        title=doc.title, department=dept, assets=", ".join(assets),
                        required_action=doc.required_action or "",
                        deadline=str(doc.action_deadline or "—"))
    return sent


def daily_reminders(today: str | date | None = None) -> dict:
    """Scheduler daily (BR-10-18): dòng mở quá hạn ⇒ nhắc kỹ sư + trưởng khoa; hạn báo cáo
    còn 3 ngày ⇒ nhắc Recall Manager. Đánh dấu ``deadline_status = Quá hạn``."""
    today = getdate(today or nowdate())
    overdue = frappe.get_all(DT_ACTION, filters={
        "action_status": ("in", list(OPEN_STATUSES)), "action_deadline": ("<", today),
    }, fields=["name", "recall_notice", "asset", "department", "deadline_status"])
    engineers = _users_with_roles([ROLE_USER])
    notified = 0
    for r in overdue:
        if _notice_state(r.recall_notice) not in _LIVE_STATES:
            continue
        if r.deadline_status != DEADLINE_OVERDUE:
            frappe.db.set_value(DT_ACTION, r.name, "deadline_status", DEADLINE_OVERDUE,
                                update_modified=False)
        head = frappe.db.get_value("AC Department", r.department, "dept_head") \
            if r.department else None
        users = engineers + ([head] if head else [])
        if _notify(users, MSG.IMM10_RECALL_ACTION_OVERDUE, frappe._dict(doctype=DT_ACTION,
                                                                         name=r.name),
                   notice=r.recall_notice, asset=r.asset, action=r.name):
            notified += 1
    due_day = add_days(today, 3)
    due = frappe.get_all(DT_NOTICE, filters={
        "workflow_state": ("in", list(_LIVE_STATES)), "report_due_date": due_day,
    }, fields=["name", "title", "report_due_date"])
    managers = _users_with_roles([ROLE_MANAGER])
    report_due = 0
    for n in due:
        if _notify(managers, MSG.IMM10_RECALL_REPORT_DUE,
                   frappe._dict(doctype=DT_NOTICE, name=n.name), notice=n.name,
                   title=n.title, due=str(n.report_due_date)):
            report_due += 1
    return {"overdue": len(overdue), "overdue_notified": notified, "report_due": report_due}


# ═══════════════════════════════════════════════════════════════════════════
# Entrypoint cho api/imm10.py
# ═══════════════════════════════════════════════════════════════════════════

def _clean_notice_data(data: dict) -> dict:
    out = {k: data[k] for k in NOTICE_WRITABLE if k in data}
    for k in ("mfg_date_from", "mfg_date_to", "action_deadline", "report_due_date",
              "published_date"):
        if k in out and not out[k]:
            out[k] = None
    return out


def _apply_models(doc, models: Any) -> None:
    if models is None:
        return
    doc.set("affected_models", [])
    for m in models or []:
        if isinstance(m, str):
            m = {"device_model": m}
        if m.get("device_model"):
            doc.append("affected_models", {"device_model": m["device_model"],
                                           "udi_di": m.get("udi_di") or None})


def create_notice(data: dict) -> dict:
    """Tạo thông báo (Draft)."""
    data = data or {}
    if not (data.get("affected_models") or data.get("device_model")):
        nthrow(MSG.IMM10_RECALL_MODELS_REQUIRED)
    doc = frappe.get_doc({"doctype": DT_NOTICE, "workflow_state": RecallState.DRAFT,
                          **_clean_notice_data(data)})
    if data.get("device_model") and not data.get("affected_models"):
        doc.device_model = data["device_model"]
    _apply_models(doc, data.get("affected_models"))
    doc.insert()
    return get_notice(doc.name)


def update_notice(name: str, data: dict) -> dict:
    """Sửa thông báo — phạm vi chỉ sửa được ở Draft/Under Review (validate chặn)."""
    doc = _notice_or_throw(name)
    if not frappe.has_permission(DT_NOTICE, "write", doc=doc):
        nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    state = doc.workflow_state or RecallState.DRAFT
    clean = _clean_notice_data(data or {})
    if state in (RecallState.CLOSED, RecallState.NOT_APPLICABLE):
        nthrow(MSG.IMM10_RECALL_NOT_EDITABLE, state=state)
    if state not in (RecallState.DRAFT, RecallState.UNDER_REVIEW):
        scope_changed = [k for k in _SCOPE_FIELDS if k in clean]
        if scope_changed or (data or {}).get("affected_models") is not None:
            nthrow(MSG.IMM10_RECALL_NOT_EDITABLE, state=state)
    doc.update(clean)
    _apply_models(doc, (data or {}).get("affected_models"))
    doc.save()
    return get_notice(doc.name)


def import_serials(name: str, file_url: str) -> dict:
    """Nạp CSV serial (cột đầu) từ tệp đã tải lên vào ``serial_list`` (gộp, bỏ trùng)."""
    doc = _notice_or_throw(name)
    if not frappe.has_permission(DT_NOTICE, "write", doc=doc):
        nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    if (doc.workflow_state or RecallState.DRAFT) not in (RecallState.DRAFT,
                                                         RecallState.UNDER_REVIEW):
        nthrow(MSG.IMM10_RECALL_NOT_EDITABLE, state=doc.workflow_state)
    fname = frappe.db.get_value("File", {"file_url": file_url}, "name") if file_url else None
    if not fname:
        nthrow(MSG.IMM10_RECALL_CSV_INVALID)
    f = frappe.get_doc("File", fname)
    # SEC: chỉ nhận tệp CSV gắn với CHÍNH thông báo này (hoặc do chính người gọi vừa tải
    # lên) và người gọi đọc được — chặn đọc tệp riêng tư bất kỳ qua ``file_url``.
    own_upload = f.owner == frappe.session.user and not f.attached_to_name
    attached_here = f.attached_to_doctype == DT_NOTICE and f.attached_to_name == doc.name
    if not (own_upload or attached_here) or not frappe.has_permission("File", "read", doc=f):
        nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    if not (f.file_name or f.file_url or "").lower().endswith((".csv", ".txt")):
        nthrow(MSG.IMM10_RECALL_CSV_INVALID)
    if cint(f.file_size) > CSV_MAX_BYTES:
        nthrow(MSG.IMM10_RECALL_CSV_TOO_LARGE, limit_kb=CSV_MAX_BYTES // 1000)
    try:
        serials = parse_serial_csv(f.get_content())
    except Exception:
        nthrow(MSG.IMM10_RECALL_CSV_INVALID)
    if not serials:
        nthrow(MSG.IMM10_RECALL_CSV_INVALID)
    before = parse_list(doc.serial_list, upper=True)
    merged = parse_list("\n".join(before + serials), upper=True)
    doc.serial_list = "\n".join(merged)
    doc.save()
    return {"imported": len(serials), "added": len(merged) - len(before), "total": len(merged)}


def run_match(name: str) -> dict:
    doc = _notice_or_throw(name)
    if not frappe.has_permission(DT_NOTICE, "write", doc=doc):
        nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    return match_assets(name)


def allowed_actions(doc) -> list[dict]:
    """Action workflow người dùng hiện tại được bấm ở trạng thái hiện tại (đọc động từ
    Workflow — không viết cứng role)."""
    state = doc.workflow_state or RecallState.DRAFT
    if not frappe.db.exists("Workflow", WORKFLOW):
        return []
    roles = _roles()
    is_admin = frappe.session.user == "Administrator"
    labels = {t.action for t in frappe.get_doc("Workflow", WORKFLOW).transitions
              if t.state == state and (is_admin or t.allowed in roles)}
    return [{"action": key, "label": label, "next_state": to}
            for key, (label, frm, to) in TRANSITIONS.items() if frm == state and label in labels]


def transition_notice(name: str, action: str, data: dict | None = None) -> dict:
    """Chuyển trạng thái thông báo theo workflow (04 §P1-E8.2)."""
    from frappe.model.workflow import apply_workflow  # noqa: PLC0415

    doc = _notice_or_throw(name)
    spec = TRANSITIONS.get((action or "").strip())
    if not spec:
        nthrow(MSG.IMM10_RECALL_INVALID_ACTION, action=action or "")
    label, frm, to = spec
    state = doc.workflow_state or RecallState.DRAFT
    if state != frm:
        nthrow(MSG.IMM10_RECALL_BAD_STATE, name=name, state=state)
    if label not in {a["label"] for a in allowed_actions(doc)}:
        nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    extra = {k: v for k, v in (data or {}).items()
             if k in ("not_applicable_evidence", "not_applicable_file", "report_file")}
    doc.update(extra)
    _check_transition(doc, frm, to, nthrow)
    if extra:
        # apply_workflow nạp lại bản ghi từ DB ⇒ lưu dữ liệu kèm (bằng chứng, báo cáo) trước.
        doc.save()
    try:
        apply_workflow(doc, label)
    except frappe.PermissionError:
        nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    return get_notice(name)


def _row_fields() -> list[str]:
    return ["name", "recall_notice", "asset", "asset_name", "match_basis", "department",
            "location", "action_status", "is_blocked", "action_taken", "performed_by",
            "performed_on", "evidence", "linked_repair", "linked_transfer",
            "patient_impact_reported", "incident_report", "action_deadline",
            "deadline_status", "closed_on", "modified"]


def _enrich_rows(rows: list[dict]) -> list[dict]:
    depts = {r.get("department") for r in rows if r.get("department")}
    dnames = {d.name: d.department_name for d in frappe.get_all(
        "AC Department", filters={"name": ("in", list(depts))},
        fields=["name", "department_name"])} if depts else {}
    for r in rows:
        r["department_name"] = dnames.get(r.get("department")) or r.get("department") or ""
        r["is_open"] = r.get("action_status") in OPEN_STATUSES
        r["needs_manual_check"] = r.get("match_basis") == MatchBasis.MODEL
        r["is_blocked"] = cint(r.get("is_blocked"))
        r["patient_impact_reported"] = cint(r.get("patient_impact_reported"))
    return rows


def get_notice(name: str) -> dict:
    """Chi tiết thông báo + số đếm + ``allowed_actions`` + dòng xử lý người dùng được xem."""
    doc = _notice_or_throw(name)
    if not frappe.has_permission(DT_NOTICE, "read", doc=doc):
        nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    data = {k: doc.get(k) for k in ("name", "workflow_state", "status", *NOTICE_WRITABLE,
                                    "device_model", "match_run_on", "match_run_by",
                                    "matched_count", "closed_count", "modified")}
    data["affected_models"] = [
        {"device_model": r.device_model, "udi_di": r.udi_di,
         "model_name": frappe.db.get_value("IMM Device Model", r.device_model, "model_name")}
        for r in doc.get("affected_models") or []]
    data["unmatched_serials"] = parse_list(doc.get("unmatched_serials"), upper=True)
    data["serial_count"] = len(parse_list(doc.get("serial_list"), upper=True))
    rows = frappe.get_list(DT_ACTION, filters={"recall_notice": name}, fields=_row_fields(),
                           order_by="department asc, asset asc",
                           limit_page_length=DETAIL_ROW_LIMIT)
    data["actions"] = _enrich_rows(rows)
    data["counts"] = RecallActionRepo.count_by_status(name)
    data["allowed_actions"] = allowed_actions(doc)
    state = doc.workflow_state or RecallState.DRAFT
    can_write = bool(frappe.has_permission(DT_NOTICE, "write", doc=doc))
    data["can_edit"] = can_write and state in (RecallState.DRAFT, RecallState.UNDER_REVIEW)
    data["can_match"] = can_write and state in _MATCHABLE_STATES
    data["can_add_action"] = data["can_match"] and bool(
        frappe.has_permission(DT_ACTION, "create"))
    data["can_block"] = (_is_manager() and state == RecallState.ACTIVE
                         and doc.required_action not in BLOCKING_ACTIONS)
    data["auto_block"] = doc.required_action in BLOCKING_ACTIONS
    data["report_required"] = bool(doc.get("report_due_date"))
    return data


def list_notices(filters: dict, page: int = 1, page_size: int = 20) -> dict:
    page_size = max(1, min(int(page_size or 20), 100))
    page = max(1, int(page or 1))
    f: dict = {}
    for k in ("workflow_state", "notice_type", "source", "required_action"):
        if filters.get(k):
            f[k] = filters[k]
    if filters.get("device_model"):
        parents = frappe.get_all("IMM Recall Affected Model",
                                 filters={"device_model": filters["device_model"]},
                                 pluck="parent", distinct=True)
        f["name"] = ("in", parents or ["__none__"])
    or_filters = None
    if filters.get("search"):
        s = f"%{filters['search']}%"
        or_filters = {"title": ("like", s), "name": ("like", s), "reference_no": ("like", s)}
    fields = ["name", "title", "source", "notice_type", "required_action", "workflow_state",
              "status", "published_date", "action_deadline", "report_due_date",
              "matched_count", "closed_count", "device_model", "modified"]
    rows = frappe.get_list(DT_NOTICE, filters=f, or_filters=or_filters, fields=fields,
                           order_by="published_date desc, name desc",
                           start=(page - 1) * page_size, page_length=page_size)
    total = len(frappe.get_list(DT_NOTICE, filters=f, or_filters=or_filters, pluck="name",
                                limit_page_length=0))
    for r in rows:
        r["open_count"] = cint(r.matched_count) - cint(r.closed_count)
    return {"items": rows, "pagination": {"page": page, "page_size": page_size,
                                          "total": total}}


def list_actions(filters: dict, page: int = 1, page_size: int = 50) -> dict:
    """Dòng xử lý — quyền theo khoa / nhà cung cấp do permission_query_conditions áp."""
    page_size = max(1, min(int(page_size or 50), 200))
    page = max(1, int(page or 1))
    f: dict = {}
    for k in ("recall_notice", "department", "action_status", "asset", "match_basis"):
        if filters.get(k):
            f[k] = filters[k]
    if filters.get("open_only"):
        f["action_status"] = ("in", list(OPEN_STATUSES))
    if filters.get("live_only"):
        live = frappe.get_all(DT_NOTICE, filters={"workflow_state": ("in", list(_LIVE_STATES))},
                              pluck="name")
        f["recall_notice"] = ("in", live or ["__none__"])
    rows = frappe.get_list(DT_ACTION, filters=f, fields=_row_fields(),
                           order_by="action_deadline asc, modified desc",
                           start=(page - 1) * page_size, page_length=page_size)
    total = len(frappe.get_list(DT_ACTION, filters=f, pluck="name", limit_page_length=0))
    titles = {n.name: n for n in frappe.get_all(
        DT_NOTICE, filters={"name": ("in", list({r.recall_notice for r in rows}) or [""])},
        fields=["name", "title", "required_action", "workflow_state"])}
    for r in rows:
        n = titles.get(r.recall_notice)
        r["notice_title"] = n.title if n else ""
        r["required_action"] = n.required_action if n else ""
        r["notice_state"] = n.workflow_state if n else ""
    return {"items": _enrich_rows(rows),
            "pagination": {"page": page, "page_size": page_size, "total": total}}


def action_payload(name: str) -> dict:
    row = frappe.db.get_value(DT_ACTION, name, _row_fields(), as_dict=True)
    return _enrich_rows([row])[0] if row else {}


def add_action(notice: str, asset: str) -> dict:
    """Thêm tay 1 thiết bị (``match_basis = Thêm tay``)."""
    doc = _notice_or_throw(notice)
    if not frappe.has_permission(DT_ACTION, "create"):
        nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    state = doc.workflow_state or RecallState.DRAFT
    if state not in _MATCHABLE_STATES:
        nthrow(MSG.IMM10_RECALL_BAD_STATE, name=notice, state=state)
    a = RecallAssetRepo.get(asset) if asset else None
    if not a:
        nthrow(MSG.IMM10_RECALL_ASSET_NOT_FOUND, asset=asset or "")
    if a.lifecycle_status == "Decommissioned":
        nthrow(MSG.IMM10_RECALL_ASSET_DECOMMISSIONED, asset=asset)
    # SEC: trưởng khoa / Vendor Engineer chỉ thêm (và khoá) thiết bị trong phạm vi mình.
    scope = action_scope()
    if scope is not None:
        field, values = scope
        if (asset if field == "asset" else a.get(field)) not in set(values or []):
            nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    dup = frappe.db.get_value(DT_ACTION, {"recall_notice": notice, "asset": asset}, "name")
    if dup:
        nthrow(MSG.IMM10_RECALL_ACTION_DUPLICATE, asset=asset, name=dup)
    row = _new_action(doc, a, MatchBasis.MANUAL)
    if state == RecallState.ACTIVE and doc.required_action in BLOCKING_ACTIONS:
        _block_row(row, reason=doc.required_action)
    recount(notice)
    refresh_asset_flags(asset)
    return action_payload(row)


def _create_repair(doc) -> str:
    """BR-10-23: phiếu ``Asset Repair`` khắc phục tại chỗ từ dòng thu hồi."""
    repair = frappe.get_doc({
        "doctype": "Asset Repair", "asset_ref": doc.asset, "repair_type": "Corrective",
        "priority": "Normal",
        "failure_description": (f"Khắc phục tại chỗ theo thông báo thu hồi {doc.recall_notice} "
                                f"(dòng {doc.name}). Không phải hỏng hóc khi sử dụng."),
    })
    repair.flags.ignore_mandatory = True
    repair.insert(ignore_permissions=True)
    _audit(doc.asset, DT_ACTION, doc.name, f"Tạo phiếu sửa chữa {repair.name} từ dòng thu hồi")
    return repair.name


def update_action(name: str, data: dict) -> dict:
    """Đổi ``action_status`` / ghi việc đã làm, bằng chứng, phiếu sửa, sự cố (BR-10-13/14/22/23)."""
    doc = _action_or_throw(name)
    if not frappe.has_permission(DT_ACTION, "write", doc=doc):
        nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    state = _notice_state(doc.recall_notice)
    if state not in _MATCHABLE_STATES:
        nthrow(MSG.IMM10_RECALL_NOT_EDITABLE, state=state)
    data = data or {}
    status = (data.get("action_status") or "").strip() or doc.action_status
    if status not in _STATUS_RANK:
        nthrow(MSG.IMM10_RECALL_ACTION_STATUS_INVALID, from_status=doc.action_status,
               to_status=status)
    if status != doc.action_status and (
            doc.action_status in CLOSED_STATUSES
            or _STATUS_RANK[status] <= _STATUS_RANK[doc.action_status]):
        nthrow(MSG.IMM10_RECALL_ACTION_STATUS_INVALID, from_status=doc.action_status,
               to_status=status)
    for k in ACTION_WRITABLE:
        if k in data:
            doc.set(k, data[k] or (0 if k == "patient_impact_reported" else None))
    if status in CLEARING_STATUSES and not doc.get("evidence"):
        nthrow(MSG.IMM10_RECALL_EVIDENCE_REQUIRED, status=status)
    if cint(doc.get("patient_impact_reported")) and not doc.get("incident_report"):
        nthrow(MSG.IMM10_RECALL_INCIDENT_REQUIRED)
    if cint(data.get("create_repair")) and not doc.get("linked_repair"):
        doc.linked_repair = _create_repair(doc)
    if (status == ActionStatus.FIXING and not doc.get("linked_repair")
            and frappe.db.get_value(DT_NOTICE, doc.recall_notice,
                                    "required_action") == RequiredAction.FIX_ON_SITE):
        nthrow(MSG.IMM10_RECALL_REPAIR_REQUIRED)
    doc.action_status = status
    doc.save(ignore_permissions=True)
    return action_payload(name)


def get_result_report(name: str) -> dict:
    """COO §9.7 "Báo cáo kết quả thực hiện thu hồi" (+ BR-10-26 serial không tìm thấy)."""
    doc = _notice_or_throw(name)
    if not frappe.has_permission(DT_NOTICE, "read", doc=doc):
        nthrow(MSG.IMM10_RECALL_FORBIDDEN)
    rows = frappe.get_all(DT_ACTION, filters={"recall_notice": name},
                          fields=["name", "asset", "asset_name", "department", "match_basis",
                                  "action_status", "action_taken", "closed_on", "creation",
                                  "deadline_status", "linked_repair", "linked_transfer"],
                          order_by="department asc, asset asc")
    # SEC: trưởng khoa / Vendor Engineer chỉ thấy dòng trong phạm vi (cùng luật với
    # permission_query_conditions của IMM Recall Asset Action).
    scope = action_scope()
    if scope is not None:
        field, values = scope
        allowed = set(values or [])
        rows = [r for r in rows if r.get(field) in allowed]
    counts = {s: 0 for s in _STATUS_RANK}
    for r in rows:
        counts[r.action_status] = counts.get(r.action_status, 0) + 1
    days = [(getdate(r.closed_on) - getdate(r.creation)).days for r in rows if r.closed_on]
    by_dept: dict[str, dict] = {}
    for r in _enrich_rows(rows):
        d = by_dept.setdefault(r["department"] or "", {
            "department": r["department"] or "", "department_name": r["department_name"],
            "total": 0, "open": 0, "closed": 0})
        d["total"] += 1
        d["open" if r["is_open"] else "closed"] += 1
    crit = criteria_of(doc)
    serials = sorted(crit["serials"])
    return {
        "notice": name, "title": doc.title, "workflow_state": doc.workflow_state,
        "source": doc.source, "notice_type": doc.notice_type,
        "required_action": doc.required_action, "reference_no": doc.reference_no,
        "byt_decision_no": doc.byt_decision_no, "match_run_on": doc.match_run_on,
        "summary": {
            "affected": len(rows),
            "isolated": counts.get(ActionStatus.ISOLATED, 0),
            "fixing": counts.get(ActionStatus.FIXING, 0),
            "fixed": counts.get(ActionStatus.FIXED, 0),
            "returned": counts.get(ActionStatus.RETURNED, 0),
            "not_affected": counts.get(ActionStatus.NOT_AFFECTED, 0),
            "pending": counts.get(ActionStatus.PENDING, 0),
            "on_time": sum(1 for r in rows if r.deadline_status == DEADLINE_ON_TIME),
            "late": sum(1 for r in rows if r.deadline_status in (DEADLINE_LATE,
                                                                  DEADLINE_OVERDUE)),
            "avg_processing_days": round(sum(days) / len(days), 1) if days else None,
        },
        "by_status": counts,
        "by_department": sorted(by_dept.values(), key=lambda d: d["department_name"]),
        "rows": rows,
        "serial_count": len(serials),
        "unmatched_serials": parse_list(doc.get("unmatched_serials"), upper=True),
    }


def get_open_recalls_widget() -> dict:
    """Widget "Thông báo thu hồi đang mở" (dashboard Trưởng phòng VT-TTBYT)."""
    notices = frappe.get_list(DT_NOTICE, filters={"workflow_state": ("in", [
        RecallState.UNDER_REVIEW, *_LIVE_STATES])},
        fields=["name", "title", "workflow_state", "required_action", "action_deadline",
                "report_due_date", "matched_count", "closed_count"],
        order_by="action_deadline asc", limit_page_length=50)
    today = getdate(nowdate())
    for n in notices:
        n["open_count"] = cint(n.matched_count) - cint(n.closed_count)
        n["overdue_count"] = frappe.db.count(DT_ACTION, {
            "recall_notice": n.name, "action_status": ("in", list(OPEN_STATUSES)),
            "action_deadline": ("<", today)}) if n.action_deadline else 0
    return {
        "items": notices,
        "totals": {
            "notices": len(notices),
            "under_review": sum(1 for n in notices
                                if n.workflow_state == RecallState.UNDER_REVIEW),
            "open_actions": sum(n["open_count"] for n in notices
                                if n.workflow_state in _LIVE_STATES),
            "overdue_actions": sum(n["overdue_count"] for n in notices),
            "blocked_assets": frappe.db.count(DT_ASSET, {"recall_block_use": 1})
            if frappe.get_meta(DT_ASSET).has_field("recall_block_use") else 0,
        },
    }


# ═══════════════════════════════════════════════════════════════════════════
# API mobile — check_asset_recall (BR-10-28, giữ shape Spec 47 §3b)
# ═══════════════════════════════════════════════════════════════════════════

def recall_notices_for_asset(asset: str) -> list[str]:
    """Thông báo cảnh báo cho 1 tài sản (BR-10-28): (1) dòng xử lý MỞ của chính tài sản thuộc
    thông báo đang hiệu lực; (2) thông báo Active theo model của tài sản CHƯA chạy đối chiếu."""
    names: list[str] = []
    for r in RecallActionRepo.open_for_asset(asset, OPEN_STATUSES):
        if _notice_state(r.recall_notice) in _LIVE_STATES:
            names.append(r.recall_notice)
    model = frappe.db.get_value(DT_ASSET, asset, "device_model")
    if model:
        for n in RecallNoticeRepo.notices_for_model(model, (RecallState.ACTIVE,)):
            if not frappe.db.get_value(DT_NOTICE, n, "match_run_on"):
                names.append(n)
        # Thông báo cũ (trước E8, chưa có bảng model) — theo device_model, chưa đối chiếu.
        for n in frappe.get_all(DT_NOTICE, filters={"device_model": model,
                                                    "workflow_state": RecallState.ACTIVE,
                                                    "match_run_on": ("is", "not set")},
                                pluck="name"):
            names.append(n)
    return list(dict.fromkeys(names))


# ═══════════════════════════════════════════════════════════════════════════
# #19 — Bản in E8 qua cơ chế mẫu in chung (IMM Report Template)
# ═══════════════════════════════════════════════════════════════════════════

def get_recall_print(name: str, report_code: str, department: str | None = None) -> dict:
    """"Danh sách thiết bị bị ảnh hưởng theo khoa" / "Báo cáo kết quả thực hiện thu hồi".

    Dữ liệu = ``get_result_report`` (đã kiểm quyền + lọc phạm vi trưởng khoa/Vendor) ⇒ bản in
    không lộ dòng ngoài phạm vi. ``department`` lọc 1 khoa (bản gửi khoa).
    """
    from assetcore.services.shared import report_print  # noqa: PLC0415 — tránh vòng nạp

    codes = (report_print.ReportCode.RECALL_AFFECTED_BY_DEPT, report_print.ReportCode.RECALL_RESULT)
    if report_code not in codes:
        nthrow(MSG.IMM10_RECALL_PRINT_INVALID, template=report_code)
    rep = get_result_report(name)
    rows = [r for r in rep["rows"]  # đã _enrich_rows trong get_result_report
            if not department or r.get("department") == department]
    for r in rows:
        r["closed_on"] = report_print.fmt_date(r.get("closed_on"))
        r["deadline_status"] = r.get("deadline_status") or ""
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.setdefault(r["department_name"] or "—", {"department_name": r["department_name"]
                                                           or "—", "rows": []})
        g["rows"].append(r)
    by_dept = rep["by_department"]
    if department:
        by_dept = [d for d in by_dept if d["department"] == department]
    out = report_print.render(report_code, {
        "report": rep, "summary": rep["summary"], "by_department": by_dept,
        "groups": sorted(groups.values(), key=lambda g: g["department_name"]),
        "department_name": (frappe.db.get_value("AC Department", department, "department_name")
                            or department) if department else "Toàn viện",
        "match_run_on": report_print.fmt_date(rep.get("match_run_on")),
    }, rows=rows)
    suffix = "ds-theo-khoa" if report_code == codes[0] else "bao-cao-ket-qua"
    out["filename"] = f"thu-hoi-{name}-{suffix}"
    return out
