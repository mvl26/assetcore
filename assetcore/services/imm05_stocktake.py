# Copyright (c) 2026, AssetCore Team
"""IMM-05 §P1-E3 — kiểm kê định kỳ thiết bị + hồ sơ tài sản bị mất (G4-01, G4-02).

Nghiệp vụ: docs/imm-05/02_Analysis_Design.md §P1-E3 (BR-05-E3-01…25, OQ-E3-01…14).
Kỹ thuật: docs/imm-05/04_Backend_Design.md §P1-E3; API 05 §P1-E3 (S-01…S-13, L-01…L-04).

Căn cứ: TT 141/2025/TT-BTC Đ5 (kiểm kê TSCĐ hằng năm, điều chỉnh chênh lệch); NĐ 98/2021
Đ63; NĐ 186/2025/NĐ-CP Đ34–Đ35, Đ61 (tài sản bị mất); W-Inventory §6 (mã tình trạng).

Thiết kế ghi song song (BR-05-E3-06): mỗi lần quét khoá MỘT dòng ``IMM Asset Stocktake Line``
bằng ``SELECT … FOR UPDATE``; số tổng hợp trên phiếu tính lại bằng ``GROUP BY`` khi đọc hoặc
khi chuyển trạng thái — không cộng dồn trên phiếu nên không có hot-row lock.

Kiểm kê KHÔNG tự sửa giá trị kế toán và KHÔNG tự đổi trạng thái vòng đời (BR-05-E3-16/20).
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from typing import Any, Iterator

import frappe
from frappe.utils import (
    add_days,
    cint,
    date_diff,
    flt,
    getdate,
    now_datetime,
    nowdate,
)

from assetcore.repositories.stocktake_repo import (
    DT_ASSET,
    DT_LINE,
    DT_LOSS,
    DT_STK,
    DT_TEMPLATE,
    OPEN_STATES,
    StocktakeRepo as Repo,
)
from assetcore.services.shared import legal_config, rbac
from assetcore.utils.lifecycle import create_lifecycle_event, log_audit_event
from assetcore.utils.messages import MSG, format_message
from assetcore.utils.notify import nthrow, nthrow_in_hook

# ─── Hằng nghiệp vụ ───────────────────────────────────────────────────────────

DT_TRANSFER = "Asset Transfer"
STK_WORKFLOW = "IMM-05 Stocktake Workflow"
ALC_WORKFLOW = "IMM-05 Asset Loss Case Workflow"
ORIGIN_SURPLUS = "Phát hiện thừa khi kiểm kê"
LOSS_REASON = "Mất"
REPORT_MINUTES = "STOCKTAKE_MINUTES"
REGIME_ALL = "Tất cả"


class ScanStatus:
    UNCHECKED = "Chưa kiểm"
    FOUND = "Có"
    MISSING = "Không tìm thấy"
    SURPLUS = "Thừa"


class Discrepancy:
    NONE = "Không"
    MISSING = "Thiếu"
    SURPLUS = "Thừa"
    MISLOCATED = "Sai vị trí"
    WRONG_CONDITION = "Sai tình trạng"


class Resolution:
    UPDATE_LOCATION = "Cập nhật vị trí"
    UPDATE_CONDITION = "Cập nhật tình trạng"
    RECORD_ASSET = "Ghi tăng tài sản"
    THIRD_PARTY = "Tài sản của bên khác"
    LOSS_CASE = "Lập hồ sơ thiếu mất"
    FOUND_LATER = "Tìm thấy sau"


#: BR-05-E3-14 — hướng xử lý hợp lệ cho từng loại chênh lệch.
ALLOWED_RESOLUTIONS: dict[str, tuple[str, ...]] = {
    Discrepancy.MISSING: (Resolution.FOUND_LATER, Resolution.LOSS_CASE),
    Discrepancy.SURPLUS: (Resolution.RECORD_ASSET, Resolution.THIRD_PARTY),
    Discrepancy.MISLOCATED: (Resolution.UPDATE_LOCATION,),
    Discrepancy.WRONG_CONDITION: (Resolution.UPDATE_CONDITION,),
}
#: Hướng xử lý cần ghi chú giải trình.
_NOTE_REQUIRED = (Resolution.UPDATE_CONDITION, Resolution.THIRD_PARTY, Resolution.FOUND_LATER)
#: BR-05-E3-20 — dòng có điều chỉnh giá trị chờ kế toán duyệt.
_VALUE_ADJUSTMENTS = (Resolution.RECORD_ASSET, Resolution.LOSS_CASE)

#: BR-05-E3-09 — tình trạng thực tế (W-Inventory) ⇒ lifecycle sổ chấp nhận được.
CONDITION_LIFECYCLE: dict[str, frozenset[str]] = {
    "Tốt": frozenset({"Active", "Commissioned"}),
    "Hoạt động nhưng cần sửa": frozenset({"Active", "Under Maintenance", "Under Repair"}),
    "Hỏng": frozenset({"Out of Service", "Under Repair"}),
    "Không sử dụng": frozenset({"Out of Service", "Commissioned", "Draft"}),
    "Chờ thanh lý": frozenset({"Out of Service"}),
}

#: «Cập nhật tình trạng» (BR-05-E3-14) — trạng thái vòng đời đích mặc định theo tình trạng thực tế.
#: Mỗi đích thuộc ``CONDITION_LIFECYCLE[tình trạng]``; «cần sửa» vẫn đang dùng được ⇒ Active
#: (đưa vào sửa chữa phải đi qua phiếu sửa chữa IMM-09, không đổi tay ở đây).
CONDITION_TARGET_STATUS: dict[str, str] = {
    "Tốt": "Active",
    "Hoạt động nhưng cần sửa": "Active",
    "Hỏng": "Out of Service",
    "Không sử dụng": "Out of Service",
    "Chờ thanh lý": "Out of Service",
}


#: Đích được phép chọn tay. Bảo trì / sửa chữa / hiệu chuẩn chỉ vào qua phiếu công việc.
_CONDITION_MANUAL_TARGETS = frozenset({"Active", "Out of Service"})


def condition_target_status(condition: str | None, requested: str | None = None) -> str | None:
    """Đích chuyển trạng thái cho «Cập nhật tình trạng» — hàm thuần.

    ``requested`` (nếu có) phải nằm trong tập trạng thái chấp nhận được của tình trạng;
    trả ``None`` khi tình trạng không có trong bảng hoặc ``requested`` không hợp lệ.
    """
    allowed = CONDITION_LIFECYCLE.get(condition or "")
    if not allowed:
        return None
    target = requested or CONDITION_TARGET_STATUS.get(condition or "")
    return target if target in allowed and target in _CONDITION_MANUAL_TARGETS else None


class STKState:
    DRAFT = "Draft"
    APPROVED = "Approved"
    IN_PROGRESS = "In Progress"
    RECONCILING = "Reconciling"
    CLOSED = "Closed"
    CANCELLED = "Cancelled"
    ALL = (DRAFT, APPROVED, IN_PROGRESS, RECONCILING, CLOSED, CANCELLED)


class STKAction:
    APPROVE = "Duyệt kế hoạch"
    SEND_BACK = "Trả lại"
    START = "Bắt đầu kiểm kê"
    END_SCAN = "Kết thúc quét"
    REOPEN = "Mở lại quét"
    CLOSE = "Đóng phiên"
    CANCEL = "Huỷ phiên"


class ALCState:
    DRAFT = "Draft"
    INVESTIGATING = "Investigating"
    SUBMITTED = "Submitted to Authority"
    DECIDED = "Decided"
    WRITTEN_OFF = "Written Off"
    FOUND = "Found"
    ALL = (DRAFT, INVESTIGATING, SUBMITTED, DECIDED, WRITTEN_OFF, FOUND)
    PENDING = (DRAFT, INVESTIGATING, SUBMITTED)


class ALCAction:
    INVESTIGATE = "Bắt đầu điều tra"
    SUBMIT = "Trình cấp có thẩm quyền"
    SEND_BACK = "Trả lại"
    DECIDE = "Ghi nhận quyết định"
    WRITE_OFF = "Ghi giảm sổ"
    FOUND = "Đã tìm thấy"


_ADMIN = frozenset({"AssetCore Super Admin", "System Manager"})
_SM = frozenset({"Stocktake Manager"}) | _ADMIN
_ACC = frozenset({"Asset Accountant", "Stocktake Manager"}) | _ADMIN
#: BR-05-E3-20 — kế toán tài sản duyệt điều chỉnh (Stocktake Manager KHÔNG duyệt).
_ACCOUNTANT_ROLES = frozenset({"Asset Accountant"}) | _ADMIN

#: SSoT state machine — guard đối chiếu fixture workflow + DocPerm (PLAN D2).
STK_TRANSITIONS: dict[str, list[tuple[str, str, frozenset]]] = {
    STKState.DRAFT: [(STKAction.APPROVE, STKState.APPROVED, _SM),
                     (STKAction.CANCEL, STKState.CANCELLED, _SM)],
    STKState.APPROVED: [(STKAction.SEND_BACK, STKState.DRAFT, _SM),
                        (STKAction.START, STKState.IN_PROGRESS, _SM),
                        (STKAction.CANCEL, STKState.CANCELLED, _SM)],
    STKState.IN_PROGRESS: [(STKAction.END_SCAN, STKState.RECONCILING, _SM)],
    STKState.RECONCILING: [(STKAction.REOPEN, STKState.IN_PROGRESS, _SM),
                           (STKAction.CLOSE, STKState.CLOSED, _SM)],
}
ALC_TRANSITIONS: dict[str, list[tuple[str, str, frozenset]]] = {
    ALCState.DRAFT: [(ALCAction.INVESTIGATE, ALCState.INVESTIGATING, _SM),
                     (ALCAction.FOUND, ALCState.FOUND, _SM)],
    ALCState.INVESTIGATING: [(ALCAction.SUBMIT, ALCState.SUBMITTED, _SM),
                             (ALCAction.FOUND, ALCState.FOUND, _SM)],
    ALCState.SUBMITTED: [(ALCAction.SEND_BACK, ALCState.INVESTIGATING, _SM),
                         (ALCAction.DECIDE, ALCState.DECIDED, _SM)],
    ALCState.DECIDED: [(ALCAction.WRITE_OFF, ALCState.WRITTEN_OFF, _ACC)],
}


DEFAULT_MINUTES_TEMPLATE = "assetcore/templates/reports/stocktake_minutes_hcsn.html"
_TEMPLATE_PATH_RE = re.compile(r"^assetcore/templates/reports/[a-z0-9_]+\.html$")
_XLSX_FORMULA_PREFIX = ("=", "+", "-", "@", "\t", "\r")


def safe_template_path(path: str | None) -> str:
    """Chỉ nhận tệp mẫu nằm trong ``assetcore/templates/reports/`` (chặn SSTI qua cấu hình)."""
    path = (path or "").strip()
    return path if _TEMPLATE_PATH_RE.match(path) else DEFAULT_MINUTES_TEMPLATE


def validate_report_template(doc) -> None:
    """``IMM Report Template.validate`` — ``template_path`` chỉ trỏ tệp mẫu của app."""
    if doc.get("template_path") and safe_template_path(doc.template_path) != doc.template_path.strip():
        frappe.throw(frappe._("Đường dẫn mẫu phải nằm trong assetcore/templates/reports/ "
                              "(chữ thường, số, gạch dưới, đuôi .html)."))


def xlsx_safe(rows: list[list]) -> list[list]:
    """Chặn chèn công thức Excel: chuỗi bắt đầu bằng = + - @ tab CR được thêm dấu ``'``."""
    return [[("'" + v) if isinstance(v, str) and v.startswith(_XLSX_FORMULA_PREFIX) else v
             for v in row] for row in rows]


_QR_URL_RE = re.compile(r"/a/([A-Za-z0-9_\-]+)/?$")
_LIST_LIMIT = 20

# ═════════════════════════════════════════════════════════════════════════════
# Tiện ích chung
# ═════════════════════════════════════════════════════════════════════════════


def _param(code: str, on_date=None, cast=None):
    return legal_config.get_parameter(code, on_date, cast=cast)


def _require_profile() -> dict:
    """BR-05-E3-01 / COO §11.1 — chưa có hồ sơ bệnh viện hoàn chỉnh ⇒ chặn."""
    from assetcore.services.hospital_profile import require_complete_profile

    return require_complete_profile()


def _fmt(d) -> str:
    return getdate(d).strftime("%d/%m/%Y") if d else "—"


def _ds(d) -> str | None:
    return str(getdate(d)) if d else None


def _join(items: list[str], total: int | None = None) -> str:
    shown = [i for i in items if i][:_LIST_LIMIT]
    total = len(items) if total is None else total
    more = f" và {total - len(shown)} thiết bị khác" if total > len(shown) else ""
    return ", ".join(shown) + more


def _audit(event_type: str, ref_doctype: str, ref_name: str, summary: str, *, asset: str = "",
           from_status: str = "", to_status: str = "") -> None:
    log_audit_event(asset=asset or "", event_type=event_type, ref_doctype=ref_doctype,
                    ref_name=ref_name, change_summary=summary[:1000], from_status=from_status,
                    to_status=to_status)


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


def _user_actions(transitions: dict, state: str) -> list[dict]:
    roles = set(frappe.get_roles())
    return [{"action": a, "next_state": n} for a, n, allowed in transitions.get(state, [])
            if roles & allowed]


def _is_admin() -> bool:
    return bool(set(frappe.get_roles()) & _ADMIN) or frappe.session.user == "Administrator"


# ═════════════════════════════════════════════════════════════════════════════
# Phiên kiểm kê — validate + hook (BR-05-E3-01…05)
# ═════════════════════════════════════════════════════════════════════════════


def validate_stocktake(doc) -> None:
    """Controller ``validate``: hồ sơ bệnh viện, ngày, tên thành viên."""
    if doc.is_new():
        from assetcore.services.hospital_profile import (
            get_hospital_profile,
            is_profile_complete,
        )

        if not is_profile_complete(get_hospital_profile()):
            nthrow_in_hook(MSG.IMM00_HOSPITAL_PROFILE_INCOMPLETE)
    if doc.start_date and doc.end_date and getdate(doc.end_date) < getdate(doc.start_date):
        nthrow_in_hook(MSG.IMM05_STK_DATES_INVALID, start=_fmt(doc.start_date),
                       end=_fmt(doc.end_date))
    for row in doc.get("committee") or []:
        if row.user and not row.full_name:
            row.full_name = frappe.db.get_value("User", row.user, "full_name") or row.user


def scope_of(doc) -> tuple[list[str], list[str]]:
    deps = [r.department for r in doc.get("scope_departments") or [] if r.department]
    cats = [r.asset_category for r in doc.get("scope_categories") or [] if r.asset_category]
    return deps, cats


def _prev_state(doc) -> str:
    before = doc.get_doc_before_save()
    return (before.workflow_state if before else None) or ""


def on_stocktake_state_change(doc) -> None:
    """Audit mọi chuyển trạng thái phiên (BR-05-E3-21) + việc kèm theo."""
    prev, cur = _prev_state(doc), doc.workflow_state or STKState.DRAFT
    if prev == cur or (not prev and cur == STKState.DRAFT):
        return
    if cur == STKState.IN_PROGRESS and not doc.opened_at:
        _open_scan(doc)
    if cur == STKState.CLOSED:
        refresh_counts(doc.name)
        doc.db_set("closed_at", now_datetime(), update_modified=False)
    _audit_stk_transition(doc, prev, cur)


def _audit_stk_transition(doc, prev: str | None, cur: str) -> None:
    """Audit chuyển trạng thái phiên — event_type literal (guard audit options)."""
    s = f"Phiên kiểm kê «{doc.title}»: {prev or 'Mới'} → {cur}"
    kw = {"from_status": prev, "to_status": cur}
    if prev == STKState.RECONCILING and cur == STKState.IN_PROGRESS:
        _audit("stocktake_reopened", DT_STK, doc.name, s, **kw)
    elif cur == STKState.APPROVED:
        _audit("stocktake_approved", DT_STK, doc.name, s, **kw)
    elif cur == STKState.IN_PROGRESS:
        _audit("stocktake_started", DT_STK, doc.name, s, **kw)
    elif cur == STKState.RECONCILING:
        _audit("stocktake_reconciling", DT_STK, doc.name, s, **kw)
    elif cur == STKState.CLOSED:
        _audit("stocktake_closed", DT_STK, doc.name, s, **kw)
    elif cur == STKState.CANCELLED:
        _audit("stocktake_cancelled", DT_STK, doc.name, s, **kw)
    elif cur == STKState.DRAFT:
        _audit("stocktake_sent_back", DT_STK, doc.name, s, **kw)


def _open_scan(doc) -> None:
    """BR-05-E3-04 — sinh dòng + chụp giá trị sổ + chế độ kế toán/mẫu biên bản.

    Tra hồ sơ bệnh viện/mẫu biên bản TRƯỚC khi chèn dòng: lỗi ở đây không được để lại
    phiên «Đang kiểm kê» có dòng mà thiếu ``opened_at`` (envelope lỗi nghiệp vụ vẫn được
    Frappe commit). Phiên đã có dòng nhưng thiếu ``opened_at`` (dữ liệu cũ) ⇒ không sinh
    lại dòng, chỉ đóng dấu mở phiên.
    """
    from assetcore.services.imm03_placed import is_third_party

    profile = _require_profile()
    regime = profile.get("accounting_regime") or ""
    tpl = resolve_template(REPORT_MINUTES, regime, doc.reference_date, required=False)
    stamp = {"opened_at": now_datetime(), "accounting_regime": regime,
             "report_template": tpl.name if tpl else None}
    if Repo.line_count(doc.name):
        doc.db_set(stamp, update_modified=False)
        refresh_counts(doc.name)
        return
    deps, cats = scope_of(doc)
    rows = []
    for a in Repo.scope_assets(deps, cats):
        rows.append({
            "stocktake": doc.name, "line_key": f"{doc.name}::{a.name}", "asset": a.name,
            "asset_name": a.asset_name, "asset_code": a.asset_code,
            "asset_category": a.asset_category, "is_third_party": 1 if is_third_party(a) else 0,
            "book_department": a.department, "book_location": a.location,
            "book_lifecycle_status": a.lifecycle_status,
            "book_value": flt(a.gross_purchase_amount),
            "book_accumulated_wear": flt(a.accumulated_depreciation),
            "book_residual_value": flt(a.current_book_value) if a.current_book_value is not None
            else flt(a.gross_purchase_amount) - flt(a.accumulated_depreciation),
        })
    Repo.bulk_insert_lines(rows)
    doc.db_set(stamp, update_modified=False)
    refresh_counts(doc.name)


def before_close_stocktake(doc) -> None:
    """``before_submit`` (đường Desk/REST) — cùng điều kiện với service (BR-05-E3-13/14)."""
    problem = close_blockers(doc)
    if problem:
        code, ctx = problem
        nthrow_in_hook(code, **ctx)


def close_blockers(doc) -> tuple[str, dict] | None:
    """Lý do chưa đóng được phiên, hoặc ``None``."""
    unchecked = Repo.count_lines(doc.name, [[DT_LINE, "scan_status", "=", ScanStatus.UNCHECKED]])
    if unchecked:
        return MSG.IMM05_STK_UNCHECKED_LINES, {
            "count": unchecked, "assets": _join(Repo.unchecked_assets(doc.name), unchecked)}
    unresolved = unresolved_lines(doc.name)
    if unresolved:
        labels = [r.asset or (r.surplus_description or "Thừa")[:40] for r in unresolved]
        return MSG.IMM05_STK_UNRESOLVED_LINES, {"count": len(unresolved),
                                                "assets": _join(labels)}
    if not doc.minutes_file:
        return MSG.IMM05_STK_MINUTES_REQUIRED, {}
    return None


def unresolved_lines(stocktake: str) -> list:
    out = []
    rows = Repo.lines(stocktake, [[DT_LINE, "discrepancy_type", "!=", Discrepancy.NONE]],
                      fields=["name", "asset", "discrepancy_type", "resolution",
                              "surplus_description"])
    for r in rows:
        if r.resolution not in ALLOWED_RESOLUTIONS.get(r.discrepancy_type, ()):
            out.append(r)
    return out


def has_scan_lines(doc) -> bool:
    """Phiên đã sinh dòng kiểm kê — nguồn duy nhất cho số tổng hợp (tab Tổng quan + biên bản).

    Không dựa riêng vào ``opened_at``: phiên mở dở (lỗi sau khi chèn dòng) có dòng đã kiểm
    nhưng thiếu dấu mở phiên ⇒ trước đây tab Tổng quan luôn báo 0.
    """
    return bool(doc.get("opened_at")) or bool(Repo.line_count(doc.name))


def refresh_counts(stocktake: str) -> dict:
    """Ghi số tổng hợp lên phiếu (GROUP BY) — gọi khi đọc/chuyển trạng thái."""
    c = Repo.counts(stocktake)
    book = c["book_count"]
    c["location_rate"] = round(100.0 * c["found_count"] / book, 2) if book else 0
    frappe.db.set_value(DT_STK, stocktake, c, update_modified=False)
    return c


# ═════════════════════════════════════════════════════════════════════════════
# Dòng kiểm kê — tính chênh lệch (BR-05-E3-08…10)
# ═════════════════════════════════════════════════════════════════════════════


def condition_mismatch(condition: str | None, lifecycle: str | None) -> bool:
    if not condition or condition not in CONDITION_LIFECYCLE:
        return False
    return (lifecycle or "") not in CONDITION_LIFECYCLE[condition]


def compute_discrepancy(line) -> tuple[str, int]:
    """(loại chênh lệch, cờ sai tình trạng) — hàm thuần, dùng cho validate + test."""
    status = line.get("scan_status") or ScanStatus.UNCHECKED
    if status == ScanStatus.MISSING:
        return Discrepancy.MISSING, 0
    if status == ScanStatus.SURPLUS:
        return Discrepancy.SURPLUS, 0
    if status != ScanStatus.FOUND:
        return Discrepancy.NONE, 0
    mism = 1 if condition_mismatch(line.get("actual_condition"),
                                   line.get("book_lifecycle_status")) else 0
    book, actual = line.get("book_department"), line.get("actual_department")
    if actual and book and actual != book:
        return Discrepancy.MISLOCATED, mism
    return (Discrepancy.WRONG_CONDITION if mism else Discrepancy.NONE), mism


def validate_line(doc) -> None:
    """Controller ``validate`` dòng: khoá dòng, chênh lệch, dòng thừa bắt buộc ảnh."""
    if not doc.line_key:
        suffix = doc.asset or f"S::{frappe.generate_hash(length=10)}"
        doc.line_key = f"{doc.stocktake}::{suffix}"
    if doc.scan_status == ScanStatus.SURPLUS and not (doc.photo and (doc.surplus_description
                                                                       or "").strip()):
        nthrow_in_hook(MSG.IMM05_STK_SURPLUS_PHOTO_REQUIRED)
    doc.discrepancy_type, doc.condition_mismatch = compute_discrepancy(doc)
    if doc.resolution and doc.resolution not in ALLOWED_RESOLUTIONS.get(doc.discrepancy_type, ()):
        nthrow_in_hook(MSG.IMM05_STK_RESOLUTION_INVALID, resolution=doc.resolution,
                       discrepancy=doc.discrepancy_type)


# ═════════════════════════════════════════════════════════════════════════════
# CRUD phiên (S-01…S-04)
# ═════════════════════════════════════════════════════════════════════════════

_EDITABLE = ("title", "stocktake_type", "reference_date", "start_date", "end_date",
             "decision_no", "decision_file", "notes", "minutes_file")


def _stocktake_or_404(name: str, ptype: str = "read"):
    """Nạp phiên + kiểm DocPerm mức bản ghi (User Permission theo khoa…)."""
    if not name or not frappe.db.exists(DT_STK, name):
        nthrow(MSG.IMM05_STK_NOT_FOUND, name=name or "")
    doc = frappe.get_doc(DT_STK, name)
    doc.check_permission("write" if ptype == "write" and doc.docstatus == 0 else "read")
    return doc


def _apply_payload(doc, payload: dict) -> None:
    for f in _EDITABLE:
        if f in payload:
            doc.set(f, payload.get(f) or None)
    if "scope_departments" in payload:
        doc.set("scope_departments", [{"department": d} for d in payload.get("scope_departments")
                                      or [] if d])
    if "scope_categories" in payload:
        doc.set("scope_categories", [{"asset_category": c} for c in payload.get("scope_categories")
                                     or [] if c])
    if "committee" in payload:
        doc.set("committee", [{k: m.get(k) for k in ("user", "full_name", "committee_role",
                                                      "department")}
                              for m in payload.get("committee") or []])


def create_stocktake(payload: dict) -> dict:
    """S-03 — tạo phiên (Draft)."""
    rbac.require("stocktake.create")
    _require_profile()
    doc = frappe.new_doc(DT_STK)
    _apply_payload(doc, payload or {})
    doc.insert()
    return {"name": doc.name, "workflow_state": doc.workflow_state or STKState.DRAFT}


def update_stocktake(name: str, payload: dict) -> dict:
    """S-03 — sửa phiên. Sau khi mở quét chỉ còn sửa ghi chú, ngày kết thúc, biên bản."""
    rbac.require("stocktake.write")
    doc = _stocktake_or_404(name, "write")
    state = doc.workflow_state or STKState.DRAFT
    payload = dict(payload or {})
    if state not in (STKState.DRAFT, STKState.APPROVED):
        payload = {k: v for k, v in payload.items() if k in ("notes", "end_date", "minutes_file")}
    if doc.docstatus == 1:
        if "minutes_file" in payload:
            doc.db_set("minutes_file", payload["minutes_file"] or None)
        return {"name": doc.name, "workflow_state": state}
    _apply_payload(doc, payload)
    doc.save()
    return {"name": doc.name, "workflow_state": doc.workflow_state}


def transition_stocktake(name: str, action: str) -> dict:
    """S-04 — chuyển trạng thái qua workflow engine (enforce role)."""
    rbac.require("stocktake.submit")
    doc = _stocktake_or_404(name)
    doc.check_permission("read")
    state = doc.workflow_state or STKState.DRAFT
    if action not in {a for a, _n, _r in STK_TRANSITIONS.get(state, [])}:
        nthrow(MSG.IMM05_STK_ACTION_INVALID, action=action or "", state=state)
    if action == STKAction.START:
        _assert_scope_ok(doc)
        _require_profile()  # chặn TRƯỚC khi chuyển trạng thái/sinh dòng (không ghi dở)
    elif action == STKAction.CLOSE:
        refresh_counts(doc.name)
        problem = close_blockers(doc)
        if problem:
            nthrow(problem[0], **problem[1])
    doc = _apply(doc, action)
    counts = refresh_counts(doc.name) if has_scan_lines(doc) else {}
    return {"name": doc.name, "workflow_state": doc.workflow_state, "docstatus": doc.docstatus,
            "counts": counts}


def _assert_scope_ok(doc) -> None:
    """BR-05-E3-03 — phạm vi phải có tài sản và không chồng phiên đang mở."""
    deps, cats = scope_of(doc)
    assets = [a.name for a in Repo.scope_assets(deps, cats)]
    if not assets:
        nthrow(MSG.IMM05_STK_SCOPE_EMPTY)
    overlap = []
    for i in range(0, len(assets), 1000):
        overlap += Repo.overlapping_open_assets(assets[i:i + 1000], doc.name)
        if len(overlap) >= _LIST_LIMIT:
            break
    if overlap:
        nthrow(MSG.IMM05_STK_SCOPE_OVERLAP, assets=_join(overlap))


# ═════════════════════════════════════════════════════════════════════════════
# Quét (S-06, S-07) — ghi song song, khoá dòng
# ═════════════════════════════════════════════════════════════════════════════


def normalize_code(code: str | None) -> str:
    """Token trần, URL nhãn ``…/a/<token>`` hoặc mã nhập tay (BR-05-E3-06)."""
    code = (code or "").strip()
    m = _QR_URL_RE.search(code.split("?", 1)[0])
    return m.group(1) if m else code


def _assert_open(doc, *, allow_reconciling: bool = True) -> None:
    state = doc.workflow_state or STKState.DRAFT
    ok = (STKState.IN_PROGRESS, STKState.RECONCILING) if allow_reconciling else (
        STKState.IN_PROGRESS,)
    if state not in ok:
        nthrow(MSG.IMM05_STK_NOT_OPEN, name=doc.name, state=state)


def scan_asset(stocktake: str, code: str, department: str | None = None,
               location: str | None = None, condition: str | None = None,
               method: str | None = None) -> dict:
    """S-06 — ghi nhận một thiết bị. Quét trùng cập nhật dòng cũ (không tạo dòng mới)."""
    rbac.require("stocktake.write")
    doc = _stocktake_or_404(stocktake, "write")
    _assert_open(doc)
    code = normalize_code(code)
    if not code:
        nthrow(MSG.IMM05_STK_CODE_REQUIRED)
    asset = Repo.find_asset(code)
    if not asset:
        return {"result": "not_found", "code": code, "can_record_surplus": 1}
    line_name = Repo.lock_line_for_asset(doc.name, asset)
    if not line_name:
        nthrow(MSG.IMM05_STK_ASSET_OUT_OF_SCOPE, asset=asset, name=doc.name)
    line = frappe.get_doc(DT_LINE, line_name)
    state = doc.workflow_state
    first_found = line.scan_status != ScanStatus.FOUND
    line.scan_status = ScanStatus.FOUND
    line.actual_department = department or line.actual_department or line.book_department
    line.actual_location = location or line.actual_location or (
        line.book_location if line.actual_department == line.book_department else None)
    if condition:
        line.actual_condition = condition
    line.scan_method = method if method in ("QR", "Nhập tay") else "QR"
    line.scanned_by = frappe.session.user
    line.scanned_at = now_datetime()
    line.scan_count = cint(line.scan_count) + 1
    if state == STKState.RECONCILING and first_found:
        line.resolution = None  # «Không tìm thấy» → Có: tính lại rồi gắn «Tìm thấy sau» dưới
    line.flags.ignore_permissions = True
    line.save()
    if state == STKState.RECONCILING and first_found and line.discrepancy_type == Discrepancy.NONE:
        line.db_set({"resolution_note": "Tìm thấy khi đối chiếu", "resolved_by":
                     frappe.session.user, "resolved_at": now_datetime()})
    if first_found:
        create_lifecycle_event(asset=asset, event_type="stocktake_found", root_doctype=DT_STK,
                               root_record=doc.name,
                               notes=(f"Kiểm kê «{doc.title}»: có tại "
                                      f"{line.actual_department or '—'} ({line.scan_method})"))
    return {"result": "found", "duplicate": 0 if first_found else 1,
            "line": _line_payload(line, names=True)}


def record_surplus(stocktake: str, payload: dict) -> dict:
    """S-07 — mã không thuộc tài sản nào ⇒ dòng «Thừa» kèm ảnh bắt buộc (BR-05-E3-10)."""
    rbac.require("stocktake.write")
    doc = _stocktake_or_404(stocktake, "write")
    _assert_open(doc)
    payload = payload or {}
    if not (payload.get("photo") and (payload.get("surplus_description") or "").strip()):
        nthrow(MSG.IMM05_STK_SURPLUS_PHOTO_REQUIRED)
    line = frappe.get_doc({
        "doctype": DT_LINE, "stocktake": doc.name, "scan_status": ScanStatus.SURPLUS,
        "actual_department": payload.get("department"), "actual_location": payload.get("location"),
        "actual_condition": payload.get("condition") or None, "photo": payload["photo"],
        "surplus_description": payload["surplus_description"].strip(),
        "surplus_serial": (payload.get("serial") or payload.get("code") or "").strip() or None,
        "scan_method": "Nhập tay" if payload.get("method") == "Nhập tay" else "QR",
        "scanned_by": frappe.session.user, "scanned_at": now_datetime(), "scan_count": 1,
    })
    line.insert(ignore_permissions=True)
    _audit("stocktake_surplus_recorded", DT_STK, doc.name,
           f"Dòng thừa: {line.surplus_description} (serial {line.surplus_serial or '—'})")
    return {"line": _line_payload(line, names=True)}


def mark_unchecked_missing(stocktake: str) -> dict:
    """S-08 — Hội đồng chuyển dòng «Chưa kiểm» thành «Không tìm thấy» (BR-05-E3-12)."""
    rbac.require("stocktake.submit")
    doc = _stocktake_or_404(stocktake, "write")
    if (doc.workflow_state or "") != STKState.RECONCILING:
        nthrow(MSG.IMM05_STK_ACTION_INVALID, action="Chuyển chưa kiểm thành không tìm thấy",
               state=doc.workflow_state or STKState.DRAFT)
    assets = Repo.mark_unchecked_missing(doc.name, frappe.session.user)
    for a in assets:
        create_lifecycle_event(asset=a, event_type="stocktake_missing", root_doctype=DT_STK,
                               root_record=doc.name,
                               notes=f"Kiểm kê «{doc.title}»: không tìm thấy (Hội đồng xác nhận)")
    if assets:
        _audit("stocktake_marked_missing", DT_STK, doc.name,
               f"Hội đồng xác nhận {len(assets)} thiết bị không tìm thấy: {_join(assets)}")
    return {"marked": len(assets), "counts": refresh_counts(doc.name)}


# ═════════════════════════════════════════════════════════════════════════════
# Xử lý chênh lệch (S-09, S-10) — BR-05-E3-14…20
# ═════════════════════════════════════════════════════════════════════════════


def _line_or_404(name: str):
    if not name or not frappe.db.exists(DT_LINE, name):
        nthrow(MSG.IMM05_STK_LINE_NOT_FOUND, name=name or "")
    return frappe.get_doc(DT_LINE, name)


def resolve_line(line: str, resolution: str, note: str | None = None,
                 payload: dict | None = None) -> dict:
    """S-09 — chọn hướng xử lý cho một dòng chênh lệch và sinh chứng từ tương ứng."""
    rbac.require("stocktake.write")
    Repo.lock_line(line)
    ln = _line_or_404(line)
    stk = _stocktake_or_404(ln.stocktake, "write")
    _assert_open(stk)
    payload = payload or {}
    note = (note or "").strip()
    disc = ln.discrepancy_type or Discrepancy.NONE
    if resolution not in ALLOWED_RESOLUTIONS.get(disc, ()):
        nthrow(MSG.IMM05_STK_RESOLUTION_INVALID, resolution=resolution or "", discrepancy=disc)
    if resolution in _NOTE_REQUIRED and not note:
        nthrow(MSG.IMM05_STK_RESOLUTION_NOTE_REQUIRED, resolution=resolution)
    ref_dt, ref = None, None
    if resolution == Resolution.UPDATE_LOCATION:
        ref_dt, ref = DT_TRANSFER, _create_internal_transfer(ln, stk, note)
    elif resolution == Resolution.LOSS_CASE:
        ref_dt, ref = DT_LOSS, create_loss_case_from_line(ln, stk)
    elif resolution == Resolution.RECORD_ASSET:
        ref_dt, ref = DT_ASSET, _record_surplus_asset(ln, payload)
    elif resolution == Resolution.UPDATE_CONDITION:
        ref_dt, ref = DT_ASSET, _apply_condition_status(ln, stk, note, payload.get("target_status"))
    elif resolution == Resolution.THIRD_PARTY and payload.get("placed_agreement"):
        ref_dt, ref = "IMM Placed Equipment Agreement", payload["placed_agreement"]
    values: dict[str, Any] = {"resolution": resolution, "resolution_note": note or None,
                              "resolution_ref_doctype": ref_dt, "resolution_ref": ref,
                              "resolved_by": frappe.session.user, "resolved_at": now_datetime()}
    if resolution == Resolution.FOUND_LATER:
        values.update({"scan_status": ScanStatus.FOUND, "scan_method": "Hội đồng xác nhận",
                       "actual_department": ln.actual_department or ln.book_department})
    ln.update(values)
    if resolution == Resolution.FOUND_LATER:
        # dòng chuyển Có ⇒ hết chênh lệch, giữ resolution làm vết (không qua validate).
        ln.db_set({**values, "discrepancy_type": Discrepancy.NONE, "condition_mismatch": 0})
        if ln.asset:
            create_lifecycle_event(asset=ln.asset, event_type="stocktake_found",
                                   root_doctype=DT_STK, root_record=stk.name,
                                   notes=f"Tìm thấy sau: {note}")
    else:
        ln.flags.ignore_permissions = True
        ln.save()
    _audit("stocktake_line_resolved", DT_STK, stk.name,
           f"{ln.asset or ln.surplus_description}: {disc} → {resolution}"
           + (f" ({ref})" if ref else "") + (f" — {note}" if note else ""), asset=ln.asset or "")
    return {"line": _line_payload(frappe.get_doc(DT_LINE, ln.name), names=True), "ref_doctype": ref_dt,
            "ref": ref}


def _apply_condition_status(ln, stk, note: str, requested: str | None = None) -> str:
    """«Cập nhật tình trạng» — đổi ``lifecycle_status`` của tài sản theo tình trạng thực tế.

    Đi qua ``transition_asset_status`` (state machine + khoá ngừng hoạt động + lifecycle event
    + audit). Gọi như thao tác tay trên tài sản (không ``root_doctype``) để khoá «Ngừng sử
    dụng» do kiểm kê đặt được gỡ bằng thao tác kích hoạt lại thông thường; phiên + dòng kiểm kê
    nằm trong lý do. Tài sản đã ở trạng thái phù hợp ⇒ không chuyển. Trả mã tài sản.
    """
    from assetcore.services.imm00 import (
        _LIFECYCLE_VI,
        InvalidAssetTransition,
        is_valid_asset_transition,
        transition_asset_status,
    )

    asset, cond = ln.asset, ln.actual_condition
    if not asset:
        nthrow(MSG.IMM05_STK_RESOLUTION_INVALID, resolution=Resolution.UPDATE_CONDITION,
               discrepancy=ln.discrepancy_type or Discrepancy.NONE)
    current = frappe.db.get_value(DT_ASSET, asset, "lifecycle_status") or ""
    if current in CONDITION_LIFECYCLE.get(cond or "", ()):
        return asset  # đã khớp (vd đã sửa tay sau khi quét) ⇒ chỉ ghi nhận
    target = condition_target_status(cond, requested)

    def _fail(reason: str) -> None:
        nthrow(MSG.IMM05_STK_CONDITION_STATUS_INVALID, asset=asset,
               from_status=_LIFECYCLE_VI.get(current, current or "—"),
               to_status=_LIFECYCLE_VI.get(target or requested or "", target or requested or "—"),
               reason=reason)

    if not target:
        _fail(f"trạng thái đích không phù hợp với tình trạng «{cond or '—'}»")
    if not is_valid_asset_transition(current, target):
        _fail("quy trình vòng đời không cho phép bước chuyển này")
    reason = (f"Kiểm kê {stk.name} (dòng {ln.name}): tình trạng thực tế «{cond}»"
              + (f" — {note}" if note else ""))
    try:
        transition_asset_status(asset, target, actor=frappe.session.user, reason=reason)
    except InvalidAssetTransition as e:
        _fail(str(e))
    return asset


def _create_internal_transfer(ln, stk, note: str) -> str:
    """BR-05-E3-15 — «Cập nhật vị trí» ⇒ phiếu Asset Transfer nội bộ (Pending Approval).

    Không gọi ``imm00.create_transfer_request`` vì hàm đó ``commit`` giữa chừng và đòi
    DocPerm Asset Transfer của người kiểm kê; phiếu vẫn đi đúng luồng duyệt của IMM-00.
    """
    from assetcore.services import imm00

    prev = frappe.db.get_value(DT_ASSET, ln.asset, ["location", "department", "custodian"],
                               as_dict=True) or {}
    doc = frappe.get_doc({
        "doctype": DT_TRANSFER, "asset": ln.asset, "transfer_date": nowdate(),
        "transfer_type": "Internal", "from_location": prev.get("location"),
        "from_department": prev.get("department"), "from_custodian": prev.get("custodian"),
        "to_location": ln.actual_location, "to_department": ln.actual_department,
        "reason": f"Cập nhật vị trí theo kiểm kê {stk.name} («{stk.title}»)",
        "notes": note or None, "status": "Pending Approval",
    })
    frappe.flags.in_stocktake_resolution = True
    try:
        doc.insert(ignore_permissions=True)
    finally:
        frappe.flags.in_stocktake_resolution = False
    try:
        imm00._notify_transfer_approvers(doc)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"E3 notify transfer {doc.name}")
    log_audit_event(asset=ln.asset, event_type="Transfer", ref_doctype=DT_TRANSFER,
                    ref_name=doc.name,
                    change_summary=f"Kiểm kê {stk.name}: yêu cầu luân chuyển đến {ln.actual_department}")
    return doc.name


def _record_surplus_asset(ln, payload: dict) -> str:
    """BR-05-E3-19 — ghi tăng thiết bị thừa: AC Asset Draft, nguồn «Phát hiện thừa…»."""
    category = payload.get("asset_category")
    name = (payload.get("asset_name") or ln.surplus_description or "").strip()[:140]
    if not category or not name:
        nthrow(MSG.IMM05_STK_SURPLUS_CATEGORY_REQUIRED)
    data: dict[str, Any] = {
        "doctype": DT_ASSET, "asset_name": name, "asset_category": category,
        "department": ln.actual_department or payload.get("department"),
        "location": ln.actual_location, "lifecycle_status": "Draft",
        "manufacturer_sn": ln.surplus_serial or payload.get("serial") or None,
        "gross_purchase_amount": flt(payload.get("gross_purchase_amount")) or None,
        "notes": f"Ghi tăng từ kiểm kê {ln.stocktake}: {ln.surplus_description}",
    }
    meta = frappe.get_meta(DT_ASSET)
    if meta.has_field("asset_origin"):
        data["asset_origin"] = ORIGIN_SURPLUS
    if payload.get("device_model") and meta.has_field("device_model"):
        data["device_model"] = payload["device_model"]
    doc = frappe.get_doc({k: v for k, v in data.items() if v not in (None, "")})
    doc.insert(ignore_permissions=True)
    _audit("stocktake_surplus_recorded", DT_STK, ln.stocktake,
           f"Ghi tăng tài sản {doc.name} ({name}) từ dòng thừa", asset=doc.name)
    return doc.name


def approve_line_adjustment(line: str) -> dict:
    """S-10 — kế toán duyệt điều chỉnh giá trị (BR-05-E3-20). Chỉ cờ + audit."""
    if not (set(frappe.get_roles()) & _ACCOUNTANT_ROLES):
        nthrow(MSG.IMM05_STK_ACCOUNTANT_ONLY)
    ln = _line_or_404(line)
    _stocktake_or_404(ln.stocktake)
    if ln.resolution not in _VALUE_ADJUSTMENTS or ln.accounting_approved:
        nthrow(MSG.IMM05_STK_ADJUSTMENT_NOT_APPLICABLE, name=ln.name)
    ln.db_set({"accounting_approved": 1, "accounting_approved_by": frappe.session.user,
               "accounting_approved_at": now_datetime()})
    _audit("stocktake_adjustment_approved", DT_STK, ln.stocktake,
           f"Kế toán duyệt điều chỉnh: {ln.asset or ln.surplus_description} — {ln.resolution}"
           f" (nguyên giá {flt(ln.book_value):,.0f})", asset=ln.asset or "")
    posting = _post_surplus_increase(ln)
    return {"line": _line_payload(frappe.get_doc(DT_LINE, ln.name), names=True), "posting": posting}


def _post_surplus_increase(ln) -> str | None:
    """P1-E5 — dòng thừa đã «Ghi tăng tài sản» được kế toán duyệt ⇒ hàng đợi bút toán ghi
    tăng (JE Draft do worker lập, kế toán soát). Best-effort: lỗi adapter không chặn duyệt."""
    if ln.resolution != Resolution.RECORD_ASSET or ln.resolution_ref_doctype != DT_ASSET \
            or not ln.resolution_ref:
        return None
    try:
        from assetcore.services.accounting import erpnext_adapter
        return erpnext_adapter.post_stocktake_surplus(ln.resolution_ref)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1-E5 surplus posting {ln.name}")
        return None


# ═════════════════════════════════════════════════════════════════════════════
# Đọc (S-01, S-02, S-05)
# ═════════════════════════════════════════════════════════════════════════════


def _can_read() -> bool:
    return rbac.can("stocktake.read")


def _require_read() -> None:
    if not _can_read():
        frappe.throw(frappe._("Không đủ quyền: stocktake.read"), frappe.PermissionError)


def list_stocktakes(filters: dict, page: int = 1, page_size: int = 20) -> dict:
    """S-01 — danh sách phiên (lọc trạng thái, loại, năm, tìm theo tên)."""
    _require_read()
    page, page_size = max(1, cint(page)), max(1, min(cint(page_size) or 20, 100))
    filters = filters or {}
    f: list = []
    if filters.get("status"):
        f.append([DT_STK, "workflow_state", "=", filters["status"]])
    if filters.get("stocktake_type"):
        f.append([DT_STK, "stocktake_type", "=", filters["stocktake_type"]])
    if filters.get("year"):
        y = cint(filters["year"])
        f.append([DT_STK, "reference_date", "between", [f"{y}-01-01", f"{y}-12-31"]])
    if filters.get("search"):
        f.append([DT_STK, "title", "like", f"%{filters['search']}%"])
    fields = ["name", "title", "stocktake_type", "reference_date", "start_date", "end_date",
              "workflow_state", "status", "book_count", "checked_count", "found_count",
              "missing_count", "surplus_count", "mislocated_count", "location_rate", "modified"]
    total = Repo.count_for_user(DT_STK, f)
    rows = Repo.list_for_user(DT_STK, f, fields=fields, start=(page - 1) * page_size,
                              page_len=page_size)
    items = [{**r, "status": r.workflow_state or r.status or STKState.DRAFT,
              "reference_date": _ds(r.reference_date), "start_date": _ds(r.start_date),
              "end_date": _ds(r.end_date)} for r in rows]
    return {"items": items, "pagination": {"page": page, "page_size": page_size, "total": total}}


def get_stocktake(name: str) -> dict:
    """S-02 — phiên + số tổng hợp + tiến độ theo khoa + thao tác được phép."""
    _require_read()
    doc = _stocktake_or_404(name)
    doc.check_permission("read")
    opened = has_scan_lines(doc)
    counts = refresh_counts(doc.name) if opened else {}
    if counts:
        doc.update(counts)
    data = doc.as_dict(no_default_fields=False)
    state = doc.workflow_state or STKState.DRAFT
    deps = Repo.names("AC Department", {r.department for r in doc.scope_departments},
                      "department_name")
    cats = Repo.names("AC Asset Category", {r.asset_category for r in doc.scope_categories},
                      "category_name")
    data["scope_departments"] = [{"department": r.department,
                                  "department_name": deps.get(r.department) or r.department}
                                 for r in doc.scope_departments]
    data["scope_categories"] = [{"asset_category": r.asset_category,
                                 "category_name": cats.get(r.asset_category) or r.asset_category}
                                for r in doc.scope_categories]
    data["status"] = state
    data["progress_by_department"] = Repo.progress_by_department(doc.name) if opened else []
    data["allowed_transitions"] = (_user_actions(STK_TRANSITIONS, state)
                                   if rbac.can("stocktake.submit") else [])
    is_open = state in OPEN_STATES
    can_write = rbac.can("stocktake.write")
    data["can_edit"] = 1 if state in (STKState.DRAFT, STKState.APPROVED) and can_write else 0
    data["can_scan"] = 1 if is_open and can_write else 0
    data["can_resolve"] = 1 if is_open and can_write else 0
    data["can_mark_missing"] = 1 if (state == STKState.RECONCILING
                                     and rbac.can("stocktake.submit")) else 0
    data["can_upload_minutes"] = 1 if state in (STKState.RECONCILING, STKState.CLOSED) and (
        can_write) else 0
    data["can_approve_adjustment"] = 1 if set(frappe.get_roles()) & _ACCOUNTANT_ROLES else 0
    blockers = close_blockers(doc) if state == STKState.RECONCILING else None
    if blockers:
        title, message, _entry = format_message(blockers[0], blockers[1])
        data["close_blocker"] = {"code": blockers[0], "title": title, "message": message}
    else:
        data["close_blocker"] = None
    return data


_LINE_FIELDS = ["name", "stocktake", "asset", "asset_name", "asset_code", "asset_category",
                "is_third_party", "book_department", "book_location", "book_lifecycle_status",
                "book_value", "book_accumulated_wear", "book_residual_value", "scan_status",
                "actual_department", "actual_location", "actual_condition", "scan_method",
                "scanned_by", "scanned_at", "scan_count", "photo", "surplus_description",
                "surplus_serial", "discrepancy_type", "condition_mismatch", "resolution",
                "resolution_ref_doctype", "resolution_ref", "resolution_note", "resolved_by",
                "resolved_at", "accounting_approved", "accounting_approved_by",
                "accounting_approved_at"]


def _line_payload(line, names: bool = False) -> dict:
    """Dòng kiểm kê cho client. ``names`` (trả MỘT dòng — quét/ghi thừa/xử lý): kèm tên khoa
    theo sổ/thực tế để màn quét không hiện mã «AC-DEPT-…» (C1); danh sách tự tra theo lô."""
    out = {k: line.get(k) for k in _LINE_FIELDS}
    if names:
        deps = Repo.names("AC Department", {line.get("book_department"),
                                            line.get("actual_department")}, "department_name")
        out["book_department_name"] = deps.get(line.get("book_department"))
        out["actual_department_name"] = deps.get(line.get("actual_department"))
    out["scanned_at"] = str(out["scanned_at"]) if out.get("scanned_at") else None
    out["resolved_at"] = str(out["resolved_at"]) if out.get("resolved_at") else None
    out["accounting_approved_at"] = (str(out["accounting_approved_at"])
                                     if out.get("accounting_approved_at") else None)
    out["allowed_resolutions"] = list(ALLOWED_RESOLUTIONS.get(out.get("discrepancy_type"), ()))
    return out


def list_lines(stocktake: str, filters: dict, page: int = 1, page_size: int = 50) -> dict:
    """S-05 — dòng kiểm kê phân trang (lọc kết quả, chênh lệch, khoa, chưa xử lý, tìm)."""
    _require_read()
    doc = _stocktake_or_404(stocktake)
    doc.check_permission("read")
    page, page_size = max(1, cint(page)), max(1, min(cint(page_size) or 50, 200))
    filters = filters or {}
    f: list = []
    for key in ("scan_status", "discrepancy_type"):
        if filters.get(key):
            f.append([DT_LINE, key, "=", filters[key]])
    if filters.get("department"):
        f.append([DT_LINE, "book_department", "=", filters["department"]])
    if cint(filters.get("discrepancy_only")):
        f.append([DT_LINE, "discrepancy_type", "!=", Discrepancy.NONE])
    if cint(filters.get("unresolved_only")):
        f.append([DT_LINE, "discrepancy_type", "!=", Discrepancy.NONE])
        f.append([DT_LINE, "resolution", "is", "not set"])
    if filters.get("search"):
        f.append([DT_LINE, "asset_name", "like", f"%{filters['search']}%"])
    total = Repo.count_lines(doc.name, f)
    rows = Repo.lines(doc.name, f, fields=_LINE_FIELDS, start=(page - 1) * page_size,
                      page_len=page_size)
    deps = Repo.names("AC Department", {r.book_department for r in rows}
                      | {r.actual_department for r in rows}, "department_name")
    items = []
    for r in rows:
        p = _line_payload(r)
        p["book_department_name"] = deps.get(r.book_department)
        p["actual_department_name"] = deps.get(r.actual_department)
        items.append(p)
    return {"items": items, "pagination": {"page": page, "page_size": page_size, "total": total}}


def location_rate_kpi() -> dict | None:
    """KPI dashboard — tỷ lệ định vị của phiên kiểm kê năm gần nhất đã đóng (BR-05-E3-25).

    Số tổng hợp, không lộ dòng tài sản ⇒ không kiểm quyền đọc phiên (dashboard đã gate
    theo persona). ``None`` khi chưa có phiên ``Định kỳ năm`` nào đóng.
    """
    rows = Repo.closed_annual_stocktakes()
    if not rows:
        return None
    r = rows[-1]
    return {"year": getdate(r.reference_date).year, "stocktake": r.name,
            "book_count": cint(r.book_count), "found_count": cint(r.found_count),
            "location_rate": flt(r.location_rate)}


def get_location_rate_trend() -> dict:
    """S-13 — KPI tỷ lệ định vị được theo năm (BR-05-E3-25, W-IMM25 §8)."""
    _require_read()
    out = []
    for r in Repo.closed_annual_stocktakes():
        out.append({"year": getdate(r.reference_date).year, "stocktake": r.name,
                    "title": r.title, "book_count": r.book_count, "found_count": r.found_count,
                    "missing_count": r.missing_count, "location_rate": flt(r.location_rate)})
    return {"items": out}


# ═════════════════════════════════════════════════════════════════════════════
# Biên bản + xuất chênh lệch (S-11, S-12) — mẫu theo chế độ kế toán (COO §11.5)
# ═════════════════════════════════════════════════════════════════════════════


def resolve_template(report_code: str, regime: str | None, on_date=None, *,
                     required: bool = True):
    """Mẫu hiệu lực cho chế độ kế toán; không có thì dùng mẫu «Tất cả».

    ``regime=None`` ⇒ lấy chế độ kế toán từ hồ sơ bệnh viện (BC-15 / công khai không có
    phiên riêng để đóng dấu chế độ); ``""`` = cố ý không có chế độ.
    """
    if regime is None:
        from assetcore.services.hospital_profile import get_hospital_profile

        regime = get_hospital_profile().get("accounting_regime") or ""
    for r in ((regime or "").strip(), REGIME_ALL):
        if not r:
            continue
        rec = legal_config.get_effective_record(
            DT_TEMPLATE, on_date, filters={"report_code": report_code, "applies_to_regime": r},
            fields=["report_name", "form_no", "version", "template_path", "applies_to_regime"])
        if rec:
            return rec
    if required:
        # Người dùng đọc TÊN báo cáo, không đọc mã cấu hình (BC15_PUBLIC_ASSET…).
        nthrow(MSG.IMM05_RPT_TEMPLATE_MISSING, report_code=_report_label(report_code),
               regime=regime or "chưa khai báo trong hồ sơ bệnh viện")
    return None


_REPORT_LABELS = {
    REPORT_MINUTES: "Biên bản kiểm kê",
    "BC15_PUBLIC_ASSET": "Báo cáo kê khai tài sản công (BC-15)",
    "PUBLIC_DISCLOSURE_FORMATION": "Công khai tình hình hình thành tài sản",
    "PUBLIC_DISCLOSURE_USAGE": "Công khai tình hình sử dụng tài sản",
    "PUBLIC_DISCLOSURE_DISPOSAL": "Công khai tình hình xử lý tài sản",
}


def _report_label(report_code: str) -> str:
    """Tên hiển thị của một mã báo cáo: tên đã khai ở biểu mẫu (bất kỳ phiên bản) ⇒ bảng
    tên dựng sẵn ⇒ «báo cáo này» (không bao giờ trả mã thô)."""
    return (frappe.db.get_value(DT_TEMPLATE, {"report_code": report_code}, "report_name")
            or _REPORT_LABELS.get(report_code) or "báo cáo này")


def template_columns(name: str) -> list[dict]:
    doc = frappe.get_doc(DT_TEMPLATE, name)
    return [{"key": c.column_key, "label": c.column_label, "source": c.source_field,
             "fmt": c.fmt} for c in doc.columns]


def minutes_rows(stocktake: str, department: str | None = None) -> list[dict]:
    """Dòng biên bản: số lượng/nguyên giá/hao mòn/còn lại theo sổ và thực tế + chênh lệch."""
    f = [[DT_LINE, "is_third_party", "=", 0]]
    if department:
        f.append([DT_LINE, "book_department", "=", department])
    rows = []
    for r in Repo.lines(stocktake, f, fields=_LINE_FIELDS, order_by="book_department asc, "
                        "asset_name asc"):
        on_book = 1 if r.asset and r.scan_status != ScanStatus.SURPLUS else 0
        present = 1 if r.scan_status in (ScanStatus.FOUND, ScanStatus.SURPLUS) else 0
        bv = flt(r.book_value) if on_book else 0
        brv = flt(r.book_residual_value) if on_book else 0
        av = flt(r.book_value) if present and on_book else 0
        arv = brv if present and on_book else 0
        rows.append({
            "asset_code": r.asset_code or r.asset or "", "asset_name": r.asset_name or (
                r.surplus_description or ""), "book_department": r.book_department or
            r.actual_department or "", "book_qty": on_book, "book_value": bv,
            "book_accumulated_wear": flt(r.book_accumulated_wear) if on_book else 0,
            "book_residual_value": brv, "actual_qty": present, "actual_value": av,
            "actual_residual_value": arv, "diff_qty": present - on_book, "diff_value": av - bv,
            "discrepancy_type": r.discrepancy_type, "resolution": r.resolution or "",
        })
    return rows


def get_minutes(stocktake: str, department: str | None = None) -> dict:
    """S-11 — biên bản kiểm kê (HTML) theo mẫu của chế độ kế toán bệnh viện."""
    _require_read()
    doc = _stocktake_or_404(stocktake)
    doc.check_permission("read")
    regime = doc.accounting_regime or (_require_profile().get("accounting_regime") or "")
    if doc.report_template:
        tpl = frappe.db.get_value(DT_TEMPLATE, doc.report_template,
                                  ["name", "report_name", "form_no", "version", "template_path",
                                   "applies_to_regime"], as_dict=True)
    else:
        tpl = resolve_template(REPORT_MINUTES, regime, doc.reference_date)
    rows = minutes_rows(doc.name, department)
    totals = {k: sum(flt(r[k]) for r in rows) for k in (
        "book_qty", "book_value", "book_accumulated_wear", "book_residual_value", "actual_qty",
        "actual_value", "actual_residual_value", "diff_qty", "diff_value")}
    third_party = Repo.count_lines(doc.name, [[DT_LINE, "is_third_party", "=", 1]])
    dep_name = (frappe.db.get_value("AC Department", department, "department_name")
                if department else None)
    ctx = {"doc": doc, "rows": rows, "totals": totals, "columns": template_columns(tpl.name),
           "template": tpl, "regime": regime, "department": dep_name or "Toàn viện",
           "committee": doc.committee, "third_party_count": third_party,
           "fmt_date": _fmt, "fmt_money": lambda v: f"{flt(v):,.0f}".replace(",", ".")}
    path = safe_template_path(tpl.template_path)
    html = frappe.get_jenv().get_template(path).render(ctx)
    return {"html": html, "template": {"name": tpl.name, "report_name": tpl.report_name,
                                       "form_no": tpl.form_no, "version": tpl.version},
            "regime": regime, "totals": totals, "row_count": len(rows)}


def export_discrepancies(stocktake: str) -> tuple[str, bytes]:
    """S-12 — .xlsx danh sách chênh lệch và hướng xử lý (COO §4.7)."""
    from frappe.utils.xlsxutils import make_xlsx

    _require_read()
    doc = _stocktake_or_404(stocktake)
    doc.check_permission("read")
    data = [["Mã tài sản", "Tên tài sản", "Khoa theo sổ", "Khoa thực tế", "Kết quả",
             "Loại chênh lệch", "Tình trạng thực tế", "Nguyên giá", "Giá trị còn lại",
             "Hướng xử lý", "Chứng từ xử lý", "Ghi chú", "Kế toán duyệt"]]
    rows = Repo.lines(doc.name, [[DT_LINE, "discrepancy_type", "!=", Discrepancy.NONE]],
                      fields=_LINE_FIELDS)
    deps = Repo.names("AC Department", {r.book_department for r in rows}
                      | {r.actual_department for r in rows}, "department_name")
    for r in rows:
        data.append([r.asset or "", r.asset_name or r.surplus_description or "",
                     deps.get(r.book_department) or r.book_department or "",
                     deps.get(r.actual_department) or r.actual_department or "", r.scan_status,
                     r.discrepancy_type, r.actual_condition or "", flt(r.book_value),
                     flt(r.book_residual_value), r.resolution or "", r.resolution_ref or "",
                     r.resolution_note or "", "Đã duyệt" if r.accounting_approved else ""])
    xlsx = make_xlsx(xlsx_safe(data), "Chenh lech")
    return f"chenh-lech-kiem-ke-{doc.name}.xlsx", xlsx.getvalue()


# ═════════════════════════════════════════════════════════════════════════════
# Cảnh báo điều chuyển trong phiên (BR-05-E3-05)
# ═════════════════════════════════════════════════════════════════════════════


def warn_transfer_during_stocktake(doc, method: str | None = None) -> None:
    """``Asset Transfer.validate`` — cảnh báo, KHÔNG chặn (COO §4.4 quy tắc 1)."""
    if not doc.is_new() or not doc.get("asset") or frappe.flags.in_stocktake_resolution:
        return
    open_ = Repo.open_stocktakes_for_asset(doc.asset)
    if open_:
        title, message, _entry = format_message(
            MSG.IMM05_STK_TRANSFER_WARNING, {"asset": doc.asset, "stocktakes": ", ".join(open_)})
        frappe.msgprint(message, title=title, indicator="orange", alert=True)


# ═════════════════════════════════════════════════════════════════════════════
# Hồ sơ tài sản bị mất (L-01…L-04) — BR-05-E3-17/22/23
# ═════════════════════════════════════════════════════════════════════════════


def validate_loss_case(doc) -> None:
    """Controller ``validate``: chụp giá trị sổ, hạn điều tra/ghi giảm, chống trùng."""
    if doc.is_new():
        from assetcore.services.hospital_profile import (
            get_hospital_profile,
            is_profile_complete,
        )

        if not is_profile_complete(get_hospital_profile()):
            nthrow_in_hook(MSG.IMM00_HOSPITAL_PROFILE_INCOMPLETE)
        other = Repo.open_loss_case(doc.asset)
        if other:
            nthrow_in_hook(MSG.IMM05_ALC_DUPLICATE, asset=doc.asset, other=other)
        a = frappe.db.get_value(DT_ASSET, doc.asset, ["asset_name", "department",
                                                      "gross_purchase_amount",
                                                      "accumulated_depreciation",
                                                      "current_book_value"], as_dict=True) or {}
        doc.asset_name = doc.asset_name or a.get("asset_name")
        doc.department = doc.department or a.get("department")
        if not doc.book_value:
            doc.book_value = flt(a.get("gross_purchase_amount"))
            doc.book_accumulated_wear = flt(a.get("accumulated_depreciation"))
            doc.book_residual_value = flt(a.get("current_book_value"))
    if doc.discovered_date:
        doc.investigation_deadline = add_days(
            doc.discovered_date, _param("STOCKTAKE_LOSS_INVESTIGATION_DAYS", doc.discovered_date,
                                        cast=int))
    if doc.decision_date:
        doc.writeoff_deadline = add_days(
            doc.decision_date, _param("STOCKTAKE_LOSS_WRITEOFF_DAYS", doc.decision_date, cast=int))
    doc.compensation_amount = doc.compensation_amount or sum(
        flt(r.liability_amount) for r in doc.get("responsible_persons") or []) or None


def before_decide_loss_case(doc) -> None:
    missing = _decision_missing(doc)
    if missing:
        nthrow_in_hook(MSG.IMM05_ALC_DECISION_REQUIRED, missing=", ".join(missing))


def _decision_missing(doc) -> list[str]:
    return [label for f, label in (("decision_no", "số quyết định"),
                                   ("decision_date", "ngày quyết định"),
                                   ("decision_file", "tệp quyết định")) if not doc.get(f)]


def on_loss_case_state_change(doc) -> None:
    """Audit + hệ quả của từng trạng thái (ghi giảm ⇒ Decommissioned lý do «Mất»)."""
    prev, cur = _prev_state(doc), doc.workflow_state or ALCState.DRAFT
    if not prev and cur == ALCState.DRAFT:
        _audit("loss_case_created", DT_LOSS, doc.name,
               f"Lập hồ sơ tài sản bị mất {doc.asset} — hạn điều tra {_fmt(doc.investigation_deadline)}",
               asset=doc.asset)
        return
    if prev == cur:
        return
    _audit_loss_transition(doc, prev, cur)
    if cur == ALCState.WRITTEN_OFF:
        _write_off_asset(doc)
    elif cur == ALCState.FOUND:
        _mark_source_found(doc)


def _audit_loss_transition(doc, prev: str | None, cur: str) -> None:
    """Audit chuyển trạng thái hồ sơ mất — event_type literal (guard audit options)."""
    s = f"Hồ sơ mất {doc.asset}: {prev} → {cur}"
    kw = {"asset": doc.asset, "from_status": prev, "to_status": cur}
    if prev == ALCState.SUBMITTED and cur == ALCState.INVESTIGATING:
        _audit("loss_case_returned", DT_LOSS, doc.name, s, **kw)
    elif cur == ALCState.INVESTIGATING:
        _audit("loss_case_investigating", DT_LOSS, doc.name, s, **kw)
    elif cur == ALCState.SUBMITTED:
        _audit("loss_case_submitted", DT_LOSS, doc.name, s, **kw)
    elif cur == ALCState.DECIDED:
        _audit("loss_case_decided", DT_LOSS, doc.name, s, **kw)
    elif cur == ALCState.WRITTEN_OFF:
        _audit("loss_case_written_off", DT_LOSS, doc.name, s, **kw)
    elif cur == ALCState.FOUND:
        _audit("loss_case_found", DT_LOSS, doc.name, s, **kw)


def is_loss_writeoff(asset: str, root_record: str | None) -> bool:
    """Nhánh cổng Decommissioned (imm14): hồ sơ mất của chính tài sản đã có quyết định."""
    if not root_record:
        return False
    return bool(frappe.db.exists(DT_LOSS, {"name": root_record, "asset": asset,
                                           "docstatus": 1}))


def _write_off_asset(doc) -> None:
    """BR-05-E3-22 — có quyết định ⇒ tài sản Decommissioned, lý do «Mất» (NĐ 186 Đ35)."""
    from assetcore.services.imm00 import transition_asset_status

    note = (f"{LOSS_REASON} — quyết định {doc.decision_no} ngày {_fmt(doc.decision_date)}, "
            f"hồ sơ {doc.name}")
    if frappe.db.get_value(DT_ASSET, doc.asset, "lifecycle_status") != "Decommissioned":
        transition_asset_status(doc.asset, "Decommissioned", reason=note,
                                root_doctype=DT_LOSS, root_record=doc.name)
    frappe.db.set_value(DT_ASSET, doc.asset, "out_of_service_reason", LOSS_REASON,
                        update_modified=False)
    _post_loss_writeoff_accounting(doc)
    if doc.writeoff_deadline and doc.book_writeoff_date and getdate(
            doc.book_writeoff_date) > getdate(doc.writeoff_deadline):
        _audit("loss_case_overdue", DT_LOSS, doc.name,
               f"Ghi giảm sổ ngày {_fmt(doc.book_writeoff_date)} quá hạn "
               f"{_fmt(doc.writeoff_deadline)} (NĐ 186/2025/NĐ-CP Đ35)", asset=doc.asset)


def _post_loss_writeoff_accounting(doc) -> str | None:
    """COO §11.2c — ghi giảm tài sản mất vào hàng đợi bút toán (JE Draft, kế toán duyệt).

    Adapter tắt / thiếu ánh xạ ⇒ dòng ``Skipped`` kèm lý do; lỗi adapter không chặn
    ghi giảm hồ sơ (ADR-IMM00-E5-03) — ghi Error Log.
    """
    from assetcore.services.accounting import erpnext_adapter

    try:
        return erpnext_adapter.post_stocktake_adjustment(doc.name)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1-E3 post_stocktake_adjustment {doc.name}")
        return None


def _mark_source_found(doc) -> None:
    """BR-05-E3-23 — tìm thấy ⇒ dòng nguồn (nếu phiên chưa đóng) thành «Tìm thấy sau»."""
    if not doc.source_line or not frappe.db.exists(DT_LINE, doc.source_line):
        return
    stk_state = frappe.db.get_value(DT_STK, doc.source_stocktake, "workflow_state")
    if stk_state not in OPEN_STATES:
        return
    frappe.db.set_value(DT_LINE, doc.source_line, {
        "scan_status": ScanStatus.FOUND, "discrepancy_type": Discrepancy.NONE,
        "resolution": Resolution.FOUND_LATER, "resolution_note": doc.found_note,
        "resolved_by": frappe.session.user, "resolved_at": now_datetime()})


def create_loss_case_from_line(ln, stk) -> str:
    """BR-05-E3-17 — hồ sơ Draft, hạn điều tra +30 ngày; tài sản KHÔNG bị ghi giảm."""
    doc = frappe.get_doc({
        "doctype": DT_LOSS, "asset": ln.asset, "department": ln.book_department,
        "source_stocktake": stk.name, "source_line": ln.name, "discovered_date": nowdate(),
        "book_value": ln.book_value, "book_accumulated_wear": ln.book_accumulated_wear,
        "book_residual_value": ln.book_residual_value,
    })
    doc.insert(ignore_permissions=True)
    return doc.name


def _loss_or_404(name: str):
    if not name or not frappe.db.exists(DT_LOSS, name):
        nthrow(MSG.IMM05_ALC_NOT_FOUND, name=name or "")
    return frappe.get_doc(DT_LOSS, name)


_LOSS_EDITABLE = ("cause", "compensation_amount", "proposal_form_file", "authority_level",
                  "decision_no", "decision_date", "decision_file", "found_note")
_LOSS_EDITABLE_SUBMITTED = ("book_writeoff_date", "decision_file")


def update_loss_case(name: str, payload: dict) -> dict:
    """L-03 — cập nhật hồ sơ (sau quyết định chỉ còn ngày ghi giảm sổ)."""
    doc = _loss_or_404(name)
    doc.check_permission("write")
    payload = payload or {}
    if doc.docstatus == 1:
        vals = {k: payload.get(k) or None for k in _LOSS_EDITABLE_SUBMITTED if k in payload}
        for k, v in vals.items():
            doc.set(k, v)
        doc.save()
        return {"name": doc.name, "workflow_state": doc.workflow_state}
    for k in _LOSS_EDITABLE:
        if k in payload:
            doc.set(k, payload.get(k) or None)
    if "responsible_persons" in payload:
        doc.set("responsible_persons", [
            {k: p.get(k) for k in ("person_name", "user", "position", "liability_amount")}
            for p in payload.get("responsible_persons") or [] if p.get("person_name")])
    doc.save()
    return {"name": doc.name, "workflow_state": doc.workflow_state}


def transition_loss_case(name: str, action: str) -> dict:
    """L-04 — chuyển trạng thái hồ sơ mất (điều kiện BR-05-E3-22/23)."""
    doc = _loss_or_404(name)
    doc.check_permission("read")
    state = doc.workflow_state or ALCState.DRAFT
    if action not in {a for a, _n, _r in ALC_TRANSITIONS.get(state, [])}:
        nthrow(MSG.IMM05_ALC_ACTION_INVALID, action=action or "", state=state)
    if action == ALCAction.SUBMIT:
        missing = [label for f, label in (("cause", "nguyên nhân"),
                                          ("proposal_form_file", "văn bản đề nghị xử lý"),
                                          ("authority_level", "cấp có thẩm quyền quyết định"))
                   if not doc.get(f)]
        if not doc.get("responsible_persons"):
            missing.append("người chịu trách nhiệm")
        if missing:
            nthrow(MSG.IMM05_ALC_SUBMIT_INCOMPLETE, missing=", ".join(missing))
    elif action == ALCAction.DECIDE:
        missing = _decision_missing(doc)
        if missing:
            nthrow(MSG.IMM05_ALC_DECISION_REQUIRED, missing=", ".join(missing))
    elif action == ALCAction.WRITE_OFF:
        if not doc.book_writeoff_date or getdate(doc.book_writeoff_date) < getdate(
                doc.decision_date):
            nthrow(MSG.IMM05_ALC_WRITEOFF_DATE_INVALID, decision_date=_fmt(doc.decision_date))
    elif action == ALCAction.FOUND:
        if not (doc.found_note or "").strip():
            nthrow(MSG.IMM05_ALC_FOUND_NOTE_REQUIRED)
    doc = _apply(doc, action)
    return {"name": doc.name, "workflow_state": doc.workflow_state, "docstatus": doc.docstatus}


def get_loss_case(name: str) -> dict:
    """L-02 — hồ sơ + thao tác được phép + số ngày còn lại."""
    doc = _loss_or_404(name)
    doc.check_permission("read")
    data = doc.as_dict(no_default_fields=False)
    state = doc.workflow_state or ALCState.DRAFT
    data["status"] = state
    data["allowed_transitions"] = _user_actions(ALC_TRANSITIONS, state)
    data["can_edit"] = 1 if doc.has_permission("write") and state not in (
        ALCState.WRITTEN_OFF, ALCState.FOUND) else 0
    data["days_to_deadline"] = (date_diff(doc.investigation_deadline, nowdate())
                                if doc.investigation_deadline and state in ALCState.PENDING
                                else None)
    data["department_name"] = frappe.db.get_value("AC Department", doc.department,
                                                  "department_name") if doc.department else None
    data["stocktake_title"] = frappe.db.get_value(DT_STK, doc.source_stocktake,
                                                  "title") if doc.source_stocktake else None
    return data


def list_loss_cases(filters: dict, page: int = 1, page_size: int = 20) -> dict:
    """L-01 — danh sách hồ sơ mất (lọc trạng thái, khoa, quá hạn)."""
    if not frappe.has_permission(DT_LOSS, "read"):
        frappe.throw(frappe._("Không đủ quyền đọc hồ sơ tài sản bị mất"), frappe.PermissionError)
    page, page_size = max(1, cint(page)), max(1, min(cint(page_size) or 20, 100))
    filters = filters or {}
    f: list = []
    if filters.get("status"):
        f.append([DT_LOSS, "workflow_state", "=", filters["status"]])
    if filters.get("department"):
        f.append([DT_LOSS, "department", "=", filters["department"]])
    if filters.get("stocktake"):
        f.append([DT_LOSS, "source_stocktake", "=", filters["stocktake"]])
    if cint(filters.get("overdue")):
        f.append([DT_LOSS, "workflow_state", "in", list(ALCState.PENDING)])
        f.append([DT_LOSS, "investigation_deadline", "<", nowdate()])
    if filters.get("search"):
        f.append([DT_LOSS, "asset_name", "like", f"%{filters['search']}%"])
    fields = ["name", "asset", "asset_name", "department", "source_stocktake",
              "discovered_date", "investigation_deadline", "workflow_state", "status",
              "book_value", "decision_no", "modified"]
    total = Repo.count_for_user(DT_LOSS, f)
    rows = Repo.list_for_user(DT_LOSS, f, fields=fields, start=(page - 1) * page_size,
                              page_len=page_size)
    deps = Repo.names("AC Department", {r.department for r in rows}, "department_name")
    today = getdate(nowdate())
    items = [{**r, "status": r.workflow_state or r.status or ALCState.DRAFT,
              "department_name": deps.get(r.department),
              "discovered_date": _ds(r.discovered_date),
              "investigation_deadline": _ds(r.investigation_deadline),
              "days_to_deadline": (date_diff(r.investigation_deadline, today)
                                   if r.investigation_deadline and r.workflow_state in
                                   ALCState.PENDING else None)} for r in rows]
    return {"items": items, "pagination": {"page": page, "page_size": page_size, "total": total}}


# ═════════════════════════════════════════════════════════════════════════════
# Job ngày (BR-05-E3-24)
# ═════════════════════════════════════════════════════════════════════════════


def _notify(users: list[str], subject: str, message: str, doc) -> None:
    try:
        from assetcore.services import notifications

        if users:
            notifications._dispatch(sorted(set(users)), subject, message, doc)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"E3 notify {subject[:60]}")


def _role_users(role: str) -> list[str]:
    from assetcore.services.shared.ac_users import ac_user_names

    return sorted(ac_user_names(role=role))


def daily_stocktake_jobs(on_date=None) -> dict:
    """Nhắc kiểm kê năm, tiến độ theo khoa, mốc hạn hồ sơ mất."""
    today = getdate(on_date or nowdate())
    out = {"annual_reminder": 0, "progress": 0, "loss_reminders": 0}
    try:
        mark = getdate(_param("STOCKTAKE_ANNUAL_REMINDER_DATE", today))
        if (today.month, today.day) == (mark.month, mark.day) and not Repo.annual_exists(
                today.year):
            _notify(_role_users("Stocktake Manager"), f"Lập phiên kiểm kê thiết bị năm {today.year}",
                    (f"Đến kỳ lập kế hoạch kiểm kê thiết bị năm {today.year} (TT 141/2025/TT-BTC "
                     "Đ5). Chưa có phiên «Định kỳ năm» nào."), None)
            out["annual_reminder"] = 1
    except Exception:
        frappe.log_error(frappe.get_traceback(), "E3 annual reminder")
    for name in frappe.get_all(DT_STK, filters={"workflow_state": STKState.IN_PROGRESS},
                               pluck="name"):
        doc = frappe.get_doc(DT_STK, name)
        prog = Repo.progress_by_department(name)
        lines = [f"- {p.department_name or p.department or 'Chưa gán khoa'}: "
                 f"{int(p.checked or 0)}/{int(p.total or 0)}" for p in prog]
        users = [r.user for r in doc.committee if r.user] or _role_users("Stocktake Manager")
        _notify(users, f"Tiến độ kiểm kê «{doc.title}» ngày {_fmt(today)}",
                "Đã kiểm / tổng số theo khoa:\n" + "\n".join(lines), doc)
        out["progress"] += 1
    try:
        marks = _param("STOCKTAKE_LOSS_REMINDER_DAYS", today)
        marks = sorted({int(m) for m in (marks if isinstance(marks, list) else [marks])})
    except Exception:
        marks = []
    for c in Repo.loss_cases_pending():
        if not c.discovered_date:
            continue
        age = date_diff(today, c.discovered_date)
        due = [m for m in marks if age >= m and m > cint(c.last_reminder_mark)]
        if not due:
            continue
        m = max(due)
        frappe.db.set_value(DT_LOSS, c.name, "last_reminder_mark", m, update_modified=False)
        overdue = age >= (marks[-1] if marks else 30)
        _notify(_role_users("Stocktake Manager"),
                f"{'Quá hạn' if overdue else 'Nhắc hạn'} hồ sơ tài sản bị mất {c.asset}",
                (f"Hồ sơ {c.name} ({c.asset_name}) đã {age} ngày kể từ khi phát hiện; hạn xác "
                 f"định nguyên nhân, trách nhiệm là {_fmt(c.investigation_deadline)} "
                 "(NĐ 186/2025/NĐ-CP Đ35)."), frappe.get_doc(DT_LOSS, c.name))
        if overdue:
            _audit("loss_case_overdue", DT_LOSS, c.name, f"Quá hạn điều tra ({age} ngày)",
                   asset=c.asset)
        out["loss_reminders"] += 1
    out["writeoff_reminders"] = remind_writeoff_deadlines(today)
    return out


def remind_writeoff_deadlines(on_date=None) -> int:
    """Nhắc TRƯỚC hạn ghi giảm sổ tài sản mất (NĐ 186/2025 Đ35) — hồ sơ đã có quyết định.

    Mốc = số ngày kể từ ``decision_date`` (``STOCKTAKE_LOSS_WRITEOFF_REMINDER_DAYS``), mỗi mốc
    nhắc một lần (``writeoff_reminder_mark``). Mốc cuối ≥ hạn ⇒ «Quá hạn» + audit.
    """
    today = getdate(on_date or nowdate())
    try:
        marks = _param("STOCKTAKE_LOSS_WRITEOFF_REMINDER_DAYS", today)
        marks = sorted({int(m) for m in (marks if isinstance(marks, list) else [marks])
                        if int(m) > 0})
    except Exception:
        marks = []
    if not marks:
        return 0
    sent = 0
    users = sorted(set(_role_users("Asset Accountant")) | set(_role_users("Stocktake Manager")))
    for c in Repo.loss_cases_awaiting_writeoff():
        if not c.decision_date:
            continue
        age = date_diff(today, c.decision_date)
        due = [m for m in marks if age >= m and m > cint(c.writeoff_reminder_mark)]
        if not due:
            continue
        m = max(due)
        frappe.db.set_value(DT_LOSS, c.name, "writeoff_reminder_mark", m, update_modified=False)
        deadline = c.writeoff_deadline
        overdue = bool(deadline) and today > getdate(deadline)
        left = date_diff(deadline, today) if deadline else None
        when = ("đã quá hạn" if overdue else
                f"còn {left} ngày" if left is not None else "chưa tính được hạn")
        _notify(users,
                f"{'Quá hạn' if overdue else 'Nhắc hạn'} ghi giảm tài sản mất {c.asset}",
                (f"Hồ sơ {c.name} ({c.asset_name}) đã có quyết định {c.decision_no or ''} ngày "
                 f"{_fmt(c.decision_date)}; hạn ghi giảm sổ kế toán là {_fmt(deadline)} ({when}, "
                 "NĐ 186/2025/NĐ-CP Đ35)."), frappe.get_doc(DT_LOSS, c.name))
        if overdue:
            _audit("loss_case_overdue", DT_LOSS, c.name,
                   f"Quá hạn ghi giảm sổ ({_fmt(deadline)})", asset=c.asset)
        sent += 1
    return sent


# ═════════════════════════════════════════════════════════════════════════════
# Biểu mẫu báo cáo (R-03)
# ═════════════════════════════════════════════════════════════════════════════


def list_report_templates(report_code: str | None = None) -> dict:
    """R-03 — các phiên bản biểu mẫu, đánh dấu bản đang hiệu lực hôm nay."""
    if not frappe.has_permission(DT_TEMPLATE, "read"):
        frappe.throw(frappe._("Không đủ quyền đọc biểu mẫu báo cáo"), frappe.PermissionError)
    filters = {"report_code": report_code} if report_code else {}
    rows = frappe.get_list(DT_TEMPLATE, filters=filters, fields=[
        "name", "report_code", "report_name", "form_no", "version", "applies_to_regime",
        "legal_reference", "effective_from", "effective_to"], order_by="report_code asc, "
        "effective_from desc", limit_page_length=0)
    today = getdate(nowdate())
    for r in rows:
        r["is_effective"] = 1 if legal_config.is_effective(r, today) else 0
        r["effective_from"] = _ds(r.effective_from)
        r["effective_to"] = _ds(r.effective_to)
    return {"items": rows}
