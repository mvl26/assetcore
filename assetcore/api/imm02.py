# Copyright (c) 2026, AssetCore Team
"""IMM-02 REST API — Wave 2.

Tier 1 — parse HTTP input → gọi services.imm02 → _ok / _err envelope.
"""
from __future__ import annotations

import json

import frappe
from frappe import _

from assetcore.services import imm02 as svc
from assetcore.services import imm02_norm as svc_norm
from assetcore.utils.api_handler import _service_error_to_envelope, handle
from assetcore.services.shared import ErrorCode, ServiceError, rbac
from assetcore.services.shared.filters import count_with_or, pop_search
from assetcore.utils.helpers import _ok, _err
from assetcore.utils.lifecycle import log_audit_event as _audit

_DT_TS = "IMM Tech Spec"
_DT_MB = "IMM Market Benchmark"
_DT_LR = "IMM Lock-in Risk Assessment"


def _parse_json(raw, *, default=None):
    if not raw: return default if default is not None else {}
    if not isinstance(raw, str): return raw
    try: return json.loads(raw)
    except (ValueError, TypeError) as e:
        raise ServiceError(ErrorCode.INVALID_PARAMS, f"JSON không hợp lệ: {e}")


def _handle(fn, *args, **kwargs) -> dict:
    try:
        return _ok(fn(*args, **kwargs))
    except ServiceError as e:
        if getattr(e, "message_code", None):
            # P1-E5: lỗi có mã registry (IMM0x-NORM-*…) giữ đủ message_code/http_status.
            return _service_error_to_envelope(e)
        return _err(e.message, e.code)
    except frappe.DoesNotExistError as e:
        return _err(str(e), ErrorCode.NOT_FOUND)
    except frappe.PermissionError as e:
        return _err(str(e), ErrorCode.FORBIDDEN)
    except frappe.ValidationError as e:
        return _err(str(e), ErrorCode.VALIDATION)
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), f"IMM-02 {fn.__name__}")
        return _err(str(e), ErrorCode.INTERNAL)


# ─── Tech Spec ────────────────────────────────────────────────────────────────

@frappe.whitelist()
def list_tech_specs(filters: str = "{}", page: int = 1, page_size: int = 20) -> dict:
    return _handle(_list_tech_specs, filters, int(page), int(page_size))


def _list_tech_specs(filters: str, page: int, page_size: int) -> dict:
    """List Tech Spec kèm display names (BE-DC-02-01).

    Data contract: gắn `plan_ref_name`, `device_model_name`, `created_by_name`.
    """
    f = _parse_json(filters)
    # FE search: "mã hồ sơ, tên model hoặc phiên bản". `device_model_ref` lưu
    # mã link → resolve qua link_search để tìm theo model_name.
    f, or_filters = pop_search(
        f, ["name", "version"],
        link_search={"device_model_ref": ("IMM Device Model", "model_name")},
    )
    fields = ["name", "device_model_ref", "version", "candidate_count",
              "lock_in_score", "workflow_state", "source_plan", "source_needs_request",
              "owner", "draft_date", "total_mandatory"]
    page_size = max(1, min(page_size, 100))
    start = (max(1, page) - 1) * page_size
    items = frappe.get_list(_DT_TS, filters=f or None, or_filters=or_filters, fields=fields,
                             order_by="draft_date desc", start=start, page_length=page_size)
    _enrich_tech_spec_display_names(items)
    return {"items": items, "total": count_with_or(_DT_TS, f or None, or_filters),
            "page": page, "page_size": page_size}


def _enrich_tech_spec_display_names(items: list[dict]) -> None:
    if not items:
        return
    plan_ids  = {it.get("source_plan")      for it in items if it.get("source_plan")}
    model_ids = {it.get("device_model_ref") for it in items if it.get("device_model_ref")}
    user_ids  = {it.get("owner")            for it in items if it.get("owner")}

    def _map(doctype, ids, field):
        if not ids:
            return {}
        try:
            rows = frappe.get_all(
                doctype, filters={"name": ["in", list(ids)]},
                fields=["name", field], ignore_permissions=True,
            )
            return {r["name"]: r.get(field) for r in rows}
        except Exception:
            return {}

    plan_map  = _map("IMM Procurement Plan", plan_ids,  "plan_period")
    model_map = _map("IMM Device Model",     model_ids, "model_name")
    user_map  = _map("User",                 user_ids,  "full_name")

    for it in items:
        # plan_ref_name = plan_period + plan_year (đẹp hơn raw ID)
        plan_val = plan_map.get(it.get("source_plan"))
        it["plan_ref_name"]      = plan_val
        it["device_model_name"]  = model_map.get(it.get("device_model_ref"))
        it["created_by_name"]    = user_map.get(it.get("owner"))


@frappe.whitelist()
def get_tech_spec(name: str) -> dict:
    return _handle(_get_tech_spec, name)


def _get_tech_spec(name: str) -> dict:
    doc = frappe.get_doc(_DT_TS, name)
    data = doc.as_dict()
    # Enrich display names so FE doesn't show raw codes/slugs.
    if doc.get("device_model_ref"):
        data["device_model_name"] = frappe.db.get_value(
            "IMM Device Model", doc.get("device_model_ref"), "model_name"
        ) or doc.get("device_model_ref")
    if doc.get("device_category"):
        data["device_category_name"] = frappe.db.get_value(
            "AC Asset Category", doc.get("device_category"), "category_name"
        ) or doc.get("device_category")
    # CTA gating (GATE-8 / LL-FE-51) — cờ server-driven cho FE ẩn/hiện nút duyệt.
    # allowed_transitions chỉ là display hint; guard THẬT ở _lock/_withdraw/_reissue.
    data.update(svc._spec_cta_flags(doc))
    # 6 transition TRUNG GIAN → server-driven CTA (CR-WF-02-SPEC). allowed_actions =
    # tập ACTION đã LỌC role của user (mirror IMM-03 AVL). Tách kênh khỏi 3 cờ
    # EXCEPTION ở trên (lock/withdraw/reissue) — FE render 1 nút / action, KHÔNG
    # double-render 'Phê duyệt spec'/'Rút spec'.
    data["allowed_actions"] = svc.spec_allowed_actions(
        doc.workflow_state, frappe.get_roles(frappe.session.user))
    # P1-E5 / P1-E6b (BR-02-11, 14, 15, 16): định mức tính lại khi mở + điều kiện đặt máy.
    data["norm"] = svc_norm.norm_payload(doc)
    data["placement_terms_complete"] = svc_norm.placement_terms_complete(doc)
    data["missing_placement_terms"] = svc_norm.missing_placement_terms(doc)
    return data


@frappe.whitelist()
def get_placement_terms(spec: str) -> dict:
    """BR-02-17 — trách nhiệm/điều kiện nhóm «Điều kiện đặt máy» (IMM-03 điền sẵn hợp đồng)."""
    rbac.require("spec.read")
    return handle(svc_norm.get_placement_terms, spec)


@frappe.whitelist(methods=["POST"])
def create_tech_spec(payload: str = "{}") -> dict:
    return _handle(_create_tech_spec, payload)


def _create_tech_spec(payload: str) -> dict:
    data = _parse_json(payload)
    if not data:
        raise ServiceError(ErrorCode.INVALID_PARAMS, _("payload trống"))
    doc = frappe.new_doc(_DT_TS)
    for k, v in data.items():
        if k in ("requirements", "documents", "infra_compat"):
            for row in v or []:
                doc.append(k, row)
        else:
            setattr(doc, k, v)
    doc.insert()
    return {"name": doc.name, "workflow_state": doc.workflow_state, "version": doc.version}


@frappe.whitelist(methods=["POST"])
def draft_from_plan(plan: str, plan_lines: str = "[]") -> dict:
    return _handle(_draft_from_plan, plan, plan_lines)


def _draft_from_plan(plan: str, plan_lines: str) -> dict:
    """Tạo Tech Spec drafts từ plan_items — 1 spec / NR."""
    line_names = _parse_json(plan_lines, default=[])
    pp = frappe.get_doc("IMM Procurement Plan", plan)
    created = []
    for it in pp.plan_items or []:
        if line_names and it.name not in line_names:
            continue
        # Tránh tạo trùng
        if frappe.db.exists(_DT_TS, {"source_needs_request": it.needs_request, "docstatus": ["<", 2]}):
            continue
        nr = frappe.get_doc("IMM Needs Request", it.needs_request)
        ts = frappe.new_doc(_DT_TS)
        ts.source_plan          = plan
        ts.source_plan_line     = it.name
        ts.source_needs_request = nr.name
        ts.device_model_ref     = nr.device_model_ref
        ts.quantity             = nr.quantity
        ts.draft_date           = frappe.utils.today()
        ts.version              = "1.0"
        ts.insert(ignore_permissions=True)
        created.append(ts.name)
    return {"created": created}


@frappe.whitelist(methods=["POST"])
def update_tech_spec(name: str, payload: str = "{}") -> dict:
    return _handle(_update_tech_spec, name, payload)


def _update_tech_spec(name: str, payload: str) -> dict:
    data = _parse_json(payload)
    doc = frappe.get_doc(_DT_TS, name)
    if doc.docstatus != 0:
        raise ServiceError(ErrorCode.BAD_STATE, _("Spec đã submit/cancel — không sửa được"))
    for k, v in data.items():
        if k in ("requirements", "documents", "infra_compat"):
            doc.set(k, [])
            for row in v or []:
                doc.append(k, row)
        else:
            setattr(doc, k, v)
    doc.save()
    return {"name": doc.name, "workflow_state": doc.workflow_state}


@frappe.whitelist(methods=["POST"])
def add_requirement(spec: str, requirement: str = "{}") -> dict:
    """Docs §3.5 — Thêm 1 requirement row vào Tech Spec.

    `requirement` truyền dưới dạng JSON string (Frappe HTTP form-encoded).
    """
    return _handle(_add_requirement, spec, requirement)


def _add_requirement(spec: str, requirement: str) -> dict:
    req = _parse_json(requirement)
    return svc.add_requirement_to_spec(spec, req)


@frappe.whitelist(methods=["POST"])
def bulk_import_requirements(spec: str, rows: str = "[]") -> dict:
    """Docs §3.6 — Bulk import requirements từ CSV (FE đã parse thành list dict)."""
    return _handle(_bulk_import_requirements, spec, rows)


def _bulk_import_requirements(spec: str, rows: str) -> dict:
    rows_list = _parse_json(rows, default=[])
    return svc.bulk_import_requirements_from_csv(spec, rows_list)


@frappe.whitelist(methods=["POST"])
def transition_workflow(name: str, action: str) -> dict:
    """Áp dụng 1 workflow transition lên Tech Spec."""
    return _handle(_transition_workflow, name, action)


def _transition_workflow(name: str, action: str) -> dict:
    from frappe.model.workflow import apply_workflow
    doc_before = frappe.get_doc(_DT_TS, name)
    prev_state = doc_before.workflow_state or "Draft"
    # Guard tường minh (advertise ⟺ reachable): action PHẢI ∈ SoT đã-lọc-role của
    # prev_state, HOẶC là action EXCEPTION (lock/withdraw đi qua apply_workflow như
    # lớp 2 enforce role). Chống nhảy-cóc / action lạ → BAD_STATE. Giữ atomic —
    # chỉ 1 guard-check, apply_workflow vẫn là chốt role enforcement thật.
    if (action not in svc.spec_allowed_actions(
            prev_state, frappe.get_roles(frappe.session.user))
            and action not in svc._SPEC_EXCEPTION_ACTIONS):
        raise ServiceError(
            ErrorCode.BAD_STATE,
            _("Không thể thực hiện '{0}' từ trạng thái '{1}'").format(action, prev_state),
        )
    apply_workflow(doc_before, action)
    doc = frappe.get_doc(_DT_TS, name)
    try:
        _audit(
            asset="",  # không gắn AC Asset — truy vết qua ref_doctype/ref_name
            event_type="imm02_workflow_transition",
            ref_doctype=_DT_TS,
            ref_name=doc.name,
            change_summary=f"IMM-02 [{action}]: {prev_state} → {doc.workflow_state}",
        )
    except Exception:
        frappe.log_error(frappe.get_traceback(), "IMM-02 audit trail failed")
    return {"name": doc.name, "workflow_state": doc.workflow_state, "docstatus": doc.docstatus}


@frappe.whitelist()
def get_market_benchmark(name: str) -> dict:
    return _handle(lambda n: frappe.get_doc(_DT_MB, n).as_dict(), name)


@frappe.whitelist()
def get_lock_in_assessment(name: str) -> dict:
    return _handle(lambda n: frappe.get_doc(_DT_LR, n).as_dict(), name)


@frappe.whitelist(methods=["POST"])
def lock_spec(name: str, approver: str, remarks: str = "") -> dict:
    return _handle(_lock_spec, name, approver, remarks)


def _lock_spec(name: str, approver: str, remarks: str) -> dict:
    # Defense-in-depth capability → state: chặn RBAC TRƯỚC khi load/đổi state.
    svc._require_spec_approver()
    doc = frappe.get_doc(_DT_TS, name)
    if not svc._spec_lock_state_ok(doc.workflow_state):
        raise ServiceError(
            ErrorCode.BAD_STATE,
            _("Chỉ spec ở 'Pending Approval' mới Lock được (hiện: {0})")
            .format(doc.workflow_state),
        )
    doc.approver = approver
    doc.workflow_state = "Locked"
    doc.submit()
    try:
        _audit(
            asset="",  # không gắn AC Asset — truy vết qua ref_doctype/ref_name
            event_type="imm02_spec_locked",
            ref_doctype=_DT_TS,
            ref_name=doc.name,
            change_summary=f"IMM-02 Spec locked. Approver: {approver}. {remarks}",
        )
    except Exception:
        frappe.log_error(frappe.get_traceback(), "IMM-02 audit trail failed")
    return {"name": doc.name, "workflow_state": "Locked"}


@frappe.whitelist(methods=["POST"])
def withdraw_spec(name: str, withdrawal_reason: str) -> dict:
    return _handle(_withdraw_spec, name, withdrawal_reason)


def _withdraw_spec(name: str, withdrawal_reason: str) -> dict:
    # Defense-in-depth capability → state: chặn RBAC TRƯỚC input/state guard.
    svc._require_spec_approver()
    if not (withdrawal_reason or "").strip():
        raise ServiceError(ErrorCode.VALIDATION, _("Phải nhập withdrawal_reason"))
    doc = frappe.get_doc(_DT_TS, name)
    if not svc._spec_withdraw_state_ok(doc.workflow_state):
        raise ServiceError(
            ErrorCode.BAD_STATE,
            _("Chỉ Pending Approval / Locked mới withdraw được (hiện: {0})")
            .format(doc.workflow_state),
        )
    prev_state = doc.workflow_state
    doc.withdrawal_reason = withdrawal_reason
    doc.workflow_state = "Withdrawn"
    if doc.docstatus == 0:
        doc.submit()
    try:
        _audit(
            asset="",  # không gắn AC Asset — truy vết qua ref_doctype/ref_name
            event_type="imm02_spec_withdrawn",
            ref_doctype=_DT_TS,
            ref_name=doc.name,
            change_summary=f"IMM-02 Spec withdrawn from {prev_state}. Reason: {withdrawal_reason}",
        )
    except Exception:
        frappe.log_error(frappe.get_traceback(), "IMM-02 audit trail failed")
    return {"name": doc.name, "workflow_state": "Withdrawn"}


@frappe.whitelist(methods=["POST"])
def reissue_spec(from_spec: str) -> dict:
    return _handle(_reissue_spec, from_spec)


def _reissue_spec(from_spec: str) -> dict:
    # Reissue không bắt buộc role duyệt — gate theo quyền soạn (create) Tech Spec.
    svc._require_reissue_actor()
    src = frappe.get_doc(_DT_TS, from_spec)
    if not svc._spec_reissue_state_ok(src.workflow_state):
        raise ServiceError(
            ErrorCode.BAD_STATE,
            _("Chỉ Withdrawn spec mới reissue (hiện: {0})").format(src.workflow_state),
        )
    new = frappe.copy_doc(src, ignore_no_copy=False)
    new.parent_spec = src.name
    # Bump version
    try:
        major = int((src.version or "1.0").split(".")[0])
        new.version = f"{major + 1}.0"
    except Exception:
        new.version = "2.0"
    new.workflow_state = "Draft"
    new.amended_from   = None
    new.approver       = None
    new.approval_date  = None
    new.withdrawal_reason = None
    new.insert()
    return {"name": new.name, "version": new.version, "parent_spec": src.name}


# ─── Market Benchmark ─────────────────────────────────────────────────────────

@frappe.whitelist(methods=["POST"])
def submit_benchmark(spec_ref: str, candidates: str = "[]",
                      weighting_scheme: str = "{}") -> dict:
    return _handle(_submit_benchmark, spec_ref, candidates, weighting_scheme)


def _submit_benchmark(spec_ref: str, candidates: str, weighting_scheme: str) -> dict:
    cands = _parse_json(candidates, default=[])
    weights = _parse_json(weighting_scheme, default={})
    mb = frappe.new_doc(_DT_MB)
    mb.spec_ref = spec_ref
    if weights:
        mb.weighting_scheme = json.dumps(weights)
    for c in cands:
        mb.append("candidates", c)
    mb.insert()
    return {"name": mb.name, "recommended": mb.recommended_candidate}


# ─── Lock-in Risk ─────────────────────────────────────────────────────────────

@frappe.whitelist(methods=["POST"])
def submit_lock_in_assessment(spec_ref: str, items: str = "[]",
                               threshold: float = 0,
                               mitigation_plan: str = "",
                               mitigation_evidence: str = "") -> dict:
    return _handle(_submit_lock_in_assessment, spec_ref, items, threshold,
                    mitigation_plan, mitigation_evidence)


def _submit_lock_in_assessment(spec_ref: str, items: str, threshold,
                                 mitigation_plan: str, mitigation_evidence: str) -> dict:
    item_rows = _parse_json(items, default=[])
    lr = frappe.new_doc(_DT_LR)
    lr.spec_ref = spec_ref
    # D-PRECOND OpenAPI: API param threshold đổi union-optional sang `float=0`.
    # `0` ≡ 'không truyền' (None-cũ) → KHÔNG override threshold mặc định của DocType
    # (lock-in threshold=0% là vô nghĩa nghiệp vụ; caller chưa từng truyền 0).
    # `if threshold:` (falsy) thay `if threshold is not None:` để 0 đồng nhất None-cũ.
    if threshold:
        lr.threshold_used = float(threshold)
    if mitigation_plan:
        lr.mitigation_plan = mitigation_plan
    if mitigation_evidence:
        lr.mitigation_evidence = mitigation_evidence
    for it in item_rows:
        lr.append("items", it)
    lr.insert()
    return {"name": lr.name, "lock_in_score": lr.lock_in_score, "threshold": lr.threshold_used}


# ─── Dashboard ────────────────────────────────────────────────────────────────

@frappe.whitelist()
def dashboard_kpis() -> dict:
    return _handle(_dashboard_kpis)


def _dashboard_kpis() -> dict:
    by_state = dict(frappe.db.sql(
        f"""SELECT workflow_state, COUNT(*) FROM `tab{_DT_TS}` WHERE docstatus < 2
            GROUP BY workflow_state""",
    ))
    avg_lock_in = frappe.db.sql(
        f"SELECT COALESCE(AVG(lock_in_score), 0) FROM `tab{_DT_TS}` WHERE docstatus = 1"
    )[0][0]
    return {
        "by_state": by_state,
        "avg_lock_in_score": round(float(avg_lock_in or 0), 4),
        "backlog_over_30d": frappe.db.sql(
            f"""SELECT COUNT(*) FROM `tab{_DT_TS}`
                WHERE docstatus=0 AND workflow_state IN ('Draft','Reviewing','Benchmarked')
                  AND DATEDIFF(CURDATE(), draft_date) > 30"""
        )[0][0],
    }
