# Copyright (c) 2026, AssetCore Team
"""P1-E1 / NT-12 — chấm điểm EM (Fennigkoh–Smith) và chương trình IPM (IMM-08).

Nguồn nghiệp vụ: ``docs/imm-08/02_Analysis_Design.md`` §P1-E1 (BR-08-21…34),
``04_Backend_Design.md`` §P1-E1.

- Điểm EM tính PHÍA SERVER (BR-08-21…23) — client gửi ``em_number`` bị bỏ qua.
- Workflow ``IMM-08 EM Scoring Workflow``: Draft → Pending Approval → Approved
  (→ Superseded khi bản mới của cùng model được duyệt; ``Trả lại`` về Draft).
- Mỗi chuyển trạng thái ghi ``IMM Audit Trail`` (asset="" — OQ-E1-09: KHÔNG có
  loại sự kiện vòng đời cho EM).
- Duyệt ⇒ cập nhật ``AC Asset.em_number/in_ipm_program`` của mọi tài sản cùng model
  + tính lại chu kỳ ``PM Schedule`` đang mở qua resolver DUY NHẤT
  ``imm08.resolve_pm_interval_detail`` (BR-08-25/31/34).
"""
from __future__ import annotations

import frappe
from frappe.utils import add_days, add_months, cint, get_fullname, getdate, now_datetime, nowdate

from assetcore.repositories.asset_repo import AssetRepo, DeviceModelRepo
from assetcore.repositories.pm_repo import EMScoringRepo, PMScheduleRepo
from assetcore.services.shared import state
from assetcore.services.shared.constants import BytDeviceClass
from assetcore.utils.lifecycle import log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook, render
from assetcore.utils.pagination import paginate

DOCTYPE = "IMM EM Scoring"
WORKFLOW = "IMM-08 EM Scoring Workflow"


class EMStatus:
    """Trạng thái workflow — khớp ``assetcore/workflow/imm_08_em_scoring_workflow.json``."""

    DRAFT = "Draft"
    PENDING = "Pending Approval"
    APPROVED = "Approved"
    SUPERSEDED = "Superseded"
    LOCKED = (APPROVED, SUPERSEDED)


class EMAction:
    """Nhãn hành động workflow (Workflow Action Master)."""

    SUBMIT = "Gửi duyệt"
    APPROVE = "Phê duyệt"
    RETURN = "Trả lại"
    SUPERSEDE = "Thay thế"


IPM_THRESHOLD = 12            # BR-08-22
VALIDITY_MONTHS = 12          # BR-08-33
EXPIRY_NOTICE_DAYS = 30       # BR-08-33
HISTORY_WINDOW_MONTHS = 30    # BR-08-32
HISTORY_SOURCE_MANUAL = "Nhập tay"
HISTORY_SOURCE_AUTO = "Gợi ý tự động"

SCORE_FIELDS: tuple[tuple[str, str], ...] = (
    ("function_score", "điểm chức năng"),
    ("risk_score", "điểm rủi ro ứng dụng"),
    ("maintenance_score", "điểm yêu cầu bảo trì"),
    ("history_factor", "hệ số tiền sử hỏng hóc"),
)
_SCORE_RANGE = {
    "function_score": range(2, 11),
    "risk_score": range(1, 6),
    "maintenance_score": range(1, 6),
    "history_factor": range(-2, 3),
}
_EDITABLE_DRAFT = tuple(f for f, _ in SCORE_FIELDS) + (
    "approved_ipm_months", "deviation_reason", "notes",
)
_EDITABLE_PENDING = ("approved_ipm_months", "deviation_reason", "notes")
#: SEC — bản Approved/Superseded khoá CẢ dấu duyệt + model, không chỉ trường nhập
#: (đổi ``device_model``/``approved_by``/``valid_until`` qua desk/REST = sửa hồ sơ đã duyệt).
#: ``superseded_by`` không nằm đây: thay thế ghi qua repo (``set_values``), không qua validate.
_LOCKED_FIELDS = _EDITABLE_DRAFT + (
    "device_model", "scored_by", "approved_by", "approved_on", "valid_until", "return_reason",
    "history_source",
)
_DETAIL_FIELDS = (
    "name", "device_model", "model_name", "byt_device_class", "function_score",
    "risk_score", "maintenance_score", "history_factor", "history_source", "em_number",
    "in_ipm_program", "suggested_ipm_months", "approved_ipm_months", "deviation_reason",
    "workflow_state", "scored_by", "approved_by", "approved_on", "valid_until",
    "superseded_by", "return_reason", "notes", "creation", "modified", "owner",
)
_LIST_FIELDS = [
    "name", "device_model", "model_name", "byt_device_class", "em_number",
    "in_ipm_program", "suggested_ipm_months", "approved_ipm_months", "workflow_state",
    "valid_until", "history_source", "modified",
]
_LIST_FILTER_KEYS = ("device_model", "workflow_state", "in_ipm_program", "byt_device_class")


# ─── Tính điểm (hàm thuần) ───────────────────────────────────────────────────

def _score(value) -> int | None:
    """Chuỗi Select ("9", "-2") → int; rỗng → None."""
    if value in (None, ""):
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def missing_scores(data) -> list[str]:
    """Nhãn các điểm thành phần còn trống / ngoài khoảng cho phép."""
    missing = []
    for field, label in SCORE_FIELDS:
        val = _score(data.get(field))
        if val is None or val not in _SCORE_RANGE[field]:
            missing.append(label)
    return missing


def suggested_months_for(em_number: int, maintenance_score: int) -> int:
    """BR-08-23 — chu kỳ IPM đề xuất (tháng); 0 khi ngoài chương trình (BR-08-22)."""
    if em_number < IPM_THRESHOLD:
        return 0
    months = 6 if maintenance_score >= 4 else 12
    if em_number >= 19:
        return 4
    if em_number >= 15:
        return min(months, 6)
    return months


def compute_em(data) -> dict:
    """BR-08-21/22/23 — ``{em_number, in_ipm_program, suggested_ipm_months}``.

    Args:
        data: dict/Document có 4 điểm thành phần (chuỗi Select hoặc số).
    """
    scores = {f: _score(data.get(f)) or 0 for f, _ in SCORE_FIELDS}
    em_number = sum(scores.values())
    in_program = 1 if em_number >= IPM_THRESHOLD else 0
    return {
        "em_number": em_number,
        "in_ipm_program": in_program,
        "suggested_ipm_months": suggested_months_for(em_number, scores["maintenance_score"]),
    }


def history_factor_from_rate(failures_per_device: float) -> int:
    """BR-08-32 — số lần hỏng / thiết bị / 30 tháng → bậc ``history_factor``.

    Khoảng TB giữa 2 lần hỏng = 30 / số lần: ≤ 6 tháng → +2; ≤ 9 → +1; ≤ 18 → 0;
    ≤ 30 → −1; không hỏng hoặc > 30 tháng → −2 (bảng COO §2.4.1).
    """
    if not failures_per_device or failures_per_device <= 0:
        return -2
    interval = HISTORY_WINDOW_MONTHS / failures_per_device
    if interval <= 6:
        return 2
    if interval <= 9:
        return 1
    if interval <= 18:
        return 0
    if interval <= 30:
        return -1
    return -2


def _warning(code: str, **ctx) -> dict:
    title, message, entry = render(code, **ctx)
    return {"code": code, "title": title, "message": message,
            "severity": entry.get("severity", "warning")}


def low_em_warnings(doc) -> list[dict]:
    """BR-08-26 (QT5) — EM < 12 → cảnh báo người duyệt, KHÔNG chặn, khi model:

    * là loại C/D (NĐ98), hoặc
    * thuộc danh mục phải kiểm định còn hiệu lực (E2, ``inspection_regulation``; #30).

    EM < 12 ⇒ ngoài chương trình IPM ⇒ không có lịch bảo trì định kỳ; với thiết bị
    phải kiểm định đó thường là chấm điểm sai, nên người duyệt cần xem lại.
    """
    em_number = cint(doc.get("em_number"))
    if em_number >= IPM_THRESHOLD:
        return []
    model = doc.get("device_model")
    # C10: người duyệt đọc TÊN model, không đọc mã bản ghi (IMM-MODEL-…).
    model_label = (frappe.db.get_value("IMM Device Model", model, "model_name") if model else None) or model
    out: list[dict] = []
    cls = doc.get("byt_device_class") or ""
    if cls in BytDeviceClass.HIGH:
        out.append(_warning(MSG.IMM08_EM_LOW_FOR_CLASS, model=model_label, cls=cls, em=em_number))
    from assetcore.services.inspection import effective_regulation_for_model  # noqa: PLC0415

    reg = effective_regulation_for_model(model)
    if reg:
        out.append(_warning(MSG.IMM08_EM_LOW_FOR_INSPECTION, model=model_label, em=em_number,
                            regulation=reg.get("device_type_name") or reg.get("name")))
    return out


# ─── DocType hooks ───────────────────────────────────────────────────────────

def _previous_state(doc) -> str | None:
    before = doc.get_doc_before_save()
    return before.get("workflow_state") if before else None


def validate_scoring(doc) -> None:
    """Hook ``validate`` — tính EM phía server + BR-08-24 + đóng dấu duyệt."""
    before = doc.get_doc_before_save()
    if before and before.get("workflow_state") in EMStatus.LOCKED and any(
        str(before.get(f) or "") != str(doc.get(f) or "") for f in _LOCKED_FIELDS
    ):
        nthrow_in_hook(MSG.IMM08_EM_BAD_STATE, name=doc.name,
                       state=before.get("workflow_state"), action="sửa")
    missing = missing_scores(doc)
    if missing:
        nthrow_in_hook(MSG.IMM08_EM_SCORE_REQUIRED, missing=", ".join(missing))
    doc.update(compute_em(doc))
    if doc.is_new():
        doc.scored_by = doc.scored_by or frappe.session.user
        doc.history_source = doc.history_source or HISTORY_SOURCE_MANUAL
    approved_was_default = bool(before) and (
        cint(before.approved_ipm_months) == cint(before.suggested_ipm_months)
        and cint(doc.approved_ipm_months) == cint(before.approved_ipm_months)
    )
    if (doc.get("approved_ipm_months") in (None, "")
            or (doc.is_new() and not cint(doc.approved_ipm_months))
            or approved_was_default):
        doc.approved_ipm_months = doc.suggested_ipm_months
    approved, suggested = cint(doc.approved_ipm_months), cint(doc.suggested_ipm_months)
    if approved > suggested and not (doc.get("deviation_reason") or "").strip():
        nthrow_in_hook(MSG.IMM08_EM_DEVIATION_REASON_REQUIRED,
                       approved=approved, suggested=suggested)

    prev = _previous_state(doc)
    if doc.workflow_state == EMStatus.APPROVED and prev != EMStatus.APPROVED:
        today = getdate(nowdate())
        doc.approved_by = frappe.session.user
        doc.approved_on = today
        doc.valid_until = add_months(today, VALIDITY_MONTHS)
        doc.return_reason = ""
    if doc.workflow_state == EMStatus.PENDING and prev == EMStatus.DRAFT:
        doc.return_reason = doc.return_reason or ""


def on_scoring_update(doc) -> None:
    """Hook ``on_update`` — BR-08-34 audit mỗi chuyển trạng thái; duyệt ⇒ hiệu ứng."""
    prev = _previous_state(doc)
    cur = doc.workflow_state
    if prev == cur:
        return
    log_audit_event(
        asset="",
        event_type="State Change",
        ref_doctype=DOCTYPE,
        ref_name=doc.name,
        change_summary=f"EM {doc.em_number} — model {doc.device_model}",
        from_status=prev or "",
        to_status=cur or "",
    )
    if cur == EMStatus.APPROVED:
        doc.flags.em_approval_result = _on_approved(doc)


def guard_delete(doc) -> None:
    """Hook ``on_trash`` — BR-08-28: không xoá bản Approved/Superseded."""
    if doc.workflow_state in EMStatus.LOCKED:
        nthrow_in_hook(MSG.IMM08_EM_DELETE_FORBIDDEN, name=doc.name)


def apply_em_to_asset(doc, method: str | None = None) -> None:
    """Hook ``AC Asset.validate`` — BR-08-31: em_number/in_ipm_program theo bản duyệt mới nhất.

    Model chưa có bản duyệt → để trống (0). Không đụng trục trạng thái tài sản.
    """
    model = doc.get("device_model")
    em = latest_approved(model) if model else None
    doc.em_number = cint(em["em_number"]) if em else 0
    doc.in_ipm_program = cint(em["in_ipm_program"]) if em else 0


# ─── Hiệu ứng khi duyệt ──────────────────────────────────────────────────────

def _supersede_others(doc) -> list[str]:
    """BR-08-29 — mọi bản Approved khác của model → Superseded (qua workflow)."""
    olds = frappe.get_all(
        DOCTYPE,
        filters={"device_model": doc.device_model, "workflow_state": EMStatus.APPROVED,
                 "name": ["!=", doc.name]},
        pluck="name",
    )
    done = []
    for name in olds:
        EMScoringRepo.set_values(name, {"superseded_by": doc.name})
        old = frappe.get_doc(DOCTYPE, name)
        state.transition(old, EMAction.SUPERSEDE)
        done.append(name)
    return done


def _sync_assets(model: str, em_number: int, in_program: int) -> int:
    """BR-08-31 — đồng bộ em_number/in_ipm_program cho tài sản của model (không đổi status)."""
    frappe.db.sql(
        "UPDATE `tabAC Asset` SET em_number=%s, in_ipm_program=%s WHERE device_model=%s",
        (em_number, in_program, model),
    )
    return AssetRepo.count({"device_model": model})


def _recompute_open_schedules(doc) -> int:
    """BR-08-31/34 — tính lại chu kỳ PM Schedule đang Active của tài sản cùng model.

    Chỉ đổi ``pm_interval_days`` (và ``next_due_date`` nếu có ``last_pm_date``); ghi
    ``IMM Audit Trail`` trên PM Schedule (giá trị cũ → mới, nguồn = bản EM). Tài sản
    ngoài IPM (BR-08-30) giữ nguyên lịch cũ — không xoá lịch đã có, chỉ không sinh mới.
    """
    from assetcore.services import imm08  # noqa: PLC0415 — tránh vòng import

    assets = frappe.get_all("AC Asset", filters={"device_model": doc.device_model}, pluck="name")
    updated = 0
    for asset in assets:
        new_days = imm08.resolve_pm_interval(asset)
        if not new_days:
            continue
        scheds = frappe.get_all(
            "PM Schedule", filters={"asset_ref": asset, "status": "Active"},
            fields=["name", "pm_interval_days", "last_pm_date"],
        )
        for s in scheds:
            old_days = cint(s.pm_interval_days)
            if old_days == new_days:
                continue
            patch = {"pm_interval_days": new_days}
            if s.last_pm_date:
                patch["next_due_date"] = add_days(s.last_pm_date, new_days)
            PMScheduleRepo.set_values(s.name, patch)
            log_audit_event(
                asset=asset,
                event_type="Maintenance",
                ref_doctype="PM Schedule",
                ref_name=s.name,
                change_summary=f"Chu kỳ PM {old_days} → {new_days} ngày theo bản EM {doc.name}",
                from_status=str(old_days),
                to_status=str(new_days),
            )
            updated += 1
    return updated


def _on_approved(doc) -> dict:
    superseded = _supersede_others(doc)
    assets = _sync_assets(doc.device_model, cint(doc.em_number), cint(doc.in_ipm_program))
    updated = _recompute_open_schedules(doc)
    return {
        "superseded": superseded,
        "assets_updated": assets,
        "pm_schedules_updated": updated,
        "warnings": low_em_warnings(doc),
    }


# ─── Truy vấn ────────────────────────────────────────────────────────────────

def latest_approved(device_model: str) -> dict | None:
    """Bản ``Approved`` mới nhất của model (BR-08-29: tối đa 1) — None nếu chưa có."""
    if not device_model:
        return None
    rows = frappe.get_all(
        DOCTYPE,
        filters={"device_model": device_model, "workflow_state": EMStatus.APPROVED},
        fields=["name", "em_number", "in_ipm_program", "suggested_ipm_months",
                "approved_ipm_months", "valid_until", "approved_on"],
        order_by="approved_on desc, creation desc",
        limit=1,
    )
    return dict(rows[0]) if rows else None


def _load(name: str):
    if not name or not EMScoringRepo.exists(name):
        nthrow(MSG.IMM08_EM_NOT_FOUND, name=name or "")
    return frappe.get_doc(DOCTYPE, name)


def _to_dict(doc) -> dict:
    data = {f: doc.get(f) for f in _DETAIL_FIELDS}
    data["allowed_actions"] = state.allowed_actions(doc)
    # Hiển thị TÊN người, không lộ slug email ra UI (LL-BE slug-in-display).
    data["scored_by_name"] = get_fullname(doc.scored_by) if doc.scored_by else None
    data["approved_by_name"] = get_fullname(doc.approved_by) if doc.approved_by else None
    data["warnings"] = low_em_warnings(doc)
    data["asset_count"] = AssetRepo.count({"device_model": doc.device_model})
    data["history"] = frappe.get_all(
        DOCTYPE,
        filters={"device_model": doc.device_model, "name": ["!=", doc.name]},
        fields=["name", "em_number", "workflow_state", "approved_on", "valid_until"],
        order_by="creation desc",
        limit=20,
    )
    return data


def get_em_scoring(name: str) -> dict:
    """Chi tiết bản chấm điểm + ``allowed_actions`` (nút workflow) + cảnh báo."""
    doc = _load(name)
    doc.check_permission("read")
    return _to_dict(doc)


def list_em_scorings(filters: dict | None = None, page: int = 1, page_size: int = 20,
                     search: str = "") -> dict:
    """Danh sách có phân trang — tổng đếm DƯỚI quyền người dùng (LL-BE-42)."""
    filters = filters or {}
    cond = {k: filters[k] for k in _LIST_FILTER_KEYS if filters.get(k) not in (None, "")}
    or_filters = None
    if search:
        like = f"%{search}%"
        or_filters = {"name": ["like", like], "model_name": ["like", like],
                      "device_model": ["like", like]}
    total = len(frappe.get_list(DOCTYPE, filters=cond, or_filters=or_filters, pluck="name",
                                limit_page_length=0))
    pag = paginate(total, page, page_size)
    items = frappe.get_list(
        DOCTYPE, filters=cond, or_filters=or_filters, fields=_LIST_FIELDS,
        order_by="modified desc", limit_start=pag["offset"], limit_page_length=pag["page_size"],
    )
    return {"items": items, "pagination": pag}


# ─── Entry points (mutating) ─────────────────────────────────────────────────

def _clean(data: dict, keys: tuple[str, ...]) -> dict:
    return {k: data[k] for k in keys if k in data}


def _check_deviation(doc) -> None:
    approved, suggested = cint(doc.approved_ipm_months), cint(compute_em(doc)["suggested_ipm_months"])
    if approved > suggested and not (doc.get("deviation_reason") or "").strip():
        nthrow(MSG.IMM08_EM_DEVIATION_REASON_REQUIRED, approved=approved, suggested=suggested)


def create_em_scoring(data: dict) -> dict:
    """Tạo bản chấm điểm ở Draft. ``em_number``/kết quả do server tính (bỏ qua input)."""
    data = data or {}
    missing = missing_scores(data)
    if not data.get("device_model") or not DeviceModelRepo.exists(data["device_model"]):
        missing.insert(0, "model thiết bị")
    if missing:
        nthrow(MSG.IMM08_EM_SCORE_REQUIRED, missing=", ".join(missing))
    payload = {"doctype": DOCTYPE, "device_model": data["device_model"],
               **_clean(data, _EDITABLE_DRAFT)}
    if "history_source" in data and data["history_source"] in (HISTORY_SOURCE_MANUAL,
                                                               HISTORY_SOURCE_AUTO):
        payload["history_source"] = data["history_source"]
    doc = frappe.get_doc(payload)
    if doc.get("approved_ipm_months") not in (None, ""):
        _check_deviation(doc)
    doc.insert()
    return _result(doc)


def update_em_scoring(name: str, data: dict) -> dict:
    """Sửa bản Draft (mọi điểm) hoặc Pending Approval (chu kỳ duyệt + lý do) — BR-08-24."""
    doc = _load(name)
    if doc.workflow_state == EMStatus.DRAFT:
        allowed = _EDITABLE_DRAFT
    elif doc.workflow_state == EMStatus.PENDING:
        allowed = _EDITABLE_PENDING
    else:
        nthrow(MSG.IMM08_EM_BAD_STATE, name=doc.name, state=doc.workflow_state, action="sửa")
    doc.update(_clean(data or {}, allowed))
    missing = missing_scores(doc)
    if missing:
        nthrow(MSG.IMM08_EM_SCORE_REQUIRED, missing=", ".join(missing))
    if "approved_ipm_months" in (data or {}) or "deviation_reason" in (data or {}):
        _check_deviation(doc)
    doc.save()
    return _result(doc)


def _do_action(name: str, action: str, from_state: str, label: str):
    doc = _load(name)
    if doc.workflow_state != from_state:
        nthrow(MSG.IMM08_EM_BAD_STATE, name=doc.name, state=doc.workflow_state, action=label)
    if action not in [a["action"] for a in state.allowed_actions(doc)]:
        nthrow(MSG.AUTH_FORBIDDEN)
    return state.transition(doc, action)


def submit_em_scoring(name: str) -> dict:
    """Draft → Pending Approval (PM User)."""
    return _result(_do_action(name, EMAction.SUBMIT, EMStatus.DRAFT, "gửi duyệt"))


def approve_em_scoring(name: str) -> dict:
    """Pending Approval → Approved (PM Manager) + hiệu ứng BR-08-29/31/34.

    Returns: ``{name, workflow_state, …, warnings, superseded, assets_updated,
    pm_schedules_updated}`` — ``warnings`` (BR-08-26) KHÔNG chặn duyệt.
    """
    doc = _do_action(name, EMAction.APPROVE, EMStatus.PENDING, "phê duyệt")
    out = _result(doc)
    out.update(doc.flags.get("em_approval_result") or {
        "superseded": [], "assets_updated": 0, "pm_schedules_updated": 0,
        "warnings": low_em_warnings(doc),
    })
    return out


def return_em_scoring(name: str, reason: str) -> dict:
    """Pending Approval → Draft (PM Manager), bắt buộc lý do."""
    if not (reason or "").strip():
        nthrow(MSG.IMM08_EM_RETURN_REASON_REQUIRED)
    doc = _load(name)
    if doc.workflow_state != EMStatus.PENDING:
        nthrow(MSG.IMM08_EM_BAD_STATE, name=doc.name, state=doc.workflow_state, action="trả lại")
    # SEC: kiểm quyền action TRƯỚC khi ghi lý do — người không có quyền trả lại không được
    # để lại ``return_reason`` trên phiếu đang chờ duyệt.
    if EMAction.RETURN not in [a["action"] for a in state.allowed_actions(doc)]:
        nthrow(MSG.AUTH_FORBIDDEN)
    EMScoringRepo.set_values(name, {"return_reason": reason.strip()})
    return _result(_do_action(name, EMAction.RETURN, EMStatus.PENDING, "trả lại"))


def _result(doc) -> dict:
    return {
        "name": doc.name,
        "workflow_state": doc.workflow_state,
        "em_number": cint(doc.em_number),
        "in_ipm_program": cint(doc.in_ipm_program),
        "suggested_ipm_months": cint(doc.suggested_ipm_months),
        "approved_ipm_months": cint(doc.approved_ipm_months),
    }


# ─── Báo cáo / preview ───────────────────────────────────────────────────────

def get_pm_interval_preview(asset: str) -> dict:
    """Chu kỳ PM resolver sẽ dùng cho tài sản (hiển thị trên màn tài sản/lịch PM)."""
    from assetcore.services import imm08  # noqa: PLC0415

    if not asset or not AssetRepo.exists(asset):
        nthrow(MSG.IMM09_ASSET_NOT_FOUND, asset=asset or "")
    frappe.get_doc("AC Asset", asset).check_permission("read")
    return imm08.resolve_pm_interval_detail(asset)


def get_ipm_program_report(filters: dict | None = None) -> dict:
    """COO §2.7 — chương trình IPM: mỗi model có bản Approved → điểm, chu kỳ, độ lệch."""
    filters = filters or {}
    cond = {"workflow_state": EMStatus.APPROVED}
    for key in ("device_model", "byt_device_class", "in_ipm_program"):
        if filters.get(key) not in (None, ""):
            cond[key] = filters[key]
    rows = frappe.get_list(
        DOCTYPE, filters=cond,
        fields=["name", "device_model", "model_name", "byt_device_class", "em_number",
                "in_ipm_program", "suggested_ipm_months", "approved_ipm_months",
                "deviation_reason", "approved_on", "valid_until"],
        order_by="em_number desc, device_model asc",
        limit_page_length=0,
    )
    counts = {}
    if rows:
        counts = dict(frappe.db.sql(
            "SELECT device_model, COUNT(*) FROM `tabAC Asset` WHERE device_model IN %s"
            " GROUP BY device_model", (tuple(r.device_model for r in rows),),
        ))
    out = []
    for r in rows:
        approved, suggested = cint(r.approved_ipm_months), cint(r.suggested_ipm_months)
        out.append({
            **r, "scoring": r.name, "em_number": cint(r.em_number),
            "in_ipm_program": cint(r.in_ipm_program), "suggested_ipm_months": suggested,
            "approved_ipm_months": approved, "deviation_months": approved - suggested,
            "asset_count": cint(counts.get(r.device_model)),
        })
    return {
        "rows": out,
        "totals": {
            "models": len(out),
            "in_program": sum(1 for r in out if r["in_ipm_program"]),
            "repair_only": sum(1 for r in out if not r["in_ipm_program"]),
            "with_deviation": sum(1 for r in out if r["deviation_months"]),
        },
    }


# ─── Scheduler jobs ──────────────────────────────────────────────────────────

def _non_failure_repair_names() -> set[str]:
    """OQ-E1-10 — phiếu sửa chữa KHÔNG do hỏng thật (không đếm cho tiền sử hỏng hóc).

    1. Phiếu sinh từ thu hồi E8 — ``linked_repair`` của ``IMM Recall Asset Action``
       (nguồn: ``services/recall.linked_repair_names``).
    2. Phiếu liên quan lắp đặt — mở TRƯỚC ``commissioning_date`` của tài sản (giai đoạn
       lắp đặt/nghiệm thu; ``Asset Repair`` không có trường phân biệt riêng).
    """
    from assetcore.services.recall import linked_repair_names  # noqa: PLC0415 — P1-E8

    names: set[str] = set(linked_repair_names())
    names.update(r for (r,) in frappe.db.sql(
        "SELECT r.name FROM `tabAsset Repair` r JOIN `tabAC Asset` a ON a.name = r.asset_ref"
        " WHERE a.commissioning_date IS NOT NULL AND r.open_datetime < a.commissioning_date"
    ))
    return names


def _notify_roles(stage_states: tuple[str, ...]) -> list[str]:
    """Người nhận = holder các role được phép hành động ở các state cho trước (đọc động từ
    Workflow — KHÔNG hard-code role, anti-pattern #13); bỏ role admin override."""
    from frappe.utils.user import get_users_with_role

    if not frappe.db.exists("Workflow", WORKFLOW):
        return []
    roles = {
        t.allowed for t in frappe.get_doc("Workflow", WORKFLOW).transitions
        if t.state in stage_states
    } - {"AssetCore Super Admin", "System Manager"}
    users: set[str] = set()
    for role in roles:
        users.update(get_users_with_role(role))
    users.discard("Administrator")
    users.discard("Guest")
    return sorted(users)


def _notify(users: list[str], msg_code: str, doc, **ctx) -> None:
    from assetcore.services.notifications import _dispatch  # noqa: PLC0415

    if not users:
        return
    title, message, _entry = render(msg_code, **ctx)
    try:
        _dispatch(users, title, message, doc)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "P1-E1 EM notification")


def suggest_history_factor() -> dict:
    """Scheduler monthly — BR-08-32/27: gợi ý ``history_factor`` theo sửa chữa thực tế.

    Với mỗi model có bản Approved: đếm phiếu hỏng thật 30 tháng / số thiết bị → bậc gợi
    ý; khác bản đang dùng và chưa có Draft nào của model → tạo Draft (copy điểm thành
    phần, ``history_source = Gợi ý tự động``) và báo người chấm điểm.
    """
    since = add_months(now_datetime(), -HISTORY_WINDOW_MONTHS)
    excluded = _non_failure_repair_names()
    current_rows = frappe.get_all(
        DOCTYPE, filters={"workflow_state": EMStatus.APPROVED},
        fields=["name", "device_model", "function_score", "risk_score", "maintenance_score",
                "history_factor"],
    )
    drafted: list[str] = []
    for cur in current_rows:
        model = cur.device_model
        devices = AssetRepo.count({"device_model": model})
        if not devices:
            continue
        repairs = frappe.db.sql(
            "SELECT r.name FROM `tabAsset Repair` r JOIN `tabAC Asset` a ON a.name = r.asset_ref"
            " WHERE a.device_model = %s AND r.open_datetime >= %s AND r.docstatus < 2",
            (model, since),
        )
        failures = sum(1 for (n,) in repairs if n not in excluded)
        suggested = history_factor_from_rate(failures / devices)
        if suggested == _score(cur.history_factor):
            continue
        if EMScoringRepo.count({"device_model": model, "workflow_state": EMStatus.DRAFT}):
            continue
        doc = frappe.get_doc({
            "doctype": DOCTYPE, "device_model": model,
            "function_score": cur.function_score, "risk_score": cur.risk_score,
            "maintenance_score": cur.maintenance_score, "history_factor": str(suggested),
            "history_source": HISTORY_SOURCE_AUTO,
            "notes": f"Gợi ý tự động: {failures} lần hỏng / {devices} thiết bị / "
                     f"{HISTORY_WINDOW_MONTHS} tháng (thay bản {cur.name}).",
        })
        doc.flags.ignore_permissions = True
        doc.insert(ignore_permissions=True)
        drafted.append(model)
        _notify(_notify_roles((EMStatus.DRAFT,)), MSG.IMM08_EM_DRAFT_SUGGESTED, doc,
                history=suggested, model=model, name=doc.name)
    return {"models_checked": len(current_rows), "models_drafted": drafted}


def notify_expiring(days: int = EXPIRY_NOTICE_DAYS) -> dict:
    """Scheduler daily — BR-08-33: báo bản Approved hết hiệu lực đúng ``days`` ngày tới.

    Lọc ĐÚNG ngày (``valid_until = hôm nay + days``) để mỗi bản chỉ báo 1 lần.
    """
    target = add_days(nowdate(), cint(days))
    rows = frappe.get_all(
        DOCTYPE, filters={"workflow_state": EMStatus.APPROVED, "valid_until": target},
        fields=["name", "device_model", "valid_until"],
    )
    users = _notify_roles((EMStatus.DRAFT, EMStatus.PENDING)) if rows else []
    notified = []
    for r in rows:
        doc = frappe.get_doc(DOCTYPE, r.name)
        _notify(users, MSG.IMM08_EM_EXPIRING, doc, name=r.name, model=r.device_model,
                valid_until=str(r.valid_until))
        notified.append(r.name)
    return {"notified": notified}
