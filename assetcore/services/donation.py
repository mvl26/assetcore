# Copyright (c) 2026, AssetCore Team
"""IMM-04 §P1-E7 — tiếp nhận tài trợ, viện trợ, tặng cho thiết bị y tế (G2-09, G2-10).

Nghiệp vụ: docs/imm-04/02_Analysis_Design.md §P1-E7 (BR-04-30…53, ADR-IMM04-E7-01…03).
Kỹ thuật: docs/imm-04/04_Backend_Design.md §P1-E7; API 05 §P1-E7.

Luồng: ``IMM Donation Offer`` (chấm bộ tiêu chí WHO snapshot từ template) → hội đồng →
quyết định tiếp nhận (submit) ⇒ sinh một ``Asset Commissioning`` Draft cho MỖI chiếc
(ADR-IMM04-E7-01) ⇒ phiếu chỉ rời Draft khi offer ``Received in Hospital`` (BR-04-46) ⇒
nghiệm thu IMM-04 sẵn có mint ``AC Asset`` mang ``donation_offer`` (BR-04-41/52) ⇒ mọi phiếu
kết thúc thì offer tự ``Closed`` (BR-04-47).

Phụ thuộc E5 (Đợt 3, chưa gộp): ``AC Asset.asset_origin/funding_source/is_public_asset`` và
``IMM Asset Cost Entry`` — mọi chỗ dùng đều hỏi ``meta.has_field``/``DocType`` trước, nên
code chạy được trước và sau khi E5 gộp (BR-04-44 ghi chi phí: [CHƯA CÀI — chờ E5]).
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import frappe
from frappe.utils import add_days, cint, date_diff, flt, getdate, now_datetime, nowdate

from assetcore.repositories.donation_repo import (
    DT_ASSET,
    DT_COMM,
    DT_DEPT,
    DT_MODEL,
    DT_OFFER,
    DT_TEMPLATE,
    DonationRepo as Repo,
)
from assetcore.services.shared import ServiceError, legal_config, rbac
from assetcore.utils.lifecycle import create_lifecycle_event, log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, render

# ─── Hằng nghiệp vụ ───────────────────────────────────────────────────────────

SOURCE_PURCHASE = "Mua sắm"
SOURCE_DONATION = "Tài trợ, viện trợ, tặng cho"
#: ``AC Asset.asset_origin`` / ``funding_source`` (E5 — chỉ ghi khi field tồn tại).
ORIGIN_DONATION = "Tài trợ, viện trợ, tặng cho"
FUNDING_DONATION = "Tài trợ"

DONOR_CONTRACTOR = "Nhà thầu (tặng kèm hợp đồng)"
CONDITION_USED = "Đã qua sử dụng"
APPLIES_USED = "Thiết bị đã qua sử dụng"

ANSWER_PASS = "Đạt"
ANSWER_FAIL = "Không đạt"
ANSWER_NA = "Không áp dụng"
ANSWERS = (ANSWER_PASS, ANSWER_FAIL, ANSWER_NA)

CONCLUSION_ACCEPT = "Chấp nhận"
CONCLUSION_CONDITIONAL = "Chấp nhận có điều kiện"
CONCLUSION_DECLINE = "Từ chối"

VALUATION_NEEDS_FILE = ("Thẩm định giá", "Hội đồng đánh giá")

#: Cấp thẩm quyền — thứ tự từ thấp tới cao (BR-04-37, cùng 3 cấp như E4).
AUTHORITY_LEVELS = ("Thủ trưởng đơn vị", "Cơ quan quản lý cấp trên",
                    "Bộ trưởng / Chủ tịch UBND tỉnh")

#: Mã câu "số lưu hành / giấy phép nhập khẩu" trong template (BR-04-34).
REGISTRATION_ITEM_KEY = "REG-01"

COMM_RELEASED = "Clinical Release"
COMM_RETURNED = "Return To Vendor"
COMM_TERMINAL = (COMM_RELEASED, COMM_RETURNED)

PARAM_REMINDER_DAYS = "DONATION_STEP_REMINDER_DAYS"

WORKFLOW_NAME = "IMM-04 Donation Offer Workflow"


class DonState:
    RECEIVED = "Received"
    ASSESSMENT = "Technical Assessment"
    COMMITTEE = "Committee Review"
    PENDING = "Pending Decision"
    ACCEPTED = "Accepted"
    IN_HOSPITAL = "Received in Hospital"
    CLOSED = "Closed"
    DECLINED = "Declined"
    WITHDRAWN = "Withdrawn"
    CANCELLED = "Cancelled"
    ALL = (RECEIVED, ASSESSMENT, COMMITTEE, PENDING, ACCEPTED, IN_HOSPITAL, CLOSED, DECLINED,
           WITHDRAWN, CANCELLED)
    TERMINAL = (CLOSED, DECLINED, WITHDRAWN, CANCELLED)
    #: Đứng lâu ở các bước này ⇒ nhắc (BR-04-53; bỏ trạng thái cuối và Received in Hospital).
    REMINDABLE = (RECEIVED, ASSESSMENT, COMMITTEE, PENDING, ACCEPTED)
    #: Phiếu nghiệm thu nguồn tài trợ được rời Draft (BR-04-46).
    HANDED_OVER = (IN_HOSPITAL, CLOSED)


class DonAction:
    SEND_ASSESSMENT = "Giao đánh giá kỹ thuật"
    WITHDRAW = "Bên tặng rút"
    SUBMIT_COMMITTEE = "Trình hội đồng"
    RETURN_ASSESSMENT = "Trả lại đánh giá"
    DECLINE = "Từ chối tiếp nhận"
    SUBMIT_DECISION = "Trình quyết định"
    DECLINE_DECISION = "Không đồng ý tiếp nhận"
    ACCEPT = "Quyết định tiếp nhận"
    CONFIRM_RECEIVED = "Xác nhận đã bàn giao"
    CLOSE = "Hoàn tất tiếp nhận"
    CANCEL = "Huỷ tiếp nhận"


#: Khoá API (05 §P1-E7 ``transition_donation_offer.action``) → nhãn hành động workflow.
ACTION_KEYS: dict[str, str] = {
    "send_assessment": DonAction.SEND_ASSESSMENT,
    "withdraw": DonAction.WITHDRAW,
    "submit_committee": DonAction.SUBMIT_COMMITTEE,
    "return_assessment": DonAction.RETURN_ASSESSMENT,
    "decline": DonAction.DECLINE,
    "submit_decision": DonAction.SUBMIT_DECISION,
    "decline_decision": DonAction.DECLINE_DECISION,
    "accept": DonAction.ACCEPT,
    "confirm_received": DonAction.CONFIRM_RECEIVED,
}
_KEY_BY_LABEL = {v: k for k, v in ACTION_KEYS.items()}

_ADMIN = frozenset({"AssetCore Super Admin", "System Manager"})
_DM = frozenset({"Donation Manager"}) | _ADMIN
_DU = frozenset({"Donation User", "Donation Manager"}) | _ADMIN

#: SSoT state machine — guard TC-IMM04-E7-WF-01 đối chiếu fixture workflow + DocPerm.
DON_TRANSITIONS: dict[str, list[tuple[str, str, frozenset]]] = {
    DonState.RECEIVED: [(DonAction.SEND_ASSESSMENT, DonState.ASSESSMENT, _DU),
                        (DonAction.WITHDRAW, DonState.WITHDRAWN, _DM)],
    DonState.ASSESSMENT: [(DonAction.SUBMIT_COMMITTEE, DonState.COMMITTEE, _DU),
                          (DonAction.WITHDRAW, DonState.WITHDRAWN, _DM)],
    DonState.COMMITTEE: [(DonAction.RETURN_ASSESSMENT, DonState.ASSESSMENT, _DM),
                         (DonAction.DECLINE, DonState.DECLINED, _DM),
                         (DonAction.SUBMIT_DECISION, DonState.PENDING, _DM)],
    DonState.PENDING: [(DonAction.DECLINE_DECISION, DonState.DECLINED, _DM),
                       (DonAction.ACCEPT, DonState.ACCEPTED, _DM)],
    DonState.ACCEPTED: [(DonAction.CONFIRM_RECEIVED, DonState.IN_HOSPITAL, _DU),
                        (DonAction.CANCEL, DonState.CANCELLED, _DM)],
    DonState.IN_HOSPITAL: [(DonAction.CLOSE, DonState.CLOSED, _ADMIN)],
}

#: Hậu tố audit ``donation_offer_<hậu tố>`` theo trạng thái đích (04 §P1-E7.5).
_STATE_EVENT_SUFFIX = {
    DonState.ASSESSMENT: "assessment",
    DonState.COMMITTEE: "committee_review",
    DonState.PENDING: "pending_decision",
    DonState.ACCEPTED: "accepted",
    DonState.IN_HOSPITAL: "received_in_hospital",
    DonState.CLOSED: "closed",
    DonState.DECLINED: "declined",
    DonState.WITHDRAWN: "withdrawn",
    DonState.CANCELLED: "cancelled",
}

#: Trường người dùng được sửa theo trạng thái (update_donation_offer — BR theo bước).
_HEADER_FIELDS = ("donor_name", "donor_type", "donor_country", "donor_contact", "contract_ref",
                  "donation_form", "program_name", "linked_needs_request", "receiving_department",
                  "conditions_attached")
_VALUATION_FIELDS = ("valuation_method", "recognized_value", "valuation_file")
_DECISION_FIELDS = ("decision_no", "decision_date", "decision_file") + _VALUATION_FIELDS
_COMMITTEE_FIELDS = ("committee_conclusion", "remediation_plan", "committee_minutes_file",
                     "authority_rule_ref")
EDITABLE_BY_STATE: dict[str, tuple[str, ...]] = {
    DonState.RECEIVED: _HEADER_FIELDS + ("items", "used_equipment_permit_file",
                                         "norm_exceed_reason"),
    DonState.ASSESSMENT: _HEADER_FIELDS + ("items", "used_equipment_permit_file",
                                           "norm_exceed_reason"),
    DonState.COMMITTEE: _COMMITTEE_FIELDS + ("used_equipment_permit_file", "norm_exceed_reason",
                                             "decline_reason") + _VALUATION_FIELDS,
    DonState.PENDING: _DECISION_FIELDS + ("used_equipment_permit_file", "item_values",
                                          "decline_reason", "committee_minutes_file"),
    DonState.ACCEPTED: ("hospital_costs", "received_date", "handover_minutes"),
    DonState.IN_HOSPITAL: ("hospital_costs",),
}
_ITEM_FIELDS = ("device_model", "model_description", "qty", "condition", "manufacture_year",
                "serial_nos", "registration_no", "import_permit_no", "declared_unit_value",
                "recognized_unit_value", "condition_report_file", "decontamination_confirmed",
                "remaining_life_years")

#: Giá trị bổ sung mỗi hành động được phép mang theo (``values`` của transition).
_ACTION_VALUES: dict[str, tuple[str, ...]] = {
    DonAction.WITHDRAW: ("cancel_reason",),
    DonAction.SUBMIT_COMMITTEE: ("norm_exceed_reason",),
    DonAction.DECLINE: ("decline_reason", "committee_conclusion", "committee_minutes_file"),
    DonAction.SUBMIT_DECISION: ("committee_conclusion", "remediation_plan",
                                "committee_minutes_file"),
    DonAction.DECLINE_DECISION: ("decline_reason", "decision_no", "decision_date",
                                 "decision_file"),
    DonAction.ACCEPT: _DECISION_FIELDS + ("used_equipment_permit_file", "item_values"),
    DonAction.CONFIRM_RECEIVED: ("received_date", "handover_minutes"),
}


# ═════════════════════════════════════════════════════════════════════════════
# Hàm thuần (không DB) — test ở test_donation_rules_e7.py
# ═════════════════════════════════════════════════════════════════════════════


def _g(row: Any, key: str, default: Any = None) -> Any:
    return row.get(key, default) if isinstance(row, dict) else getattr(row, key, default)


def compute_assessment(rows: list) -> dict:
    """BR-04-32/33 — điểm = Đạt / (Đạt + Không đạt) × 100 (bỏ Không áp dụng).

    Trả ``{score, critical_fail, unanswered, failed, problems}``; ``problems`` liệt kê câu
    chặn rời Technical Assessment (chưa trả lời, Không đạt thiếu ghi chú, câu bắt buộc chọn
    Không áp dụng).
    """
    passed = failed_n = 0
    critical_fail = 0
    unanswered: list[int] = []
    failed: list[dict] = []
    problems: list[str] = []
    for i, r in enumerate(rows or [], start=1):
        idx = cint(_g(r, "idx")) or i
        ans = (_g(r, "answer") or "").strip()
        crit = cint(_g(r, "is_critical"))
        if ans == ANSWER_PASS:
            passed += 1
        elif ans == ANSWER_FAIL:
            failed_n += 1
            failed.append({"idx": idx, "question": _g(r, "question"), "is_critical": crit,
                           "criterion_group": _g(r, "criterion_group"), "note": _g(r, "note")})
            if crit:
                critical_fail = 1
            if not (_g(r, "note") or "").strip():
                problems.append(f"câu {idx} Không đạt chưa có ghi chú")
        elif ans == ANSWER_NA:
            if crit:
                problems.append(f"câu bắt buộc {idx} không được chọn Không áp dụng")
        else:
            unanswered.append(idx)
            problems.append(f"câu {idx} chưa trả lời")
    denom = passed + failed_n
    score = round(passed * 100.0 / denom, 2) if denom else 0.0
    failed.sort(key=lambda f: (-f["is_critical"], f["idx"]))
    return {"score": score, "critical_fail": critical_fail, "unanswered": unanswered,
            "failed": failed, "problems": problems}


def allocate_recognized_value(items: list, total: Any) -> list[float]:
    """BR-04-39 — giá trị ghi sổ từng chiếc theo thứ tự dòng × ``qty``.

    1. Mọi dòng có ``recognized_unit_value`` > 0 ⇒ dùng nguyên; Σ phải bằng ``total``.
    2. Không thì theo tỷ lệ ``declared_unit_value``; tất cả kê khai 0 ⇒ chia đều.
    Làm tròn đến đồng, phần lẻ dồn vào chiếc cuối.
    """
    total = flt(total)
    units: list[tuple[float, float]] = []  # (recognized, declared) mỗi chiếc
    for r in items or []:
        for _ in range(max(0, cint(_g(r, "qty")))):
            units.append((flt(_g(r, "recognized_unit_value")), flt(_g(r, "declared_unit_value"))))
    if not units:
        return []
    if all(rec > 0 for rec, _d in units):
        values = [rec for rec, _d in units]
        if abs(sum(values) - total) >= 0.5:
            nthrow(MSG.DON_ALLOCATION_MISMATCH, allocated=_money(sum(values)), total=_money(total))
        return values
    weights = [d for _r, d in units]
    if sum(weights) <= 0:
        weights = [1.0] * len(units)
    wsum = sum(weights)
    out = [float(round(total * w / wsum)) for w in weights[:-1]]
    out.append(round(total - sum(out), 2))
    return out


def resolve_donation_authority(form: str, value: Any, on_date: Any, rules: list, *,
                               public: bool) -> dict:
    """BR-04-37 — cấp thẩm quyền theo bảng phân cấp còn hiệu lực; nhiều dòng ⇒ cấp cao nhất.

    Bệnh viện không áp quy định tài sản công ⇒ ``Thủ trưởng đơn vị``, không cần bảng.
    """
    if not public:
        return {"authority_level": AUTHORITY_LEVELS[0],
                "legal_reference": "Bệnh viện không áp quy định tài sản công"}
    value = flt(value)
    hits = []
    for r in rules or []:
        if _g(r, "donation_form") != form:
            continue
        if not legal_config.is_effective(r, on_date):
            continue
        lo = flt(_g(r, "min_value"))
        hi = flt(_g(r, "max_value"))
        if value < lo or (hi and value >= hi):
            continue
        hits.append(r)
    if not hits:
        nthrow(MSG.DON_AUTHORITY_RULE_MISSING, form=form or "—", value=_money(value))

    def rank(r: Any) -> int:
        lvl = _g(r, "authority_level")
        return AUTHORITY_LEVELS.index(lvl) if lvl in AUTHORITY_LEVELS else -1

    best = max(hits, key=rank)
    return {"authority_level": _g(best, "authority_level"),
            "legal_reference": _g(best, "legal_reference") or ""}


def split_serials(text: str | None) -> list[str]:
    """Số serial — mỗi dòng một số (chấp nhận dấu phẩy, chấm phẩy)."""
    raw = (text or "").replace(";", "\n").replace(",", "\n")
    return [s.strip() for s in raw.splitlines() if s.strip()]


def registration_missing_rows(items: list) -> list[int]:
    """BR-04-34 — dòng thiếu cả số lưu hành lẫn giấy phép nhập khẩu."""
    return [cint(_g(r, "idx")) or i for i, r in enumerate(items or [], start=1)
            if not (_g(r, "registration_no") or "").strip()
            and not (_g(r, "import_permit_no") or "").strip()]


# ═════════════════════════════════════════════════════════════════════════════
# Template bộ tiêu chí (ADR-IMM04-E7-03)
# ═════════════════════════════════════════════════════════════════════════════

CRITERION_GROUPS = (
    "Nhu cầu và phù hợp với kế hoạch",
    "Chất lượng, an toàn và tình trạng thiết bị",
    "Pháp lý lưu hành",
    "Hạ tầng và điều kiện lắp đặt",
    "Vật tư tiêu hao và phụ tùng",
    "Tài liệu, đào tạo",
    "Bảo trì, hỗ trợ kỹ thuật",
    "Chi phí vận hành và xử lý cuối đời",
)


def validate_template(doc) -> None:
    """Template: đủ 8 nhóm; tối đa một template mặc định hiệu lực chồng thời gian."""
    legal_config.validate_legal_config(doc)
    have = {r.criterion_group for r in doc.get("items") or []}
    missing = [g for g in CRITERION_GROUPS if g not in have]
    if missing:
        nthrow(MSG.DON_TEMPLATE_GROUP_MISSING, groups=", ".join(missing))
    for i, r in enumerate(doc.get("items") or [], start=1):
        if not r.item_key:
            r.item_key = f"Q-{i:02d}"
        if not r.sort_order:
            r.sort_order = i * 10
    if not cint(doc.is_default):
        return
    for other in Repo.default_templates():
        if other.name == doc.name:
            continue
        if legal_config.ranges_overlap(doc.effective_from, doc.effective_to,
                                       other.effective_from, other.effective_to):
            nthrow(MSG.DON_TEMPLATE_DEFAULT_OVERLAP, other=other.name)


def default_template(on_date: Any = None) -> str | None:
    d = getdate(on_date or nowdate())
    for t in Repo.default_templates():
        if legal_config.is_effective(t, d):
            return t.name
    return None


def snapshot_checklist(doc, template: str | None = None) -> int:
    """BR-04-31 — chép câu hỏi từ template; câu "đã qua sử dụng" chỉ khi có dòng như vậy.

    Không xoá câu đã có (kể cả khi bỏ dòng đã qua sử dụng sau đó). Trả số câu thêm mới.
    """
    template = template or doc.get("checklist_template")
    if not template:
        return 0
    used = any(r.condition == CONDITION_USED for r in doc.get("items") or [])
    have = {r.template_item for r in doc.get("assessment") or [] if r.template_item}
    added = 0
    for it in Repo.template_items(template):
        key = it.item_key or it.name
        if key in have:
            continue
        if it.applies_to == APPLIES_USED and not used:
            continue
        doc.append("assessment", {"criterion_group": it.criterion_group,
                                  "question": it.question, "is_critical": cint(it.is_critical),
                                  "template_item": key})
        added += 1
    return added


# ═════════════════════════════════════════════════════════════════════════════
# Controller hooks — IMM Donation Offer
# ═════════════════════════════════════════════════════════════════════════════


def before_insert_offer(doc) -> None:
    """BR-04-30/31 — hồ sơ bệnh viện đủ; chụp bộ tiêu chí từ template mặc định."""
    from assetcore.services.hospital_profile import require_complete_profile

    require_complete_profile()
    # Trạng thái khởi đầu ``Received`` là ``default`` của field ``workflow_state`` trong
    # DocType (metadata) — KHÔNG gán tay trục trạng thái ở đây (ADR-CORE-01).
    if not doc.get("checklist_template"):
        doc.checklist_template = default_template()
    if not doc.checklist_template:
        nthrow(MSG.DON_TEMPLATE_MISSING)
    snapshot_checklist(doc)
    doc.state_changed_on = now_datetime()


def _prev_state(doc) -> str:
    before = doc.get_doc_before_save()
    return (before.workflow_state if before else "") or ""


def validate_offer(doc) -> None:
    """``validate`` — trường tính + BR theo trạng thái đích (``workflow_state`` mới vs cũ)."""
    _assert_service_write(doc)
    items = doc.get("items") or []
    if not items or any(cint(r.qty) < 1 for r in items):
        nthrow(MSG.DON_ITEMS_REQUIRED)
    if doc.donor_type == DONOR_CONTRACTOR and not doc.get("contract_ref"):
        nthrow(MSG.DON_CONTRACT_REF_REQUIRED)
    doc.has_used_equipment = 1 if any(r.condition == CONDITION_USED for r in items) else 0
    if doc.docstatus == 0 and not doc.is_new():
        snapshot_checklist(doc)
    enforce_registration_criterion(doc)
    res = compute_assessment(doc.get("assessment"))
    doc.assessment_score = res["score"]
    doc.critical_fail = res["critical_fail"]
    if doc.docstatus == 0:
        evaluate_item_norms(doc)
    check_conclusion(doc)
    prev = _prev_state(doc)
    cur = doc.workflow_state or DonState.RECEIVED
    if prev and prev != cur:
        doc.state_changed_on = now_datetime()
        _check_entering(doc, cur, res)


def _check_entering(doc, state: str, res: dict | None = None) -> None:
    if state == DonState.COMMITTEE:
        check_leave_assessment(doc, res)
    elif state == DonState.PENDING:
        check_committee_to_decision(doc)
    elif state == DonState.DECLINED:
        check_decline(doc)
    elif state == DonState.WITHDRAWN:
        if not (doc.get("cancel_reason") or "").strip():
            nthrow(MSG.DON_CANCEL_REASON_REQUIRED)


def enforce_registration_criterion(doc) -> None:
    """BR-04-34 — dòng thiếu số lưu hành và GPNK ⇒ câu pháp lý lưu hành = Không đạt (khoá)."""
    missing = registration_missing_rows(doc.get("items"))
    if not missing:
        return
    note = f"Tự động: dòng thiết bị {', '.join(map(str, missing))} chưa có số lưu hành hoặc GPNK."
    for r in doc.get("assessment") or []:
        if r.template_item == REGISTRATION_ITEM_KEY and r.answer != ANSWER_FAIL:
            r.answer = ANSWER_FAIL
            r.note = r.note or note


def evaluate_item_norms(doc) -> list[dict]:
    """BR-04-36 — đối chiếu định mức E5 cho từng dòng có model (chỉ cảnh báo, Q5)."""
    from assetcore.services import imm01_norm

    out = []
    for r in doc.get("items") or []:
        if not r.device_model:
            r.norm_status = ""
            out.append({"idx": r.idx, "exceeds_norm": 0, "has_norm": False})
            continue
        etype = imm01_norm.resolve_equipment_type(r.device_model, None)
        res = imm01_norm.evaluate(etype, doc.receiving_department, cint(r.qty),
                                  check_enabled=False)
        if not res.get("has_norm"):
            r.norm_status = "Chưa có định mức" if etype else "Chưa gắn chủng loại"
        elif res.get("exceeds_norm"):
            r.norm_status = (f"Vượt định mức ({res['current_qty']}+{res['in_procurement_qty']}"
                             f"+{cint(r.qty)} > {res['norm_max_qty']})")
        else:
            r.norm_status = "Trong định mức"
        out.append({"idx": r.idx, "device_model": r.device_model, "equipment_type": etype,
                    "exceeds_norm": cint(res.get("exceeds_norm")), "has_norm": res.get("has_norm"),
                    "norm_status": r.norm_status, "message": res.get("message")})
    return out


def _norm_exceeded_rows(doc) -> list[int]:
    return [r.idx for r in doc.get("items") or []
            if (r.norm_status or "").startswith("Vượt định mức")]


def check_conclusion(doc) -> None:
    """BR-04-32 — kết luận hội đồng nhất quán với tiêu chí bắt buộc."""
    concl = doc.get("committee_conclusion")
    if concl == CONCLUSION_ACCEPT and cint(doc.critical_fail):
        crit = compute_assessment(doc.get("assessment"))["failed"]
        names = "; ".join(f["question"] for f in crit if f["is_critical"])[:300]
        nthrow(MSG.DON_CRITICAL_FAIL_ACCEPT, criteria=names or "—")
    if concl == CONCLUSION_CONDITIONAL and not (doc.get("remediation_plan") or "").strip():
        nthrow(MSG.DON_REMEDIATION_REQUIRED)


def check_leave_assessment(doc, res: dict | None = None) -> None:
    """D03 — BR-04-33 (đủ câu trả lời), BR-04-35 (hồ sơ máy cũ), BR-04-36 (lý do vượt ĐM)."""
    res = res or compute_assessment(doc.get("assessment"))
    if res["problems"] or not doc.get("assessment"):
        detail = "; ".join(res["problems"][:5]) or "chưa có câu hỏi"
        nthrow(MSG.DON_UNANSWERED_CRITERIA, count=len(res["problems"]) or 1, detail=detail)
    used_missing = [r.idx for r in doc.get("items") or [] if r.condition == CONDITION_USED
                    and (not r.condition_report_file or not cint(r.decontamination_confirmed))]
    if used_missing:
        nthrow(MSG.DON_USED_EQUIPMENT_REPORT_REQUIRED, rows=_rows(used_missing))
    exceeded = _norm_exceeded_rows(doc)
    if exceeded and not (doc.get("norm_exceed_reason") or "").strip():
        nthrow(MSG.DON_NORM_REASON_REQUIRED, rows=_rows(exceeded))


def _authority_value(doc) -> float:
    if flt(doc.get("recognized_value")):
        return flt(doc.recognized_value)
    return sum(flt(r.declared_unit_value) * cint(r.qty) for r in doc.get("items") or [])


def apply_authority(doc) -> dict:
    """BR-04-37 — ghi ``authority_level`` + ``authority_rule_ref``."""
    from assetcore.services.hospital_profile import public_asset_rules_apply

    res = resolve_donation_authority(doc.donation_form, _authority_value(doc), nowdate(),
                                     Repo.authority_rules(), public=public_asset_rules_apply())
    doc.authority_level = res["authority_level"]
    doc.authority_rule_ref = (res["legal_reference"] or "")[:140]
    return res


def check_committee_to_decision(doc) -> None:
    """D06 — kết luận chấp nhận (có điều kiện), biên bản họp, thẩm quyền (BR-04-32/37)."""
    missing = []
    if doc.get("committee_conclusion") not in (CONCLUSION_ACCEPT, CONCLUSION_CONDITIONAL):
        missing.append("kết luận Chấp nhận / Chấp nhận có điều kiện")
    if not doc.get("committee_minutes_file"):
        missing.append("biên bản họp hội đồng")
    if missing:
        nthrow(MSG.DON_COMMITTEE_FIELDS_REQUIRED, missing=", ".join(missing))
    check_conclusion(doc)
    apply_authority(doc)


def check_decline(doc) -> None:
    """D05/D07 — BR-04-48: lý do từ chối bắt buộc; từ hội đồng cần biên bản họp."""
    if not (doc.get("decline_reason") or "").strip():
        nthrow(MSG.DON_DECLINE_REASON_REQUIRED)
    if _prev_state(doc) == DonState.COMMITTEE and not doc.get("committee_minutes_file"):
        nthrow(MSG.DON_COMMITTEE_FIELDS_REQUIRED, missing="biên bản họp hội đồng")


def assert_acceptable(doc) -> list[float]:
    """D08 — BR-04-35/38/39: đủ điều kiện ghi quyết định tiếp nhận. Trả giá trị từng chiếc."""
    missing = []
    if doc.get("committee_conclusion") not in (CONCLUSION_ACCEPT, CONCLUSION_CONDITIONAL):
        missing.append("kết luận hội đồng chấp nhận")
    for f, label in (("decision_no", "số quyết định"), ("decision_date", "ngày quyết định"),
                     ("decision_file", "tệp quyết định"),
                     ("valuation_method", "cách xác định giá trị")):
        if not doc.get(f):
            missing.append(label)
    if flt(doc.get("recognized_value")) <= 0:
        missing.append("giá trị ghi sổ lớn hơn 0")
    if doc.get("valuation_method") in VALUATION_NEEDS_FILE and not doc.get("valuation_file"):
        missing.append("tệp thẩm định / biên bản định giá")
    no_model = [r.idx for r in doc.get("items") or [] if not r.device_model]
    if no_model:
        missing.append(f"model thiết bị ở dòng {_rows(no_model)}")
    if missing:
        nthrow(MSG.DON_DECISION_FIELDS_REQUIRED, missing=", ".join(missing))
    check_conclusion(doc)
    for r in doc.get("items") or []:
        serials = split_serials(r.serial_nos)
        if serials and len(serials) != cint(r.qty):
            nthrow(MSG.DON_SERIAL_COUNT_MISMATCH, row=r.idx, serials=len(serials), qty=r.qty)
    if cint(doc.get("has_used_equipment")) and not doc.get("used_equipment_permit_file"):
        nthrow(MSG.DON_USED_EQUIPMENT_PERMIT_REQUIRED)
    return allocate_recognized_value(doc.get("items"), doc.recognized_value)


def check_handover(doc) -> None:
    """D09 — BR-04-46: ngày nhận + biên bản bàn giao."""
    if not doc.get("received_date") or not doc.get("handover_minutes"):
        nthrow(MSG.DON_HANDOVER_REQUIRED)


def before_submit_offer(doc) -> None:
    assert_acceptable(doc)
    apply_authority(doc)


def on_update_offer(doc) -> None:
    _log_state_change(doc)


def on_submit_offer(doc) -> None:
    """D08 — sinh phiếu nghiệm thu từng chiếc (BR-04-40) + audit + thông báo."""
    _log_state_change(doc)
    created = create_commissionings(doc)
    _notify_roles(("Commissioning Manager", "Donation User"), MSG.DON_ACCEPTED_COMMISSIONINGS,
                  doc, name=doc.name, count=len(created))


def before_update_after_submit_offer(doc) -> None:
    _assert_service_write(doc)  # validate không chạy khi sửa sau submit
    prev = _prev_state(doc)
    cur = doc.workflow_state
    if prev != cur:
        doc.state_changed_on = now_datetime()
        if cur == DonState.IN_HOSPITAL:
            check_handover(doc)


def on_update_after_submit_offer(doc) -> None:
    _log_state_change(doc)


def before_cancel_offer(doc) -> None:
    """BR-04-49 — chỉ huỷ khi mọi phiếu còn Draft; xoá phiếu Draft (ghi audit)."""
    _assert_service_write(doc)
    if not (doc.get("cancel_reason") or "").strip():
        nthrow(MSG.DON_CANCEL_REASON_REQUIRED)
    rows = Repo.commissionings(doc.name)
    started = [c.name for c in rows if c.docstatus != 0 or (c.workflow_state or "Draft") != "Draft"]
    if started:
        nthrow(MSG.DON_CANCEL_COMMISSIONING_STARTED, commissionings=", ".join(started[:5]))
    for c in rows:
        _audit("donation_commissioning_cancelled", doc.name,
               f"Huỷ phiếu nghiệm thu Draft {c.name} (dòng {c.donation_item_row}, chiếc "
               f"{c.donation_unit_index}) do huỷ đề nghị tài trợ: {doc.cancel_reason}")
        frappe.delete_doc(DT_COMM, c.name, ignore_permissions=True, force=True)
    doc.commissioning_count = 0


def on_cancel_offer(doc) -> None:
    _log_state_change(doc)
    Repo.set_offer(doc.name, {"commissioning_count": 0, "commissioning_closed_count": 0})


def _log_state_change(doc) -> None:
    prev = _prev_state(doc)
    cur = doc.workflow_state or DonState.RECEIVED
    if prev == cur:
        return
    if not prev:
        _audit("donation_offer_created", doc.name,
               f"Ghi nhận đề nghị tài trợ của {doc.donor_name} ({doc.donation_form})",
               to_status=cur)
        return
    suffix = _STATE_EVENT_SUFFIX.get(cur)
    if not suffix:
        return
    _audit(f"donation_offer_{suffix}", doc.name,
           f"Đề nghị tài trợ {doc.name}: {_label(prev)} → {_label(cur)}",
           from_status=prev, to_status=cur)
    if cur == DonState.COMMITTEE:
        _notify_roles(("Donation Manager",), MSG.DON_COMMITTEE_REVIEW, doc, name=doc.name,
                      donor=doc.donor_name)


# ═════════════════════════════════════════════════════════════════════════════
# Sinh phiếu nghiệm thu (BR-04-40) + liên kết IMM-04 (BR-04-41/42/46/47)
# ═════════════════════════════════════════════════════════════════════════════


def create_commissionings(doc) -> list[str]:
    """Một ``Asset Commissioning`` Draft mỗi chiếc; idempotent theo (offer, dòng, chiếc)."""
    values = allocate_recognized_value(doc.get("items"), doc.recognized_value)
    created: list[str] = []
    pos = 0
    expected = add_days(doc.get("decision_date") or nowdate(), 30)
    for row in doc.get("items") or []:
        serials = split_serials(row.serial_nos)
        for i in range(1, cint(row.qty) + 1):
            price = values[pos] if pos < len(values) else 0
            pos += 1
            if Repo.commissioning_for_unit(doc.name, row.name, i):
                continue
            comm = frappe.get_doc({
                "doctype": DT_COMM,
                "source_type": SOURCE_DONATION,
                "donation_offer": doc.name,
                "donation_item_row": row.name,
                "donation_unit_index": i,
                "master_item": row.device_model,
                "clinical_dept": doc.receiving_department,
                "vendor_serial_no": serials[i - 1] if i <= len(serials) else "",
                "purchase_price": price,
                "expected_installation_date": expected,
                "asset_description": _unit_description(doc, row, i),
            })
            comm.flags.ignore_permissions = True  # người submit đã qua DocPerm offer
            comm.flags.from_donation_offer = True  # BR-04-40: chỉ đường này được sinh phiếu tài trợ
            comm.insert()
            created.append(comm.name)
            _audit("donation_commissioning_created", doc.name,
                   f"Sinh phiếu nghiệm thu {comm.name} — dòng {row.idx}, chiếc {i}/{row.qty}, "
                   f"giá trị ghi sổ {_money(price)}")
    total = len(Repo.commissionings(doc.name))
    Repo.set_offer(doc.name, {"commissioning_count": total})
    doc.commissioning_count = total
    return created


def _unit_description(doc, row, i: int) -> str:
    model = row.model_description or row.device_model or ""
    return f"{model} — tài trợ {doc.name} ({i}/{row.qty})"[:140]


def is_donation_commissioning(doc) -> bool:
    return (doc.get("source_type") or SOURCE_PURCHASE) == SOURCE_DONATION


def _source_keys(d) -> tuple:
    return ((d.get("source_type") or SOURCE_PURCHASE), d.get("donation_offer") or "",
            d.get("donation_item_row") or "", cint(d.get("donation_unit_index")))


def _source_keys_changed(doc) -> bool:
    """Nguồn phiếu (loại, offer, dòng, chiếc) bất biến sau khi tạo — chống trỏ lại sang offer khác."""
    before = None if doc.is_new() else doc.get_doc_before_save()
    return before is not None and _source_keys(before) != _source_keys(doc)


def validate_commissioning_source(doc, method: str | None = None) -> None:
    """``Asset Commissioning.validate`` — BR-04-40 (chỉ sinh từ offer), BR-04-46 (chờ bàn giao)."""
    if not doc.meta.has_field("source_type"):
        return
    doc.source_type = doc.get("source_type") or SOURCE_PURCHASE
    if _source_keys_changed(doc):
        nthrow(MSG.DON_MANUAL_COMMISSIONING_FORBIDDEN)  # khoá nguồn không đổi sau khi sinh
    if not is_donation_commissioning(doc):
        return
    if doc.is_new() and not doc.flags.get("from_donation_offer"):
        nthrow(MSG.DON_MANUAL_COMMISSIONING_FORBIDDEN)
    offer = doc.get("donation_offer")
    head = Repo.offer_header(offer) if offer else {}
    if not head or cint(head.get("docstatus")) != 1:
        nthrow(MSG.DON_MANUAL_COMMISSIONING_FORBIDDEN)
    state = doc.workflow_state or "Draft"
    if state != "Draft" and head.get("workflow_state") not in DonState.HANDED_OVER:
        before = doc.get_doc_before_save()
        if before is None or (before.workflow_state or "Draft") == "Draft":
            nthrow(MSG.DON_NOT_RECEIVED_YET, offer=offer,
                   state=_label(head.get("workflow_state")))


def on_commissioning_finished(doc, method: str | None = None) -> None:
    """``Asset Commissioning.on_submit`` (Clinical Release / Return To Vendor) — BR-04-47."""
    offer = doc.get("donation_offer")
    if not offer or not is_donation_commissioning(doc):
        return
    refresh_offer_progress(offer)


def refresh_offer_progress(offer: str) -> dict:
    rows = Repo.commissionings(offer)
    live = [c for c in rows if c.docstatus < 2]
    done = [c for c in live if c.docstatus == 1 and c.workflow_state in COMM_TERMINAL]
    Repo.set_offer(offer, {"commissioning_count": len(live),
                           "commissioning_closed_count": len(done)})
    head = Repo.offer_header(offer)
    closed = False
    if live and len(done) == len(live) and head.get("workflow_state") == DonState.IN_HOSPITAL:
        _system_transition(offer, DonAction.CLOSE)
        closed = True
        released = sum(1 for c in done if c.workflow_state == COMM_RELEASED)
        _notify_roles(("Donation Manager", "Asset Accountant"), MSG.DON_CLOSED,
                      frappe.get_doc(DT_OFFER, offer), name=offer, released=released,
                      returned=len(done) - released)
    return {"count": len(live), "closed_count": len(done), "closed": closed}


# ─── AC Asset (BR-04-41/42/52) ───────────────────────────────────────────────


def apply_donation_on_mint(doc, method: str | None = None) -> None:
    """``AC Asset.before_insert`` — mint từ phiếu nghiệm thu nguồn tài trợ (BR-04-41)."""
    ref = doc.get("commissioning_ref")
    if not ref or not doc.meta.has_field("donation_offer"):
        return
    src = Repo.commissioning_source(ref)
    if (src.get("source_type") or SOURCE_PURCHASE) != SOURCE_DONATION or not src.get("donation_offer"):
        return
    head = Repo.offer_header(src["donation_offer"])
    doc.donation_offer = src["donation_offer"]
    if head.get("received_date"):
        doc.purchase_date = head["received_date"]
    meta = doc.meta
    if meta.has_field("asset_origin"):
        doc.asset_origin = ORIGIN_DONATION
    if meta.has_field("funding_source"):
        doc.funding_source = FUNDING_DONATION
    if meta.has_field("is_public_asset"):
        from assetcore.services.hospital_profile import public_asset_rules_apply

        third = meta.has_field("ownership") and doc.get("ownership") not in (None, "", "Sở hữu của bệnh viện")
        doc.is_public_asset = 1 if (public_asset_rules_apply() and not third) else 0


def assert_donation_origin(doc, method: str | None = None) -> None:
    """``AC Asset.validate`` — BR-04-42: tài sản nguồn tài trợ phải trỏ offer đã submit."""
    origin = doc.get("asset_origin") if doc.meta.has_field("asset_origin") else None
    offer = doc.get("donation_offer") if doc.meta.has_field("donation_offer") else None
    if origin != ORIGIN_DONATION and not offer:
        return
    if not offer or cint(Repo.offer_header(offer).get("docstatus")) != 1:
        nthrow(MSG.DON_ASSET_ORIGIN_REQUIRES_OFFER)


def on_donation_asset_minted(asset_doc, method: str | None = None) -> None:
    """``AC Asset.after_insert`` — sự kiện ``donation_received`` + audit (BR-04-52)."""
    offer = asset_doc.get("donation_offer")
    if not offer:
        return
    notes = (f"Tiếp nhận tài trợ {offer} qua nghiệm thu {asset_doc.get('commissioning_ref') or '—'}; "
             f"giá trị ghi sổ {_money(asset_doc.get('gross_purchase_amount'))}")
    create_lifecycle_event(asset=asset_doc.name, event_type="donation_received",
                           root_doctype=DT_OFFER, root_record=offer, notes=notes)
    log_audit_event(asset=asset_doc.name, event_type="donation_asset_minted", ref_doctype=DT_OFFER,
                    ref_name=offer, change_summary=notes)
    record_donation_costs(asset_doc, offer)


def record_donation_costs(asset_doc, offer: str) -> int:
    """BR-04-44 — dòng chi phí ``Mua sắm`` = 0 + chi phí bệnh viện tự chi chia đều theo chiếc.

    [CHƯA CÀI — chờ E5] ``IMM Asset Cost Entry`` (spec IMM-00 §P1-E5) chưa có trên nhánh này:
    trả 0, không ghi gì. Khi E5 gộp, gọi ``asset_cost.record`` tại đây.
    """
    if not frappe.db.exists("DocType", "IMM Asset Cost Entry"):
        return 0
    try:
        from assetcore.services import asset_cost  # type: ignore[attr-defined]
    except ImportError:
        return 0
    offer_doc = frappe.get_doc(DT_OFFER, offer)
    units = max(1, cint(offer_doc.commissioning_count))
    n = 0
    if asset_cost.record(asset_doc, "Mua sắm", 0, allow_zero=True):
        n += 1
    for c in offer_doc.get("hospital_costs") or []:
        if asset_cost.record(asset_doc, c.cost_type, flt(c.amount) / units):
            n += 1
    return n


# ═════════════════════════════════════════════════════════════════════════════
# Entry points (Tier 1 gọi) — 05 §P1-E7
# ═════════════════════════════════════════════════════════════════════════════


def _offer_or_404(name: str):
    if not Repo.exists(name):
        nthrow(MSG.DON_NOT_FOUND, name=name or "")
    doc = frappe.get_doc(DT_OFFER, name)
    doc.check_permission("read")
    return doc


def _roles() -> set[str]:
    return set(frappe.get_roles())


def _is_donation_staff() -> bool:
    return bool(_roles() & _DU)


_SERVICE_FLAG = "donation_service_write"


@contextmanager
def _service_write() -> Iterator[None]:
    """Đánh dấu ghi offer đi qua service (khoá trường theo trạng thái/vai trò đã áp)."""
    prev = frappe.flags.get(_SERVICE_FLAG)
    frappe.flags[_SERVICE_FLAG] = True
    try:
        yield
    finally:
        frappe.flags[_SERVICE_FLAG] = prev


def _assert_service_write(doc) -> None:
    """Chặn ghi offer qua API DocType chung (/api/resource, desk) — mọi ghi phải qua service
    để khoá trường ``EDITABLE_BY_STATE`` + giới hạn kế toán có hiệu lực."""
    if (frappe.flags.get(_SERVICE_FLAG) or frappe.session.user == "Administrator"
            or frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch):
        return
    nthrow(MSG.AUTH_FORBIDDEN)


def _check_needs_request_access(nr: str | None) -> None:
    """Không cho liên kết / đọc phiếu nhu cầu mà người dùng không có quyền đọc (chống IDOR)."""
    if nr and not frappe.has_permission("IMM Needs Request", "read", doc=nr):
        nthrow(MSG.AUTH_FORBIDDEN)


def _apply_item_rows(doc, rows: list) -> None:
    existing = {r.name: r for r in doc.get("items") or []}
    keep = []
    for raw in rows or []:
        data = {k: raw.get(k) for k in _ITEM_FIELDS if k in raw}
        row = existing.get(raw.get("name")) if raw.get("name") else None
        if row:
            row.update(data)
        else:
            row = doc.append("items", data)
        keep.append(row)
    doc.set("items", keep)


def _apply_item_values(doc, values: list) -> None:
    by_name = {r.name: r for r in doc.get("items") or []}
    for v in values or []:
        row = by_name.get(v.get("row") or v.get("name"))
        if row is not None and "recognized_unit_value" in v:
            row.recognized_unit_value = flt(v.get("recognized_unit_value"))


def _apply_payload(doc, payload: dict, allowed: tuple[str, ...]) -> None:
    locked = [k for k in payload if k not in allowed and k != "name"]
    if locked:
        nthrow(MSG.DON_FIELD_LOCKED, fields=", ".join(sorted(locked)),
               state=_label(doc.workflow_state))
    for k, v in payload.items():
        if k == "items":
            _apply_item_rows(doc, v)
        elif k == "item_values":
            _apply_item_values(doc, v)
        elif k == "hospital_costs":
            doc.set("hospital_costs", [{f: c.get(f) for f in ("cost_type", "amount", "note")}
                                       for c in v or []])
        elif k != "name":
            doc.set(k, v)


def prefill_from_needs_request(nr: str) -> dict:
    """G-E7-06 — điền sẵn khoa, model, số lượng từ ``IMM Needs Request``."""
    _check_needs_request_access(nr)
    r = Repo.needs_request(nr)
    if not r:
        return {}
    out: dict[str, Any] = {"linked_needs_request": nr}
    if r.get("requesting_department"):
        out["receiving_department"] = r["requesting_department"]
    if r.get("device_model_ref"):
        out["items"] = [{"device_model": r["device_model_ref"], "qty": max(1, cint(r.get("quantity"))),
                         "condition": "Mới"}]
    return out


def create_donation_offer(payload: dict, from_needs_request: str | None = None) -> dict:
    """UC-04-E7-01 — ghi nhận đề nghị tài trợ (BR-04-30/31)."""
    rbac.require("donation.create")
    base = prefill_from_needs_request(from_needs_request) if from_needs_request else {}
    data = {**base, **(payload or {})}
    _check_needs_request_access(data.get("linked_needs_request"))
    doc = frappe.new_doc(DT_OFFER)
    _apply_payload(doc, data, EDITABLE_BY_STATE[DonState.RECEIVED])
    with _service_write():
        doc.insert()
    return get_donation_offer(doc.name)


def update_donation_offer(name: str, payload: dict) -> dict:
    """Sửa trường được phép theo trạng thái; kế toán chỉ sửa trường giá trị."""
    rbac.require("donation.write")
    doc = _offer_or_404(name)
    state = doc.workflow_state or DonState.RECEIVED
    allowed = EDITABLE_BY_STATE.get(state, ())
    if doc.docstatus == 2 or state in DonState.TERMINAL:
        allowed = ()
    if not _is_donation_staff():
        allowed = tuple(f for f in allowed if f in _VALUATION_FIELDS + ("item_values",))
    if "linked_needs_request" in (payload or {}):
        _check_needs_request_access(payload.get("linked_needs_request"))
    _apply_payload(doc, payload or {}, allowed)
    with _service_write():
        doc.save()
    return get_donation_offer(doc.name)


def answer_donation_criteria(name: str, answers: list) -> dict:
    """UC-04-E7-02 — chấm tiêu chí; trả điểm + cờ bắt buộc ngay (BR-04-32/33/34)."""
    rbac.require("donation.write")
    if not _is_donation_staff():  # kế toán có donation.write nhưng KHÔNG chấm tiêu chí
        nthrow(MSG.AUTH_FORBIDDEN)
    doc = _offer_or_404(name)
    state = doc.workflow_state or DonState.RECEIVED
    if doc.docstatus != 0 or state not in (DonState.RECEIVED, DonState.ASSESSMENT):
        nthrow(MSG.DON_ACTION_INVALID, action="Chấm tiêu chí", state=_label(state))
    rows = {r.name: r for r in doc.get("assessment") or []}
    by_idx = {r.idx: r for r in doc.get("assessment") or []}
    for a in answers or []:
        row = rows.get(a.get("row")) or by_idx.get(cint(a.get("idx")))
        if row is None:
            continue
        ans = a.get("answer") or ""
        if ans and ans not in ANSWERS:
            nthrow(MSG.DON_UNANSWERED_CRITERIA, count=1, detail=f"câu {row.idx}: giá trị {ans}")
        if ans == ANSWER_NA and cint(row.is_critical):
            nthrow(MSG.DON_UNANSWERED_CRITERIA, count=1,
                   detail=f"câu bắt buộc {row.idx} không được chọn Không áp dụng")
        if "answer" in a:
            row.answer = ans
        for f in ("note", "evidence"):
            if f in a:
                row.set(f, a.get(f))
    with _service_write():
        doc.save()
    doc.reload()
    return {"name": doc.name, "assessment_score": doc.assessment_score,
            "critical_fail": cint(doc.critical_fail),
            "assessment": [_criterion_dict(doc, r) for r in doc.assessment]}


def _criterion_dict(doc, r) -> dict:
    locked = (r.template_item == REGISTRATION_ITEM_KEY
              and bool(registration_missing_rows(doc.get("items"))))
    return {"name": r.name, "idx": r.idx, "criterion_group": r.criterion_group,
            "question": r.question, "is_critical": cint(r.is_critical), "answer": r.answer or "",
            "evidence": r.evidence, "note": r.note, "template_item": r.template_item,
            "locked": 1 if locked else 0}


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
    with _as_system_user():
        _apply(frappe.get_doc(DT_OFFER, name), action)


def transition_donation_offer(name: str, action: str, values: dict | None = None) -> dict:
    """D01–D09 — ``action`` là khoá API (05 §P1-E7) hoặc nhãn hành động workflow."""
    label = ACTION_KEYS.get(action, action)
    rbac.require("donation.submit" if label == DonAction.ACCEPT else "donation.write")
    doc = _offer_or_404(name)
    state = doc.workflow_state or DonState.RECEIVED
    valid = {a: roles for a, _n, roles in DON_TRANSITIONS.get(state, [])}
    if label not in _KEY_BY_LABEL or label not in valid:
        nthrow(MSG.DON_ACTION_INVALID, action=action or "", state=_label(state))
    if not (_roles() & valid[label]):
        nthrow(MSG.AUTH_FORBIDDEN)
    values = values or {}
    if values:
        _apply_payload(doc, values, _ACTION_VALUES.get(label, ()))
        if doc.docstatus == 0:
            with _service_write():
                doc.save()
        else:
            doc.db_set({k: doc.get(k) for k in values if k in _ACTION_VALUES.get(label, ())
                        and k not in ("item_values", "hospital_costs")}, update_modified=False)
    with _service_write():
        doc = _apply(frappe.get_doc(DT_OFFER, doc.name), label)
    return get_donation_offer(doc.name)


def cancel_donation_offer(name: str, reason: str) -> dict:
    """D11 / BR-04-49 — huỷ sau Accepted khi mọi phiếu nghiệm thu còn Draft."""
    rbac.require("donation.cancel")
    doc = _offer_or_404(name)
    if doc.docstatus != 1 or doc.workflow_state != DonState.ACCEPTED:
        nthrow(MSG.DON_ACTION_INVALID, action=DonAction.CANCEL, state=_label(doc.workflow_state))
    if not (reason or "").strip():
        nthrow(MSG.DON_CANCEL_REASON_REQUIRED)
    started = [c.name for c in Repo.commissionings(doc.name)
               if c.docstatus != 0 or (c.workflow_state or "Draft") != "Draft"]
    if started:
        nthrow(MSG.DON_CANCEL_COMMISSIONING_STARTED, commissionings=", ".join(started[:5]))
    doc.db_set("cancel_reason", reason.strip(), update_modified=False)
    with _service_write():
        _apply(frappe.get_doc(DT_OFFER, doc.name), DonAction.CANCEL)
    return get_donation_offer(doc.name)


def _preflight(doc, label: str) -> str | None:
    """Lý do chặn (``blocked_reason``) — CÙNG hàm kiểm với lúc thực thi (LL-BE-69 d)."""
    checks = {
        DonAction.SUBMIT_COMMITTEE: check_leave_assessment,
        DonAction.SUBMIT_DECISION: check_committee_to_decision,
        DonAction.ACCEPT: assert_acceptable,
        DonAction.CONFIRM_RECEIVED: check_handover,
    }
    fn = checks.get(label)
    if not fn:
        return None
    probe = doc  # kiểm trên bản đang đọc (không ghi); khôi phục trường tính sau khi kiểm
    snapshot = {f: probe.get(f) for f in ("authority_level", "authority_rule_ref")}
    try:
        fn(probe)
    except ServiceError as e:
        return e.message
    finally:
        for f, v in snapshot.items():
            probe.set(f, v)
    return None


def allowed_actions(doc) -> list[dict]:
    """Hành động người dùng được bấm (theo role) + ``blocked_reason`` nếu chưa đủ điều kiện."""
    roles = _roles()
    out = []
    for label, nxt, allowed in DON_TRANSITIONS.get(doc.workflow_state or DonState.RECEIVED, []):
        key = _KEY_BY_LABEL.get(label)
        if not key or not roles & allowed:
            continue
        out.append({"action": key, "label": label, "to_state": nxt,
                    "blocked_reason": _preflight(doc, label)})
    if (doc.workflow_state == DonState.ACCEPTED and doc.docstatus == 1 and roles & _DM):
        started = [c for c in Repo.commissionings(doc.name)
                   if c.docstatus != 0 or (c.workflow_state or "Draft") != "Draft"]
        out = [a for a in out if a["label"] != DonAction.CANCEL]
        out.append({"action": "cancel", "label": DonAction.CANCEL, "to_state": DonState.CANCELLED,
                    "blocked_reason": (render(MSG.DON_CANCEL_COMMISSIONING_STARTED,
                                              commissionings=", ".join(c.name for c in started[:5]))[1]
                                       if started else None)})
    return out


def _allocation_preview(doc) -> dict:
    try:
        values = allocate_recognized_value(doc.get("items"), doc.recognized_value)
    except ServiceError as e:
        return {"units": [], "error": e.message}
    units = []
    pos = 0
    for r in doc.get("items") or []:
        for i in range(1, cint(r.qty) + 1):
            units.append({"row": r.name, "idx": r.idx, "unit": i,
                          "device_model": r.device_model, "value": values[pos] if pos < len(values) else 0})
            pos += 1
    return {"units": units, "total": sum(u["value"] for u in units), "error": None}


def get_donation_offer(name: str) -> dict:
    """Chi tiết + ``allowed_actions`` + ``commissionings`` + ``allocation_preview`` (05 §P1-E7)."""
    rbac.require("donation.read")
    doc = _offer_or_404(name)
    if hasattr(doc, "apply_fieldlevel_read_permissions"):
        doc.apply_fieldlevel_read_permissions()  # BR-04-50: donor_contact permlevel 1
    data = doc.as_dict(no_default_fields=False)
    models = Repo.names(DT_MODEL, {r.device_model for r in doc.items}, "model_name")
    data["receiving_department_name"] = Repo.names(
        DT_DEPT, {doc.receiving_department}, "department_name").get(doc.receiving_department)
    data["items"] = [{**{k: r.get(k) for k in ("name", "idx", "norm_status") + _ITEM_FIELDS},
                      "device_model_name": models.get(r.device_model)} for r in doc.items]
    data["assessment"] = [_criterion_dict(doc, r) for r in doc.assessment]
    data["failed_criteria"] = compute_assessment(doc.assessment)["failed"]
    comms = Repo.commissionings(doc.name)
    data["commissionings"] = [{"name": c.name, "workflow_state": c.workflow_state,
                               "docstatus": c.docstatus, "final_asset": c.final_asset,
                               "donation_unit_index": c.donation_unit_index,
                               "donation_item_row": c.donation_item_row,
                               "vendor_serial_no": c.vendor_serial_no,
                               "purchase_price": c.purchase_price} for c in comms]
    data["allowed_actions"] = allowed_actions(doc) if rbac.can("donation.write") else []
    state = doc.workflow_state or DonState.RECEIVED
    data["can_edit"] = 1 if (doc.docstatus < 2 and state not in DonState.TERMINAL
                             and doc.has_permission("write")) else 0
    data["can_answer"] = 1 if (doc.docstatus == 0 and state in (DonState.RECEIVED,
                                                                 DonState.ASSESSMENT)
                               and rbac.can("donation.write") and _is_donation_staff()) else 0
    data["editable_fields"] = list(EDITABLE_BY_STATE.get(state, ())) if data["can_edit"] else []
    data["allocation_preview"] = _allocation_preview(doc)
    data["days_in_state"] = (date_diff(nowdate(), getdate(doc.state_changed_on))
                             if doc.get("state_changed_on") else None)
    return data


def list_donation_offers(filters: dict, page: int = 1, page_size: int = 20) -> dict:
    """Danh sách phân trang (DocPerm; ``total`` cùng truy vấn với ``items`` — LL-BE-42)."""
    rbac.require("donation.read")
    page = max(1, cint(page))
    page_size = max(1, min(cint(page_size) or 20, 100))
    f: list = []
    for key in ("donor_type", "donation_form", "receiving_department"):
        if filters.get(key):
            f.append([DT_OFFER, key, "=", filters[key]])
    status = filters.get("workflow_state") or filters.get("status")
    if status:
        f.append([DT_OFFER, "workflow_state", "=", status])
    if filters.get("has_used_equipment") not in (None, ""):
        f.append([DT_OFFER, "has_used_equipment", "=", cint(filters["has_used_equipment"])])
    if filters.get("year"):
        y = cint(filters["year"])
        f.append([DT_OFFER, "creation", ">=", f"{y}-01-01"])
        f.append([DT_OFFER, "creation", "<", f"{y + 1}-01-01"])
    if filters.get("search"):
        f.append([DT_OFFER, "donor_name", "like", f"%{filters['search']}%"])
    total = Repo.count_for_user(f)
    rows = Repo.list_for_user(f, start=(page - 1) * page_size, page_len=page_size)
    dep = Repo.names(DT_DEPT, {r.receiving_department for r in rows}, "department_name")
    units = Repo.unit_counts([r.name for r in rows])
    items = [{
        "name": r.name, "donor_name": r.donor_name, "donor_type": r.donor_type,
        "donation_form": r.donation_form, "receiving_department": r.receiving_department,
        "receiving_department_name": dep.get(r.receiving_department),
        "workflow_state": r.workflow_state or DonState.RECEIVED, "docstatus": r.docstatus,
        "recognized_value": flt(r.recognized_value), "unit_count": units.get(r.name, 0),
        "has_used_equipment": cint(r.has_used_equipment),
        "assessment_score": flt(r.assessment_score), "critical_fail": cint(r.critical_fail),
        "commissioning_count": cint(r.commissioning_count),
        "commissioning_closed_count": cint(r.commissioning_closed_count),
        "creation": str(r.creation) if r.creation else None,
    } for r in rows]
    return {"items": items, "pagination": {"page": page, "page_size": page_size, "total": total}}


def preview_donation_rules(name: str | None = None, payload: dict | None = None) -> dict:
    """BR-04-36/37/39 — xem trước định mức, thẩm quyền, phân bổ (không ghi)."""
    rbac.require("donation.read")
    if name:
        doc = _offer_or_404(name)
    else:
        doc = frappe.new_doc(DT_OFFER)
        _apply_payload(doc, payload or {}, EDITABLE_BY_STATE[DonState.RECEIVED] + _DECISION_FIELDS)
    norm = evaluate_item_norms(doc)
    try:
        auth = apply_authority(doc)
        auth_err = None
    except ServiceError as e:
        auth, auth_err = {"authority_level": None, "legal_reference": None}, e.message
    return {"norm": norm, "authority_level": auth["authority_level"],
            "legal_reference": auth["legal_reference"], "authority_error": auth_err,
            "allocation": _allocation_preview(doc)}


def list_donation_templates() -> dict:
    rbac.require("donation.read")
    rows = Repo.list_templates()
    today = getdate(nowdate())
    out = []
    for t in rows:
        out.append({**t, "is_effective": 1 if legal_config.is_effective(t, today) else 0,
                    "items": Repo.template_items(t.name)})
    return {"items": out}


def save_donation_template(payload: dict) -> dict:
    """UC-04-E7-08 — tạo/sửa template; ``items`` thay trọn danh sách câu hỏi."""
    if not frappe.has_permission(DT_TEMPLATE, "write"):
        nthrow(MSG.AUTH_FORBIDDEN)
    name = payload.get("name")
    doc = frappe.get_doc(DT_TEMPLATE, name) if name and frappe.db.exists(DT_TEMPLATE, name) \
        else frappe.new_doc(DT_TEMPLATE)
    for f in ("template_name", "is_default", "legal_reference", "effective_from", "effective_to"):
        if f in payload:
            doc.set(f, payload[f])
    if "items" in payload:
        doc.set("items", [{k: it.get(k) for k in ("criterion_group", "question", "is_critical",
                                                  "applies_to", "sort_order", "item_key")}
                          for it in payload.get("items") or []])
    doc.save() if not doc.is_new() else doc.insert()
    return {"name": doc.name}


# ─── In (PF-E7-01/02) — HTML để trình duyệt in, chưa có Print Format (G-E7-08) ──


def get_donation_print(name: str, template: str) -> dict:
    rbac.require("donation.read")
    doc = _offer_or_404(name)
    if template == "decline_letter":
        if doc.workflow_state != DonState.DECLINED:
            nthrow(MSG.DON_ACTION_INVALID, action="In thư từ chối", state=_label(doc.workflow_state))
        return {"title": f"Thư từ chối tiếp nhận — {doc.name}", "html": render_decline_letter(doc)}
    return {"title": f"Phiếu đánh giá thiết bị tài trợ — {doc.name}",
            "html": render_assessment_sheet(doc)}


def _esc(v: Any) -> str:
    return frappe.utils.escape_html(str(v if v is not None else ""))


def render_assessment_sheet(doc) -> str:
    rows = []
    for g in CRITERION_GROUPS:
        qs = [r for r in doc.assessment if r.criterion_group == g]
        if not qs:
            continue
        rows.append(f"<tr><th colspan='3'>{_esc(g)}</th></tr>")
        for r in qs:
            star = " ★" if cint(r.is_critical) else ""
            rows.append(f"<tr><td>{_esc(r.question)}{star}</td><td>{_esc(r.answer or '—')}</td>"
                        f"<td>{_esc(r.note or '')}</td></tr>")
    return (f"<h2>PHIẾU ĐÁNH GIÁ THIẾT BỊ TÀI TRỢ</h2><p>Số: {_esc(doc.name)} — Bên tặng: "
            f"{_esc(doc.donor_name)} ({_esc(doc.donor_type)}) — Hình thức: {_esc(doc.donation_form)}</p>"
            f"<p>Điểm đánh giá: {flt(doc.assessment_score):.0f}% — "
            f"{'Có' if cint(doc.critical_fail) else 'Không có'} tiêu chí bắt buộc không đạt — "
            f"Kết luận hội đồng: {_esc(doc.committee_conclusion or '—')}</p>"
            f"<table border='1' cellspacing='0' cellpadding='4'><tr><th>Tiêu chí</th><th>Kết quả</th>"
            f"<th>Ghi chú</th></tr>{''.join(rows)}</table>")


def render_decline_letter(doc) -> str:
    failed = compute_assessment(doc.assessment)["failed"]
    items = "".join(f"<li>{'★ ' if f['is_critical'] else ''}{_esc(f['question'])}"
                    f"{(' — ' + _esc(f['note'])) if f.get('note') else ''}</li>" for f in failed)
    return (f"<h2>THƯ TỪ CHỐI TIẾP NHẬN TÀI TRỢ</h2><p>Kính gửi: {_esc(doc.donor_name)}</p>"
            f"<p>Bệnh viện cảm ơn đề nghị tài trợ số {_esc(doc.name)} ({_esc(doc.donation_form)}). "
            f"Sau khi đánh giá theo bộ tiêu chí, bệnh viện không tiếp nhận vì: "
            f"{_esc(doc.decline_reason)}.</p><p>Các tiêu chí không đạt:</p><ol>{items}</ol>")


# ─── Báo cáo RP-E7-01 ─────────────────────────────────────────────────────────


def get_annual_donation_report(year: int) -> dict:
    """Tài trợ theo năm — công khai hình thành tài sản công (NĐ 186/2025 Đ104)."""
    rbac.require("donation.read")
    year = cint(year) or getdate(nowdate()).year
    offers = Repo.offers_for_report(year)
    units = Repo.unit_counts([o.name for o in offers])
    groups: dict[tuple, dict] = {}
    accepted_states = (DonState.ACCEPTED, DonState.IN_HOSPITAL, DonState.CLOSED)
    for o in offers:
        key = (o.donor_name, o.donor_type, o.donation_form)
        g = groups.setdefault(key, {"donor_name": o.donor_name, "donor_type": o.donor_type,
                                    "donation_form": o.donation_form, "offers": 0, "accepted": 0,
                                    "declined": 0, "units_accepted": 0, "recognized_value": 0.0})
        g["offers"] += 1
        if o.workflow_state in accepted_states and o.docstatus == 1:
            g["accepted"] += 1
            g["units_accepted"] += units.get(o.name, 0)
            g["recognized_value"] += flt(o.recognized_value)
        elif o.workflow_state == DonState.DECLINED:
            g["declined"] += 1
    rows = sorted(groups.values(), key=lambda g: (-g["recognized_value"], g["donor_name"] or ""))
    for g in rows:
        decided = g["accepted"] + g["declined"]
        g["acceptance_rate"] = round(g["accepted"] * 100.0 / decided, 1) if decided else None
    acc = sum(g["accepted"] for g in rows)
    dec = sum(g["declined"] for g in rows)
    return {"year": year, "rows": rows, "totals": {
        "offers": len(offers), "accepted": acc, "declined": dec,
        "units_accepted": sum(g["units_accepted"] for g in rows),
        "recognized_value": sum(g["recognized_value"] for g in rows),
        "acceptance_rate": round(acc * 100.0 / (acc + dec), 1) if acc + dec else None}}


# ─── Scheduler BR-04-53 ──────────────────────────────────────────────────────


def remind_stale_offers() -> int:
    """Hằng ngày: offer đứng quá N ngày ở một bước ⇒ nhắc người phụ trách, tối đa 1 lần/ngày."""
    try:
        days = cint(legal_config.get_parameter(PARAM_REMINDER_DAYS, cast=int))
    except ServiceError:
        frappe.log_error(frappe.get_traceback(), "E7 remind_stale_offers: thiếu tham số")
        return 0
    today = getdate(nowdate())
    sent = 0
    for o in Repo.stale_candidates(DonState.REMINDABLE):
        since = getdate(o.state_changed_on or o.creation)
        age = date_diff(today, since)
        if age <= days or (o.last_reminded_on and getdate(o.last_reminded_on) == today):
            continue
        doc = frappe.get_doc(DT_OFFER, o.name)
        role = "Donation User" if o.workflow_state in (DonState.RECEIVED, DonState.ASSESSMENT,
                                                        DonState.ACCEPTED) else "Donation Manager"
        _notify_roles((role,), MSG.DON_STALE_STEP, doc, name=o.name, donor=o.donor_name,
                      state=_label(o.workflow_state), days=age)
        Repo.set_offer(o.name, {"last_reminded_on": str(today)})
        _audit("donation_offer_reminded", o.name,
               f"Nhắc: đứng ở bước {_label(o.workflow_state)} {age} ngày (ngưỡng {days})")
        sent += 1
    return sent


# ─── Tiện ích ─────────────────────────────────────────────────────────────────

_STATE_LABELS = {
    DonState.RECEIVED: "Đã ghi nhận", DonState.ASSESSMENT: "Đánh giá kỹ thuật",
    DonState.COMMITTEE: "Hội đồng xem xét", DonState.PENDING: "Chờ quyết định tiếp nhận",
    DonState.ACCEPTED: "Đã chấp nhận", DonState.IN_HOSPITAL: "Đã bàn giao",
    DonState.CLOSED: "Hoàn tất", DonState.DECLINED: "Từ chối", DonState.WITHDRAWN: "Bên tặng rút",
    DonState.CANCELLED: "Đã huỷ",
}


def _label(state: str | None) -> str:
    return _STATE_LABELS.get(state or "", state or "—")


def _rows(idx: list) -> str:
    return ", ".join(str(i) for i in idx)


def _money(v: Any) -> str:
    return f"{flt(v):,.0f} đ".replace(",", ".")


def _audit(event_type: str, ref_name: str, summary: str, *, from_status: str = "",
           to_status: str = "") -> None:
    """``IMM Audit Trail`` không gắn tài sản (asset="") cho đề nghị tài trợ."""
    log_audit_event(asset="", event_type=event_type, ref_doctype=DT_OFFER, ref_name=ref_name,
                    change_summary=summary[:1000], from_status=from_status, to_status=to_status)


def _notify_roles(roles: tuple[str, ...], code: str, doc, **ctx) -> None:
    try:
        from assetcore.services import notifications
        from assetcore.services.shared.ac_users import ac_user_names

        users: set[str] = set()
        for r in roles:
            users |= ac_user_names(role=r)
        users.discard(frappe.session.user)
        if users:
            title, message, _e = render(code, **ctx)
            notifications._dispatch(sorted(users), title, message, doc)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"E7 notify {code}")
