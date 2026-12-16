# Copyright (c) 2026, AssetCore Team
"""IMM-14 P1-E4 — Thanh lý, tiêu hủy theo NĐ 186/2025 và thiết bị bức xạ (G8-03, G8-06).

Spec: docs/imm-14/02 §P1-E4 (BR-14-09…40), 04 §P1-E4.2–4.5, 05 §P1-E4.

Tách khỏi ``services/imm14.py`` (đã 510 dòng) theo 04 §P1-E4.3 ("tách file khi > 800 dòng"):
file này giữ quy tắc thuần, kiểm tra theo bước, chuyển trạng thái, huỷ, hạn, nhắc và mẫu in.
``imm14.py`` giữ cổng ``assert_decommission_gate`` + tạo/đọc/danh sách và uỷ quyền vào đây.

Nguyên tắc:
- Mọi ngưỡng pháp lý đọc từ ``IMM Legal Parameter`` (``legal_config.get_parameter``) và
  phân cấp thẩm quyền từ ``IMM Hospital Profile.disposal_authority_rules`` — không viết cứng.
- Kiểm tra "vào trạng thái X" (``assert_can_enter``) chạy CẢ ở service (báo lỗi rõ trước khi
  đổi trạng thái) VÀ ở hook ``validate`` (đường Desk / REST trần không bỏ qua được).
- Đổi trạng thái tài sản chỉ qua ``imm00.transition_asset_status`` (khoá, Decommissioned).
- Module KHÔNG có ``@frappe.whitelist`` — endpoint ở ``api/imm14.py``.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import frappe
from frappe.utils import add_days, cint, flt, getdate, nowdate

from assetcore.services import asset_hold
from assetcore.services.shared import legal_config, working_days
from assetcore.services.shared.permissions import assert_doctype_read_permission, rowscoped
from assetcore.utils.errors import ServiceError
from assetcore.utils.lifecycle import create_lifecycle_event, log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow

DT = "Asset Decommission"
DT_ASSET = "AC Asset"
DT_PROFILE = "IMM Hospital Profile"
DT_RULE = "IMM Disposal Authority Rule"
DT_RECALL_ACTION = "IMM Recall Asset Action"     # E8 — có thể chưa có trên nhánh này
HOLD_SOURCE = DT


class DecomState:
    """Trạng thái workflow ``IMM-14 Asset Decommission Workflow`` (khớp fixture byte-by-byte)."""

    DRAFT = "Draft"
    ASSESSMENT = "Technical Assessment"
    COMMITTEE = "Committee Review"
    PROPOSAL = "Proposal Submitted"
    SUPERIOR = "Awaiting Superior Decision"
    DECIDED = "Decided"
    APPROVED = "Approved"
    EXECUTING = "Executing"
    RADIATION = "Radiation Clearance"
    EXECUTED = "Executed"
    WRITTEN_OFF = "Written Off"
    COMPLETED = "Completed"
    REJECTED = "Rejected"
    WITHDRAWN = "Withdrawn"
    CANCELLED = "Cancelled"


#: Trạng thái cuối (BR-14-36).
TERMINAL_STATES: tuple[str, ...] = (DecomState.COMPLETED, DecomState.REJECTED,
                                    DecomState.WITHDRAWN, DecomState.CANCELLED)
#: Giá trị còn được làm mới từ AC Asset cho tới khi rời Committee Review (BR-14-14).
SNAPSHOT_STATES: tuple[str, ...] = (DecomState.DRAFT, DecomState.ASSESSMENT,
                                    DecomState.COMMITTEE)
#: Huỷ (docstatus 2) chỉ được ở các trạng thái này (BR-14-30b); sau đó amend (30c).
CANCELLABLE_STATES: tuple[str, ...] = (DecomState.DECIDED, DecomState.APPROVED,
                                       DecomState.EXECUTING)

PROC_PUBLIC = "Tài sản công (NĐ 186/2025)"
PROC_INTERNAL = "Duyệt nội bộ"

TYPE_LIQUIDATION = "Thanh lý"
TYPE_DESTRUCTION = "Tiêu hủy"
TYPE_SALE = "Bán"
TYPE_TRANSFER = "Điều chuyển"
TYPE_RADIATION_TRANSFER = "Chuyển giao nguồn bức xạ"
DISPOSAL_TYPES: tuple[str, ...] = (TYPE_LIQUIDATION, TYPE_DESTRUCTION, TYPE_SALE,
                                   TYPE_TRANSFER, TYPE_RADIATION_TRANSFER)

FORM_DISMANTLE = "Phá dỡ, hủy bỏ"
FORM_SALE = "Bán"
GROUND_USEFUL_LIFE = "Hết thời gian sử dụng theo chế độ"
GROUND_REPAIR = "Hư hỏng, chi phí sửa > 30% nguyên giá"

SALE_DIRECT = "Bán chỉ định"
SALE_LISTED = "Niêm yết giá"
SALE_AUCTION = "Đấu giá"

AUTH_UNIT_HEAD = "Thủ trưởng đơn vị"
AUTH_SUPERIOR = "Cơ quan quản lý cấp trên"
AUTH_MINISTER = "Bộ trưởng / Chủ tịch UBND tỉnh"
#: Thứ tự cấp — nhiều dòng khớp ⇒ lấy cấp cao nhất (BR-14-17).
AUTH_RANK: dict[str, int] = {AUTH_UNIT_HEAD: 1, AUTH_SUPERIOR: 2, AUTH_MINISTER: 3}

OUTCOME_APPROVED = "Chấp thuận"
OUTCOME_REJECTED = "Không chấp thuận"

RAD_ACTIONS_NEED_RECEIVER: tuple[str, ...] = ("Trả nhà cung cấp",
                                              "Chuyển giao cho tổ chức có giấy phép")
#: Hình thức cần biên bản bàn giao 02/TSC-BBGN khi vào Executed.
HANDOVER_TYPES: tuple[str, ...] = (TYPE_SALE, TYPE_TRANSFER, TYPE_RADIATION_TRANSFER)

#: Ánh xạ ``disposal_method`` cũ → ``disposal_type`` (ADR-IMM14-E4-04). "Lưu trữ" không
#: phải hình thức xử lý ⇒ không ánh xạ (hồ sơ cũ giữ trống, người dùng chọn lại).
LEGACY_METHOD_MAP: dict[str, str] = {
    "Huỷ": TYPE_DESTRUCTION,
    "Điều chuyển/Donation": TYPE_TRANSFER,
    "Bán/Trade-in": TYPE_SALE,
}

#: Mã action API (05 §P1-E4.2) → nhãn action Workflow (khớp fixture).
ACTION_LABELS: dict[str, tuple[str, ...]] = {
    "send_assessment": ("Gửi đánh giá kỹ thuật",),
    "submit_committee": ("Trình hội đồng",),
    "approve_internal": ("Duyệt nội bộ",),
    "return_assessment": ("Trả lại đánh giá",),
    "reject_committee": ("Không đề xuất xử lý",),
    "submit_proposal": ("Gửi hồ sơ đề nghị",),
    "record_decision": ("Ghi quyết định",),
    "escalate_superior": ("Chuyển cấp trên quyết định",),
    "record_superior_decision": ("Ghi quyết định cấp trên",),
    "reject_decision": ("Kết thúc — không chấp thuận",),
    "start_execution": ("Bắt đầu thực hiện",),
    "request_radiation_clearance": ("Chờ xác nhận bức xạ",),
    "confirm_executed": ("Xác nhận đã thực hiện",),
    "confirm_radiation_clearance": ("Xác nhận an toàn bức xạ",),
    "write_off": ("Ghi giảm tài sản",),
    "complete": ("Hoàn tất hồ sơ",),
    "withdraw": ("Rút đề nghị", "Rút hồ sơ"),
}
_LABEL_TO_CODE: dict[str, str] = {lb: code for code, lbs in ACTION_LABELS.items() for lb in lbs}

#: Trường người dùng được ghi qua ``update_decommission`` / ``values`` của transition.
#: Sau submit chỉ trường ``allow_on_submit`` (meta) được ghi.
EDITABLE_FIELDS: tuple[str, ...] = (
    "dossier_no", "disposal_type", "liquidation_form", "liquidation_ground", "ground_note",
    "destruction_ground", "transfer_ref", "decommission_reason", "responsible",
    "reference_new_price", "estimated_repair_cost", "revalued_amount", "valuation_file",
    "committee_conclusion", "committee_minutes_file", "proposal_file",
    "dossier_complete_date", "decision_outcome", "decision_no", "decision_date",
    "decision_file", "execution_done_date", "writeoff_date", "buyer", "contract_ref_doctype",
    "contract_ref",
    "handover_minutes", "proceeds_amount", "disposal_cost", "proceeds_handling",
    "decontaminated", "decontamination_note", "patient_data_sanitized", "sanitization_note",
    "radiation_source_type", "source_serial", "source_activity", "radiation_action",
    "receiving_org", "receiving_org_license_no", "regulator_notification_date",
    "regulator_notification_file", "license_amendment_file", "cancel_reason",
    "revocation_file",
)
_PART_FIELDS: tuple[str, ...] = ("spare_part", "part_description", "qty", "condition",
                                 "estimated_value", "handling")

_MIN_REASON_LEN = 20          # BR-14-W2-04 (giữ)
_MIN_CANCEL_REASON_LEN = 10   # BR-14-30
_PATIENT_DATA_RISK: tuple[str, ...] = ("High", "Critical")   # BR-14-W2-03 (giữ)

#: Nhãn tiếng Việt cho thông báo "thiếu trường" (không lộ fieldname ra người dùng).
FIELD_LABELS: dict[str, str] = {
    "contract_ref_doctype": "Loại chứng từ gói thầu / hợp đồng",
    "contract_ref": "Gói thầu / hợp đồng liên quan",
    "disposal_type": "Hình thức xử lý", "liquidation_form": "Hình thức thanh lý",
    "liquidation_ground": "Căn cứ thanh lý", "destruction_ground": "Căn cứ tiêu hủy",
    "transfer_ref": "Phiếu điều chuyển", "ground_note": "Giải trình căn cứ",
    "estimated_repair_cost": "Chi phí sửa chữa ước tính",
    "revalued_amount": "Giá trị đánh giá lại", "valuation_file": "Hồ sơ đánh giá lại",
    "committee_minutes_file": "Biên bản họp hội đồng",
    "proposal_file": "Văn bản đề nghị (01/TSC-XLTS)",
    "dossier_complete_date": "Ngày cấp có thẩm quyền nhận đủ hồ sơ",
    "decision_no": "Số quyết định", "decision_date": "Ngày quyết định",
    "decision_file": "Tệp quyết định", "decision_outcome": "Kết quả quyết định",
    "execution_done_date": "Ngày thực hiện xong",
    "handover_minutes": "Biên bản bàn giao (02/TSC-BBGN)",
    "writeoff_date": "Ngày ghi giảm", "proceeds_handling": "Xử lý tiền thu",
    "regulator_notification_file": "Văn bản thông báo cơ quan quản lý an toàn bức xạ",
    "receiving_org": "Tổ chức nhận", "receiving_org_license_no": "Số giấy phép của tổ chức nhận",
    "license_amendment_file": "Văn bản điều chỉnh / chấm dứt giấy phép",
    "radiation_action": "Biện pháp xử lý nguồn", "cancel_reason": "Lý do rút / huỷ",
    "decommission_reason": "Lý do đề nghị", "responsible": "Người chịu trách nhiệm",
}

PARAM_CODES: tuple[str, ...] = (
    "REPAIR_COST_RATIO_ALERT_PCT", "DISPOSAL_DIRECT_SALE_MAX_REVALUED",
    "DISPOSAL_LISTED_PRICE_MAX_REVALUED", "DISPOSAL_LISTED_PRICE_MAX_ORIGINAL",
    "DISPOSAL_PARTS_DIRECT_SALE_MAX", "DISPOSAL_PARTS_AUCTION_MIN",
    "DISPOSAL_DECISION_WORKING_DAYS", "DISPOSAL_EXECUTION_DAYS", "DISPOSAL_WRITEOFF_DAYS",
    "DISPOSAL_SUGGEST_OOS_DAYS",
)


# ═══════════════════════════════════════════════════════════════════════════
# Quy tắc thuần (test không cần DB)
# ═══════════════════════════════════════════════════════════════════════════

def compute_repair_cost_ratio(original_cost: Any, reference_new_price: Any,
                              estimated_repair_cost: Any) -> float | None:
    """BR-14-12: % chi phí sửa / nguyên giá (nguyên giá 0 ⇒ giá mới tương đương).

    Trả ``None`` khi không có mẫu số (cả hai đều 0/trống) ⇒ caller chặn.
    """
    base = flt(original_cost) or flt(reference_new_price)
    if base <= 0:
        return None
    return round(flt(estimated_repair_cost) / base * 100, 2)


def resolve_sale_method(original_cost: Any, revalued_amount: Any, *, params: dict) -> str:
    """BR-14-15 (NĐ 186/2025 Đ31): phương thức bán theo giá trị đánh giá lại và nguyên giá."""
    revalued = flt(revalued_amount)
    direct_max = flt(params["DISPOSAL_DIRECT_SALE_MAX_REVALUED"])
    listed_max = flt(params["DISPOSAL_LISTED_PRICE_MAX_REVALUED"])
    listed_orig_max = flt(params["DISPOSAL_LISTED_PRICE_MAX_ORIGINAL"])
    if revalued < direct_max:
        return SALE_DIRECT
    if flt(original_cost) < listed_orig_max and direct_max <= revalued < listed_max:
        return SALE_LISTED
    return SALE_AUCTION


def resolve_parts_sale_method(value: Any, *, params: dict) -> str:
    """BR-14-16 (NĐ 186/2025 Đ13): phương thức bán vật tư, phụ tùng thu hồi."""
    v = flt(value)
    if v >= flt(params["DISPOSAL_PARTS_AUCTION_MIN"]):
        return SALE_AUCTION
    if v >= flt(params["DISPOSAL_PARTS_DIRECT_SALE_MAX"]):
        return SALE_LISTED
    return SALE_DIRECT


def _in_range(value: float, lo: Any, hi: Any) -> bool:
    """Khoảng nửa mở ``[lo, hi)``; biên trống/0 = không giới hạn."""
    if flt(lo) and value < flt(lo):
        return False
    if flt(hi) and value >= flt(hi):
        return False
    return True


def resolve_authority(disposal_type: str, original_cost: Any, revalued_amount: Any,
                      on_date: Any, rules: Iterable[dict]) -> dict | None:
    """BR-14-17: dòng phân cấp còn hiệu lực, khớp hình thức + khoảng giá trị; nhiều dòng ⇒ cấp cao nhất.

    Trả ``{authority_level, rule_name, legal_reference}`` hoặc ``None`` (không dòng nào khớp).
    """
    d = getdate(on_date or nowdate())
    oc, rv = flt(original_cost), flt(revalued_amount)
    best: dict | None = None
    for r in rules or []:
        if r.get("disposal_type") != disposal_type:
            continue
        if r.get("effective_from") and getdate(r["effective_from"]) > d:
            continue
        if r.get("effective_to") and getdate(r["effective_to"]) < d:
            continue
        if not _in_range(oc, r.get("min_original_cost"), r.get("max_original_cost")):
            continue
        if not _in_range(rv, r.get("min_revalued"), r.get("max_revalued")):
            continue
        if best is None or AUTH_RANK.get(r.get("authority_level"), 0) > AUTH_RANK.get(
                best["authority_level"], 0):
            best = {"authority_level": r.get("authority_level"),
                    "rule_name": r.get("name") or "",
                    "legal_reference": r.get("legal_reference") or ""}
    return best


def compute_deadlines(*, dossier_complete_date: Any = None, decision_date: Any = None,
                      execution_done_date: Any = None, params: dict,
                      holidays: Any = None) -> dict[str, date | None]:
    """BR-14-20: 20 ngày làm việc (ngày lễ của hồ sơ bệnh viện) · 30 ngày lịch · 30 ngày lịch."""
    out: dict[str, date | None] = {"decision_due_date": None, "execution_due_date": None,
                                   "writeoff_due_date": None}
    if dossier_complete_date:
        out["decision_due_date"] = working_days.add_working_days(
            getdate(dossier_complete_date), cint(params["DISPOSAL_DECISION_WORKING_DAYS"]),
            holidays=holidays)
    if decision_date:
        out["execution_due_date"] = getdate(add_days(getdate(decision_date),
                                                     cint(params["DISPOSAL_EXECUTION_DAYS"])))
    if execution_done_date:
        out["writeoff_due_date"] = getdate(add_days(getdate(execution_done_date),
                                                    cint(params["DISPOSAL_WRITEOFF_DAYS"])))
    return out


def years_in_use(start: Any, on_date: Any = None) -> float:
    """Số năm (thập phân) từ mốc nghiệm thu tới ``on_date`` (BR-14-13, Q2)."""
    if not start:
        return 0.0
    return round((getdate(on_date or nowdate()) - getdate(start)).days / 365.25, 2)


def action_code(label: str) -> str:
    """Nhãn action Workflow → mã action API (không có ⇒ trả nguyên nhãn)."""
    return _LABEL_TO_CODE.get(label, label)


# ═══════════════════════════════════════════════════════════════════════════
# Đọc cấu hình / dữ liệu liên quan
# ═══════════════════════════════════════════════════════════════════════════

def load_params(on_date: Any = None) -> dict[str, Any]:
    """10 tham số pháp lý E4 có hiệu lực vào ``on_date`` (thiếu ⇒ CFG-LEGAL-PARAM-MISSING)."""
    return {c: legal_config.get_parameter(c, on_date) for c in PARAM_CODES}


def authority_rules() -> list[dict]:
    """Dòng ``IMM Disposal Authority Rule`` của hồ sơ bệnh viện (cấu hình, không phân quyền)."""
    return frappe.get_all(
        DT_RULE, filters={"parent": DT_PROFILE, "parenttype": DT_PROFILE,
                          "parentfield": "disposal_authority_rules"},
        fields=["name", "disposal_type", "min_original_cost", "max_original_cost",
                "min_revalued", "max_revalued", "authority_level", "legal_reference",
                "effective_from", "effective_to"],
        ignore_permissions=True, order_by="idx asc")


def default_proceeds_handling() -> str | None:
    """``IMM Hospital Profile.default_proceeds_handling`` (BR-14-33)."""
    return frappe.db.get_single_value(DT_PROFILE, "default_proceeds_handling") or None


def _asset_row(asset: str) -> dict:
    return frappe.db.get_value(DT_ASSET, asset, [
        "name", "asset_name", "department", "device_model", "asset_category",
        "commissioning_ref", "commissioning_date", "in_service_date", "useful_life_years",
        "gross_purchase_amount", "accumulated_depreciation", "current_book_value",
        "risk_classification", "lifecycle_status"], as_dict=True) or frappe._dict()


def is_radiation_asset(asset: str) -> tuple[bool, str]:
    """BR-14-21: cờ bức xạ (model ∨ category ∨ phiếu nghiệm thu) + số giấy phép (nếu có)."""
    a = _asset_row(asset)
    flag = False
    if a.get("device_model"):
        flag = bool(cint(frappe.db.get_value("IMM Device Model", a.device_model,
                                             "is_radiation_device")))
    if not flag and a.get("asset_category"):
        flag = bool(cint(frappe.db.get_value("AC Asset Category", a.asset_category,
                                             "has_radiation")))
    license_no = ""
    if a.get("commissioning_ref"):
        comm = frappe.db.get_value("Asset Commissioning", a.commissioning_ref,
                                   ["is_radiation_device", "radiation_license_no"],
                                   as_dict=True) or {}
        flag = flag or bool(cint(comm.get("is_radiation_device")))
        license_no = comm.get("radiation_license_no") or ""
    return flag, license_no


def requires_patient_data_sanitization(doc) -> bool:
    """BR-14-24: model lưu dữ liệu người bệnh ∨ rủi ro High/Critical (BR-14-W2-03)."""
    if (doc.get("risk_classification_snapshot") or "").strip() in _PATIENT_DATA_RISK:
        return True
    model = frappe.db.get_value(DT_ASSET, doc.asset, "device_model")
    return bool(model and cint(frappe.db.get_value("IMM Device Model", model,
                                                   "stores_patient_data")))


def open_recall_actions(asset: str) -> list[str]:
    """BR-14-40: dòng ``IMM Recall Asset Action`` chưa đóng (E8). DocType chưa có ⇒ []."""
    if not frappe.db.exists("DocType", DT_RECALL_ACTION):
        return []
    meta = frappe.get_meta(DT_RECALL_ACTION)
    if not meta.has_field("asset"):
        return []
    filters: dict = {"asset": asset, "docstatus": ["<", 2]}
    if meta.has_field("is_closed"):
        filters["is_closed"] = 0
    elif meta.has_field("status"):
        filters["status"] = ["not in", ["Closed", "Completed", "Đã đóng", "Cancelled"]]
    return frappe.get_all(DT_RECALL_ACTION, filters=filters, pluck="name",
                          ignore_permissions=True)


def _is_public(doc) -> bool:
    return doc.get("procedure_type") == PROC_PUBLIC


def _sale_applies(doc) -> bool:
    return doc.get("disposal_type") == TYPE_SALE or (
        doc.get("disposal_type") == TYPE_LIQUIDATION
        and doc.get("liquidation_form") == FORM_SALE)


def _blank(v: Any) -> bool:
    return v in (None, "") or (isinstance(v, str) and not v.strip())


# ═══════════════════════════════════════════════════════════════════════════
# Hook: before_insert / validate (gọi từ services/imm14.py — controller uỷ quyền)
# ═══════════════════════════════════════════════════════════════════════════

def on_before_insert(doc) -> None:
    """BR-14-09/14/21: chụp thủ tục, giá trị, cờ bức xạ lúc tạo."""
    from assetcore.services.hospital_profile import require_complete_profile  # noqa: PLC0415

    prof = require_complete_profile()
    doc.procedure_type = PROC_PUBLIC if prof.get("public_asset_rules_apply") else PROC_INTERNAL
    if not doc.get("disposal_type") and doc.get("disposal_method") in LEGACY_METHOD_MAP:
        doc.disposal_type = LEGACY_METHOD_MAP[doc.disposal_method]
    _snapshot_values(doc)
    a = _asset_row(doc.asset)
    doc.department = a.get("department") or None
    rad, license_no = is_radiation_asset(doc.asset)
    doc.is_radiation_device = 1 if rad else 0
    doc.radiation_license_no = license_no or None
    if _blank(doc.get("proceeds_handling")):
        doc.proceeds_handling = default_proceeds_handling()
    # ``workflow_state`` khởi đầu = ``Draft``: ``default`` của field trong DocType (khớp
    # state đầu của Workflow) — KHÔNG gán tay trục trạng thái (ADR-CORE-01).


def _snapshot_values(doc) -> None:
    """BR-14-14: nguyên giá / hao mòn / còn lại từ AC Asset."""
    a = _asset_row(doc.asset)
    doc.original_cost = flt(a.get("gross_purchase_amount"))
    doc.accumulated_wear = flt(a.get("accumulated_depreciation"))
    doc.net_book_value = flt(a.get("current_book_value"))


def _previous_state(doc) -> str | None:
    before = doc.get_doc_before_save() if hasattr(doc, "get_doc_before_save") else None
    return before.get("workflow_state") if before else None


def on_validate(doc) -> None:
    """Tính lại trường suy ra (khi còn nháp) + kiểm tra điều kiện vào trạng thái mới."""
    if doc.get("disposal_type") and doc.disposal_type not in DISPOSAL_TYPES:
        nthrow(MSG.IMM14_DISPOSAL_TYPE_INVALID, value=doc.disposal_type)
    if doc.docstatus == 0:
        refresh_derived(doc)
    prev = _previous_state(doc)
    target = doc.get("workflow_state")
    if prev and target and prev != target:
        assert_can_enter(doc, target, prev)


def on_before_update_after_submit(doc) -> None:
    """Sau submit: chỉ kiểm tra vào trạng thái mới + tính hạn (không đụng trường đã khoá)."""
    prev = _previous_state(doc)
    target = doc.get("workflow_state")
    if prev and target and prev != target:
        assert_can_enter(doc, target, prev)


def refresh_derived(doc) -> None:
    """Trường tính (không raise): giá trị chụp, tỷ lệ, phương thức bán, thẩm quyền, hạn."""
    if doc.get("workflow_state") in SNAPSHOT_STATES and doc.get("asset"):
        _snapshot_values(doc)
    ratio = compute_repair_cost_ratio(doc.get("original_cost"), doc.get("reference_new_price"),
                                      doc.get("estimated_repair_cost"))
    doc.repair_cost_ratio = ratio if ratio is not None else 0
    params = _params_or_none()
    if params and _sale_applies(doc) and flt(doc.get("revalued_amount")) > 0:
        doc.sale_method = resolve_sale_method(doc.get("original_cost"),
                                              doc.get("revalued_amount"), params=params)
    elif not _sale_applies(doc):
        doc.sale_method = None
    if params:
        for row in doc.get("recovered_parts") or []:
            row.sale_method = (resolve_parts_sale_method(row.estimated_value, params=params)
                               if row.handling == "Bán theo Đ13" else None)
    if _is_public(doc) and doc.get("disposal_type"):
        hit = resolve_authority(doc.disposal_type, doc.get("original_cost"),
                                doc.get("revalued_amount"), nowdate(), authority_rules())
        doc.authority_level = hit["authority_level"] if hit else None
        doc.authority_rule_ref = (f"{hit['rule_name']} — {hit['legal_reference']}"
                                  if hit else None)
    else:
        doc.authority_level = None
        doc.authority_rule_ref = None
    if _is_public(doc) and params:
        dl = compute_deadlines(dossier_complete_date=doc.get("dossier_complete_date"),
                               params=params, holidays=None)
        doc.decision_due_date = dl["decision_due_date"]


def _params_or_none(on_date: Any = None) -> dict | None:
    try:
        return load_params(on_date)
    except ServiceError:
        return None


# ═══════════════════════════════════════════════════════════════════════════
# Điều kiện vào trạng thái (BR-14-10…40) — SSoT cho service + hook + allowed_actions
# ═══════════════════════════════════════════════════════════════════════════

def _require(doc, fields: Iterable[str], *, state: str, legal: str) -> None:
    missing = [f for f in fields if _blank(doc.get(f))]
    if missing:
        nthrow(MSG.IMM14_STEP_FIELDS_REQUIRED, state=state,
               missing=", ".join(FIELD_LABELS.get(f, f) for f in missing), legal=legal,
               fields={f: f"Bắt buộc: {FIELD_LABELS.get(f, f)}" for f in missing})


def _check_basic(doc) -> None:
    """BR-14-10 + BR-14-W2-04/05: hình thức, lý do, người chịu trách nhiệm."""
    _require(doc, ("disposal_type", "responsible"), state=DecomState.ASSESSMENT,
             legal="NĐ 186/2025 Đ20–Đ33")
    if doc.disposal_type not in DISPOSAL_TYPES:
        nthrow(MSG.IMM14_DISPOSAL_TYPE_INVALID, value=doc.disposal_type)
    if len((doc.get("decommission_reason") or "").strip()) < _MIN_REASON_LEN:
        nthrow(MSG.IMM14_REASON_TOO_SHORT, min=_MIN_REASON_LEN)


def _check_grounds(doc, state: str) -> None:
    """BR-14-11/12/13 + BR-14-22: căn cứ theo hình thức, tỷ lệ sửa, thời gian sử dụng, bức xạ."""
    _check_basic(doc)
    legal = "NĐ 186/2025 Đ20–Đ28"
    if doc.disposal_type == TYPE_LIQUIDATION:
        _require(doc, ("liquidation_form", "liquidation_ground"), state=state, legal=legal)
    elif doc.disposal_type == TYPE_DESTRUCTION:
        _require(doc, ("destruction_ground",), state=state, legal=legal)
    elif doc.disposal_type == TYPE_TRANSFER:
        _require(doc, ("transfer_ref",), state=state, legal="NĐ 186/2025 Đ20–Đ21")
        t = frappe.db.get_value("Asset Transfer", doc.transfer_ref,
                                ["asset", "transfer_type"], as_dict=True) or {}
        if t.get("asset") != doc.asset or t.get("transfer_type") != "External":
            nthrow(MSG.IMM14_TRANSFER_REF_INVALID, ref=doc.transfer_ref, asset=doc.asset)
    if doc.get("liquidation_ground") == GROUND_REPAIR and doc.disposal_type == TYPE_LIQUIDATION:
        _require(doc, ("estimated_repair_cost",), state=state, legal="NĐ 186/2025 Đ28")
        ratio = compute_repair_cost_ratio(doc.get("original_cost"),
                                          doc.get("reference_new_price"),
                                          doc.get("estimated_repair_cost"))
        if ratio is None:
            nthrow(MSG.IMM14_REPAIR_BASE_MISSING,
                   fields={"reference_new_price": "Nhập giá thiết bị mới tương đương"})
        threshold = flt(legal_config.get_parameter("REPAIR_COST_RATIO_ALERT_PCT"))
        if ratio <= threshold:
            nthrow(MSG.IMM14_REPAIR_RATIO_TOO_LOW, ratio=f"{ratio:g}",
                   threshold=f"{threshold:g}")
    if doc.get("liquidation_ground") == GROUND_USEFUL_LIFE \
            and doc.disposal_type == TYPE_LIQUIDATION:
        a = _asset_row(doc.asset)
        life = cint(a.get("useful_life_years"))
        used = years_in_use(a.get("commissioning_date") or a.get("in_service_date"))
        if life and used < life and _blank(doc.get("ground_note")):
            nthrow(MSG.IMM14_USEFUL_LIFE_NOT_REACHED, years=f"{used:g}", useful_life=life,
                   fields={"ground_note": "Giải trình lý do thanh lý trước hạn"})
    _check_radiation_sale(doc)


def _check_radiation_sale(doc) -> None:
    """BR-14-22: thiết bị bức xạ không bán / phá dỡ khi chưa xử lý nguồn hoặc chưa thông báo."""
    if not cint(doc.get("is_radiation_device")):
        return
    risky = doc.disposal_type == TYPE_SALE or (
        doc.disposal_type == TYPE_LIQUIDATION
        and doc.get("liquidation_form") in (FORM_SALE, FORM_DISMANTLE))
    if risky and _blank(doc.get("radiation_cleared_on")) \
            and _blank(doc.get("regulator_notification_file")):
        nthrow(MSG.IMM14_RADIATION_NOT_CLEARED)


def _check_execution_preconditions(doc) -> None:
    """BR-14-24/25/40: dữ liệu người bệnh, khử nhiễm, thu hồi E8."""
    if requires_patient_data_sanitization(doc) and not (
            cint(doc.get("patient_data_sanitized"))
            and not _blank(doc.get("sanitization_note"))):
        nthrow(MSG.IMM14_PATIENT_DATA_REQUIRED,
               risk=(doc.get("risk_classification_snapshot") or "lưu dữ liệu người bệnh"))
    if not cint(doc.get("decontaminated")):
        nthrow(MSG.IMM14_DECONTAMINATION_REQUIRED, fields={"decontaminated": "Xác nhận khử nhiễm"})
    recalls = open_recall_actions(doc.asset)
    if recalls:
        nthrow(MSG.IMM14_OPEN_RECALL_ACTION, recall=", ".join(recalls))


def _user_roles() -> set[str]:
    return set(frappe.get_roles(frappe.session.user))


def assert_can_enter(doc, target: str, prev: str | None = None) -> None:
    """Raise nếu ``doc`` chưa đủ điều kiện vào ``target`` (BR theo bảng T01–T19)."""
    S = DecomState
    if target == S.ASSESSMENT and prev == S.DRAFT:
        _check_basic(doc)
    elif target == S.COMMITTEE:
        _check_grounds(doc, target)
    elif target == S.APPROVED:
        _check_grounds(doc, target)
        _require(doc, ("decision_file", "decision_date"), state=target,
                 legal="Quy chế nội bộ — biên bản duyệt (BR-14-35)")
    elif target == S.REJECTED and prev == S.COMMITTEE:
        _require(doc, ("committee_minutes_file",), state=target, legal="NĐ 186/2025 Đ29")
    elif target == S.PROPOSAL:
        _check_grounds(doc, target)
        _require(doc, ("committee_minutes_file", "proposal_file", "dossier_complete_date"),
                 state=target, legal="NĐ 186/2025 Đ29; TT 120/2025/TT-BTC mẫu 01/TSC-XLTS")
        if _sale_applies(doc):
            _require(doc, ("revalued_amount", "valuation_file"), state=target,
                     legal="NĐ 186/2025 Đ31")
        if not doc.get("authority_level"):
            value = flt(doc.get("revalued_amount")) or flt(doc.get("original_cost"))
            nthrow(MSG.IMM14_AUTHORITY_RULE_MISSING, disposal_type=doc.disposal_type,
                   value=f"{value:,.0f} đ")
    elif target == S.DECIDED:
        missing = [f for f in ("decision_no", "decision_date", "decision_file",
                               "decision_outcome") if _blank(doc.get(f))]
        if missing:
            nthrow(MSG.IMM14_DECISION_FIELDS_REQUIRED,
                   missing=", ".join(FIELD_LABELS[f] for f in missing),
                   fields={f: f"Bắt buộc: {FIELD_LABELS[f]}" for f in missing})
    elif target == S.RADIATION:
        _check_radiation_sale(doc)
        _check_execution_preconditions(doc)
    elif target == S.EXECUTED:
        if prev == S.RADIATION:
            _check_radiation_clearance(doc)
        else:
            _check_execution_preconditions(doc)
        _require(doc, ("execution_done_date",), state=target, legal="NĐ 186/2025 Đ29")
        if doc.get("disposal_type") in HANDOVER_TYPES or (
                doc.get("disposal_type") == TYPE_LIQUIDATION
                and doc.get("liquidation_form") == FORM_SALE):
            _require(doc, ("handover_minutes",), state=target,
                     legal="TT 120/2025/TT-BTC mẫu 02/TSC-BBGN")
    elif target == S.WRITTEN_OFF:
        _require(doc, ("writeoff_date",), state=target, legal="NĐ 186/2025 Đ29")
        if flt(doc.get("proceeds_amount")) > 0:
            _require(doc, ("proceeds_handling",), state=target, legal="NĐ 186/2025 Đ29")
    elif target == S.COMPLETED:
        if cint(doc.get("is_radiation_device")) and _blank(doc.get("radiation_cleared_on")):
            nthrow(MSG.IMM14_RADIATION_NOT_CLEARED)
    elif target == S.WITHDRAWN:
        if len((doc.get("cancel_reason") or "").strip()) < _MIN_CANCEL_REASON_LEN:
            nthrow(MSG.IMM14_CANCEL_REASON_REQUIRED, min=_MIN_CANCEL_REASON_LEN,
                   fields={"cancel_reason": "Nhập lý do rút hồ sơ"})


def _check_radiation_clearance(doc) -> None:
    """BR-14-23: chỉ RSO; văn bản thông báo; tổ chức nhận + giấy phép; điều chỉnh giấy phép."""
    roles = _user_roles()
    if frappe.session.user != "Administrator" and not (
            roles & {"Radiation Safety Officer", "AssetCore Super Admin"}):
        nthrow(MSG.IMM14_RADIATION_OFFICER_ONLY)
    legal = "Luật Năng lượng nguyên tử 94/2025/QH15; NĐ 332/2025"
    _require(doc, ("radiation_action", "regulator_notification_file"),
             state=DecomState.EXECUTED, legal=legal)
    if doc.get("radiation_action") in RAD_ACTIONS_NEED_RECEIVER:
        _require(doc, ("receiving_org", "receiving_org_license_no"),
                 state=DecomState.EXECUTED, legal=legal)
    if not _blank(doc.get("radiation_license_no")):
        _require(doc, ("license_amendment_file",), state=DecomState.EXECUTED, legal=legal)
    _check_execution_preconditions(doc)


# ═══════════════════════════════════════════════════════════════════════════
# Side effect theo trạng thái mới (hook on_update / on_update_after_submit)
# ═══════════════════════════════════════════════════════════════════════════

def on_workflow_change(doc) -> None:
    """Sau khi lưu: nếu ``workflow_state`` đổi ⇒ audit + side effect của trạng thái đích."""
    prev = _previous_state(doc)
    target = doc.get("workflow_state")
    if not prev or prev == target:
        return
    S = DecomState
    actor = frappe.session.user
    log_audit_event(asset=doc.asset, event_type="State Change", actor=actor, ref_doctype=DT,
                    ref_name=doc.name, from_status=prev, to_status=target,
                    change_summary=_transition_summary(doc, prev, target))
    if (target == S.DECIDED and doc.get("decision_outcome") == OUTCOME_APPROVED) \
            or target == S.APPROVED:
        _place_disposal_hold(doc, actor=actor)
    elif target == S.EXECUTING:
        params = _params_or_none()
        if params and _is_public(doc):
            due = compute_deadlines(decision_date=doc.get("decision_date"),
                                    params=params)["execution_due_date"]
            frappe.db.set_value(DT, doc.name, "execution_due_date", due, update_modified=False)
    elif target == S.RADIATION:
        _notify_roles(["Radiation Safety Officer"], MSG.IMM14_RADIATION_CLEARANCE_REQUESTED,
                      doc, key="rad")
    elif target == S.EXECUTED:
        updates: dict = {}
        if prev == S.RADIATION:
            updates.update({"radiation_officer": actor, "radiation_cleared_on": nowdate()})
        params = _params_or_none()
        if params and _is_public(doc):
            updates["writeoff_due_date"] = compute_deadlines(
                execution_done_date=doc.get("execution_done_date"),
                params=params)["writeoff_due_date"]
        if updates:
            frappe.db.set_value(DT, doc.name, updates, update_modified=False)
        _notify_roles(["Asset Accountant"], MSG.IMM14_WRITEOFF_REQUESTED, doc, key="wo")
        create_recovered_parts_receipt(doc, actor=actor)
    elif target == S.WRITTEN_OFF:
        _post_writeoff_accounting(doc)
    elif target == S.COMPLETED:
        _complete(doc, actor=actor)
    elif target in (S.WITHDRAWN, S.REJECTED):
        _release_and_restore(doc, actor=actor, note=f"Hồ sơ {doc.name}: {target}")


def _transition_summary(doc, prev: str, target: str) -> str:
    parts = [f"{prev} → {target}"]
    for f in ("decision_no", "decision_outcome", "authority_level", "writeoff_date",
              "cancel_reason"):
        if not _blank(doc.get(f)):
            parts.append(f"{FIELD_LABELS.get(f, f)}: {doc.get(f)}")
    return "Hồ sơ xử lý tài sản — " + "; ".join(parts)


def _place_disposal_hold(doc, *, actor: str) -> None:
    """BR-14-26: khoá "Chờ xử lý"; thiết bị đang dùng ⇒ Out of Service. Sự kiện disposal_decided."""
    from assetcore.services.imm00 import transition_asset_status  # noqa: PLC0415

    reason = f"Chờ xử lý tài sản theo hồ sơ {doc.name}"
    status = frappe.db.get_value(DT_ASSET, doc.asset, "lifecycle_status") or ""
    if status == "Decommissioned":
        return
    if status == "Active":
        transition_asset_status(doc.asset, "Out of Service", actor=actor, reason=reason,
                                root_doctype=HOLD_SOURCE, root_record=doc.name)
    else:
        asset_hold.place_hold(doc.asset, HOLD_SOURCE, doc.name, reason=reason, actor=actor)
    create_lifecycle_event(asset=doc.asset, event_type="disposal_decided", actor=actor,
                           from_status=status, to_status=frappe.db.get_value(
                               DT_ASSET, doc.asset, "lifecycle_status"),
                           root_doctype=DT, root_record=doc.name,
                           notes=f"{doc.get('decision_no') or 'Duyệt nội bộ'} — "
                                 f"{doc.get('disposal_type') or ''}")


def _complete(doc, *, actor: str) -> None:
    """BR-14-27: tài sản Decommissioned (gỡ khoá, dừng lịch, dừng khấu hao do imm00)."""
    from assetcore.services.imm00 import transition_asset_status  # noqa: PLC0415

    if frappe.db.get_value(DT_ASSET, doc.asset, "lifecycle_status") != "Decommissioned":
        transition_asset_status(
            doc.asset, "Decommissioned", actor=actor,
            reason=(f"Hình thức: {doc.get('disposal_type')}. Quyết định: "
                    f"{doc.get('decision_no') or 'nội bộ'}. Hồ sơ xử lý: {doc.name}."),
            root_doctype=DT, root_record=doc.name)
    frappe.db.set_value(DT, doc.name, "decommissioned_on", frappe.utils.now_datetime(),
                        update_modified=False)
    _record_disposal_costs(doc)


# ── BR-14-16 — phụ tùng thu hồi «Nhập kho dùng tiếp» ⇒ phiếu nhập kho nháp khi Executed ──
PART_HANDLING_RESTOCK = "Nhập kho dùng tiếp"
_DT_STOCK_MOVEMENT = "AC Stock Movement"
_DT_RECOVERED_PART = "IMM Disposal Recovered Part"


#: Phiếu nhập phụ tùng thu hồi chỉ lập sau bước thực hiện (BR-14-16).
_RECEIPT_STATES: tuple[str, ...] = (DecomState.EXECUTED, DecomState.WRITTEN_OFF,
                                    DecomState.COMPLETED)


def _pending_restock_rows(doc) -> list:
    return [r for r in (doc.get("recovered_parts") or [])
            if r.get("handling") == PART_HANDLING_RESTOCK and r.get("spare_part")
            and flt(r.get("qty")) > 0 and not r.get("stock_entry_ref")]


def create_recovered_parts_receipt(doc, *, actor: str, warehouse: str | None = None) -> str | None:
    """Lập phiếu nhập kho NHÁP (``AC Stock Movement`` Receipt) cho phụ tùng thu hồi.

    Chỉ dòng ``handling = Nhập kho dùng tiếp`` có mã phụ tùng, số lượng > 0 và chưa có
    ``stock_entry_ref`` (idempotent). Kho nhận: ``warehouse`` người dùng chọn (phải thuộc
    ``receipt_warehouses``) hoặc kho đang hoạt động DUY NHẤT của khoa hồ sơ; không xác định
    được ⇒ KHÔNG đoán kho, ghi chú trên hồ sơ để người có quyền kho chọn kho trên màn hồ sơ.
    Phiếu để nháp: thủ kho kiểm đếm rồi mới duyệt (tồn kho chỉ tăng khi duyệt).
    Đơn giá = giá trị ước tính của dòng / số lượng.
    """
    rows = _pending_restock_rows(doc)
    if not rows:
        return None
    if warehouse:
        if warehouse not in {w["name"] for w in receipt_warehouses(doc)}:
            nthrow(MSG.IMM14_RECEIPT_WAREHOUSE_INVALID, warehouse=warehouse, name=doc.name)
    else:
        warehouse = _receipt_warehouse(doc.get("department"))
    if not warehouse:
        doc.add_comment("Comment", (
            f"Chưa lập phiếu nhập kho {len(rows)} dòng phụ tùng thu hồi: khoa "
            f"{doc.get('department') or '(trống)'} không có đúng một kho đang hoạt động. "
            "Người phụ trách kho chọn kho nhận trên màn hồ sơ để lập phiếu."))
        return None
    movement = frappe.get_doc({
        "doctype": _DT_STOCK_MOVEMENT,
        "movement_type": "Receipt",
        "movement_date": frappe.utils.now_datetime(),
        "to_warehouse": warehouse,
        "reference_type": DT,
        "reference_name": doc.name,
        "requested_by": actor,
        "notes": f"Phụ tùng thu hồi từ hồ sơ xử lý tài sản {doc.name} ({doc.asset})",
        "items": [{"spare_part": r.spare_part, "qty": flt(r.qty),
                   "unit_cost": flt(r.get("estimated_value")) / flt(r.qty),
                   "notes": r.get("condition")} for r in rows],
    })
    movement.insert(ignore_permissions=True)
    for r in rows:
        frappe.db.set_value(_DT_RECOVERED_PART, r.name, "stock_entry_ref", movement.name,
                            update_modified=False)
        r.stock_entry_ref = movement.name
    doc.add_comment("Comment", f"Đã lập phiếu nhập kho nháp {movement.name} "
                               f"({len(rows)} dòng phụ tùng thu hồi, kho {warehouse}).")
    return movement.name


def receipt_warehouses(doc) -> list[dict]:
    """Kho chọn được cho phiếu nhập: kho đang hoạt động của khoa hồ sơ; khoa chưa có kho
    nào ⇒ mọi kho đang hoạt động (không đoán, người dùng chọn)."""
    fields = ["name", "warehouse_name", "department"]
    dept = doc.get("department")
    rows = frappe.get_all("AC Warehouse", filters={"department": dept, "is_active": 1},
                          fields=fields, order_by="warehouse_name asc") if dept else []
    if not rows:
        rows = frappe.get_all("AC Warehouse", filters={"is_active": 1}, fields=fields,
                              order_by="warehouse_name asc", limit=200)
    return [{"name": r.name, "label": r.warehouse_name or r.name,
             "department": r.department or ""} for r in rows]


def parts_receipt_info(doc) -> dict:
    """Cờ cho FE: số dòng phụ tùng chờ nhập kho + người gọi lập phiếu được không."""
    pending = len(_pending_restock_rows(doc))
    can = (pending > 0 and doc.docstatus == 1 and doc.workflow_state in _RECEIPT_STATES
           and rbac_can("inventory.create"))
    return {"pending": pending, "can_create": int(bool(can))}


def rbac_can(cap: str) -> bool:
    from assetcore.services.shared import rbac  # noqa: PLC0415

    return rbac.can(cap)


def list_parts_receipt_warehouses(name: str) -> list[dict]:
    """Kho chọn được cho phiếu nhập phụ tùng thu hồi của hồ sơ (theo quyền đọc hồ sơ)."""
    return receipt_warehouses(load_doc(name, "read"))


def create_parts_receipt(name: str, warehouse: str) -> dict:
    """Lập phiếu nhập nháp cho dòng phụ tùng còn chờ, kho do người dùng chọn (BR-14-16)."""
    doc = load_doc(name, "read")
    if not rbac_can("inventory.create"):
        nthrow(MSG.IMM14_FORBIDDEN)
    if doc.docstatus != 1 or doc.workflow_state not in _RECEIPT_STATES \
            or not _pending_restock_rows(doc):
        nthrow(MSG.IMM14_PARTS_RECEIPT_NOT_READY, name=doc.name)
    if not warehouse:
        nthrow(MSG.IMM14_RECEIPT_WAREHOUSE_INVALID, warehouse="(trống)", name=doc.name)
    movement = create_recovered_parts_receipt(doc, actor=frappe.session.user,
                                              warehouse=warehouse)
    log_audit_event(asset=doc.asset, event_type="disposal_parts_receipt_created",
                    ref_doctype=DT, ref_name=doc.name,
                    change_summary=f"Phiếu nhập kho nháp {movement} (kho {warehouse})")
    return {"stock_movement": movement}


def _receipt_warehouse(department: str | None) -> str | None:
    if not department:
        return None
    names = frappe.get_all("AC Warehouse", filters={"department": department, "is_active": 1},
                           pluck="name", limit=2)
    return names[0] if len(names) == 1 else None


# ── 04 §G-E4-08 — trưởng khoa chỉ thấy hồ sơ của khoa mình (cùng cơ chế E3/E8) ──
_DEPT_SCOPE_FULL_ROLES: frozenset[str] = frozenset({
    "Disposal Manager", "Radiation Safety Officer", "Asset Accountant", "AssetCore Auditor",
    "AssetCore Super Admin", "System Manager"})


def department_scope(user: str | None = None) -> list[str] | None:
    """``None`` = mọi hồ sơ; danh sách = chỉ hồ sơ có ``department`` thuộc danh sách.

    Quản lý xử lý tài sản, an toàn bức xạ, kế toán tài sản, kiểm toán, quản trị ⇒ toàn bộ.
    Người làm trưởng khoa (``AC Department.dept_head``) ⇒ khoa của mình. Còn lại ⇒ toàn bộ
    (kỹ sư thiết bị lập hồ sơ cho mọi khoa).
    """
    user = user or frappe.session.user
    if not user or user == "Administrator":
        return None
    if set(frappe.get_roles(user)) & _DEPT_SCOPE_FULL_ROLES:
        return None
    depts = frappe.get_all("AC Department", filters={"dept_head": user}, pluck="name")
    return depts or None


def _post_writeoff_accounting(doc) -> list[str]:
    """COO §11.2c: ghi giảm + thu thanh lý vào hàng đợi bút toán (JE Draft do worker lập).

    Adapter tắt / thiếu ánh xạ ⇒ dòng ``Skipped`` kèm lý do; lỗi adapter không chặn
    hồ sơ (ADR-IMM00-E5-03) — ghi Error Log.
    """
    from assetcore.services.accounting import erpnext_adapter  # noqa: PLC0415

    try:
        return erpnext_adapter.post_disposal(doc.name)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1-E4 post_disposal {doc.name}")
        return []


def _record_disposal_costs(doc) -> list[str]:
    """BR-00-65 (bảng nguồn 04 §P1-E5.3): Completed ⇒ dòng «Xử lý cuối đời» (chi phí xử lý)
    và «Thu từ thanh lý» (số âm). Idempotent theo (hồ sơ, loại chi phí)."""
    from assetcore.services import cost_ledger  # noqa: PLC0415

    out: list[str] = []
    when = doc.get("writeoff_date") or nowdate()
    try:
        for cost_type, amount in ((cost_ledger.CostType.DISPOSAL, flt(doc.get("disposal_cost"))),
                                  (cost_ledger.CostType.PROCEEDS,
                                   -flt(doc.get("proceeds_amount")))):
            name = cost_ledger.record(doc, cost_type, amount, asset=doc.asset,
                                      posting_date=when)
            if name:
                out.append(name)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1-E4 disposal cost ledger {doc.name}")
    return out


def _release_and_restore(doc, *, actor: str, note: str) -> str:
    """BR-14-30: gỡ khoá nguồn hồ sơ; hết khoá ⇒ về Active (cổng imm00 giữ OoS nếu còn khoá)."""
    from assetcore.services.imm00 import transition_asset_status  # noqa: PLC0415

    before = frappe.db.get_value(DT_ASSET, doc.asset, "lifecycle_status")
    released = asset_hold.release_holds(doc.asset, HOLD_SOURCE, doc.name, actor=actor,
                                        note=note)
    after = before
    if released and before == "Out of Service":
        after = transition_asset_status(doc.asset, "Active", actor=actor, reason=note,
                                        root_doctype=DT, root_record=doc.name)
        after = after or frappe.db.get_value(DT_ASSET, doc.asset, "lifecycle_status")
    log_audit_event(asset=doc.asset, event_type="State Change", actor=actor, ref_doctype=DT,
                    ref_name=doc.name, from_status=before, to_status=after,
                    change_summary=f"{note}. Lý do: {doc.get('cancel_reason') or '—'}. "
                                   f"Trạng thái thiết bị: {before} → {after}.")
    return after


def on_cancel(doc) -> None:
    """Hook on_cancel (BR-14-30b): gỡ khoá + hoàn trạng thái (cả khi huỷ ngoài API).

    ``doc.cancel()`` không đi qua workflow ⇒ tự đặt ``workflow_state`` = Cancelled
    (state docstatus 2), nếu không hồ sơ đã huỷ vẫn hiện "Đã có quyết định".
    """
    doc.db_set("workflow_state", DecomState.CANCELLED, update_modified=False)
    _release_and_restore(doc, actor=frappe.session.user, note=f"Huỷ hồ sơ xử lý {doc.name}")


def on_trash(doc) -> None:
    """BR-14-31: chỉ xoá hồ sơ nháp chưa có quyết định."""
    if frappe.flags.in_test and not frappe.flags.e4_enforce_trash_guard:
        return
    if doc.get("decision_no") or doc.docstatus == 1 or doc.get("workflow_state") not in (
            DecomState.DRAFT, None, ""):
        nthrow(MSG.IMM14_DELETE_DECIDED, name=doc.name)


# ═══════════════════════════════════════════════════════════════════════════
# Service entrypoints: transition / update / cancel / bulk / preview
# ═══════════════════════════════════════════════════════════════════════════

def load_doc(name: str, ptype: str = "read"):
    """Đọc hồ sơ + kiểm quyền bản ghi (IDOR)."""
    if not frappe.db.exists(DT, name):
        nthrow(MSG.IMM14_RECORD_NOT_FOUND, name=name)
    doc = frappe.get_doc(DT, name)
    if not frappe.has_permission(DT, ptype, doc=doc):
        nthrow(MSG.IMM14_FORBIDDEN)
    return doc


def _raw_transitions(doc) -> list[dict]:
    from frappe.model.workflow import get_transitions  # noqa: PLC0415

    if doc.docstatus == 2 or doc.get("workflow_state") in TERMINAL_STATES:
        return []
    try:
        return get_transitions(doc)
    except Exception:  # noqa: BLE001 — không có quyền đọc / workflow chưa cài ⇒ không có action
        frappe.log_error(frappe.get_traceback(), "IMM-14 get_transitions")
        return []


#: Trường bước cần (FE dựng hộp thoại; trùng với kiểm tra ở ``assert_can_enter``).
STEP_FIELDS: dict[str, tuple[str, ...]] = {
    DecomState.ASSESSMENT: ("disposal_type", "decommission_reason", "responsible"),
    DecomState.COMMITTEE: ("liquidation_form", "liquidation_ground", "destruction_ground",
                           "transfer_ref", "estimated_repair_cost", "reference_new_price",
                           "ground_note"),
    DecomState.APPROVED: ("decision_file", "decision_date"),
    DecomState.REJECTED: ("committee_minutes_file",),
    DecomState.PROPOSAL: ("committee_conclusion", "committee_minutes_file", "proposal_file",
                          "dossier_complete_date", "revalued_amount", "valuation_file"),
    DecomState.DECIDED: ("decision_no", "decision_date", "decision_file", "decision_outcome"),
    DecomState.RADIATION: ("patient_data_sanitized", "sanitization_note", "decontaminated",
                           "decontamination_note"),
    DecomState.EXECUTED: ("execution_done_date", "handover_minutes", "buyer",
                          "proceeds_amount", "disposal_cost", "patient_data_sanitized",
                          "sanitization_note", "decontaminated", "decontamination_note"),
    DecomState.WRITTEN_OFF: ("writeoff_date", "proceeds_handling"),
    DecomState.WITHDRAWN: ("cancel_reason",),
}
_RADIATION_CONFIRM_FIELDS: tuple[str, ...] = (
    "radiation_action", "receiving_org", "receiving_org_license_no",
    "regulator_notification_date", "regulator_notification_file", "license_amendment_file",
    "execution_done_date")


def get_transition_actions(doc) -> list[dict]:
    """CTA server-driven: action workflow người gọi làm được + trường bước + lý do bị chặn."""
    out, seen = [], set()
    for t in _raw_transitions(doc):
        key = (t.get("action"), t.get("next_state"))
        if key in seen:
            continue
        seen.add(key)
        target = t.get("next_state")
        fields = (_RADIATION_CONFIRM_FIELDS if doc.get("workflow_state") == DecomState.RADIATION
                  else STEP_FIELDS.get(target, ()))
        out.append({"action": action_code(t.get("action")), "label": t.get("action"),
                    "to_state": target, "required_fields": list(fields),
                    "blocked_reason": _blocked_reason(doc, target)})
    return out


def step_field_meta(actions: list[dict]) -> dict[str, dict]:
    """Meta hiển thị cho mọi trường bước trong ``actions`` (nhãn VI, kiểu, options).

    FE dựng hộp thoại từ đây ⇒ KHÔNG chép schema DocType sang FE (tránh lệch options).
    """
    meta = frappe.get_meta(DT)
    out: dict[str, dict] = {}
    for a in actions:
        for fn in a.get("required_fields") or ():
            if fn in out:
                continue
            df = meta.get_field(fn)
            if not df:
                continue
            out[fn] = {"label": FIELD_LABELS.get(fn) or df.label, "fieldtype": df.fieldtype,
                       "options": [o for o in (df.options or "").split("\n") if o]
                       if df.fieldtype == "Select" else (df.options or "")}
    return out


def _blocked_reason(doc, target: str) -> str | None:
    """Lý do chặn KHÔNG phụ thuộc dữ liệu người dùng nhập ở hộp thoại (thẩm quyền, thu hồi)."""
    try:
        if target in (DecomState.RADIATION, DecomState.EXECUTED):
            recalls = open_recall_actions(doc.asset)
            if recalls:
                nthrow(MSG.IMM14_OPEN_RECALL_ACTION, recall=", ".join(recalls))
        if target == DecomState.EXECUTED and doc.get("workflow_state") == DecomState.RADIATION:
            roles = _user_roles()
            if frappe.session.user != "Administrator" and not (
                    roles & {"Radiation Safety Officer", "AssetCore Super Admin"}):
                nthrow(MSG.IMM14_RADIATION_OFFICER_ONLY)
    except ServiceError as e:
        return e.message
    return None


def _resolve_label(doc, action: str) -> dict:
    labels = ACTION_LABELS.get(action, (action,))
    for t in _raw_transitions(doc):
        if t.get("action") in labels:
            return t
    nthrow(MSG.IMM14_INVALID_ACTION, action=action)
    return {}


def apply_values(doc, values: dict | None) -> list[str]:
    """Ghi ``values`` vào doc (chỉ trường cho phép; sau submit chỉ ``allow_on_submit``)."""
    values = values or {}
    meta = frappe.get_meta(DT)
    changed: list[str] = []
    for k, v in values.items():
        if k == "recovered_parts":
            continue
        if k not in EDITABLE_FIELDS:
            nthrow(MSG.IMM14_NOT_EDITABLE, name=doc.name, state=doc.workflow_state, field=k)
        df = meta.get_field(k)
        if doc.docstatus == 1 and not (df and df.allow_on_submit):
            nthrow(MSG.IMM14_NOT_EDITABLE, name=doc.name, state=doc.workflow_state,
                   field=FIELD_LABELS.get(k, k))
        doc.set(k, None if v == "" else v)
        changed.append(k)
    if isinstance(values.get("recovered_parts"), list):
        doc.set("recovered_parts", [])
        for r in values["recovered_parts"]:
            if isinstance(r, dict) and (r.get("spare_part") or r.get("part_description")):
                doc.append("recovered_parts", {k: r.get(k) for k in _PART_FIELDS})
        changed.append("recovered_parts")
    return changed


#: Vai trò sửa được hồ sơ ở MỌI trạng thái (quản trị) — khớp các dòng quản trị của workflow.
_STATE_EDIT_OVERRIDE_ROLES: frozenset[str] = frozenset({"System Manager", "AssetCore Super Admin"})


def _assert_state_editor(doc) -> None:
    """Chỉ người giữ vai trò ``allow_edit`` của trạng thái hiện tại mới sửa hồ sơ.

    Frappe chỉ áp ``allow_edit`` ở form Desk; endpoint sửa phải tự kiểm (BR-14-30).
    """
    from frappe.model.workflow import get_workflow_name  # noqa: PLC0415

    user = frappe.session.user
    if user == "Administrator":
        return
    roles = set(frappe.get_roles(user))
    if roles & _STATE_EDIT_OVERRIDE_ROLES:
        return
    wf = get_workflow_name(DT)
    allowed = frappe.db.get_value("Workflow Document State",
                                  {"parent": wf, "state": doc.workflow_state}, "allow_edit")
    if not allowed or allowed not in roles:
        nthrow(MSG.IMM14_FORBIDDEN)


def can_edit_in_state(doc) -> bool:
    """Cờ cho FE: người gọi sửa được hồ sơ ở trạng thái hiện tại (cùng kiểm tra với
    ``update_decommission`` — ``allow_edit`` của workflow, không suy ở FE)."""
    if doc.docstatus == 2 or doc.workflow_state in TERMINAL_STATES:
        return False
    if not frappe.has_permission(DT, "write", doc=doc):
        return False
    try:
        _assert_state_editor(doc)
    except ServiceError:
        return False
    return True


#: BR-14-32 — chứng từ gói thầu / hợp đồng: loại → (trường số hiệu, nhà cung cấp, ngày).
CONTRACT_REF_DOCTYPES: dict[str, tuple[str, str, str]] = {
    "AC Purchase": ("po_code", "supplier", "purchase_date"),
    "IMM Procurement Decision": ("contract_no", "winner_supplier", "awarded_date"),
}


def search_contract_refs(doctype: str, query: str = "", limit: int = 20) -> list[dict]:
    """Tìm chứng từ cho ``contract_ref`` (chỉ 2 loại của BR-14-32, theo quyền đọc người gọi)."""
    if doctype not in CONTRACT_REF_DOCTYPES:
        nthrow(MSG.IMM14_CONTRACT_REF_DOCTYPE_INVALID, doctype=doctype or "")
    code_f, supplier_f, date_f = CONTRACT_REF_DOCTYPES[doctype]
    q = (query or "").strip()
    or_filters = {"name": ["like", f"%{q}%"], code_f: ["like", f"%{q}%"]} if q else None
    rows = frappe.get_list(doctype, fields=["name", code_f, supplier_f, date_f],
                           or_filters=or_filters, order_by="modified desc",
                           limit_page_length=max(1, min(int(limit or 20), 50)))
    out = []
    for r in rows:
        bits = [str(x) for x in (r.get(supplier_f), r.get(date_f) and _fmt(r.get(date_f))) if x]
        out.append({"value": r.name, "label": r.get(code_f) or r.name,
                    "description": " · ".join(bits)})
    return out


def update_decommission(name: str, values: dict) -> dict:
    """Sửa trường được phép ở trạng thái hiện tại (05 §P1-E4.2 update_decommission)."""
    doc = load_doc(name, "write")
    if doc.docstatus == 2 or doc.workflow_state in TERMINAL_STATES:
        nthrow(MSG.IMM14_NOT_EDITABLE, name=name, state=doc.workflow_state, field="—")
    _assert_state_editor(doc)
    if apply_values(doc, values):
        doc.save()
    return {"name": doc.name, "workflow_state": doc.workflow_state, "docstatus": doc.docstatus}


def transition_decommission(name: str, action: str, values: dict | None = None) -> dict:
    """Thực hiện 1 action workflow (T01–T19): ghi ``values`` → kiểm tra BR → ``apply_workflow``."""
    from frappe.model.workflow import apply_workflow  # noqa: PLC0415

    doc = load_doc(name, "read")
    match = _resolve_label(doc, action)
    target = match.get("next_state")
    if apply_values(doc, values):
        if doc.docstatus == 0:
            refresh_derived(doc)
        # Kiểm tra trên bản đã ghi giá trị mới TRƯỚC khi lưu ⇒ lỗi rõ, không lưu dở.
        assert_can_enter(doc, target, doc.workflow_state)
        doc.save()
    else:
        assert_can_enter(doc, target, doc.workflow_state)
    apply_workflow(doc.as_dict(), match.get("action"))
    fresh = frappe.db.get_value(DT, name, ["workflow_state", "docstatus"], as_dict=True)
    return {"name": name, "workflow_state": fresh.workflow_state, "docstatus": fresh.docstatus,
            "asset_lifecycle_status": frappe.db.get_value(DT_ASSET, doc.asset,
                                                          "lifecycle_status")}


def cancel_decommission(name: str, reason: str, revocation_file: str | None = None) -> dict:
    """BR-14-30: (a) trước quyết định ⇒ rút; (b) Decided/Approved/Executing ⇒ huỷ; (c) sau ⇒ chặn."""
    doc = load_doc(name, "read")
    reason = (reason or "").strip()
    if len(reason) < _MIN_CANCEL_REASON_LEN:
        nthrow(MSG.IMM14_CANCEL_REASON_REQUIRED, min=_MIN_CANCEL_REASON_LEN,
               fields={"reason": "Nhập lý do huỷ hồ sơ"})
    state = doc.workflow_state
    if doc.docstatus == 0 and state not in TERMINAL_STATES:
        return transition_decommission(name, "withdraw", {"cancel_reason": reason})
    if state not in CANCELLABLE_STATES:
        nthrow(MSG.IMM14_CANCEL_NOT_ALLOWED_AFTER_EXECUTION, name=name)
    if not frappe.has_permission(DT, "cancel", doc=doc):
        nthrow(MSG.IMM14_FORBIDDEN)
    if doc.get("decision_outcome") == OUTCOME_APPROVED and _blank(revocation_file):
        nthrow(MSG.IMM14_REVOCATION_REQUIRED,
               fields={"revocation_file": "Tải văn bản thu hồi quyết định"})
    doc.cancel_reason = reason
    if revocation_file:
        doc.revocation_file = revocation_file
    doc.save()
    doc.cancel()
    return {"name": name, "workflow_state": frappe.db.get_value(DT, name, "workflow_state"),
            "docstatus": 2,
            "asset_lifecycle_status": frappe.db.get_value(DT_ASSET, doc.asset,
                                                          "lifecycle_status")}


def bulk_transition_decommissions(dossier_no: str, action: str,
                                  values: dict | None = None) -> dict:
    """ADR-IMM14-E4-03: mọi hồ sơ cùng ``dossier_no`` + cùng trạng thái — tất cả hoặc không."""
    names = frappe.get_list(DT, filters={"dossier_no": dossier_no, "docstatus": ["<", 2]},
                            fields=["name", "workflow_state"], order_by="name asc")
    names = [r for r in names if r.workflow_state not in TERMINAL_STATES]
    if not names:
        nthrow(MSG.IMM14_DOSSIER_EMPTY, dossier_no=dossier_no)
    if len({r.workflow_state for r in names}) > 1:
        nthrow(MSG.IMM14_DOSSIER_MIXED_STATE, dossier_no=dossier_no)
    sp = f"e4bulk_{frappe.generate_hash(length=6)}"
    frappe.db.savepoint(sp)
    errors, done = [], []
    for r in names:
        try:
            done.append(transition_decommission(r.name, action, dict(values or {})))
        except ServiceError as e:
            errors.append({"name": r.name, "code": e.code, "message_code": e.message_code,
                           "message": e.message})
    if errors:
        frappe.db.rollback(save_point=sp)
        first = errors[0]
        raise ServiceError(code=first["code"], message=f"{first['name']}: {first['message']}",
                           http_status=422, message_code=first["message_code"],
                           context={"details": errors})
    return {"dossier_no": dossier_no, "count": len(done), "items": done}


def preview_disposal_rules(asset: str, disposal_type: str, *, liquidation_form: str = "",
                           liquidation_ground: str = "", estimated_repair_cost: Any = 0,
                           revalued_amount: Any = 0, reference_new_price: Any = 0) -> dict:
    """Xem trước kết quả quy tắc cho form (BR-14-12/13/15/17) — không ghi DB."""
    from assetcore.services.hospital_profile import get_hospital_profile  # noqa: PLC0415

    if not frappe.db.exists(DT_ASSET, asset):
        nthrow(MSG.IMM14_ASSET_NOT_FOUND, asset=asset)
    # Xem trước đọc nguyên giá / giá trị còn lại ⇒ phải có quyền đọc chính tài sản đó (IDOR).
    if not frappe.has_permission(DT_ASSET, "read", doc=asset):
        nthrow(MSG.IMM14_FORBIDDEN)
    if disposal_type not in DISPOSAL_TYPES:
        nthrow(MSG.IMM14_DISPOSAL_TYPE_INVALID, value=disposal_type)
    a = _asset_row(asset)
    params = load_params()
    oc = flt(a.get("gross_purchase_amount"))
    ratio = compute_repair_cost_ratio(oc, reference_new_price, estimated_repair_cost)
    threshold = flt(params["REPAIR_COST_RATIO_ALERT_PCT"])
    life = cint(a.get("useful_life_years"))
    used = years_in_use(a.get("commissioning_date") or a.get("in_service_date"))
    public = bool(get_hospital_profile().get("public_asset_rules_apply"))
    sale = (disposal_type == TYPE_SALE or (disposal_type == TYPE_LIQUIDATION
                                           and liquidation_form == FORM_SALE))
    hit = resolve_authority(disposal_type, oc, revalued_amount, nowdate(),
                            authority_rules()) if public else None
    rad, _lic = is_radiation_asset(asset)
    return {
        "procedure_type": PROC_PUBLIC if public else PROC_INTERNAL,
        "original_cost": oc, "net_book_value": flt(a.get("current_book_value")),
        "repair_cost_ratio": ratio, "repair_ratio_threshold": threshold,
        "ratio_ok": None if ratio is None else ratio > threshold,
        "years_in_use": used, "useful_life_years": life,
        "useful_life_reached": (used >= life) if life else None,
        "sale_method": (resolve_sale_method(oc, revalued_amount, params=params)
                        if sale and flt(revalued_amount) > 0 else None),
        "authority_level": hit["authority_level"] if hit else None,
        "legal_reference": hit["legal_reference"] if hit else None,
        "authority_missing": bool(public and not hit),
        "is_radiation_device": 1 if rad else 0,
    }


# ═══════════════════════════════════════════════════════════════════════════
# Hạn, nhắc, gợi ý (BR-14-37/38) — scheduler
# ═══════════════════════════════════════════════════════════════════════════

def overdue_flags(row: dict, today: Any = None) -> list[str]:
    """Mốc quá hạn của 1 hồ sơ (server-side SSoT, LL-BE-48)."""
    d = getdate(today or nowdate())
    st = row.get("workflow_state")
    out = []
    if st in (DecomState.PROPOSAL, DecomState.SUPERIOR) and row.get("decision_due_date") \
            and getdate(row["decision_due_date"]) < d:
        out.append("decision")
    if st in (DecomState.DECIDED, DecomState.EXECUTING, DecomState.RADIATION) \
            and row.get("execution_due_date") and getdate(row["execution_due_date"]) < d:
        out.append("execution")
    if st == DecomState.EXECUTED and row.get("writeoff_due_date") \
            and getdate(row["writeoff_due_date"]) < d:
        out.append("writeoff")
    return out


def _users_with_roles(roles: list[str]) -> list[str]:
    from assetcore.repositories.inspection_repo import users_with_roles  # noqa: PLC0415

    return users_with_roles(roles)


def _notify_roles(roles: list[str], code: str, doc, *, key: str, **ctx: Any) -> int:
    """Thông báo trong ứng dụng (+ email theo cài đặt người dùng); chống lặp trong ngày."""
    from assetcore.services.notifications import _dispatch  # noqa: PLC0415
    from assetcore.utils.messages import format_message  # noqa: PLC0415

    title, message, _e = format_message(code, {"name": doc.name, "asset": doc.asset, **ctx})
    users = []
    for u in _users_with_roles(roles):
        cache_key = f"e4:{key}:{doc.name}:{u}:{nowdate()}"
        if frappe.cache().get_value(cache_key):
            continue
        frappe.cache().set_value(cache_key, 1, expires_in_sec=86400)
        users.append(u)
    if users:
        try:
            _dispatch(users, title, message, frappe._dict(doctype=DT, name=doc.name))
        except Exception:  # noqa: BLE001 — nhắc không được làm hỏng chuyển trạng thái
            frappe.log_error(frappe.get_traceback(), "IMM-14 notify")
    return len(users)


_DEADLINE_FIELDS = ("name", "asset", "asset_name_snapshot", "workflow_state",
                    "decision_due_date", "execution_due_date", "writeoff_due_date")


def notify_disposal_deadlines(today: Any = None) -> dict:
    """BR-14-37 (daily): nhắc quá hạn quyết định / thực hiện (DM) và ghi giảm (kế toán)."""
    rows = frappe.get_all(DT, filters={"docstatus": ["<", 2],
                                       "workflow_state": ["not in", list(TERMINAL_STATES)]},
                          fields=list(_DEADLINE_FIELDS), ignore_permissions=True)
    sent = 0
    for r in rows:
        doc = frappe._dict(r)
        for flag in overdue_flags(r, today):
            if flag == "writeoff":
                sent += _notify_roles(["Asset Accountant"], MSG.IMM14_WRITEOFF_OVERDUE, doc,
                                      key=flag, due=_fmt(r["writeoff_due_date"]))
            else:
                due = r["decision_due_date"] if flag == "decision" else r["execution_due_date"]
                code = (MSG.IMM14_DECISION_OVERDUE if flag == "decision"
                        else MSG.IMM14_EXECUTION_OVERDUE)
                sent += _notify_roles(["Disposal Manager"], code, doc, key=flag, due=_fmt(due))
    return {"checked": len(rows), "sent": sent}


def _fmt(d: Any) -> str:
    return getdate(d).strftime("%d/%m/%Y") if d else ""


@rowscoped
def list_disposal_candidates(today: Any = None) -> list[dict]:
    """BR-14-38 (bề mặt người dùng): thiết bị nên xem xét lập hồ sơ xử lý tài sản.

    Gate DocPerm read cấp vai trò trên ``Asset Decommission`` TRƯỚC khi chạy: bước loại
    "đã có hồ sơ mở" đọc RAW toàn bảng (sự thật của tổ chức — một hồ sơ mở do người
    khác lập vẫn phải loại thiết bị khỏi danh sách gợi ý), nên không được để persona
    thiếu quyền đọc hồ sơ dùng endpoint này dò ra tập thiết bị đang có hồ sơ.
    Danh sách ``Asset`` vẫn đi ``frappe.get_list`` (row-scope của người gọi).
    """
    assert_doctype_read_permission(DT)
    return _disposal_candidates(today)


def _disposal_candidates(today: Any = None) -> list[dict]:
    """BR-14-38: đủ thời gian sử dụng ∨ Out of Service quá N ngày; chưa có hồ sơ mở.

    Lõi dùng chung cho endpoint (đã gate) và scheduler hằng tháng (không có client).
    """
    d = getdate(today or nowdate())
    params = _params_or_none(d)
    oos_days = cint(params["DISPOSAL_SUGGEST_OOS_DAYS"]) if params else 90
    open_assets = set(frappe.get_all(
        DT, filters={"docstatus": ["<", 2], "workflow_state": ["not in", list(TERMINAL_STATES)]},
        pluck="asset", ignore_permissions=True))
    assets = frappe.get_list(DT_ASSET, filters={"lifecycle_status": ["not in", [
        "Decommissioned", "Draft"]]}, fields=["name", "asset_name", "department",
                                               "lifecycle_status", "useful_life_years",
                                               "commissioning_date", "in_service_date"],
        limit_page_length=0)
    out = []
    for a in assets:
        if a.name in open_assets:
            continue
        reasons = []
        used = years_in_use(a.commissioning_date or a.in_service_date, d)
        if cint(a.useful_life_years) and used >= cint(a.useful_life_years):
            reasons.append("Hết thời gian sử dụng theo chế độ")
        oos_since = None
        if a.lifecycle_status == "Out of Service":
            oos_since = frappe.db.get_value(
                "Asset Lifecycle Event", {"asset": a.name, "to_status": "Out of Service"},
                "timestamp", order_by="timestamp desc")
            if oos_since and (d - getdate(oos_since)).days > oos_days:
                reasons.append(f"Ngừng sử dụng quá {oos_days} ngày")
        if reasons:
            out.append({"asset": a.name, "asset_name": a.asset_name,
                        "department": a.department, "lifecycle_status": a.lifecycle_status,
                        "years_in_use": used, "useful_life_years": cint(a.useful_life_years),
                        "out_of_service_days": (d - getdate(oos_since)).days
                        if oos_since else None,
                        "reasons": reasons})
    return out


def suggest_disposal_candidates(today: Any = None) -> dict:
    """BR-14-38 (monthly): gửi Disposal Manager số thiết bị nên xem xét lập hồ sơ."""
    rows = _disposal_candidates(today)
    sent = 0
    if rows:
        doc = frappe._dict(name="disposal-candidates", asset="")
        sent = _notify_roles(["Disposal Manager"], MSG.IMM14_MONTHLY_CANDIDATES, doc,
                             key="monthly", count=len(rows))
    return {"candidates": len(rows), "sent": sent}


# ═══════════════════════════════════════════════════════════════════════════
# Báo cáo, mẫu in (§P1-E4.7)
# ═══════════════════════════════════════════════════════════════════════════

TEMPLATE_PROPOSAL = "01/TSC-XLTS"
TEMPLATE_HANDOVER = "02/TSC-BBGN"
TEMPLATE_REPORT = "W-DECOM"
_PRINT_FIELDS = ("name", "asset", "asset_name_snapshot", "disposal_type", "liquidation_form",
                 "original_cost", "accumulated_wear", "net_book_value", "revalued_amount",
                 "sale_method", "decommission_reason", "committee_conclusion", "buyer",
                 "receiving_org", "proceeds_amount", "decontaminated", "decontamination_note",
                 "patient_data_sanitized", "sanitization_note", "execution_done_date",
                 "decision_no", "decision_date", "procedure_type", "dossier_no")


#: Mã mẫu in (API) → ``IMM Report Template.report_code``. Số hiệu, tên, cột, phiên bản là dữ
#: liệu trên bản ghi mẫu (kế toán sửa / thêm phiên bản), KHÔNG chép cứng trong mã.
PRINT_REPORT_CODES: dict[str, str] = {
    TEMPLATE_PROPOSAL: "DISPOSAL_PROPOSAL",
    TEMPLATE_HANDOVER: "DISPOSAL_HANDOVER",
    TEMPLATE_REPORT: "DECOMMISSION_REPORT",
}
_PRINT_DEFAULT_PATHS: dict[str, str] = {
    TEMPLATE_PROPOSAL: "assetcore/templates/reports/disposal_proposal.html",
    TEMPLATE_HANDOVER: "assetcore/templates/reports/disposal_handover.html",
    TEMPLATE_REPORT: "assetcore/templates/reports/decommission_report.html",
}
_DT_REPORT_TEMPLATE = "IMM Report Template"
_REGIME_ALL = "Tất cả"


def get_dossier_print(*, template: str, dossier_no: str = "", name: str = "") -> dict:
    """HTML mẫu 01/TSC-XLTS (bộ hồ sơ), 02/TSC-BBGN hoặc báo cáo ngừng sử dụng (1 hồ sơ).

    Mẫu lấy từ ``IMM Report Template`` hiệu lực hôm nay (như BC-15/E3): số hiệu, tên mẫu,
    phiên bản và cột là dữ liệu cấu hình. Tệp mẫu chỉ được nằm trong
    ``assetcore/templates/reports/`` và luôn autoescape (chống XSS lưu trữ qua lý do, bên nhận…).
    """
    rows = _print_rows(template, dossier_no, name)
    tpl = _print_template(template)
    columns = [{"key": c.column_key, "label": c.column_label, "source": c.source_field,
                "fmt": c.fmt} for c in frappe.get_doc(_DT_REPORT_TEMPLATE, tpl.name).columns]
    html = frappe.get_jenv().get_template(_print_template_path(template, tpl)).render({
        "rows": rows, "columns": columns, "template": tpl,
        "dossier_no": dossier_no or rows[0].get("dossier_no") or "",
        "today": _fmt(nowdate()), "fmt": _fmt, "money": _money, "cell": _print_cell,
        "total": lambda f: sum(flt(r.get(f)) for r in rows)})
    return {"template": template, "html": html, "count": len(rows),
            "template_info": {"name": tpl.name, "report_name": tpl.report_name,
                              "form_no": tpl.form_no, "version": tpl.version}}


def get_dossier_pdf(*, template: str, dossier_no: str = "", name: str = "") -> tuple[str, bytes]:
    """Tệp PDF của mẫu in (cùng nội dung ``get_dossier_print``), khổ A4, không chạy script."""
    import re  # noqa: PLC0415

    import pdfkit  # noqa: PLC0415

    out = get_dossier_print(template=template, dossier_no=dossier_no, name=name)
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>'
            "body{font-family:'Times New Roman',serif;font-size:13px}"
            "table{border-collapse:collapse}</style></head><body>"
            f"{out['html']}</body></html>")
    # pdfkit trực tiếp (như tem nhãn imm00): get_pdf cần bundle CSS in của Desk và tự chèn
    # header/footer; ở đây chỉ cần A4 + tắt JavaScript + cấm đọc tệp cục bộ.
    pdf = pdfkit.from_string(page, False, options={
        "page-size": "A4", "encoding": "UTF-8", "margin-top": "15mm", "margin-bottom": "15mm",
        "margin-left": "15mm", "margin-right": "15mm", "disable-javascript": "",
        "disable-local-file-access": "", "quiet": ""})
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", f"{template}-{name or dossier_no}").strip("-")
    return f"{slug}.pdf", pdf


def _print_rows(template: str, dossier_no: str, name: str) -> list:
    if template == TEMPLATE_PROPOSAL:
        rows = frappe.get_list(DT, filters={"dossier_no": dossier_no, "docstatus": ["<", 2]},
                               fields=list(_PRINT_FIELDS), order_by="name asc")
        if not rows:
            nthrow(MSG.IMM14_DOSSIER_EMPTY, dossier_no=dossier_no)
        if any(r.procedure_type != PROC_PUBLIC for r in rows):
            nthrow(MSG.IMM14_PRINT_TEMPLATE_INVALID, template=template)
    elif template in (TEMPLATE_HANDOVER, TEMPLATE_REPORT):
        doc = load_doc(name, "read")
        if template == TEMPLATE_HANDOVER and doc.disposal_type not in HANDOVER_TYPES and not (
                doc.disposal_type == TYPE_LIQUIDATION and doc.liquidation_form == FORM_SALE):
            nthrow(MSG.IMM14_PRINT_TEMPLATE_INVALID, template=template)
        rows = [frappe._dict({k: doc.get(k) for k in _PRINT_FIELDS})]
    else:
        nthrow(MSG.IMM14_PRINT_TEMPLATE_INVALID, template=template)
        rows = []
    for r in rows:   # trường suy ra cho cột mẫu (nguồn cột chỉ đọc khoá của dòng)
        r.disposal_form = (f"{r.disposal_type} ({r.liquidation_form})" if r.liquidation_form
                           else (r.disposal_type or ""))
        r.receiver = r.buyer or r.receiving_org or ""
        r.decontamination_text = " ".join(filter(None, [
            "Đã thực hiện" if r.decontaminated else "Chưa", r.decontamination_note]))
        r.patient_data_text = " ".join(filter(None, [
            "Đã xoá" if r.patient_data_sanitized else "Chưa", r.sanitization_note]))
    return rows


def _print_template(template: str):
    code = PRINT_REPORT_CODES[template]
    rec = legal_config.get_effective_record(
        _DT_REPORT_TEMPLATE, nowdate(),
        filters={"report_code": code, "applies_to_regime": _REGIME_ALL},
        fields=["report_name", "form_no", "version", "template_path"])
    if not rec:
        nthrow(MSG.IMM05_RPT_TEMPLATE_MISSING, report_code=code, regime=_REGIME_ALL)
    return frappe._dict(rec)


def _print_template_path(template: str, tpl) -> str:
    """Chỉ tệp trong ``assetcore/templates/reports/`` (chặn SSTI qua cấu hình); sai ⇒ mặc định."""
    from assetcore.services.imm05_stocktake import safe_template_path  # noqa: PLC0415

    path = (tpl.get("template_path") or "").strip()
    return path if path and safe_template_path(path) == path else _PRINT_DEFAULT_PATHS[template]


def _money(v: Any) -> str:
    return f"{flt(v):,.0f}".replace(",", ".")


def _print_cell(row: dict, col: dict, index: int) -> str:
    """Giá trị 1 ô theo cột mẫu: ``stt`` = số thứ tự; còn lại đọc ``source`` + định dạng."""
    if col.get("key") == "stt":
        return str(index)
    val = row.get(col.get("source") or "") if col.get("source") else None
    if val in (None, ""):
        return "…" if col.get("fmt") in ("Ngày", "Text") else _money(0)
    if col.get("fmt") == "Tiền":
        return _money(val)
    if col.get("fmt") == "Ngày":
        return _fmt(val)
    return str(val)


def get_disposal_proceeds_register(from_date: Any = None, to_date: Any = None) -> dict:
    """RP-E4-01: sổ theo dõi tiền thu thanh lý, bán tài sản (theo ngày thực hiện xong)."""
    filters: list = [[DT, "docstatus", "=", 1], [DT, "execution_done_date", "is", "set"]]
    if from_date:
        filters.append([DT, "execution_done_date", ">=", getdate(from_date)])
    if to_date:
        filters.append([DT, "execution_done_date", "<=", getdate(to_date)])
    rows = frappe.get_list(DT, filters=filters, fields=[
        "name", "asset", "asset_name_snapshot", "disposal_type", "execution_done_date",
        "proceeds_amount", "disposal_cost", "proceeds_handling", "buyer", "workflow_state"],
        order_by="execution_done_date asc", limit_page_length=0)
    total_in = sum(flt(r.proceeds_amount) for r in rows)
    total_cost = sum(flt(r.disposal_cost) for r in rows)
    return {"items": rows, "total_proceeds": total_in, "total_cost": total_cost,
            "net": total_in - total_cost}


def get_disposal_deadline_widget(today: Any = None) -> dict:
    """RP-E4-02: số hồ sơ mở theo trạng thái + số quá hạn từng mốc."""
    rows = frappe.get_list(DT, filters={"docstatus": ["<", 2],
                                        "workflow_state": ["not in", list(TERMINAL_STATES)]},
                           fields=list(_DEADLINE_FIELDS), limit_page_length=0)
    by_state: dict[str, int] = {}
    overdue = {"decision": 0, "execution": 0, "writeoff": 0}
    for r in rows:
        by_state[r.workflow_state] = by_state.get(r.workflow_state, 0) + 1
        for f in overdue_flags(r, today):
            overdue[f] += 1
    return {"open_total": len(rows), "by_state": by_state, "overdue": overdue}
