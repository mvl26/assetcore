# Copyright (c) 2026, AssetCore Team
"""IMM-03 §P1-E6b — thiết bị đặt, mượn, thuê và hợp đồng theo khối lượng dịch vụ (G2-07).

Nghiệp vụ: docs/imm-03/02_Analysis_Design.md §P1-E6b (BR-03-10…26, OQ-E6b-01…10).
Kỹ thuật: docs/imm-03/04_Backend_Design.md §P1-E6b; API 05 §P1-E6b (P-01…P-08).

ADR-IMM03-E6b-01: thiết bị bên thứ ba là ``AC Asset`` thường có cờ ``ownership``. Luồng
tài chính (hao mòn, kê khai, định mức, chi phí) hỏi :func:`is_third_party`; luồng an
toàn (PM, hiệu chuẩn, kiểm định, sự cố, thu hồi) KHÔNG lọc (BR-03-19). Kết thúc vòng đời
bằng phiếu ``Asset Transfer`` loại ``Return`` ⇒ ``Decommissioned`` với lý do "Trả chủ sở
hữu" (OQ-E6b-03), không qua ``Asset Decommission``.

ADR-IMM03-E6b-02: hợp đồng thuộc miền ``Procurement`` — capability ``procurement.*``.
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from typing import Any, Iterator

import frappe
from frappe.utils import add_days, cint, date_diff, flt, getdate, nowdate

from assetcore.repositories.placed_agreement_repo import (
    DT_ASSET,
    DT_LINE,
    DT_PEA,
    LINE_IN_USE,
    PlacedAgreementRepo as Repo,
)
from assetcore.services.shared import legal_config, rbac
from assetcore.utils.lifecycle import create_lifecycle_event, log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow

# ─── Hằng nghiệp vụ ───────────────────────────────────────────────────────────

OWNERSHIP_HOSPITAL = "Sở hữu của bệnh viện"
OWNERSHIP_THIRD_PARTY = "Đặt, mượn, thuê của bên thứ ba"
#: Giá trị ``asset_origin`` (E5, Đợt 3) — chỉ ghi khi field đã tồn tại.
ORIGIN_PLACED = "Thiết bị đặt, mượn (không phải tài sản đơn vị)"
ORIGIN_HANDOVER = "Chuyển giao khi hết hợp đồng đặt, thuê"
RETURN_REASON = "Trả chủ sở hữu"

DT_TRANSFER = "Asset Transfer"
DT_DECISION = "IMM Procurement Decision"
TRANSFER_RETURN = "Return"
TRANSFER_RECEIVED = "Received"


class AgreementType:
    PLACEMENT = "Đặt máy theo hợp đồng hóa chất, vật tư"
    SERVICE_VOLUME = "Hợp đồng theo khối lượng dịch vụ"
    LOAN = "Mượn"
    LEASE = "Thuê"
    JOINT_VENTURE = "Liên doanh, liên kết"
    ALL = (PLACEMENT, SERVICE_VOLUME, LOAN, LEASE, JOINT_VENTURE)


class Responsibility:
    SUPPLIER = "Nhà cung cấp"
    HOSPITAL = "Bệnh viện"
    SHARED = "Chia sẻ"
    ALL = (SUPPLIER, HOSPITAL, SHARED)


class EndOfTerm:
    RETURN = "Trả lại"
    HANDOVER = "Chuyển giao cho bệnh viện"
    RENEW = "Gia hạn"
    ALL = (RETURN, HANDOVER, RENEW)


class LineStatus:
    IN_USE = LINE_IN_USE
    RETURNED = "Đã trả"
    HANDED_OVER = "Đã chuyển giao"


class PEAState:
    DRAFT = "Draft"
    PENDING = "Pending Approval"
    ACTIVE = "Active"
    EXPIRING = "Expiring"
    EXPIRED = "Expired"
    RETURNED = "Returned"
    TRANSFERRED = "Transferred"
    RENEWED = "Renewed"
    TERMINATED = "Terminated"
    ALL = (DRAFT, PENDING, ACTIVE, EXPIRING, EXPIRED, RETURNED, TRANSFERRED, RENEWED,
           TERMINATED)
    #: Hợp đồng đang ràng buộc thiết bị (sau duyệt, chưa kết thúc).
    EFFECTIVE = (ACTIVE, EXPIRING, EXPIRED)
    #: Nhận thêm thiết bị (soạn hoặc còn hiệu lực).
    ATTACHABLE = (DRAFT, PENDING, ACTIVE, EXPIRING, EXPIRED)
    TERMINAL = (RETURNED, TRANSFERRED, RENEWED, TERMINATED)


class PEAAction:
    SUBMIT = "Gửi duyệt"
    SEND_BACK = "Trả lại"
    APPROVE = "Duyệt"
    MARK_EXPIRING = "Đánh dấu sắp hết hạn"
    EXPIRE = "Hết hạn"
    CLOSE_RETURNED = "Đóng — đã trả"
    HANDOVER = "Chuyển giao cho bệnh viện"
    RENEW = "Gia hạn"
    TERMINATE = "Chấm dứt"
    #: Người dùng bấm qua ``transition_placed_agreement`` (chuyển giao đi P-07 riêng,
    #: sắp hết hạn/hết hạn do job ngày).
    USER_ACTIONS = (SUBMIT, SEND_BACK, APPROVE, CLOSE_RETURNED, RENEW, TERMINATE)


WORKFLOW_NAME = "IMM-03 Placed Agreement Workflow"
_ADMIN = frozenset({"AssetCore Super Admin", "System Manager"})
_PM = frozenset({"Procurement Manager"}) | _ADMIN
_PU = frozenset({"Procurement User", "Procurement Manager"}) | _ADMIN

#: SSoT state machine — guard TC-IMM03-E6b-19 đối chiếu fixture workflow + DocPerm (D2).
PEA_TRANSITIONS: dict[str, list[tuple[str, str, frozenset]]] = {
    PEAState.DRAFT: [(PEAAction.SUBMIT, PEAState.PENDING, _PU)],
    PEAState.PENDING: [(PEAAction.SEND_BACK, PEAState.DRAFT, _PM),
                       (PEAAction.APPROVE, PEAState.ACTIVE, _PM)],
    PEAState.ACTIVE: [(PEAAction.MARK_EXPIRING, PEAState.EXPIRING, _ADMIN),
                      (PEAAction.EXPIRE, PEAState.EXPIRED, _ADMIN),
                      (PEAAction.CLOSE_RETURNED, PEAState.RETURNED, _PM),
                      (PEAAction.HANDOVER, PEAState.TRANSFERRED, _PM),
                      (PEAAction.RENEW, PEAState.RENEWED, _PM),
                      (PEAAction.TERMINATE, PEAState.TERMINATED, _PM)],
    PEAState.EXPIRING: [(PEAAction.EXPIRE, PEAState.EXPIRED, _ADMIN),
                        (PEAAction.CLOSE_RETURNED, PEAState.RETURNED, _PM),
                        (PEAAction.HANDOVER, PEAState.TRANSFERRED, _PM),
                        (PEAAction.RENEW, PEAState.RENEWED, _PM)],
    PEAState.EXPIRED: [(PEAAction.CLOSE_RETURNED, PEAState.RETURNED, _PM),
                       (PEAAction.HANDOVER, PEAState.TRANSFERRED, _PM),
                       (PEAAction.RENEW, PEAState.RENEWED, _PM)],
}

#: Hậu tố sự kiện audit ``placed_agreement_<hậu tố>`` theo trạng thái đích (04 §P1-E6b.7).
_STATE_EVENT_SUFFIX = {
    PEAState.PENDING: "submitted",
    PEAState.DRAFT: "sent_back",
    PEAState.ACTIVE: "activated",
    PEAState.EXPIRING: "expiring",
    PEAState.EXPIRED: "expired",
    PEAState.RETURNED: "returned",
    PEAState.TRANSFERRED: "transferred",
    PEAState.RENEWED: "renewed",
    PEAState.TERMINATED: "terminated",
}

_PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

# ═════════════════════════════════════════════════════════════════════════════
# SSoT chủ sở hữu — mọi module tài chính gọi các hàm dưới, KHÔNG tự so chuỗi
# ═════════════════════════════════════════════════════════════════════════════


def _asset_has_ownership() -> bool:
    return bool(frappe.get_meta(DT_ASSET).has_field("ownership"))


def is_third_party(asset: Any) -> bool:
    """True ⇔ tài sản thuộc bên thứ ba (BR-03-15…17). Nhận mã tài sản, doc hoặc dict."""
    if not asset:
        return False
    if isinstance(asset, str):
        if not _asset_has_ownership():
            return False
        own = frappe.db.get_value(DT_ASSET, asset, "ownership")
    else:
        own = asset.get("ownership")
    return (own or OWNERSHIP_HOSPITAL) == OWNERSHIP_THIRD_PARTY


def contract_no_of(asset: str) -> str:
    agreement = frappe.db.get_value(DT_ASSET, asset, "placed_agreement") if asset else None
    if not agreement:
        return "—"
    return frappe.db.get_value(DT_PEA, agreement, "contract_no") or agreement


def assert_disposable(asset: str) -> None:
    """BR-03-17 — chặn lập ``Asset Decommission`` cho tài sản bên thứ ba (mọi đường)."""
    if is_third_party(asset):
        nthrow(MSG.IMM14_THIRD_PARTY_NO_DISPOSAL, contract_no=contract_no_of(asset))


def is_owner_return(asset: str, root_record: str | None) -> bool:
    """Nhánh cổng Decommissioned (OQ-E6b-03): phiếu Return đã nhận của tài sản bên thứ ba."""
    if not root_record or not is_third_party(asset):
        return False
    return bool(frappe.db.exists(DT_TRANSFER, {
        "name": root_record, "asset": asset, "transfer_type": TRANSFER_RETURN,
        "status": TRANSFER_RECEIVED}))


# ═════════════════════════════════════════════════════════════════════════════
# Validate hợp đồng (BR-03-10…13)
# ═════════════════════════════════════════════════════════════════════════════


def _param(code: str, on_date=None, cast=None):
    return legal_config.get_parameter(code, on_date, cast=cast)


def _reference_date(doc) -> Any:
    return getdate(doc.get("sign_date") or doc.get("start_date") or nowdate())


def _term_start(doc) -> Any:
    return getdate(doc.get("original_start_date") or doc.start_date)


def _term_years(start, end) -> float:
    return round(date_diff(end, start) / 365.25, 1)


def _exceeds_years(start, end, years: float) -> bool:
    """``end`` vượt ``start`` + ``years`` năm (năm dương lịch, không làm tròn ngày)."""
    from frappe.utils import add_months
    return getdate(end) > getdate(add_months(start, int(round(years * 12))))


def validate_agreement(doc) -> None:
    """``validate`` — BR-03-10, 11, 13, 14 (trùng hợp đồng) + rollup ``status``."""
    if doc.start_date and doc.end_date and getdate(doc.end_date) < getdate(doc.start_date):
        nthrow(MSG.IMM03_PEA_DATES_INVALID, start_date=_fmt(doc.start_date),
               end_date=_fmt(doc.end_date))
    if flt(doc.committed_volume) > 0 and not doc.volume_uom:
        nthrow(MSG.IMM03_PEA_UOM_REQUIRED)
    if doc.amended_from and not doc.original_start_date:
        prev = frappe.db.get_value(DT_PEA, doc.amended_from,
                                   ["original_start_date", "start_date"], as_dict=True) or {}
        doc.original_start_date = prev.get("original_start_date") or prev.get("start_date")
    if doc.agreement_type == AgreementType.SERVICE_VOLUME and doc.start_date and doc.end_date:
        _validate_service_volume_term(doc)
    doc.flags.pea_warnings = term_warnings(doc)
    _validate_lines(doc)


def _validate_service_volume_term(doc) -> None:
    """BR-03-10 / BR-03-22 — trần thời hạn đọc ``IMM Legal Parameter`` (không viết cứng)."""
    cap = flt(_param("SERVICE_VOLUME_CONTRACT_MAX_YEARS", _reference_date(doc), cast=float))
    if not doc.max_term_years:
        doc.max_term_years = cint(cap)
    start = _term_start(doc)
    limit = min(flt(doc.max_term_years), cap)
    if flt(doc.max_term_years) > cap or _exceeds_years(start, doc.end_date, limit):
        nthrow(MSG.IMM03_PEA_TERM_EXCEEDED, max_years=_fmt_num(cap),
               years=_fmt_num(max(_term_years(start, doc.end_date), flt(doc.max_term_years))))


def term_warnings(doc) -> list[dict]:
    """BR-03-11 — cảnh báo (không chặn lưu) ký trước ngày Luật 60/2026 có hiệu lực."""
    if doc.get("agreement_type") != AgreementType.SERVICE_VOLUME:
        return []
    ref = _reference_date(doc)
    effective = getdate(_param("BIDDING_LAW_60_2026_EFFECTIVE", ref))
    if ref >= effective:
        return []
    return [{"code": "IMM03-PEA-TERM-WARNING",
             "message": (f"Hợp đồng ký ngày {_fmt(ref)}, trước ngày Luật Đấu thầu 60/2026/QH16 "
                         f"có hiệu lực ({_fmt(effective)}). Cần ghi lý do."),
             "sign_date": str(ref), "effective": str(effective),
             "reason_required": 1}]


def _validate_lines(doc) -> None:
    seen: set[str] = set()
    chain = _amend_chain(doc)
    for row in doc.get("assets") or []:
        if not row.asset:
            continue
        if row.asset in seen:
            nthrow(MSG.IMM03_PEA_ASSET_NOT_ATTACHABLE, asset=row.asset,
                   reason="thiết bị bị lặp trong danh sách")
        seen.add(row.asset)
        row.line_status = row.line_status or LineStatus.IN_USE
        if not row.serial_snapshot:
            row.serial_snapshot = frappe.db.get_value(DT_ASSET, row.asset, "manufacturer_sn")
        if row.line_status == LineStatus.IN_USE:
            _assert_not_in_other(row.asset, exclude=chain)


def _amend_chain(doc) -> tuple[str, ...]:
    names = [doc.name] if doc.name else []
    cur = doc.get("amended_from")
    while cur and cur not in names:
        names.append(cur)
        cur = frappe.db.get_value(DT_PEA, cur, "amended_from")
    return tuple(names)


def _assert_not_in_other(asset: str, *, exclude: tuple[str, ...]) -> None:
    others = [o for o in Repo.active_lines_of_asset(asset, exclude=exclude)
              if o["workflow_state"] not in PEAState.TERMINAL]
    if others:
        nthrow(MSG.IMM03_PEA_ASSET_IN_OTHER_AGREEMENT, asset=asset,
               other=others[0]["contract_no"] or others[0]["agreement"])


def _submit_missing(doc) -> list[str]:
    missing = []
    if not [r for r in doc.get("assets") or [] if r.asset]:
        missing.append("thiết bị")
    if not doc.contract_file:
        missing.append("tệp hợp đồng")
    return missing


def _assert_submittable(doc) -> None:
    """BR-03-11/12/13 — điều kiện trước khi gửi duyệt và trước khi duyệt."""
    missing = _submit_missing(doc)
    if missing:
        nthrow(MSG.IMM03_PEA_SUBMIT_INCOMPLETE, missing=", ".join(missing))
    warnings = term_warnings(doc)
    if warnings and not (doc.term_warning_reason or "").strip():
        nthrow(MSG.IMM03_PEA_TERM_REASON_REQUIRED, sign_date=_fmt(warnings[0]["sign_date"]),
               effective=_fmt(warnings[0]["effective"]))
    if doc.agreement_type == AgreementType.JOINT_VENTURE and not doc.jv_approval_file:
        from assetcore.services.hospital_profile import public_asset_rules_apply

        if public_asset_rules_apply():
            nthrow(MSG.IMM03_PEA_JV_FILE_REQUIRED)


def before_submit_agreement(doc) -> None:
    _assert_submittable(doc)


# ═════════════════════════════════════════════════════════════════════════════
# Controller hooks — audit mọi chuyển trạng thái (BR-03-25)
# ═════════════════════════════════════════════════════════════════════════════


def _log_state_change(doc) -> None:
    before = doc.get_doc_before_save()
    prev = (before.workflow_state if before else None) or ""
    cur = doc.workflow_state or PEAState.DRAFT
    if prev == cur or (not prev and cur == PEAState.DRAFT):
        return
    suffix = _STATE_EVENT_SUFFIX.get(cur)
    if suffix:
        _audit(f"placed_agreement_{suffix}", doc.name, f"Hợp đồng {doc.contract_no}: {prev or 'Mới'} → {cur}",
               from_status=prev, to_status=cur)


def on_update_agreement(doc) -> None:
    _log_state_change(doc)


def on_submit_agreement(doc) -> None:
    """BR-03-14 — duyệt hợp đồng ⇒ gắn chủ sở hữu cho mọi thiết bị trong danh sách."""
    _log_state_change(doc)
    if term_warnings(doc):
        _audit("placed_agreement_term_warning", doc.name,
               f"Ký trước ngày Luật 60/2026 có hiệu lực — lý do: {doc.term_warning_reason}")
    for row in doc.get("assets") or []:
        if row.asset and row.line_status == LineStatus.IN_USE:
            _bind_asset(doc, row.asset)


def on_update_after_submit_agreement(doc) -> None:
    _log_state_change(doc)


def on_cancel_agreement(doc) -> None:
    """Gia hạn (BR-03-22) = huỷ bản cũ (``Renewed``) + tạo bản amend mang thiết bị sang."""
    _log_state_change(doc)
    if doc.workflow_state != PEAState.RENEWED:
        return
    new = frappe.copy_doc(doc)
    new.docstatus = 0  # copy_doc giữ docstatus 2 của bản đang huỷ
    for row in new.get_all_children():
        row.docstatus = 0
    new.amended_from = doc.name
    new.original_start_date = doc.original_start_date or doc.start_date
    new.set("assets", [r for r in new.get("assets") or [] if r.line_status == LineStatus.IN_USE])
    new.set("volume_log", [])
    for f in ("handover_date", "handover_value", "handover_minutes", "termination_reason"):
        new.set(f, None)
    new.flags.ignore_permissions = True
    new.insert()
    for row in new.assets:
        Repo.set_asset(row.asset, {"placed_agreement": new.name})
    doc.flags.renewed_to = new.name
    frappe.flags.pea_renewed_to = new.name


# ═════════════════════════════════════════════════════════════════════════════
# Gắn thiết bị (BR-03-14, 15) — P-05
# ═════════════════════════════════════════════════════════════════════════════


def _bind_asset(doc, asset: str, *, notes: str = "") -> dict:
    """Đặt chủ sở hữu + huỷ kỳ hao mòn Pending; ghi lifecycle event + audit (idempotent)."""
    from assetcore.services.imm00 import _cancel_pending_depreciation

    row = Repo.asset_row(asset) or {}
    already = (row.get("ownership") == OWNERSHIP_THIRD_PARTY
               and row.get("placed_agreement") == doc.name)
    values: dict[str, Any] = {"ownership": OWNERSHIP_THIRD_PARTY, "placed_agreement": doc.name}
    meta = frappe.get_meta(DT_ASSET)
    if meta.has_field("asset_origin"):
        values["asset_origin"] = ORIGIN_PLACED
    if meta.has_field("is_public_asset"):
        values["is_public_asset"] = 0
    Repo.set_asset(asset, values)
    cancelled = _cancel_pending_depreciation(asset)
    executed = Repo.depreciation_counts(asset).get("Executed", 0)
    if not already:
        summary = (f"Gắn vào hợp đồng {doc.contract_no} ({doc.name}) — chủ sở hữu "
                   f"{doc.supplier}; huỷ {cancelled} kỳ hao mòn chưa chạy. {notes}").strip()
        create_lifecycle_event(asset=asset, event_type="placed_agreement_attached",
                               root_doctype=DT_PEA, root_record=doc.name, notes=summary)
        log_audit_event(asset=asset, event_type="placed_agreement_attached",
                        ref_doctype=DT_PEA, ref_name=doc.name, change_summary=summary)
        if executed:
            _notify_accountant(doc, asset, executed)
    return {"cancelled_depreciation_periods": cancelled, "executed_periods": executed}


def _notify_accountant(doc, asset: str, executed: int) -> None:
    """BR-03-15 / OQ-E6b-08 — đã chạy kỳ hao mòn ⇒ báo kế toán điều chỉnh."""
    try:
        from assetcore.services import notifications
        from assetcore.services.shared.ac_users import ac_user_names

        users = sorted(ac_user_names(role="Asset Accountant"))
        if users:
            notifications._dispatch(
                users, f"Thiết bị {asset} chuyển sang thiết bị bên thứ ba",
                (f"Thiết bị {asset} đã gắn vào hợp đồng đặt, mượn {doc.contract_no}. Tài sản đã "
                 f"chạy {executed} kỳ hao mòn — cần điều chỉnh sổ kế toán."), doc)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"E6b notify accountant {asset}")


def _agreement_or_404(name: str):
    if not Repo.exists(name):
        nthrow(MSG.IMM03_PEA_NOT_FOUND, name=name or "")
    return frappe.get_doc(DT_PEA, name)


def _can_attach() -> bool:
    return rbac.can("procurement.write") or rbac.can("commissioning.write")


def attach_asset(agreement: str, asset: str, received_date: str | None = None) -> dict:
    """P-05 — gắn tài sản có sẵn vào hợp đồng (BR-03-14, 15).

    SEC: gắn = sửa cả hợp đồng lẫn tài sản (đổi chủ sở hữu, huỷ kỳ hao mòn) ⇒ ngoài
    capability ghi (``_can_attach``) người gọi phải VỚI TỚI được CHÍNH hai bản ghi theo
    phạm vi dòng (NCC / khoa) — trước đây tài sản không được kiểm quyền gì (IDOR).
    Ghi ``AC Asset`` chỉ Super Admin có DocPerm (ghi qua service) nên ở đây kiểm ``read``.
    """
    if not _can_attach():
        frappe.throw(frappe._("Không đủ quyền: procurement.write"), frappe.PermissionError)
    doc = _agreement_or_404(agreement)
    doc.check_permission("read")
    if asset and frappe.db.exists(DT_ASSET, asset):
        frappe.get_doc(DT_ASSET, asset).check_permission("read")
    return _attach(doc, asset, received_date)


def _attach(doc, asset: str, received_date=None, *, notes: str = "") -> dict:
    state = doc.workflow_state or PEAState.DRAFT
    if doc.docstatus == 2 or state not in PEAState.ATTACHABLE:
        nthrow(MSG.IMM03_PEA_NOT_ATTACHABLE, name=doc.name, state=state)
    row = Repo.asset_row(asset)
    if not row:
        nthrow(MSG.IMM03_PEA_ASSET_NOT_ATTACHABLE, asset=asset or "", reason="không tồn tại")
    if row.lifecycle_status == "Decommissioned":
        nthrow(MSG.IMM03_PEA_ASSET_NOT_ATTACHABLE, asset=asset, reason="thiết bị đã kết thúc vòng đời")
    _assert_not_in_other(asset, exclude=_amend_chain(doc))
    line = next((r for r in doc.assets if r.asset == asset
                 and r.line_status == LineStatus.IN_USE), None)
    if not line:
        doc.append("assets", {"asset": asset, "received_date": received_date or nowdate(),
                              "serial_snapshot": row.manufacturer_sn,
                              "line_status": LineStatus.IN_USE})
        doc.flags.ignore_permissions = True
        doc.save()
    result = _bind_asset(doc, asset, notes=notes)
    return {"asset": asset, "agreement": doc.name, "ownership": OWNERSHIP_THIRD_PARTY,
            "placed_agreement": doc.name,
            "cancelled_depreciation_periods": result["cancelled_depreciation_periods"],
            "executed_periods_warning": 1 if result["executed_periods"] else 0,
            "executed_periods": result["executed_periods"]}


# ═════════════════════════════════════════════════════════════════════════════
# Nghiệm thu (IMM-04, OQ-E6b-04) + bảo vệ trường chủ sở hữu trên AC Asset
# ═════════════════════════════════════════════════════════════════════════════


def validate_commissioning_ownership(doc, method: str | None = None) -> None:
    """``Asset Commissioning.validate`` — chủ sở hữu bên thứ ba ⇔ có hợp đồng (BR-03-14)."""
    if not doc.meta.has_field("ownership"):
        return
    if doc.get("placed_agreement"):
        doc.ownership = OWNERSHIP_THIRD_PARTY
    doc.ownership = doc.get("ownership") or OWNERSHIP_HOSPITAL
    if doc.ownership == OWNERSHIP_THIRD_PARTY and not doc.get("placed_agreement"):
        nthrow(MSG.IMM03_PEA_COMMISSIONING_AGREEMENT_REQUIRED)
    if doc.get("placed_agreement"):
        state = frappe.db.get_value(DT_PEA, doc.placed_agreement, "workflow_state")
        if state not in PEAState.ATTACHABLE:
            nthrow(MSG.IMM03_PEA_NOT_ATTACHABLE, name=doc.placed_agreement,
                   state=state or "—")


def apply_commissioning_ownership(doc, method: str | None = None) -> None:
    """``AC Asset.before_insert`` — mint từ nghiệm thu mang chủ sở hữu sang ngay (OQ-E6b-04)."""
    if not doc.meta.has_field("ownership"):
        return
    ref = doc.get("commissioning_ref")
    if ref and frappe.get_meta("Asset Commissioning").has_field("ownership"):
        src = frappe.db.get_value("Asset Commissioning", ref,
                                  ["ownership", "placed_agreement"], as_dict=True) or {}
        if src.get("ownership") == OWNERSHIP_THIRD_PARTY and src.get("placed_agreement"):
            doc.ownership = OWNERSHIP_THIRD_PARTY
            doc.placed_agreement = src.placed_agreement
    doc.ownership = doc.get("ownership") or OWNERSHIP_HOSPITAL


def bind_minted_asset(doc, method: str | None = None) -> None:
    """``AC Asset.after_insert`` — tài sản mint kèm hợp đồng ⇒ thêm dòng vào hợp đồng."""
    agreement = doc.get("placed_agreement")
    if not agreement or not is_third_party(doc) or not Repo.exists(agreement):
        return
    pea = frappe.get_doc(DT_PEA, agreement)
    _attach(pea, doc.name, doc.get("commissioning_date") or nowdate(),
            notes=f"Nghiệm thu {doc.get('commissioning_ref') or ''}".strip())


def protect_ownership_fields(doc, method: str | None = None) -> None:
    """``AC Asset.validate`` — ``ownership``/``placed_agreement`` chỉ đổi qua hợp đồng.

    Form/REST sửa thẳng ⇒ giữ giá trị cũ (04 §P1-E6b.8 Never). Tạo mới ⇒ mặc định bệnh viện.
    """
    if not doc.meta.has_field("ownership"):
        return
    if doc.is_new():
        doc.ownership = doc.get("ownership") or OWNERSHIP_HOSPITAL
        return
    before = doc.get_doc_before_save()
    if before is None or doc.flags.get("e6b_ownership_sync"):
        return
    for f in ("ownership", "placed_agreement"):
        doc.set(f, before.get(f))


# ═════════════════════════════════════════════════════════════════════════════
# Trả thiết bị (BR-03-18) — phiếu Asset Transfer loại Return đã nhận
# ═════════════════════════════════════════════════════════════════════════════


def on_return_received(transfer_doc, method: str | None = None) -> None:
    """Phiếu Return của tài sản bên thứ ba đã nhận ⇒ dòng ``Đã trả`` + Decommissioned.

    Idempotent: gọi lại (``confirm_receipt`` + ``on_update``) không làm gì thêm.
    """
    if (transfer_doc.get("transfer_type") != TRANSFER_RETURN
            or transfer_doc.get("status") != TRANSFER_RECEIVED):
        return
    asset = transfer_doc.asset
    if not is_third_party(asset):
        return
    agreement = frappe.db.get_value(DT_ASSET, asset, "placed_agreement")
    if not agreement or not Repo.exists(agreement):
        return
    doc = frappe.get_doc(DT_PEA, agreement)
    line = next((r for r in doc.assets if r.asset == asset
                 and r.line_status == LineStatus.IN_USE), None)
    if not line:
        return
    from assetcore.services.imm00 import transition_asset_status

    Repo.set_line(line.name, {"line_status": LineStatus.RETURNED,
                              "return_transfer": transfer_doc.name})
    note = f"{RETURN_REASON} — hợp đồng {doc.contract_no}, phiếu {transfer_doc.name}"
    if frappe.db.get_value(DT_ASSET, asset, "lifecycle_status") != "Decommissioned":
        transition_asset_status(asset, "Decommissioned", reason=note,
                                root_doctype=DT_TRANSFER, root_record=transfer_doc.name)
    create_lifecycle_event(asset=asset, event_type="returned_to_owner",
                           root_doctype=DT_TRANSFER, root_record=transfer_doc.name, notes=note)
    log_audit_event(asset=asset, event_type="returned_to_owner", ref_doctype=DT_PEA,
                    ref_name=doc.name, change_summary=note)
    doc.reload()
    state = doc.workflow_state
    if state in PEAState.EFFECTIVE and not [r for r in doc.assets
                                            if r.line_status == LineStatus.IN_USE]:
        if [r for r in doc.assets if r.line_status == LineStatus.RETURNED]:
            _system_transition(doc.name, PEAAction.CLOSE_RETURNED)


# ═════════════════════════════════════════════════════════════════════════════
# Chuyển trạng thái (P-04) + chuyển giao cho bệnh viện (P-07)
# ═════════════════════════════════════════════════════════════════════════════


@contextmanager
def _as_system_user() -> Iterator[None]:
    prev = frappe.session.user
    frappe.set_user("Administrator")
    try:
        yield
    finally:
        frappe.set_user(prev)


def _apply(doc, action: str):
    from assetcore.services.shared.state import transition

    return transition(doc, action)


def _system_transition(name: str, action: str) -> None:
    """Chuyển trạng thái do hệ thống (job ngày, tự đóng khi trả đủ) qua workflow engine."""
    with _as_system_user():
        _apply(frappe.get_doc(DT_PEA, name), action)


def _open_lines(doc) -> list:
    return [r for r in doc.get("assets") or [] if r.line_status == LineStatus.IN_USE]


def user_actions(doc) -> list[dict]:
    """``allowed_transitions`` cho FE — chỉ hành động người dùng, theo role (GATE-8)."""
    roles = set(frappe.get_roles())
    out = []
    for action, nxt, allowed in PEA_TRANSITIONS.get(doc.workflow_state or PEAState.DRAFT, []):
        if action in PEAAction.USER_ACTIONS and roles & allowed:
            out.append({"action": action, "next_state": nxt})
    return out


def transition_placed_agreement(name: str, action: str, reason: str | None = None) -> dict:
    """P-04 — chuyển trạng thái qua ``apply_workflow`` (enforce role theo workflow)."""
    rbac.require("procurement.submit" if action == PEAAction.APPROVE else "procurement.write")
    doc = _agreement_or_404(name)
    doc.check_permission("read")
    state = doc.workflow_state or PEAState.DRAFT
    valid = {a for a, _n, _r in PEA_TRANSITIONS.get(state, [])}
    if action not in PEAAction.USER_ACTIONS or action not in valid:
        nthrow(MSG.IMM03_PEA_ACTION_INVALID, action=action or "", state=state)
    if action in (PEAAction.SUBMIT, PEAAction.APPROVE):
        _assert_submittable(doc)
    elif action == PEAAction.CLOSE_RETURNED:
        if _open_lines(doc):
            nthrow(MSG.IMM03_PEA_OPEN_ASSETS, name=doc.name, count=len(_open_lines(doc)))
    elif action == PEAAction.TERMINATE:
        if not (reason or "").strip():
            nthrow(MSG.IMM03_PEA_TERMINATION_REASON_REQUIRED)
        if _open_lines(doc):
            nthrow(MSG.IMM03_PEA_OPEN_ASSETS, name=doc.name, count=len(_open_lines(doc)))
        doc.db_set("termination_reason", reason.strip(), update_modified=False)
    frappe.flags.pea_renewed_to = None
    doc = _apply(doc, action)
    out = {"name": doc.name, "workflow_state": doc.workflow_state, "docstatus": doc.docstatus}
    if action == PEAAction.RENEW:
        out["renewed_to"] = frappe.flags.pea_renewed_to
    return out


_EV_ACCOUNTANT_CONFIRMED = "placed_agreement_handover_accountant_confirmed"
_ACCOUNTANT_ROLES = frozenset({"Asset Accountant", "AssetCore Super Admin", "System Manager"})


def _is_accountant(user: str | None = None) -> bool:
    user = user or frappe.session.user
    return user == "Administrator" or bool(set(frappe.get_roles(user)) & _ACCOUNTANT_ROLES)


def _values_digest(values: dict[str, float]) -> str:
    """Dấu vân tay bộ giá trị (tài sản → giá trị) để gắn xác nhận với ĐÚNG con số."""
    import hashlib  # noqa: PLC0415

    raw = "|".join(f"{a}={flt(v):.2f}" for a, v in sorted(values.items()))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def accountant_confirmation(doc) -> dict | None:
    """Xác nhận của kế toán (ghi ở bước riêng) còn hiệu lực cho hợp đồng, hoặc ``None``.

    Hiệu lực khi: người xác nhận VẪN giữ vai trò kế toán, VÀ giá trị trên các dòng đang
    dùng còn khớp dấu vân tay ghi trong audit (sửa giá trị sau xác nhận ⇒ mất hiệu lực).
    Bằng chứng nằm trong chuỗi ``IMM Audit Trail`` (có hash), không phải cờ do client gửi.
    """
    row = Repo.latest_audit(_EV_ACCOUNTANT_CONFIRMED, doc.name)
    if not row or not _is_accountant(row.actor):
        return None
    values = {r.asset: flt(r.handover_value) for r in _open_lines(doc)}
    if not values or f"[values:{_values_digest(values)}]" not in (row.change_summary or ""):
        return None
    return {"by": row.actor, "by_name": frappe.utils.get_fullname(row.actor),
            "on": str(row.timestamp) if row.timestamp else None, "values": values}


def confirm_handover_by_accountant(agreement: str, values: list[dict] | None) -> dict:
    """P-07a / BR-03-21 — KẾ TOÁN xác nhận giá trị chuyển giao từng thiết bị (4 mắt).

    SEC: trước đây «kế toán đã xác nhận» chỉ là cờ ``accountant_confirmed`` do chính người
    chuyển giao gửi kèm ⇒ ai có ``procurement.submit`` cũng tự khai được. Nay kế toán chốt
    GIÁ TRỊ (lưu vào dòng thiết bị + dấu vân tay trong audit); bước chuyển giao dùng đúng
    các giá trị đó.
    """
    doc = _agreement_or_404(agreement)
    doc.check_permission("read")
    if not _is_accountant():
        nthrow(MSG.IMM03_PEA_ACCOUNTANT_CONFIRM_REQUIRED)
    state = doc.workflow_state
    lines = _open_lines(doc)
    if doc.docstatus != 1 or state not in PEAState.EFFECTIVE or not lines:
        nthrow(MSG.IMM03_PEA_ACTION_INVALID, action=PEAAction.HANDOVER, state=state or "—")
    by_asset = {v.get("asset"): flt(v.get("handover_value")) for v in values or []}
    lacking = [r.asset for r in lines if by_asset.get(r.asset, 0) <= 0]
    if lacking:
        nthrow(MSG.IMM03_PEA_HANDOVER_REQUIRED, missing="giá trị thiết bị " + ", ".join(lacking))
    confirmed = {r.asset: by_asset[r.asset] for r in lines}
    for r in lines:
        Repo.set_line(r.name, {"handover_value": confirmed[r.asset]})
    _audit(_EV_ACCOUNTANT_CONFIRMED, doc.name,
           f"Kế toán {frappe.session.user} xác nhận giá trị chuyển giao {len(confirmed)} thiết bị, "
           f"tổng {_fmt_num(sum(confirmed.values()))} VND [values:{_values_digest(confirmed)}]")
    return {"agreement": doc.name,
            "accountant_confirmation": accountant_confirmation(frappe.get_doc(DT_PEA, doc.name))}


def transfer_to_hospital(agreement: str, handover_date: str | None, handover_minutes: str | None,
                         values: list[dict] | None, accountant_confirmed: Any = 0) -> dict:
    """P-07 / BR-03-21 — kết thúc bằng chuyển giao thiết bị cho bệnh viện.

    ``accountant_confirmed`` chỉ còn để tương thích chữ ký cũ — KHÔNG được tin: bắt buộc
    có xác nhận kế toán đã ghi qua ``confirm_handover_by_accountant``.
    """
    rbac.require("procurement.submit")
    doc = _agreement_or_404(agreement)
    state = doc.workflow_state
    if state not in PEAState.EFFECTIVE:
        nthrow(MSG.IMM03_PEA_ACTION_INVALID, action=PEAAction.HANDOVER, state=state or "—")
    confirmation = accountant_confirmation(doc)
    if not confirmation:
        nthrow(MSG.IMM03_PEA_ACCOUNTANT_CONFIRM_REQUIRED)
    if confirmation["by"] == frappe.session.user and frappe.session.user != "Administrator":
        nthrow(MSG.IMM03_PEA_HANDOVER_SELF_CONFIRM)
    # Giá trị = giá trị kế toán đã chốt; client gửi khác ⇒ từ chối (không âm thầm ghi đè).
    confirmed = confirmation["values"]
    for v in values or []:
        a = v.get("asset")
        if a in confirmed and abs(flt(v.get("handover_value")) - confirmed[a]) > 0.005:
            nthrow(MSG.IMM03_PEA_HANDOVER_VALUE_MISMATCH, asset=a)
    by_asset = dict(confirmed)
    lines = _open_lines(doc)
    missing = []
    if not handover_date:
        missing.append("ngày biên bản")
    if not handover_minutes:
        missing.append("tệp biên bản")
    lacking = [r.asset for r in lines if by_asset.get(r.asset, 0) <= 0]
    if lacking or not lines:
        missing.append("giá trị thiết bị " + ", ".join(lacking) if lacking else "thiết bị đang sử dụng")
    if missing:
        nthrow(MSG.IMM03_PEA_HANDOVER_REQUIRED, missing="; ".join(missing))
    hdate = str(getdate(handover_date))
    assets_out = []
    for r in lines:
        assets_out.append(_handover_asset(doc, r, by_asset[r.asset], hdate))
    doc.db_set({"handover_date": hdate, "handover_minutes": handover_minutes,
                "handover_value": sum(by_asset[r.asset] for r in lines)}, update_modified=False)
    _audit("placed_agreement_handover_confirmed", doc.name,
           f"Chuyển giao ({frappe.session.user}), kế toán xác nhận: {confirmation['by']}, "
           f"ngày biên bản {_fmt(hdate)}")
    _apply(frappe.get_doc(DT_PEA, doc.name), PEAAction.HANDOVER)
    return {"agreement": doc.name, "assets": assets_out, "postings": []}


def _handover_asset(doc, line, value: float, hdate: str) -> dict:
    from assetcore.services import depreciation

    asset_doc = frappe.get_doc(DT_ASSET, line.asset)
    asset_doc.gross_purchase_amount = value
    asset_doc.depreciation_start_date = hdate
    if asset_doc.asset_category:
        depreciation.inherit_depreciation_rules_from_category(asset_doc)
    values: dict[str, Any] = {
        "ownership": OWNERSHIP_HOSPITAL, "placed_agreement": None,
        "gross_purchase_amount": value, "depreciation_start_date": hdate,
        "depreciation_method": asset_doc.depreciation_method or "Straight Line",
        "depreciation_frequency": asset_doc.depreciation_frequency or "Monthly",
        "total_depreciation_months": cint(asset_doc.total_depreciation_months),
        "accumulated_depreciation": 0, "current_book_value": value,
    }
    meta = frappe.get_meta(DT_ASSET)
    if meta.has_field("asset_origin"):
        values["asset_origin"] = ORIGIN_HANDOVER
    Repo.set_asset(line.asset, values)
    Repo.set_line(line.name, {"line_status": LineStatus.HANDED_OVER, "handover_value": value})
    periods = 0
    row = Repo.asset_row(line.asset) or {}
    if depreciation.is_configured_for_depreciation(row):
        periods = depreciation.generate_schedule(line.asset, force=True).get("periods", 0)
    note = (f"Chuyển giao cho bệnh viện theo hợp đồng {doc.contract_no}: nguyên giá "
            f"{value:,.0f}, mốc hao mòn {_fmt(hdate)}")
    create_lifecycle_event(asset=line.asset, event_type="ownership_transferred_to_hospital",
                           root_doctype=DT_PEA, root_record=doc.name, notes=note)
    log_audit_event(asset=line.asset, event_type="ownership_transferred_to_hospital",
                    ref_doctype=DT_PEA, ref_name=doc.name, change_summary=note)
    return {"asset": line.asset, "gross_purchase_amount": value, "depreciation_periods": periods}


# ═════════════════════════════════════════════════════════════════════════════
# Khối lượng (BR-03-24) — P-06
# ═════════════════════════════════════════════════════════════════════════════


def record_volume(agreement: str, period: str, used_volume: Any, note: str | None = None) -> dict:
    rbac.require("procurement.write")
    doc = _agreement_or_404(agreement)
    if doc.docstatus != 1 or doc.workflow_state not in PEAState.EFFECTIVE:
        nthrow(MSG.IMM03_PEA_ACTION_INVALID, action="Ghi khối lượng",
               state=doc.workflow_state or "—")
    period = (period or "").strip()
    if not _PERIOD_RE.match(period):
        nthrow(MSG.IMM03_PEA_PERIOD_INVALID, period=period)
    try:
        used = float(used_volume)
    except (TypeError, ValueError):
        used = -1.0
    if used < 0:
        nthrow(MSG.IMM03_PEA_VOLUME_INVALID)
    row = next((r for r in doc.volume_log if r.period == period), None)
    if row:
        row.used_volume, row.note = used, note or row.note
    else:
        row = doc.append("volume_log", {"period": period, "used_volume": used, "note": note})
    doc.volume_log.sort(key=lambda r: r.period)
    for i, r in enumerate(doc.volume_log, 1):
        r.idx = i
    doc.flags.ignore_permissions = True
    doc.save()
    return {"agreement": doc.name, "period": period, "used_volume": used, "note": row.note,
            "total_used": Repo.volume_used(doc.name)}


def volume_summary(doc) -> dict:
    """Cam kết / đã dùng / tỷ lệ thời gian (báo cáo «Khối lượng dịch vụ»)."""
    committed = flt(doc.get("committed_volume"))
    used = sum(flt(r.used_volume) for r in doc.get("volume_log") or [])
    ratio = _elapsed_ratio(doc.get("start_date"), doc.get("end_date"))
    expected = committed * ratio
    deviation = round((used - expected) / expected * 100, 1) if expected > 0 else None
    return {"committed_volume": committed, "used_volume": used,
            "elapsed_ratio": round(ratio, 4), "expected_volume": round(expected, 2),
            "deviation_pct": deviation}


def _elapsed_ratio(start, end, today=None) -> float:
    if not start or not end:
        return 0.0
    total = date_diff(end, start)
    if total <= 0:
        return 1.0
    done = date_diff(today or nowdate(), start)
    return max(0.0, min(1.0, done / total))


# ═════════════════════════════════════════════════════════════════════════════
# Job ngày / tháng (BR-03-23, 24)
# ═════════════════════════════════════════════════════════════════════════════


def _reminder_marks(on_date) -> list[int]:
    raw = _param("PLACED_AGREEMENT_REMINDER_DAYS", on_date)
    marks = raw if isinstance(raw, list) else [raw]
    return sorted({int(m) for m in marks if int(m) > 0})


def daily_agreement_jobs() -> dict:
    """Daily — Expiring/Expired + nhắc hạn đúng một lần mỗi mốc (BR-03-23)."""
    today = getdate(nowdate())
    marks = _reminder_marks(today)
    out = {"expiring": 0, "expired": 0, "reminded": 0}
    for a in Repo.agreements_in_states((PEAState.ACTIVE, PEAState.EXPIRING)):
        try:
            left = date_diff(a.end_date, today)
            if left < 0:
                _system_transition(a.name, PEAAction.EXPIRE)
                out["expired"] += 1
                continue
            if marks and left <= max(marks) and a.workflow_state == PEAState.ACTIVE:
                _system_transition(a.name, PEAAction.MARK_EXPIRING)
                out["expiring"] += 1
            due = [m for m in marks if left <= m]
            if due and _remind(a, min(due), left):
                out["reminded"] += 1
        except Exception:
            frappe.log_error(frappe.get_traceback(), f"E6b daily_agreement_jobs {a.name}")
    return out


def _remind(a, mark: int, left: int) -> bool:
    marker = f"[mốc {mark} ngày]"
    if Repo.audit_exists("placed_agreement_reminded", a.name, marker):
        return False
    from assetcore.services.shared.ac_users import ac_user_names

    users = set(ac_user_names(role="Procurement Manager"))
    head = frappe.db.get_value("AC Department", a.department, "dept_head") if a.department else None
    if head:
        users.add(head)
    msg = (f"Hợp đồng đặt, mượn {a.contract_no} hết hạn ngày {_fmt(a.end_date)} "
           f"(còn {left} ngày). Cần quyết định trả lại, chuyển giao hoặc gia hạn.")
    try:
        from assetcore.services import notifications

        if users:
            notifications._dispatch(sorted(users), f"Hợp đồng {a.contract_no} sắp hết hạn", msg,
                                    frappe.get_doc(DT_PEA, a.name))
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"E6b remind {a.name}")
    _audit("placed_agreement_reminded", a.name, f"{marker} {msg}")
    return True


def monthly_volume_check() -> int:
    """Monthly — lệch khối lượng so với tỷ lệ thời gian quá ngưỡng ⇒ thông báo (BR-03-24)."""
    today = getdate(nowdate())
    pct = flt(_param("PLACED_VOLUME_DEVIATION_PCT", today, cast=float))
    period = today.strftime("%Y-%m")
    sent = 0
    for a in Repo.agreements_in_states(PEAState.EFFECTIVE):
        if flt(a.committed_volume) <= 0:
            continue
        expected = flt(a.committed_volume) * _elapsed_ratio(a.start_date, a.end_date, today)
        if expected <= 0:
            continue
        used = Repo.volume_used(a.name)
        dev = (used - expected) / expected * 100
        if abs(dev) <= pct:
            continue
        marker = f"[kỳ {period}]"
        if Repo.audit_exists("placed_volume_deviation", a.name, marker):
            continue
        msg = (f"Hợp đồng {a.contract_no}: đã dùng {used:,.0f} so với {expected:,.0f} dự kiến theo "
               f"thời gian (lệch {dev:+.1f}%, ngưỡng ±{_fmt_num(pct)}%).")
        try:
            from assetcore.services import notifications
            from assetcore.services.shared.ac_users import ac_user_names

            users = sorted(ac_user_names(role="Procurement Manager"))
            if users:
                notifications._dispatch(users, f"Lệch khối lượng hợp đồng {a.contract_no}", msg,
                                        frappe.get_doc(DT_PEA, a.name))
        except Exception:
            frappe.log_error(frappe.get_traceback(), f"E6b volume {a.name}")
        _audit("placed_volume_deviation", a.name, f"{marker} {msg}")
        sent += 1
    return sent


# ═════════════════════════════════════════════════════════════════════════════
# Đọc (P-01, P-02, P-08) + tạo/sửa (P-03)
# ═════════════════════════════════════════════════════════════════════════════

_WRITABLE = ("agreement_type", "supplier", "contract_no", "sign_date", "department",
             "procurement_decision", "tender_package_ref", "contract_file", "start_date",
             "end_date", "max_term_years", "term_warning_reason", "committed_volume",
             "volume_uom", "maintenance_responsibility", "calibration_inspection_responsibility",
             "insurance_responsibility", "end_of_term_action", "jv_approval_file")
_CONSUMABLE_FIELDS = ("item_code", "description", "uom", "committed_qty")


def _apply_payload(doc, payload: dict) -> None:
    for k in _WRITABLE:
        if k in payload:
            doc.set(k, payload.get(k) if payload.get(k) not in ("",) else None)
    if "linked_consumables" in payload:
        doc.set("linked_consumables", [{k: r.get(k) for k in _CONSUMABLE_FIELDS}
                                       for r in payload.get("linked_consumables") or []])
    if "assets" in payload and doc.docstatus == 0:
        doc.set("assets", [{"asset": r.get("asset"), "received_date": r.get("received_date")}
                           for r in payload.get("assets") or [] if r.get("asset")])


def prefill_from_decision(decision: str) -> dict:
    """BR-02-17 — điền sẵn trách nhiệm từ đặc tả nguồn của Decision (người dùng xác nhận lại)."""
    from assetcore.services import imm02_norm

    d = frappe.db.get_value(DT_DECISION, decision, ["spec_ref", "winner_supplier",
                                                     "contract_no", "contract_doc"], as_dict=True)
    if not d:
        return {}
    out: dict[str, Any] = {"procurement_decision": decision}
    if d.winner_supplier:
        out["supplier"] = d.winner_supplier
    if d.contract_no:
        out["contract_no"] = d.contract_no
    if d.contract_doc:
        out["contract_file"] = d.contract_doc
    if not d.spec_ref:
        return out
    terms = imm02_norm.get_placement_terms(d.spec_ref)
    model = terms.get("contract_model")
    if model == "Hợp đồng theo khối lượng dịch vụ":
        out["agreement_type"] = AgreementType.SERVICE_VOLUME
    elif model == "Đặt thiết bị":
        out["agreement_type"] = AgreementType.PLACEMENT
    elif model == "Thuê":
        out["agreement_type"] = AgreementType.LEASE
    for key, options in (("maintenance_responsibility", Responsibility.ALL),
                         ("calibration_inspection_responsibility", Responsibility.ALL),
                         ("insurance_responsibility", Responsibility.ALL),
                         ("end_of_term_action", EndOfTerm.ALL)):
        val = _match_option(terms.get(key), options)
        if val:
            out[key] = val
    if terms.get("committed_volume"):
        m = re.search(r"\d+(?:[.,]\d+)?", str(terms["committed_volume"]))
        if m:
            out["committed_volume"] = float(m.group(0).replace(",", "."))
    if terms.get("volume_uom") and frappe.db.exists("AC UOM", terms["volume_uom"]):
        out["volume_uom"] = terms["volume_uom"]
    if terms.get("max_term_years"):
        out["max_term_years"] = cint(terms["max_term_years"])
    return out


def _match_option(text: str | None, options: tuple[str, ...]) -> str | None:
    norm = (text or "").strip().lower()
    if not norm:
        return None
    for opt in options:
        if opt.lower() in norm:
            return opt
    return None


def create_agreement(payload: dict, from_procurement_decision: str | None = None) -> dict:
    """P-03 create — điền sẵn từ Decision (nếu có) rồi ghi đè bằng ``payload``."""
    rbac.require("procurement.create")
    base = prefill_from_decision(from_procurement_decision) if from_procurement_decision else {}
    doc = frappe.new_doc(DT_PEA)
    _apply_payload(doc, {**base, **(payload or {})})
    doc.insert()
    return get_agreement(doc.name)


def update_agreement(name: str, payload: dict) -> dict:
    """P-03 update — chỉ khi còn soạn (docstatus 0)."""
    rbac.require("procurement.write")
    doc = _agreement_or_404(name)
    if doc.docstatus != 0:
        nthrow(MSG.IMM03_PEA_ACTION_INVALID, action="Sửa hợp đồng",
               state=doc.workflow_state or "—")
    _apply_payload(doc, payload or {})
    doc.save()
    return get_agreement(doc.name)


def _can_read_agreements() -> bool:
    return bool(frappe.has_permission(DT_PEA, "read"))


def get_agreement(name: str) -> dict:
    """P-02 — doc + bảng con + ``allowed_transitions`` + cờ ``can_*`` (int 0/1, fail-closed)."""
    if not _can_read_agreements():
        frappe.throw(frappe._("Không đủ quyền: procurement.read"), frappe.PermissionError)
    doc = _agreement_or_404(name)
    doc.check_permission("read")
    data = doc.as_dict(no_default_fields=False)
    names = Repo.names("AC Supplier", {doc.supplier}, "supplier_name")
    data["supplier_name"] = names.get(doc.supplier) or doc.supplier
    if doc.department:
        data["department_name"] = Repo.names("AC Department", {doc.department},
                                             "department_name").get(doc.department)
    info = Repo.assets_info([r.asset for r in doc.assets])
    data["assets"] = [{
        "name": r.name, "idx": r.idx, "asset": r.asset,
        "asset_name": (info.get(r.asset) or {}).get("asset_name") or r.asset_name,
        "lifecycle_status": (info.get(r.asset) or {}).get("lifecycle_status"),
        "serial_snapshot": r.serial_snapshot, "received_date": _ds(r.received_date),
        "line_status": r.line_status, "return_transfer": r.return_transfer,
        "handover_value": r.handover_value,
    } for r in doc.assets]
    data["linked_consumables"] = [{k: r.get(k) for k in ("name", "idx") + _CONSUMABLE_FIELDS}
                                  for r in doc.linked_consumables]
    data["volume_log"] = [{"name": r.name, "period": r.period, "used_volume": r.used_volume,
                           "note": r.note} for r in doc.volume_log]
    state = doc.workflow_state or PEAState.DRAFT
    effective = doc.docstatus == 1 and state in PEAState.EFFECTIVE
    data["allowed_transitions"] = user_actions(doc) if rbac.can("procurement.write") else []
    data["can_edit"] = 1 if doc.docstatus == 0 and doc.has_permission("write") else 0
    data["can_attach_asset"] = 1 if (state in PEAState.ATTACHABLE and doc.docstatus < 2
                                     and _can_attach()) else 0
    data["can_record_volume"] = 1 if effective and rbac.can("procurement.write") else 0
    data["can_transfer_to_hospital"] = 1 if (effective and _open_lines(doc)
                                             and rbac.can("procurement.submit")) else 0
    data["accountant_confirmation"] = accountant_confirmation(doc) if effective else None
    data["can_confirm_handover"] = 1 if (effective and _open_lines(doc) and _is_accountant()
                                         and not data["accountant_confirmation"]) else 0
    data["warnings"] = term_warnings(doc)
    data["volume_summary"] = volume_summary(doc)
    data["days_to_end"] = date_diff(doc.end_date, nowdate()) if doc.end_date else None
    data["renewed_to"] = frappe.db.get_value(DT_PEA, {"amended_from": doc.name}, "name")
    return data


def list_agreements(filters: dict, page: int = 1, page_size: int = 20) -> dict:
    """P-01 — danh sách phân trang (DocPerm + lọc NCC cho Vendor Engineer qua permission hook)."""
    if not _can_read_agreements():
        frappe.throw(frappe._("Không đủ quyền: procurement.read"), frappe.PermissionError)
    page = max(1, cint(page))
    page_size = max(1, min(cint(page_size) or 20, 100))
    f: list = []
    for key in ("supplier", "department", "agreement_type"):
        if filters.get(key):
            f.append([DT_PEA, key, "=", filters[key]])
    if filters.get("status"):
        f.append([DT_PEA, "workflow_state", "=", filters["status"]])
    if filters.get("search"):
        f.append([DT_PEA, "contract_no", "like", f"%{filters['search']}%"])
    days = filters.get("expiring_within_days")
    if days not in (None, ""):
        today = nowdate()
        f.append([DT_PEA, "workflow_state", "in", list(PEAState.EFFECTIVE)])
        f.append([DT_PEA, "end_date", "<=", add_days(today, cint(days))])
    total = Repo.count_for_user(f)
    rows = Repo.list_for_user(f, start=(page - 1) * page_size, page_len=page_size)
    counts = Repo.in_use_counts([r.name for r in rows])
    sup = Repo.names("AC Supplier", {r.supplier for r in rows}, "supplier_name")
    dep = Repo.names("AC Department", {r.department for r in rows}, "department_name")
    today = getdate(nowdate())
    items = [{
        "name": r.name, "agreement_type": r.agreement_type, "supplier": r.supplier,
        "supplier_name": sup.get(r.supplier) or r.supplier, "contract_no": r.contract_no,
        "department": r.department, "department_name": dep.get(r.department),
        "start_date": _ds(r.start_date), "end_date": _ds(r.end_date),
        "status": r.workflow_state or r.status or PEAState.DRAFT,
        "asset_count": counts.get(r.name, 0),
        "days_to_end": date_diff(r.end_date, today) if r.end_date else None,
        "maintenance_responsibility": r.maintenance_responsibility,
    } for r in rows]
    return {"items": items, "pagination": {"page": page, "page_size": page_size,
                                           "total": total}}


def placed_equipment_report(filters: dict) -> dict:
    """P-08 — «Thiết bị đặt, mượn đang sử dụng» (COO §7.5)."""
    if not _can_read_agreements():
        frappe.throw(frappe._("Không đủ quyền: procurement.read"), frappe.PermissionError)
    rows = Repo.report_lines(filters or {})
    allowed = set(frappe.get_list(DT_PEA, filters={"name": ["in", list({r.agreement for r in rows})
                                                             or [""]]}, pluck="name",
                                  limit_page_length=0))
    rows = [r for r in rows if r.agreement in allowed]
    info = Repo.assets_info([r.asset for r in rows])
    sup = Repo.names("AC Supplier", {r.supplier for r in rows}, "supplier_name")
    dep_ids = {r.department for r in rows} | {(info.get(r.asset) or {}).get("department")
                                              for r in rows}
    dep = Repo.names("AC Department", dep_ids, "department_name")
    today = getdate(nowdate())
    out = []
    for r in rows:
        a = info.get(r.asset) or {}
        dept = r.department or a.get("department")
        out.append({
            "agreement": r.agreement, "contract_no": r.contract_no,
            "agreement_type": r.agreement_type, "supplier": r.supplier,
            "supplier_name": sup.get(r.supplier) or r.supplier,
            "department": dept, "department_name": dep.get(dept),
            "end_date": _ds(r.end_date), "days_to_end": date_diff(r.end_date, today),
            "status": r.status, "maintenance_responsibility": r.maintenance_responsibility,
            "calibration_inspection_responsibility": r.calibration_inspection_responsibility,
            "asset": r.asset, "asset_name": a.get("asset_name"),
            "serial": r.serial_snapshot or a.get("manufacturer_sn"),
            "lifecycle_status": a.get("lifecycle_status"),
            "inspection_status": a.get("inspection_status"),
            "next_inspection_due": _ds(a.get("next_inspection_due")),
            "next_calibration_date": _ds(a.get("next_calibration_date")),
        })
    return {"rows": out, "total": len(out)}


def asset_ownership_payload(asset: dict) -> dict:
    """Khoá bổ sung cho ``api.imm00.get_asset`` (05 §P1-E6b — thay đổi endpoint có sẵn)."""
    third = is_third_party(asset)
    out: dict[str, Any] = {
        "ownership": asset.get("ownership") or OWNERSHIP_HOSPITAL,
        "placed_agreement": asset.get("placed_agreement"),
        "placed_agreement_status": None, "placed_agreement_end_date": None,
        "placed_agreement_contract_no": None, "placed_agreement_supplier_name": None,
    }
    agreement = asset.get("placed_agreement")
    if agreement and Repo.exists(agreement):
        a = frappe.db.get_value(DT_PEA, agreement, ["workflow_state", "end_date", "contract_no",
                                                    "supplier"], as_dict=True)
        out.update({"placed_agreement_status": a.workflow_state,
                    "placed_agreement_end_date": _ds(a.end_date),
                    "placed_agreement_contract_no": a.contract_no,
                    "placed_agreement_supplier_name": Repo.names(
                        "AC Supplier", {a.supplier}, "supplier_name").get(a.supplier) or a.supplier})
    alive = asset.get("lifecycle_status") != "Decommissioned"
    out["can_create_decommission"] = 1 if (alive and not third
                                           and rbac.can("decommission.create")) else 0
    out["can_create_return"] = 1 if (alive and third
                                     and frappe.has_permission(DT_TRANSFER, "create")) else 0
    return out


# ═════════════════════════════════════════════════════════════════════════════
# Phạm vi Vendor Engineer (BR-03-25)
# ═════════════════════════════════════════════════════════════════════════════

_VENDOR_ROLE = "Vendor Engineer"
_BYPASS = {"AssetCore Super Admin", "AssetCore Auditor", "System Manager", "Administrator",
           "Procurement Manager", "Procurement User"}


def vendor_supplier_scope(user: str | None = None) -> list[str] | None:
    """``None`` = không giới hạn; list = chỉ hợp đồng của các NCC này (rỗng ⇒ không thấy gì)."""
    user = user or frappe.session.user
    if user == "Administrator":
        return None
    roles = set(frappe.get_roles(user))
    if _VENDOR_ROLE not in roles or roles & _BYPASS:
        return None
    return Repo.vendor_suppliers(user)


# ─── Tiện ích ─────────────────────────────────────────────────────────────────


def _audit(event_type: str, ref_name: str, summary: str, *, from_status: str = "",
           to_status: str = "") -> None:
    """``IMM Audit Trail`` không gắn tài sản (asset="") cho hợp đồng."""
    log_audit_event(asset="", event_type=event_type, ref_doctype=DT_PEA, ref_name=ref_name,
                    change_summary=summary[:1000], from_status=from_status, to_status=to_status)


def _fmt(d) -> str:
    return getdate(d).strftime("%d/%m/%Y") if d else "—"


def _fmt_num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else str(v)


def _ds(d) -> str | None:
    return str(getdate(d)) if d else None
