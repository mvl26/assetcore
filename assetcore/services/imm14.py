# Copyright (c) 2026, AssetCore Team
"""IMM-14 — Xử lý tài sản / giải nhiệm thiết bị — Service layer.

Cổng (BR-14-28, thay BR-14-W2-01): KHÔNG asset nào chuyển sang
lifecycle_status='Decommissioned' nếu chưa có 1 'Asset Decommission' trỏ đúng asset ở
``workflow_state = Completed`` (P1-E4: docstatus 1 nay bắt đầu từ ``Decided``).

Core Doc: docs/imm-14/04_Backend_Design.md §IX + §P1-E4 · 05_API_Specification.md §6 + §P1-E4.
Quy tắc E4 (thủ tục NĐ 186/2025, bức xạ, hạn, khoá, huỷ) ở ``services/imm14_disposal.py``;
file này giữ cổng + tạo/đọc/danh sách và các hook controller (uỷ quyền).

Nguyên tắc (CLAUDE.md §15):
- Controller chỉ delegate; business logic tập trung ở service.
- Mọi đổi trạng thái asset đi qua `transition_asset_status` (KHÔNG set_value status).
- Message hiển thị user qua MSG.* (notification-contract) — KHÔNG hardcode VI.
"""
from __future__ import annotations

import frappe
from assetcore.services import asset_hold
from assetcore.services import imm14_disposal as disposal
from assetcore.services.shared import AssetStatus, normalize_filters
from assetcore.services.shared import rbac
from assetcore.utils.notify import nthrow
from assetcore.utils.messages import MSG, format_message
from assetcore.utils.pagination import paginate

_DOCTYPE_ASSET = "AC Asset"
_DOCTYPE_DECOM = "Asset Decommission"

# Capability ghi quyết định / duyệt nội bộ → ("Asset Decommission", "submit").
_CAP_APPROVE = "decommission.approve"

# Giữ cho tương thích đọc dữ liệu cũ (ADR-IMM14-E4-04) — giá trị mới ở disposal_type.
_VALID_DISPOSAL_METHODS = (
    "Huỷ",
    "Điều chuyển/Donation",
    "Bán/Trade-in",
    "Lưu trữ",
)

# độ dài tối thiểu lý do giải nhiệm (BR-14-W2-04)
_MIN_REASON_LEN = 20

#: Trạng thái đích của "duyệt" (record_decision / record_superior_decision / approve_internal).
_APPROVE_TARGETS = (disposal.DecomState.DECIDED, disposal.DecomState.APPROVED)


# ─────────────────────────────────────────────────────────────────────────────
# GATE predicate (BR-14-28) — SoT cho "asset có hồ sơ xử lý đã hoàn tất chưa"
# ─────────────────────────────────────────────────────────────────────────────

def _has_approved_decommission(asset: str, *, exclude: str | None = None) -> bool:
    """True nếu có 'Asset Decommission' của asset ở ``workflow_state = Completed``.

    `exclude`: bỏ qua 1 record. Tên giữ nguyên (gọi từ nhánh khác — E6b).
    """
    filters: dict = {"asset": asset, "docstatus": 1,
                     "workflow_state": disposal.DecomState.COMPLETED}
    if exclude:
        filters["name"] = ["!=", exclude]
    return bool(frappe.db.exists(_DOCTYPE_DECOM, filters))


def assert_decommission_gate(asset: str, *, root_record: str | None = None) -> None:
    """GATE chính (BR-14-28): chặn vào Decommissioned nếu chưa có hồ sơ Completed.

    Gọi từ `transition_asset_status` khi to_status == Decommissioned. Cho qua khi:
      - đã có 1 Asset Decommission ``Completed`` cho asset, HOẶC
      - `root_record` là hồ sơ đang chuyển sang Completed trong cùng transaction
        (``on_update_after_submit`` chạy sau ``db_update`` ⇒ DB đã ghi Completed).
    Vi phạm → ServiceError, lifecycle_status GIỮ NGUYÊN.
    """
    if _has_approved_decommission(asset):
        return
    # P1-E6b (OQ-E6b-03): thiết bị bên thứ ba kết thúc bằng phiếu Return đã nhận —
    # "Trả chủ sở hữu", không cần Asset Decommission.
    from assetcore.services.imm03_placed import is_owner_return
    if is_owner_return(asset, root_record):
        return
    # P1-E3 (BR-05-E3-22): tài sản bị mất đã có quyết định xử lý (NĐ 186/2025 Đ35) —
    # ghi giảm qua IMM Asset Loss Case, không cần Asset Decommission.
    from assetcore.services.imm05_stocktake import is_loss_writeoff
    if is_loss_writeoff(asset, root_record):
        return
    if root_record and frappe.db.exists(
        _DOCTYPE_DECOM, {"name": root_record, "asset": asset,
                         "workflow_state": disposal.DecomState.COMPLETED}
    ):
        return
    nthrow(MSG.IMM14_GATE_NO_CLOSURE, asset=asset)


# ─────────────────────────────────────────────────────────────────────────────
# create_decommission — tạo Asset Decommission ở Draft (BR-14-09/10/36)
# ─────────────────────────────────────────────────────────────────────────────

def create_decommission(
    asset: str,
    disposal_method: str = "",
    decommission_reason: str = "",
    patient_data_sanitized: bool | int = 0,
    responsible: str | None = None,
    sanitization_note: str = "",
    *,
    disposal_type: str = "",
    liquidation_form: str = "",
    liquidation_ground: str = "",
    dossier_no: str = "",
    transfer_ref: str = "",
) -> dict:
    """Tạo 'Asset Decommission' Draft. KHÔNG đổi asset status.

    ``disposal_method`` (cũ) vẫn nhận một bản phát hành và được ánh xạ sang
    ``disposal_type`` (ADR-IMM14-E4-04). Hồ sơ bệnh viện chưa đủ ⇒ chặn (BR-14-09).

    Returns: {name, asset, workflow_state, docstatus, procedure_type}.
    """
    _assert_asset_creatable(asset)
    dtype = (disposal_type or "").strip() or disposal.LEGACY_METHOD_MAP.get(
        (disposal_method or "").strip(), "")
    if disposal_method and disposal_method not in _VALID_DISPOSAL_METHODS and not dtype:
        nthrow(MSG.IMM14_DISPOSAL_METHOD_INVALID, value=disposal_method)
    if dtype and dtype not in disposal.DISPOSAL_TYPES:
        nthrow(MSG.IMM14_DISPOSAL_TYPE_INVALID, value=dtype)

    doc = frappe.get_doc({
        "doctype": _DOCTYPE_DECOM,
        "asset": asset,
        "disposal_type": dtype or None,
        "disposal_method": disposal_method or None,
        "liquidation_form": liquidation_form or None,
        "liquidation_ground": liquidation_ground or None,
        "dossier_no": dossier_no or None,
        "transfer_ref": transfer_ref or None,
        "decommission_reason": decommission_reason,
        "patient_data_sanitized": 1 if patient_data_sanitized else 0,
        "responsible": responsible or frappe.session.user,
        "sanitization_note": sanitization_note or "",
    })
    doc.insert(ignore_permissions=True)
    return {
        "name": doc.name,
        "asset": doc.asset,
        "workflow_state": doc.workflow_state or disposal.DecomState.DRAFT,
        "docstatus": doc.docstatus,
        "procedure_type": doc.procedure_type,
    }


def _assert_asset_creatable(asset: str) -> None:
    """BR-14-W2-06 (terminal) + BR-14-36 (một hồ sơ mở / tài sản)."""
    status = frappe.db.get_value(_DOCTYPE_ASSET, asset, "lifecycle_status")
    if status is None:
        nthrow(MSG.IMM14_ASSET_NOT_FOUND, asset=asset)
    if status == AssetStatus.DECOMMISSIONED:
        nthrow(MSG.IMM14_ALREADY_DECOMMISSIONED, asset=asset)
    # P1-E6b BR-03-17: thiết bị bên thứ ba chỉ được trả lại, không thanh lý.
    from assetcore.services.imm03_placed import assert_disposable
    assert_disposable(asset)
    existing = frappe.db.get_value(
        _DOCTYPE_DECOM,
        {"asset": asset, "docstatus": ["<", 2],
         "workflow_state": ["not in", list(disposal.TERMINAL_STATES)]},
        "name",
    )
    if existing:
        nthrow(MSG.IMM14_DUPLICATE_ACTIVE, asset=asset, existing=existing)


# ─────────────────────────────────────────────────────────────────────────────
# Controller hooks — uỷ quyền
# ─────────────────────────────────────────────────────────────────────────────

def before_insert_decommission(doc) -> None:
    """Snapshot tên/rủi ro + chặn trùng/terminal + thủ tục/giá trị/bức xạ (E4)."""
    asset = doc.asset
    if not asset or not frappe.db.exists(_DOCTYPE_ASSET, asset):
        nthrow(MSG.IMM14_ASSET_NOT_FOUND, asset=asset or "")
    _assert_asset_creatable(asset)
    snap = frappe.db.get_value(
        _DOCTYPE_ASSET, asset,
        ["asset_name", "risk_classification"], as_dict=True,
    ) or {}
    doc.asset_name_snapshot = snap.get("asset_name") or asset
    doc.risk_classification_snapshot = snap.get("risk_classification") or ""
    disposal.on_before_insert(doc)


def validate_decommission(doc, method=None) -> None:
    """Hook validate — trường suy ra + điều kiện vào trạng thái mới."""
    disposal.on_validate(doc)


def before_update_after_submit_decommission(doc, method=None) -> None:
    """Hook before_update_after_submit — điều kiện vào trạng thái mới sau submit."""
    disposal.on_before_update_after_submit(doc)


def on_decommission_workflow_change(doc, method=None) -> None:
    """Hook on_update / on_update_after_submit — audit + side effect theo trạng thái."""
    disposal.on_workflow_change(doc)


def on_decommission_submit(doc, method=None) -> None:
    """Hook on_submit: P1-E4 KHÔNG đổi trạng thái tài sản ở đây (chuyển sang Completed)."""
    return None


def on_decommission_cancel(doc, method=None) -> None:
    """Hook on_cancel (BR-14-30b): gỡ khoá, hoàn trạng thái tài sản, audit."""
    disposal.on_cancel(doc)


def on_trash_decommission(doc, method=None) -> None:
    """Hook on_trash (BR-14-31)."""
    disposal.on_trash(doc)


# ─────────────────────────────────────────────────────────────────────────────
# SoT (GATE-8/LL-FE-51) — "duyệt được" = có action dẫn tới Decided/Approved
# ─────────────────────────────────────────────────────────────────────────────

def _approve_action(doc) -> dict | None:
    """Action workflow (của người gọi) dẫn tới Decided/Approved, nếu có."""
    for a in disposal.get_transition_actions(doc):
        if a["to_state"] in _APPROVE_TARGETS:
            return a
    return None


def _decommission_approvable(doc) -> tuple[bool, str | None]:
    """SoT trạng thái hồ sơ cho ``can_approve`` (giữ khoá cũ một bản phát hành)."""
    if doc.docstatus == 2:
        return False, MSG.IMM14_RECORD_NOT_FOUND
    if doc.workflow_state in (disposal.DecomState.COMPLETED,) or doc.docstatus == 1:
        return False, MSG.IMM14_ALREADY_APPROVED
    asset_status = frappe.db.get_value(_DOCTYPE_ASSET, doc.asset, "lifecycle_status")
    if asset_status == AssetStatus.DECOMMISSIONED:
        return False, MSG.IMM14_ALREADY_DECOMMISSIONED
    if not _approve_action(doc):
        return False, MSG.IMM14_INVALID_ACTION
    return True, None


def _render_blocked_reason(reason_code: str, doc) -> str:
    """Render MSG.* → chuỗi VI cho ``approve_blocked_reason`` (KHÔNG raise)."""
    ctx = {
        "asset": doc.asset,
        "name": doc.name,
        "risk": (doc.risk_classification_snapshot or "").strip(),
        "min": _MIN_REASON_LEN,
        "action": "Duyệt",
    }
    return format_message(reason_code, ctx)[1]


# ─────────────────────────────────────────────────────────────────────────────
# approve_decommission — tương thích: chạy action dẫn tới Decided/Approved
# ─────────────────────────────────────────────────────────────────────────────

def approve_decommission(name: str, values: dict | None = None) -> dict:
    """Giữ endpoint cũ: gọi ``transition_decommission`` với action tới Decided/Approved.

    Hồ sơ đã qua bước quyết định ⇒ idempotent no-op. Không ở trạng thái liền trước
    ⇒ ``IMM14_INVALID_ACTION`` (BAD_STATE).
    """
    if not frappe.db.exists(_DOCTYPE_DECOM, name):
        nthrow(MSG.IMM14_RECORD_NOT_FOUND, name=name)
    doc = frappe.get_doc(_DOCTYPE_DECOM, name)
    if doc.docstatus == 1:
        return _approve_payload(doc)
    if doc.docstatus == 2:
        nthrow(MSG.IMM14_RECORD_NOT_FOUND, name=name)
    if frappe.db.get_value(_DOCTYPE_ASSET, doc.asset, "lifecycle_status") \
            == AssetStatus.DECOMMISSIONED:
        nthrow(MSG.IMM14_ALREADY_DECOMMISSIONED, asset=doc.asset)
    act = _approve_action(doc)
    if not act:
        nthrow(MSG.IMM14_INVALID_ACTION, action="Duyệt")
    disposal.transition_decommission(name, act["action"], values)
    doc.reload()
    return _approve_payload(doc)


def _approve_payload(doc) -> dict:
    lifecycle = frappe.db.get_value(_DOCTYPE_ASSET, doc.asset, "lifecycle_status")
    return {
        "name": doc.name,
        "workflow_state": doc.workflow_state,
        "docstatus": doc.docstatus,
        "asset": doc.asset,
        "lifecycle_status": lifecycle,
        "decommissioned_on": doc.decommissioned_on,
    }


# ─────────────────────────────────────────────────────────────────────────────
# list_decommissions — danh sách hồ sơ (read-only, RBAC-scoped)
# ─────────────────────────────────────────────────────────────────────────────

_DECOM_LIST_FIELDS = (
    "name",
    "asset",
    "asset_name_snapshot",
    "risk_classification_snapshot",
    "workflow_state",
    "disposal_method",
    "disposal_type",
    "procedure_type",
    "dossier_no",
    "is_radiation_device",
    "decision_due_date",
    "execution_due_date",
    "writeoff_due_date",
    "decommissioned_on",
    "responsible",
)

# Whitelist khoá lọc (chống lọc field ngoài ý đồ / SQL error). ``overdue`` xử lý riêng.
_DECOM_FILTER_KEYS = ("workflow_state", "disposal_method", "asset", "disposal_type",
                      "procedure_type", "dossier_no", "is_radiation_device")


def _normalize_decom_filters(filters: dict | None) -> dict:
    """Whitelist khoá lọc + normalize list→[in,...]."""
    raw = filters or {}
    clean = {
        k: raw[k]
        for k in _DECOM_FILTER_KEYS
        if raw.get(k) not in (None, "")
    }
    return normalize_filters(clean)


def list_decommissions(
    filters: dict | None = None,
    *,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """Liệt kê hồ sơ xử lý tài sản — permission-scoped (``frappe.get_list``).

    ``filters.overdue = 1`` ⇒ chỉ hồ sơ quá ít nhất một hạn (cờ tính server-side, LL-BE-48).
    Mỗi dòng có ``overdue: [decision|execution|writeoff]`` và ``next_due_date``.
    """
    from assetcore.services.shared.filters import count_with_or

    raw = filters or {}
    f = _normalize_decom_filters(raw)
    want_overdue = str(raw.get("overdue") or "") in ("1", "true", "True")
    order = "decommissioned_on desc, creation desc"
    if want_overdue:
        rows = frappe.get_list(_DOCTYPE_DECOM, filters=f, fields=list(_DECOM_LIST_FIELDS),
                               order_by=order, limit_page_length=0)
        rows = [r for r in rows if disposal.overdue_flags(r)]
        total = len(rows)
        pg = paginate(total, page, page_size)
        rows = rows[pg["offset"]:pg["offset"] + pg["page_size"]]
    else:
        total = count_with_or(_DOCTYPE_DECOM, f, None)
        pg = paginate(total, page, page_size)
        rows = frappe.get_list(
            _DOCTYPE_DECOM,
            filters=f,
            fields=list(_DECOM_LIST_FIELDS),
            order_by=order,
            limit_start=pg["offset"],
            limit_page_length=pg["page_size"],
        )
    for r in rows:
        r["overdue"] = disposal.overdue_flags(r)
        dues = [r.get(k) for k in ("decision_due_date", "execution_due_date",
                                   "writeoff_due_date") if r.get(k)]
        r["next_due_date"] = max(dues) if dues else None
    _enrich_responsible_names(rows)
    return {"data": rows, "pagination": pg}


def _enrich_responsible_names(rows: list[dict]) -> None:
    """Gắn ``responsible_name`` = User.full_name (bulk, chống N+1, KHÔNG rò email)."""
    ids = {r["responsible"] for r in rows if r.get("responsible")}
    if not ids:
        for r in rows:
            r["responsible_name"] = None
        return
    name_map = {
        u["name"]: u["full_name"]
        for u in frappe.get_all(
            "User",
            filters={"name": ["in", list(ids)]},
            fields=["name", "full_name"],
            ignore_permissions=True,
        )
    }
    for r in rows:
        rid = r.get("responsible")
        r["responsible_name"] = name_map.get(rid) if rid else None


#: Trường khối «Thông tin nguồn bức xạ» trên màn chi tiết (đều ``allow_on_submit``).
RADIATION_INFO_FIELDS: tuple[str, ...] = (
    "radiation_source_type", "source_serial", "source_activity", "radiation_action",
    "receiving_org", "receiving_org_license_no", "regulator_notification_date",
    "regulator_notification_file", "license_amendment_file",
)
_RECOVERED_PART_DT = "IMM Disposal Recovered Part"


def recovered_part_meta() -> dict[str, list[str]]:
    """Options Select của bảng phụ tùng thu hồi — FE dựng ô chọn, không chép schema."""
    meta = frappe.get_meta(_RECOVERED_PART_DT)
    return {fn: [o for o in (meta.get_field(fn).options or "").split("\n") if o]
            for fn in ("condition", "handling") if meta.get_field(fn)}


def get_decommission(name: str) -> dict:
    """Chi tiết hồ sơ + CTA server-driven (``allowed_actions``) + hạn + khoá của tài sản.

    Giữ ``can_approve`` / ``approve_blocked_reason`` một bản phát hành (05 §P1-E4.1):
    ``can_approve = 1`` khi người gọi có action dẫn tới Decided/Approved.
    """
    doc = disposal.load_doc(name, "read")
    out = doc.as_dict()
    out["asset_name"] = doc.asset_name_snapshot or frappe.db.get_value(
        _DOCTYPE_ASSET, doc.asset, "asset_name") or ""
    out["responsible_name"] = (frappe.db.get_value(
        "User", doc.responsible, "full_name") or "") if doc.responsible else ""
    out["radiation_officer_name"] = (frappe.db.get_value(
        "User", doc.radiation_officer, "full_name") or "") if doc.radiation_officer else ""
    out["lifecycle_status"] = frappe.db.get_value(
        _DOCTYPE_ASSET, doc.asset, "lifecycle_status")

    actions = disposal.get_transition_actions(doc)
    out["allowed_actions"] = actions
    # Thiết bị bức xạ: meta khối «Thông tin nguồn bức xạ» (nhập qua update_decommission
    # TRƯỚC khi chuyển bước — BR-14-22 chặn ngay ở bước hội đồng nếu thiếu văn bản thông báo).
    extra = [{"required_fields": RADIATION_INFO_FIELDS}] if doc.get("is_radiation_device") else []
    out["field_meta"] = disposal.step_field_meta([*actions, *extra])
    out["recovered_part_meta"] = recovered_part_meta()
    flags = disposal.overdue_flags(out)
    out["deadlines"] = {
        "decision_due_date": doc.decision_due_date,
        "execution_due_date": doc.execution_due_date,
        "writeoff_due_date": doc.writeoff_due_date,
        "overdue": flags,
    }
    out["asset_holds"] = [
        {"name": h.get("name"), "source_doctype": h.get("source_doctype"),
         "source_name": h.get("source_name"), "reason": h.get("reason"),
         "label": asset_hold.source_label(h.get("source_doctype") or "")}
        for h in asset_hold.active_holds(doc.asset)
    ]
    out["can_cancel"] = int(bool(
        doc.docstatus == 1 and doc.workflow_state in disposal.CANCELLABLE_STATES
        and frappe.has_permission(_DOCTYPE_DECOM, "cancel", doc=doc)))
    # Cùng kiểm tra với update_decommission (allow_edit theo trạng thái) — FE chỉ đọc cờ.
    out["can_edit"] = int(disposal.can_edit_in_state(doc))
    out["parts_receipt"] = disposal.parts_receipt_info(doc)

    state_ok, reason_code = _decommission_approvable(doc)
    has_cap = rbac.can(_CAP_APPROVE)
    can_approve = 1 if (has_cap and state_ok) else 0
    out["can_approve"] = can_approve
    if can_approve:
        out["approve_blocked_reason"] = ""
    elif not has_cap:
        out["approve_blocked_reason"] = format_message(
            MSG.IMM14_NO_APPROVE_PERMISSION, {})[1]
    else:
        out["approve_blocked_reason"] = _render_blocked_reason(reason_code, doc)
    return out

