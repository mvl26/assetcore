# Copyright (c) 2026, AssetCore Team
"""IMM-01 §P1-E5 — Tiêu chuẩn, định mức máy móc thiết bị chuyên dùng (TT 10/2026/TT-BYT).

Tier 2 (service). Tách khỏi ``services/imm01.py`` để giữ file nhỏ (04 §P1-E5.4).

Phạm vi:
  * ``IMM Equipment Type`` (chủng loại) + resolver chủng loại của model/category/tài sản
    (ADR-IMM01-E5-01: ``IMM Device Model.equipment_type`` ưu tiên, nếu field chưa có
    hoặc trống thì ``AC Asset Category.default_equipment_type``).
  * ``IMM Equipment Norm`` (quyết định định mức, workflow ``IMM-01 Equipment Norm
    Workflow``): BR-01-12, 20…24.
  * Đối chiếu định mức trên ``IMM Needs Request``: BR-01-13…19 + cổng G06.
  * Job ngày ``expire_norms`` / ``remind_norm_expiry`` (BR-01-22).
  * Báo cáo "Tiêu chuẩn định mức và hiện trạng" (COO §6.7).

Mọi chuyển trạng thái định mức ghi ``IMM Audit Trail`` (asset="") — KHÔNG sinh
``Asset Lifecycle Event`` vì định mức không gắn một tài sản (BR-01-23).
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import frappe
from frappe.utils import add_days, add_years, cint, flt, getdate, now_datetime, nowdate

from assetcore.repositories.norm_repo import (
    DT_LINE, DT_NORM, DT_NR, DT_TYPE, NormRepo, has_field,
)
from assetcore.services import hospital_profile
from assetcore.services.shared import legal_config
from assetcore.utils.lifecycle import log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, render

# ─── Hằng số ──────────────────────────────────────────────────────────────────

WORKFLOW_NAME = "IMM-01 Equipment Norm Workflow"
LEGAL_REFERENCE_DEFAULT = "TT 10/2026/TT-BYT"
MAX_LINES = 500
#: ``AC Asset.ownership`` (E6b) — chỉ thiết bị bệnh viện sở hữu tính vào định mức
#: (thiết bị đặt, mượn, thuê KHÔNG tính; tài trợ VẪN tính — Q5).
OWNERSHIP_HOSPITAL = "Sở hữu của bệnh viện"
#: Loại đề xuất áp định mức (BR-01-17: "NR loại mua mới/thay thế").
NORM_REQUEST_TYPES = ("New", "Replacement")
NR_FINAL_APPROVAL_STATE = "Approved"


class NormState:
    """``IMM Equipment Norm.workflow_state`` — khớp ``imm_01_norm_workflow.json``."""

    DRAFT = "Draft"
    PENDING = "Pending Approval"
    ISSUED = "Issued"
    PUBLISHED = "Published"
    SUPERSEDED = "Superseded"
    EXPIRED = "Expired"
    EFFECTIVE = (ISSUED, PUBLISHED)
    ALL = (DRAFT, PENDING, ISSUED, PUBLISHED, SUPERSEDED, EXPIRED)


class NormAction:
    """Nhãn action — khớp byte-by-byte workflow JSON (LL-BE-4)."""

    SUBMIT = "Gửi duyệt"
    RETURN = "Trả lại"
    ISSUE = "Ban hành"
    PUBLISH = "Công khai"
    SUPERSEDE = "Thay thế"
    EXPIRE = "Hết hiệu lực"
    USER_ACTIONS = (SUBMIT, RETURN, ISSUE, PUBLISH)
    SYSTEM_ACTIONS = (SUPERSEDE, EXPIRE)


_ADMIN = frozenset({"AssetCore Super Admin", "System Manager"})

#: SSoT next-action (state → [(action, next_state, roles)]) — đối soát với workflow JSON
#: bằng test (completeness + exact). Dùng cho ``allowed_transitions`` server-driven.
NORM_TRANSITIONS: dict[str, list[tuple[str, str, frozenset]]] = {
    NormState.DRAFT: [(NormAction.SUBMIT, NormState.PENDING,
                       frozenset({"Norm User", "Norm Manager"}) | _ADMIN)],
    NormState.PENDING: [(NormAction.RETURN, NormState.DRAFT, frozenset({"Norm Manager"}) | _ADMIN),
                        (NormAction.ISSUE, NormState.ISSUED, frozenset({"Norm Manager"}) | _ADMIN)],
    NormState.ISSUED: [(NormAction.PUBLISH, NormState.PUBLISHED, frozenset({"Norm Manager"}) | _ADMIN),
                       (NormAction.SUPERSEDE, NormState.SUPERSEDED, _ADMIN),
                       (NormAction.EXPIRE, NormState.EXPIRED, _ADMIN)],
    NormState.PUBLISHED: [(NormAction.SUPERSEDE, NormState.SUPERSEDED, _ADMIN),
                          (NormAction.EXPIRE, NormState.EXPIRED, _ADMIN)],
}

# ═════════════════════════════════════════════════════════════════════════════
# Chủng loại
# ═════════════════════════════════════════════════════════════════════════════

def validate_equipment_type(doc) -> None:
    """``validate`` ``IMM Equipment Type``: chuẩn hoá mã, chặn vòng nhóm cha."""
    doc.type_code = (doc.type_code or "").strip()
    doc.type_name = (doc.type_name or "").strip()
    seen = {doc.type_code}
    parent = doc.parent_type
    while parent:
        if parent in seen:
            nthrow(MSG.IMM01_EQUIPMENT_TYPE_CYCLE, type_code=doc.type_code)
        seen.add(parent)
        parent = frappe.db.get_value(DT_TYPE, parent, "parent_type")


def resolve_equipment_type(device_model: str | None = None,
                           asset_category: str | None = None) -> str | None:
    """Chủng loại định mức theo ADR-IMM01-E5-01: model trước, category dự phòng.

    Khi ``IMM Device Model.equipment_type`` chưa tồn tại (E1 chưa thêm field) thì chỉ
    dùng category — sau khi thêm field model, thứ tự ưu tiên tự có hiệu lực.
    """
    if device_model:
        mt = NormRepo.model_types([device_model]).get(device_model)
        if mt:
            return mt
        if not asset_category:
            asset_category = NormRepo.model_categories([device_model]).get(device_model)
    if asset_category:
        return NormRepo.category_types([asset_category]).get(asset_category)
    return None


def _resolve_many(pairs: list[tuple[str | None, str | None]]) -> list[str | None]:
    """Resolver theo lô cho danh sách (device_model, asset_category)."""
    models = [m for m, _c in pairs if m]
    mt = NormRepo.model_types(models)
    mc = NormRepo.model_categories(models)
    cats = [c for _m, c in pairs if c] + list(mc.values())
    ct = NormRepo.category_types(cats)
    out = []
    for m, c in pairs:
        t = mt.get(m) if m else None
        if not t:
            t = ct.get(c or (mc.get(m) if m else None) or "")
        out.append(t)
    return out


# ═════════════════════════════════════════════════════════════════════════════
# Đếm hiện có / đang mua (BR-01-13, BR-01-14)
# ═════════════════════════════════════════════════════════════════════════════

def count_current(equipment_type: str, department: str | None = None) -> int:
    """BR-01-13 — tài sản chủng loại ``equipment_type`` (khoa hoặc toàn viện), chưa
    thanh lý, bệnh viện sở hữu (bỏ thiết bị đặt/mượn/thuê; tài trợ vẫn tính)."""
    cats = NormRepo.categories_of_type(equipment_type)
    models = NormRepo.models_of_type(equipment_type)
    assets = NormRepo.candidate_assets(cats, models, department)
    types = _resolve_many([(a.device_model, a.asset_category) for a in assets])
    n = 0
    for a, t in zip(assets, types):
        if t != equipment_type:
            continue
        own = a.get("ownership")
        if own and own != OWNERSHIP_HOSPITAL:
            continue
        n += 1
    return n


def count_in_procurement(equipment_type: str, department: str | None = None, *,
                         exclude_nr: str | None = None) -> int:
    """BR-01-14 / OQ-E5-04 — (a) số lượng trên Decision đã submit chưa nghiệm thu đủ +
    (b) NR đã duyệt chưa vào Decision nào. Không tính chính ``exclude_nr``."""
    total = 0
    decisions = NormRepo.submitted_decisions()
    if decisions:
        names = [d.name for d in decisions]
        items = NormRepo.decision_items(names)
        specs = NormRepo.specs([d.spec_ref for d in decisions])
        nr_dept = NormRepo.nr_departments([s.source_needs_request for s in specs.values()])
        minted = NormRepo.minted_assets_by_decision(names)
        by_pd: dict[str, list[tuple[str | None, str | None, int]]] = {}
        for it in items:
            by_pd.setdefault(it.parent, []).append((it.device_model, None, cint(it.quantity)))
        for d in decisions:
            spec = specs.get(d.spec_ref) or {}
            if department:
                dept = nr_dept.get(spec.get("source_needs_request")) if spec else None
                if dept != department:
                    continue
            rows = by_pd.get(d.name) or [(spec.get("device_model_ref"), spec.get("device_category"),
                                          cint(d.quantity or spec.get("quantity")))]
            row_types = _resolve_many([(m, c) for m, c, _q in rows])
            qty = sum(q for (_m, _c, q), t in zip(rows, row_types) if t == equipment_type)
            if not qty:
                continue
            got = minted.get(d.name) or []
            got_types = _resolve_many([(a.device_model, a.asset_category) for a in got])
            done = sum(1 for t in got_types if t == equipment_type)
            total += max(0, qty - done)
    in_decision = NormRepo.nrs_in_decisions()
    for nr in NormRepo.approved_nrs(equipment_type, department, exclude_nr):
        if nr.name not in in_decision:
            total += cint(nr.quantity)
    return total


# ═════════════════════════════════════════════════════════════════════════════
# Dòng định mức hiệu lực + đánh giá (BR-01-15…18)
# ═════════════════════════════════════════════════════════════════════════════

def get_effective_norm_lines(equipment_type: str, department: str | None = None,
                             on_date: Any = None) -> list[dict]:
    """Dòng khoa (nếu có ``department``) + dòng toàn viện còn hiệu lực (BR-01-12, 18).

    Mỗi phạm vi lấy dòng của bản mới nhất (``valid_from`` lớn nhất) — BR-01-21 đảm bảo
    bản cũ đã ``Superseded`` nên thường chỉ còn một dòng mỗi phạm vi.
    """
    d = getdate(on_date or nowdate())
    rows = NormRepo.effective_lines(equipment_type, department, d, NormState.EFFECTIVE)
    out: dict[str, dict] = {}
    for r in rows:
        scope = "department" if r.department else "hospital"
        out.setdefault(scope, {**r, "scope": scope})
    return [out[s] for s in ("department", "hospital") if s in out]


def evaluate(equipment_type: str | None, department: str | None, quantity: int, *,
             exclude_nr: str | None = None, on_date: Any = None,
             check_enabled: bool | None = None) -> dict:
    """Đánh giá định mức cho (chủng loại, khoa, số lượng đề xuất) — KHÔNG ghi gì.

    Trả ``NormEvaluation`` (05 §P1-E5): ``norm_ref, norm_line, norm_max_qty, current_qty,
    in_procurement_qty, remaining_norm, exceeds_norm, message, scope`` + ``has_norm``,
    ``check_enabled``, ``max_unit_price``, ``equipment_type``, ``lines`` (từng phạm vi).
    """
    enabled = hospital_profile.norm_check_enabled() if check_enabled is None else check_enabled
    qty = max(0, cint(quantity))
    base = {
        "equipment_type": equipment_type, "norm_ref": None, "norm_line": None,
        "norm_max_qty": None, "current_qty": 0, "in_procurement_qty": 0,
        "remaining_norm": None, "exceeds_norm": 0, "message": None, "message_code": None,
        "scope": None, "has_norm": False, "check_enabled": bool(enabled),
        "max_unit_price": None, "lines": [],
    }
    if not equipment_type:
        return base
    lines = get_effective_norm_lines(equipment_type, department, on_date)
    if not lines:
        code = MSG.IMM01_NORM_MISSING if enabled else MSG.IMM01_NORM_MISSING_WARNING
        base.update(message=render(code, equipment_type=equipment_type)[1], message_code=code)
        return base
    evaluated = []
    for ln in lines:
        dept = ln["department"] or None
        cur = count_current(equipment_type, dept)
        inproc = count_in_procurement(equipment_type, dept, exclude_nr=exclude_nr)
        mx = cint(ln["max_quantity"])
        evaluated.append({
            "scope": ln["scope"], "norm_ref": ln["norm_ref"], "norm_line": ln["norm_line"],
            "decision_no": ln["decision_no"], "department": dept,
            "norm_max_qty": mx, "current_qty": cur, "in_procurement_qty": inproc,
            "remaining_norm": mx - cur - inproc,
            "exceeds_norm": 1 if cur + inproc + qty > mx else 0,
            "max_unit_price": flt(ln["max_unit_price"]) or None,
        })
    # BR-01-18: dòng chặt hơn (còn lại ít hơn) là dòng áp dụng; vượt dòng nào cũng vượt.
    chosen = min(evaluated, key=lambda e: (e["remaining_norm"] - qty, e["scope"] != "department"))
    exceeds = 1 if any(e["exceeds_norm"] for e in evaluated) else 0
    base.update({k: chosen[k] for k in ("norm_ref", "norm_line", "norm_max_qty", "current_qty",
                                        "in_procurement_qty", "remaining_norm", "scope",
                                        "max_unit_price")})
    base.update(exceeds_norm=exceeds, has_norm=True, lines=evaluated)
    if exceeds:
        code = MSG.IMM01_NORM_EXCEEDED if enabled else MSG.IMM01_NORM_EXCEEDED_WARNING
        base.update(message_code=code, message=render(
            code, norm_max_qty=chosen["norm_max_qty"], current_qty=chosen["current_qty"],
            in_procurement_qty=chosen["in_procurement_qty"], quantity=qty)[1])
    return base


# ═════════════════════════════════════════════════════════════════════════════
# Needs Request — BR-01-13…19, cổng G06 (BR-01-16)
# ═════════════════════════════════════════════════════════════════════════════

_NR_NORM_FIELDS = ("norm_ref", "norm_line", "norm_max_qty", "current_qty",
                   "in_procurement_qty", "remaining_norm", "exceeds_norm")


def _nr_has_norm_fields(doc) -> bool:
    return doc.meta.has_field("equipment_type")


def _resolve_nr_type(doc) -> str | None:
    if doc.get("equipment_type"):
        return doc.equipment_type
    return resolve_equipment_type(doc.get("device_model_ref"), doc.get("device_category"))


def evaluate_norm(doc) -> dict:
    """Điền các trường Read Only định mức trên NR (``doc``) và trả kết quả đánh giá."""
    if not _nr_has_norm_fields(doc):
        return evaluate(None, None, 0)
    etype = _resolve_nr_type(doc)
    if etype and not doc.get("equipment_type"):
        doc.equipment_type = etype
    res = evaluate(etype, doc.get("requesting_department"), doc.get("quantity"),
                   exclude_nr=None if doc.is_new() else doc.name)
    prev = cint(doc.get("exceeds_norm"))
    doc.norm_ref = res["norm_ref"]
    doc.norm_line = res["norm_line"]
    doc.norm_max_qty = res["norm_max_qty"]
    doc.remaining_norm = res["remaining_norm"]
    doc.current_qty = res["current_qty"]
    doc.in_procurement_qty = res["in_procurement_qty"]
    doc.exceeds_norm = res["exceeds_norm"]
    doc.norm_checked_on = now_datetime()
    if prev != cint(res["exceeds_norm"]) and not doc.is_new():
        _audit("needs_request_norm_evaluated", DT_NR, doc.name,
               f"Đối chiếu định mức: vượt={res['exceeds_norm']} (định mức {res['norm_max_qty']}, "
               f"hiện có {res['current_qty']}, đang mua {res['in_procurement_qty']}, "
               f"đề xuất {doc.get('quantity')})")
    return res


def validate_norm_on_needs_request(doc) -> dict | None:
    """Gọi từ ``imm01.validate_needs_request``. Chặn BR-01-17 khi ``norm_check_enabled``.

    Loại đề xuất không thuộc ``NORM_REQUEST_TYPES`` ⇒ bỏ qua (xoá số liệu cũ).
    """
    if not _nr_has_norm_fields(doc):
        return None
    if doc.get("request_type") not in NORM_REQUEST_TYPES:
        for f in _NR_NORM_FIELDS:
            doc.set(f, None)
        doc.exceeds_norm = 0
        return None
    res = evaluate_norm(doc)
    if not res["check_enabled"]:
        return res
    if not res["equipment_type"]:
        nthrow(MSG.IMM01_EQUIPMENT_TYPE_REQUIRED)
    if not res["has_norm"]:
        nthrow(MSG.IMM01_NORM_MISSING, equipment_type=res["equipment_type"])
    return res


def gate_g06_norm(doc) -> None:
    """Cổng G06 ở bước duyệt cuối (BR-01-15 tính lại, BR-01-16 chặn).

    Gọi SAU ``validate_norm_on_needs_request`` (đã tính lại trong cùng lần lưu).
    """
    if not _nr_has_norm_fields(doc) or doc.get("request_type") not in NORM_REQUEST_TYPES:
        return
    if not cint(doc.get("exceeds_norm")):
        return
    if not hospital_profile.norm_check_enabled():
        return
    reason = (doc.get("norm_exception_reason") or "").strip()
    if not reason or not doc.get("norm_adjustment_file"):
        nthrow(MSG.IMM01_NORM_EXCEEDED, norm_max_qty=doc.norm_max_qty,
               current_qty=doc.current_qty, in_procurement_qty=doc.in_procurement_qty,
               quantity=doc.quantity)
    _audit("needs_request_norm_exception", DT_NR, doc.name,
           f"Duyệt vượt định mức với lý do: {reason[:200]} — quyết định điều chỉnh: "
           f"{doc.norm_adjustment_file}")


def evaluate_for_request(*, needs_request: str = "", equipment_type: str = "",
                         department: str = "", quantity: int = 0, device_model: str = "",
                         device_category: str = "") -> dict:
    """N-07 — đánh giá cho NR đã lưu hoặc cho bộ (chủng loại/model, khoa, số lượng)."""
    if needs_request:
        nr = frappe.get_doc(DT_NR, needs_request)
        nr.check_permission("read")
        etype = _resolve_nr_type(nr)
        return _redact_evaluation(
            evaluate(etype, nr.requesting_department, nr.quantity, exclude_nr=nr.name))
    etype = equipment_type or resolve_equipment_type(device_model or None, device_category or None)
    return _redact_evaluation(evaluate(etype, department or None, quantity))


#: Chi tiết CHỈ người đọc được định mức mới thấy: từng dòng theo phạm vi (khoa khác,
#: số quyết định) và đơn giá trần — người soạn đề xuất chỉ cần con số tổng hợp.
_NORM_DETAIL_KEYS = ("lines", "max_unit_price", "norm_line")


def _redact_evaluation(result: dict) -> dict:
    """SEC — người chỉ có ``needs.read`` không nhận chi tiết định mức (lines/đơn giá trần)."""
    from assetcore.services.shared import rbac  # noqa: PLC0415

    if rbac.can("norm.read"):
        return result
    out = dict(result)
    out["lines"] = []
    out["max_unit_price"] = None
    out["norm_line"] = None
    return out


# ═════════════════════════════════════════════════════════════════════════════
# IMM Equipment Norm — validate / submit / transitions (BR-01-12, 20…24)
# ═════════════════════════════════════════════════════════════════════════════

def validate_equipment_norm(doc) -> None:
    """``validate``: hồ sơ hoàn chỉnh (BR-01-24), dòng hợp lệ, không trùng dòng trong
    bản (BR-01-12), hiệu lực mặc định. ``status`` rollup do controller tính
    (``shared.state.rollup_status`` — ADR-CORE-01), không gán tay ở service."""
    hospital_profile.require_complete_profile()
    doc.legal_reference = (doc.legal_reference or "").strip() or LEGAL_REFERENCE_DEFAULT
    lines = doc.get("lines") or []
    if not lines:
        nthrow(MSG.IMM01_NORM_LINES_REQUIRED)
    if len(lines) > MAX_LINES:
        nthrow(MSG.IMM01_NORM_LINES_TOO_MANY, limit=MAX_LINES, count=len(lines))
    seen: dict[tuple[str, str], int] = {}
    for ln in lines:
        if cint(ln.max_quantity) <= 0:
            nthrow(MSG.IMM01_NORM_LINE_QTY_INVALID, idx=ln.idx)
        key = (ln.equipment_type, ln.department or "")
        if key in seen:
            nthrow(MSG.IMM01_NORM_OVERLAP, equipment_type=ln.equipment_type,
                   scope=ln.department or "toàn viện", decision_no=doc.decision_no or doc.name)
        seen[key] = ln.idx
    if doc.valid_from and not doc.valid_to:
        years = legal_config.get_parameter("NORM_DEFAULT_VALIDITY_YEARS", doc.valid_from,
                                           cast=int)
        doc.valid_to = add_days(add_years(getdate(doc.valid_from), years), -1)
    if doc.valid_from and doc.valid_to and getdate(doc.valid_to) < getdate(doc.valid_from):
        nthrow(MSG.IMM01_NORM_VALIDITY_INVALID, valid_from=doc.valid_from,
               valid_to=doc.valid_to)
    state = doc.get("workflow_state") or NormState.DRAFT
    if state == NormState.ISSUED and cint(doc.docstatus) <= 1:
        _require_decision(doc)


def _require_decision(doc) -> None:
    """BR-01-20 — Issued cần số, ngày và tệp quyết định."""
    missing = [label for f, label in (("decision_no", "số quyết định"),
                                      ("decision_date", "ngày quyết định"),
                                      ("decision_file", "tệp quyết định đã ký"))
               if not doc.get(f)]
    if missing:
        nthrow(MSG.IMM01_NORM_DECISION_REQUIRED, missing=", ".join(missing))


def before_submit_equipment_norm(doc) -> None:
    _require_decision(doc)


def before_update_after_submit_equipment_norm(doc) -> None:
    """BR-01-20 (Published) — chuyển 1→1 cần ngày + nơi công khai."""
    state = doc.get("workflow_state")
    if state == NormState.PUBLISHED:
        missing = [label for f, label in (("published_on", "ngày công khai"),
                                          ("publication_url", "nơi công khai"))
                   if not str(doc.get(f) or "").strip()]
        if missing:
            nthrow(MSG.IMM01_NORM_PUBLICATION_REQUIRED, missing=", ".join(missing))


def on_submit_equipment_norm(doc) -> None:
    """BR-01-21 — bản mới Issued: bản cũ có dòng trùng (chủng loại, khoa) và hiệu lực
    chồng ⇒ Superseded, ``superseded_by`` = bản mới."""
    keys = {(ln.equipment_type, ln.department or "") for ln in doc.lines}
    olds = NormRepo.norms_in_states(NormState.EFFECTIVE, exclude=doc.name)
    lines = NormRepo.lines_of([o.name for o in olds])
    hit = {ln.parent for ln in lines if (ln.equipment_type, ln.department or "") in keys}
    for o in olds:
        if o.name not in hit:
            continue
        if not legal_config.ranges_overlap(doc.valid_from, doc.valid_to, o.valid_from, o.valid_to):
            continue
        frappe.db.set_value(DT_NORM, o.name, "superseded_by", doc.name, update_modified=False)
        _system_transition(o.name, NormAction.SUPERSEDE,
                           note=f"Bị thay thế bởi {doc.name} ({doc.decision_no})")


def on_update_equipment_norm(doc) -> None:
    """Audit mọi chuyển trạng thái (BR-01-23) — so với bản trước khi lưu."""
    before = doc.get_doc_before_save()
    prev = (before.workflow_state if before else None) or None
    cur = doc.get("workflow_state") or NormState.DRAFT
    if prev == cur or (before is None and cur == NormState.DRAFT):
        return
    summary = f"Định mức {doc.decision_no}: {prev or '—'} → {cur}"
    kw = {"from_status": prev or "", "to_status": cur}
    # Literal từng event_type (guard test_audit_event_type_options resolve tĩnh).
    if cur == NormState.PENDING:
        _audit("norm_submitted_for_approval", DT_NORM, doc.name, summary, **kw)
    elif cur == NormState.DRAFT and prev == NormState.PENDING:
        _audit("norm_returned", DT_NORM, doc.name, summary, **kw)
    elif cur == NormState.ISSUED:
        _audit("norm_issued", DT_NORM, doc.name, summary, **kw)
    elif cur == NormState.PUBLISHED:
        _audit("norm_published", DT_NORM, doc.name, summary, **kw)
    elif cur == NormState.SUPERSEDED:
        _audit("norm_superseded", DT_NORM, doc.name, summary, **kw)
    elif cur == NormState.EXPIRED:
        _audit("norm_expired", DT_NORM, doc.name, summary, **kw)


@contextmanager
def _as_system_user() -> Iterator[None]:
    """Chạy chuyển trạng thái hệ thống (Superseded/Expired) bằng Administrator."""
    prev = frappe.session.user
    frappe.set_user("Administrator")
    try:
        yield
    finally:
        frappe.set_user(prev)


def _system_transition(name: str, action: str, *, note: str = "") -> None:
    """Superseded/Expired qua ``apply_workflow`` (không set workflow_state thô — LL-BE-62)."""
    from frappe.model.workflow import apply_workflow

    with _as_system_user():
        doc = frappe.get_doc(DT_NORM, name)
        apply_workflow(doc, action)
    if note:
        frappe.logger("imm01_norm").info(f"{name}: {action} — {note}")


# ─── Endpoint-level service (gọi từ api/imm01.py) ───────────────────────────

_NORM_WRITABLE = ("decision_no", "decision_date", "issued_by", "decision_file",
                  "legal_reference", "valid_from", "valid_to", "published_on",
                  "publication_url")
_LINE_WRITABLE = ("equipment_type", "department", "max_quantity", "max_unit_price",
                  "basis_note")


def _apply_payload(doc, payload: dict) -> None:
    for k in _NORM_WRITABLE:
        if k in payload:
            doc.set(k, payload.get(k) or None)
    if "lines" in payload:
        rows = payload.get("lines") or []
        if len(rows) > MAX_LINES:
            nthrow(MSG.IMM01_NORM_LINES_TOO_MANY, limit=MAX_LINES, count=len(rows))
        doc.set("lines", [])
        for r in rows:
            doc.append("lines", {k: (r.get(k) or None) for k in _LINE_WRITABLE})


def create_norm(payload: dict) -> dict:
    doc = frappe.new_doc(DT_NORM)
    _apply_payload(doc, payload or {})
    doc.insert()
    return get_norm(doc.name)


#: SEC — ai được SỬA ở từng trạng thái (mirror quyền chuyển của ``NORM_TRANSITIONS``):
#: nháp = người soạn; chờ duyệt = chỉ người duyệt (người soạn đã nộp thì không sửa ngầm
#: nội dung đang chờ duyệt); đã ban hành = chỉ người duyệt bổ sung thông tin công khai.
_EDIT_ROLES_BY_STATE: dict[str, frozenset] = {
    NormState.DRAFT: frozenset({"Norm User", "Norm Manager"}) | _ADMIN,
    NormState.PENDING: frozenset({"Norm Manager"}) | _ADMIN,
    NormState.ISSUED: frozenset({"Norm Manager"}) | _ADMIN,
    NormState.PUBLISHED: frozenset({"Norm Manager"}) | _ADMIN,
}


def _require_edit_role(doc) -> None:
    user = frappe.session.user
    if user == "Administrator":
        return
    allowed = _EDIT_ROLES_BY_STATE.get(doc.workflow_state or NormState.DRAFT, frozenset())
    if not set(frappe.get_roles(user)) & allowed:
        nthrow(MSG.IMM01_NORM_NOT_EDITABLE, name=doc.name)
    doc.check_permission("write")


def update_norm(name: str, payload: dict) -> dict:
    doc = _get_norm_doc(name)
    _require_edit_role(doc)
    if cint(doc.docstatus) != 0:
        # Sau ban hành chỉ được bổ sung thông tin công khai (allow_on_submit).
        extra = set(payload or {}) - {"published_on", "publication_url"}
        if extra:
            nthrow(MSG.IMM01_NORM_NOT_EDITABLE, name=name)
        for k in ("published_on", "publication_url"):
            if k in payload:
                doc.set(k, payload.get(k) or None)
        doc.save()
        return get_norm(name)
    _apply_payload(doc, payload or {})
    doc.save()
    return get_norm(name)


def _get_norm_doc(name: str):
    if not name or not frappe.db.exists(DT_NORM, name):
        nthrow(MSG.IMM01_NORM_NOT_FOUND, name=name)
    doc = frappe.get_doc(DT_NORM, name)
    doc.check_permission("read")
    return doc


def allowed_transitions(state: str | None, roles: list[str] | set[str]) -> list[dict]:
    """Action người dùng được phép (đã lọc role) — chỉ action người dùng, không hệ thống."""
    rs = set(roles)
    out = []
    for action, nxt, allowed in NORM_TRANSITIONS.get(state or NormState.DRAFT, []):
        if action in NormAction.USER_ACTIONS and rs & allowed:
            out.append({"action": action, "next_state": nxt})
    return out


def transition_norm(name: str, action: str) -> dict:
    """N-06 — chuyển trạng thái qua ``apply_workflow`` (enforce role theo workflow)."""
    from frappe.model.workflow import apply_workflow

    doc = _get_norm_doc(name)
    state = doc.workflow_state or NormState.DRAFT
    valid = {a for a, _n, _r in NORM_TRANSITIONS.get(state, [])}
    if action not in NormAction.USER_ACTIONS or action not in valid:
        nthrow(MSG.IMM01_NORM_ACTION_INVALID, action=action, state=state)
    if action == NormAction.ISSUE:
        _require_decision(doc)
    doc = apply_workflow(doc, action)
    return {"name": doc.name, "workflow_state": doc.workflow_state, "docstatus": doc.docstatus}


def find_overlaps(doc) -> list[dict]:
    """Cảnh báo sớm (FE hiện khi lưu): dòng trùng với bản khác còn hiệu lực sẽ bị thay thế."""
    keys = {(ln.equipment_type, ln.department or "") for ln in doc.get("lines") or []}
    olds = NormRepo.norms_in_states(NormState.EFFECTIVE, exclude=doc.name)
    by_name = {o.name: o for o in olds}
    out = []
    for ln in NormRepo.lines_of(list(by_name)):
        key = (ln.equipment_type, ln.department or "")
        o = by_name[ln.parent]
        if key in keys and doc.valid_from and legal_config.ranges_overlap(
                doc.valid_from, doc.valid_to, o.valid_from, o.valid_to):
            out.append({"norm": o.name, "decision_no": o.decision_no,
                        "equipment_type": ln.equipment_type, "department": ln.department})
    return out


def get_norm(name: str) -> dict:
    """N-04 — doc + lines (kèm tên hiển thị) + allowed_transitions + can_edit + overlaps."""
    doc = _get_norm_doc(name)
    data = doc.as_dict()
    types = {r.name: r.type_name for r in frappe.get_all(
        DT_TYPE, filters={"name": ["in", [ln.equipment_type for ln in doc.lines] or [""]]},
        fields=["name", "type_name"])}
    depts = _dept_names([ln.department for ln in doc.lines])
    data["lines"] = [{
        "name": ln.name, "idx": ln.idx, "equipment_type": ln.equipment_type,
        "equipment_type_name": types.get(ln.equipment_type, ln.equipment_type),
        "department": ln.department, "department_name": depts.get(ln.department) if ln.department
        else None, "max_quantity": ln.max_quantity, "max_unit_price": ln.max_unit_price,
        "basis_note": ln.basis_note,
    } for ln in doc.lines]
    roles = frappe.get_roles(frappe.session.user)
    data["allowed_transitions"] = allowed_transitions(doc.workflow_state, roles)
    data["can_edit"] = bool(cint(doc.docstatus) == 0 and doc.has_permission("write"))
    data["can_publish_edit"] = bool(doc.workflow_state == NormState.ISSUED
                                    and doc.has_permission("write"))
    data["overlaps"] = find_overlaps(doc) if cint(doc.docstatus) == 0 else []
    return data


def list_norms(*, status: str = "", valid_on: str = "", page: int = 1,
               page_size: int = 20) -> dict:
    """N-03 — danh sách theo DocPerm người dùng (``get_list``)."""
    flt: list = []
    if status:
        flt.append([DT_NORM, "workflow_state", "=", status])
    if valid_on:
        d = getdate(valid_on)
        flt += [[DT_NORM, "valid_from", "<=", d], [DT_NORM, "valid_to", ">=", d]]
    total = len(frappe.get_list(DT_NORM, filters=flt, pluck="name", limit_page_length=0))
    rows = frappe.get_list(DT_NORM, filters=flt, fields=[
        "name", "decision_no", "decision_date", "valid_from", "valid_to", "workflow_state",
        "status", "published_on", "superseded_by"], order_by="valid_from desc, name desc",
        start=(page - 1) * page_size, page_length=page_size)
    counts = {}
    if rows:
        for r in frappe.get_all(DT_LINE, filters={"parent": ["in", [x.name for x in rows]],
                                                  "parenttype": DT_NORM},
                                fields=["parent", "count(name) as n"], group_by="parent"):
            counts[r.parent] = r.n
    for r in rows:
        r["line_count"] = counts.get(r.name, 0)
    return {"items": rows, "pagination": {"page": page, "page_size": page_size, "total": total}}


def list_equipment_types(*, q: str = "", is_active: str = "", page: int = 1,
                         page_size: int = 20) -> dict:
    """N-01 — danh mục chủng loại kèm số model/số tài sản đang gán."""
    flt: list = []
    if is_active not in ("", None):
        flt.append([DT_TYPE, "is_active", "=", cint(is_active)])
    or_flt = None
    if q:
        like = f"%{q.strip()}%"
        or_flt = [[DT_TYPE, "type_code", "like", like], [DT_TYPE, "type_name", "like", like]]
    total = len(frappe.get_list(DT_TYPE, filters=flt, or_filters=or_flt, pluck="name",
                                limit_page_length=0))
    rows = frappe.get_list(DT_TYPE, filters=flt, or_filters=or_flt,
                           fields=["name", "type_code", "type_name", "parent_type", "is_active",
                                   "description"],
                           order_by="type_code asc", start=(page - 1) * page_size,
                           page_length=page_size)
    usage = NormRepo.type_usage([r.name for r in rows])
    parents = {r.name: r.type_name for r in frappe.get_all(
        DT_TYPE, filters={"name": ["in", [r.parent_type for r in rows if r.parent_type] or [""]]},
        fields=["name", "type_name"])}
    for r in rows:
        r.update(usage.get(r.name, {}))
        r["parent_type_name"] = parents.get(r.parent_type) if r.parent_type else None
    return {"items": rows, "pagination": {"page": page, "page_size": page_size, "total": total},
            "model_link_available": has_field("IMM Device Model", "equipment_type")}


def save_equipment_type(payload: dict) -> dict:
    """N-02 — tạo mới (chưa có ``type_code``) hoặc cập nhật."""
    code = (payload.get("type_code") or "").strip()
    if code and frappe.db.exists(DT_TYPE, code):
        doc = frappe.get_doc(DT_TYPE, code)
    else:
        doc = frappe.new_doc(DT_TYPE)
        doc.type_code = code
    for k in ("type_name", "description", "parent_type"):
        if k in payload:
            doc.set(k, payload.get(k) or None)
    if "is_active" in payload:
        doc.is_active = cint(payload.get("is_active"))
    if doc.is_new():
        doc.insert()
    else:
        doc.save()
    return doc.as_dict()


def equipment_type_exists(code: str) -> bool:
    return bool(code and frappe.db.exists(DT_TYPE, code))


def _dept_names(depts: list[str | None]) -> dict[str, str]:
    names = [d for d in set(depts) if d]
    if not names:
        return {}
    field = "department_name" if has_field("AC Department", "department_name") else "name"
    return {r.name: r.get(field) or r.name for r in frappe.get_all(
        "AC Department", filters={"name": ["in", names]}, fields=["name", field])}


# ═════════════════════════════════════════════════════════════════════════════
# Báo cáo hiện trạng (COO §6.7)
# ═════════════════════════════════════════════════════════════════════════════

def norm_status_report(*, equipment_type: str = "", department: str = "", on_date: str = "",
                       public: bool = False, norm: str = "") -> dict:
    """Theo (chủng loại, khoa): tối đa, hiện có, đang mua, còn lại.

    ``public=True`` ⇒ chỉ cột định mức (TT 10/2026 Đ9 — không lộ số liệu nội bộ).
    """
    d = getdate(on_date or nowdate())
    lines = NormRepo.all_effective_lines(d, NormState.EFFECTIVE,
                                         equipment_type=equipment_type or None,
                                         department=department or None)
    if norm:
        lines = [ln for ln in lines if ln.norm_ref == norm]
    types = {r.name: r.type_name for r in frappe.get_all(
        DT_TYPE, filters={"name": ["in", [ln.equipment_type for ln in lines] or [""]]},
        fields=["name", "type_name"])}
    depts = _dept_names([ln.department for ln in lines])
    rows = []
    for ln in lines:
        dept = ln.department or None
        row = {
            "norm_ref": ln.norm_ref, "decision_no": ln.decision_no,
            "equipment_type": ln.equipment_type,
            "equipment_type_name": types.get(ln.equipment_type, ln.equipment_type),
            "department": dept, "department_name": depts.get(dept) if dept else None,
            "max_quantity": cint(ln.max_quantity),
            "max_unit_price": flt(ln.max_unit_price) or None,
            "basis_note": ln.basis_note,
        }
        if not public:
            cur = count_current(ln.equipment_type, dept)
            inproc = count_in_procurement(ln.equipment_type, dept)
            row.update(current_qty=cur, in_procurement_qty=inproc,
                       remaining=row["max_quantity"] - cur - inproc)
        rows.append(row)
    return {"on_date": str(d), "public": bool(public), "rows": rows}


def export_norm_public(norm: str) -> tuple[str, bytes]:
    """N-09 — tệp .xlsx chỉ cột công khai của một quyết định."""
    from frappe.utils.xlsxutils import make_xlsx

    doc = _get_norm_doc(norm)
    rep = norm_status_report(public=True, norm=doc.name,
                             on_date=str(doc.valid_from) if doc.valid_from else "")
    data = [["Số quyết định", "Chủng loại", "Khoa phòng", "Số lượng tối đa",
             "Đơn giá tối đa", "Căn cứ"]]
    for r in rep["rows"]:
        data.append([r["decision_no"], r["equipment_type_name"],
                     r["department_name"] or "Toàn viện", r["max_quantity"],
                     r["max_unit_price"] or "", r["basis_note"] or ""])
    xlsx = make_xlsx(data, "Dinh muc")
    return f"dinh-muc-{doc.name}.xlsx", xlsx.getvalue()


# ═════════════════════════════════════════════════════════════════════════════
# Scheduler (BR-01-22)
# ═════════════════════════════════════════════════════════════════════════════

def expire_norms() -> int:
    """Daily — bản Issued/Published quá ``valid_to`` ⇒ Expired. Trả số bản đã chuyển."""
    today = getdate(nowdate())
    n = 0
    for o in NormRepo.norms_in_states(NormState.EFFECTIVE):
        if o.valid_to and getdate(o.valid_to) < today:
            try:
                _system_transition(o.name, NormAction.EXPIRE)
                n += 1
            except Exception:
                frappe.log_error(frappe.get_traceback(), f"IMM-01 expire_norms {o.name}")
    return n


def remind_norm_expiry() -> int:
    """Daily — nhắc ``Norm Manager`` khi còn ``NORM_EXPIRY_REMINDER_DAYS`` ngày (1 lần/bản)."""
    from assetcore.services.shared.ac_users import ac_user_names

    today = getdate(nowdate())
    days = legal_config.get_parameter("NORM_EXPIRY_REMINDER_DAYS", today, cast=int)
    horizon = add_days(today, days)
    sent = 0
    for o in NormRepo.norms_in_states(NormState.EFFECTIVE):
        if not o.valid_to or not (today <= getdate(o.valid_to) <= getdate(horizon)):
            continue
        if NormRepo.audit_exists("norm_expiry_reminded", DT_NORM, o.name):
            continue
        users = sorted(ac_user_names(role="Norm Manager"))
        subject = f"Định mức {o.decision_no} sắp hết hiệu lực"
        message = (f"Quyết định định mức {o.decision_no} hết hiệu lực ngày "
                   f"{getdate(o.valid_to).strftime('%d/%m/%Y')}. Cần lập quyết định mới.")
        try:
            from assetcore.services import notifications

            notifications._dispatch(users, subject, message, frappe.get_doc(DT_NORM, o.name))
        except Exception:
            frappe.log_error(frappe.get_traceback(), f"IMM-01 remind_norm_expiry {o.name}")
        _audit("norm_expiry_reminded", DT_NORM, o.name, message)
        sent += 1
    return sent


# ─── Audit ────────────────────────────────────────────────────────────────────

def _audit(event_type: str, ref_doctype: str, ref_name: str, summary: str, *,
           from_status: str = "", to_status: str = "") -> None:
    """Ghi ``IMM Audit Trail`` không gắn tài sản (asset="")."""
    log_audit_event(asset="", event_type=event_type, ref_doctype=ref_doctype,
                    ref_name=ref_name, change_summary=summary[:1000],
                    from_status=from_status, to_status=to_status)
