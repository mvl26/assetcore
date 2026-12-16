# Copyright (c) 2026, AssetCore Team
"""Central message registry — source of truth cho toàn bộ notification / error
message hiển thị cho user (BE + FE).

Mục đích (Phase 1 — code-first):
- Tách câu chữ ra khỏi code nghiệp vụ. BA biên tập 1 chỗ duy nhất.
- BE raise `nthrow(MSG.XXX, **ctx)` → service không hardcode tiếng Việt.
- FE đọc `MESSAGES[code]` để render lại (Phase 2: tra qua Pinia store doctype-driven).
- Generator `scripts/gen_fe_messages.py` parse file này → `frontend/src/locales/messages.ts`.

Naming convention `<MODULE>-<KIND>[-<SUBKIND>]`:
- `SYS-*` lỗi hệ thống (network, internal).
- `AUTH-*` xác thực/phân quyền.
- `VAL-*` validation chung (required, format, range).
- `IMM<NN>-*` lỗi nghiệp vụ thuộc module (`IMM04-NOT-FOUND`, `IMM09-SLA-EXPIRED`).
- `UI-*` thông báo thuần FE (form draft, navigation).
- `IMPORT-*` / `INVENTORY-*` / `PURCHASE-*` cross-module domain.

Quy chuẩn nội dung (xem §5 docs/res/frameworks/miyano-error-framework.md):
- Chủ thể + Hậu quả + Hành động (qua `action_hint`).
- Không từ kỹ thuật ('ValidationError', 'Failed', stack trace).
- Không đổ lỗi user. Dùng giọng văn thân thiện.

Quy trình thêm mã mới:
1. Sửa file này — thêm `MSG.XXX` constant + entry trong `MESSAGES`.
2. Chạy `python scripts/gen_fe_messages.py` để regen `frontend/src/locales/messages.ts`.
3. Commit cả hai file.
"""
from __future__ import annotations

from typing import Literal, TypedDict

Severity = Literal["error", "warning", "info", "success", "critical"]


class MessageEntry(TypedDict):
    """Shape 1 entry trong MESSAGES."""

    title: str
    template: str
    action_hint: str
    severity: Severity
    http_status: int


class MSG:
    """Hằng số mã thông báo — autocomplete-friendly, KHÔNG tự định nghĩa string
    inline trong service.

    Cấu trúc: `<MODULE>_<KIND>` (snake-case attr) → string `<MODULE>-<KIND>` (kebab).
    """

    # ── System ─────────────────────────────────────────────────────────────────
    SYS_500 = "SYS-500"
    SYS_NETWORK = "SYS-NETWORK"
    SYS_TIMEOUT = "SYS-TIMEOUT"
    SYS_MAINTENANCE = "SYS-MAINTENANCE"

    # ── Auth ───────────────────────────────────────────────────────────────────
    AUTH_UNAUTHORIZED = "AUTH-401"
    AUTH_FORBIDDEN = "AUTH-403"
    AUTH_SESSION_EXPIRED = "AUTH-SESSION-EXPIRED"
    AUTH_LOGIN_FAILED = "AUTH-LOGIN-FAILED"

    # ── Validation chung ───────────────────────────────────────────────────────
    VAL_REQUIRED = "VAL-REQUIRED"
    VAL_INVALID_FORMAT = "VAL-FORMAT"
    VAL_OUT_OF_RANGE = "VAL-RANGE"
    VAL_DUPLICATE = "VAL-DUPLICATE"
    VAL_INVALID_PARAMS = "VAL-INVALID-PARAMS"
    # AC-CR-79 — khoá `filters` ngoài whitelist của module list. Danh tính RIÊNG so với
    # VAL_INVALID_PARAMS (malformed JSON) để telemetry/i18n tách được 2 cách hỏng của
    # CÙNG tham số `filters`; bucket ErrorCode vẫn là INVALID_PARAMS (http_status 400 →
    # `_HTTP_TO_BUCKET` — ADR-IMM08-FILTERKEY-02, KHÔNG thêm bucket mới).
    VAL_INVALID_FILTER_KEY = "VAL-INVALID-FILTER-KEY"

    # ── Business chung ─────────────────────────────────────────────────────────
    BIZ_NOT_FOUND = "BIZ-NOT-FOUND"
    BIZ_BAD_STATE = "BIZ-BAD-STATE"
    BIZ_CONFLICT = "BIZ-CONFLICT"
    BIZ_COMPLIANCE_BLOCKED = "BIZ-COMPLIANCE-BLOCKED"

    # ── UI/UX thuần FE ─────────────────────────────────────────────────────────
    UI_SAVE_SUCCESS = "UI-SAVE-SUCCESS"
    UI_DELETE_SUCCESS = "UI-DELETE-SUCCESS"
    UI_DRAFT_RESTORED = "UI-DRAFT-RESTORED"
    UI_UNSAVED_CHANGES = "UI-UNSAVED-CHANGES"
    UI_FORM_HAS_ERRORS = "UI-FORM-HAS-ERRORS"

    # ── IMM-03 Procurement Decision — phân nhóm TT 57/2025 ─────────────────────
    IMM03_TT57_ITEMS_REQUIRED = "IMM03-TT57-ITEMS-REQUIRED"
    IMM03_TT57_GROUP_REQUIRED = "IMM03-TT57-GROUP-REQUIRED"
    IMM03_TT57_EVIDENCE_REQUIRED = "IMM03-TT57-EVIDENCE-REQUIRED"
    IMM03_TT57_EVIDENCE_NOT_ADMISSIBLE = "IMM03-TT57-EVIDENCE-NOT-ADMISSIBLE"
    IMM03_TT57_JUSTIFICATION_REQUIRED = "IMM03-TT57-JUSTIFICATION-REQUIRED"

    # ── IMM-04 Commissioning ───────────────────────────────────────────────────
    IMM04_NOT_FOUND = "IMM04-NOT-FOUND"
    IMM04_BAD_STATE = "IMM04-BAD-STATE"
    IMM04_VENDOR_NOT_ASSIGNED = "IMM04-VENDOR-NOT-ASSIGNED"
    IMM04_DEFECT_BLOCKED = "IMM04-DEFECT-BLOCKED"
    IMM04_SUBMIT_SUCCESS = "IMM04-SUBMIT-SUCCESS"
    # Sprint chuẩn hoá thông báo vòng 5 — docs/imm-04 §11.3
    IMM04_DUP_SERIAL = "IMM04-DUP-SERIAL"
    IMM04_LIFECYCLE_LOCKED = "IMM04-LIFECYCLE-LOCKED"
    IMM04_DOC_EXPIRED = "IMM04-DOC-EXPIRED"
    IMM04_DOCS_INCOMPLETE = "IMM04-DOCS-INCOMPLETE"
    IMM04_BASELINE_FAILED = "IMM04-BASELINE-FAILED"
    IMM04_OPEN_NC = "IMM04-OPEN-NC"
    IMM04_BOARD_APPROVER_REQUIRED = "IMM04-BOARD-APPROVER-REQUIRED"
    # BR-04-12 (ADR-IMM-04-03): pre-check in-handler khi transition VÀO Clinical
    # Release thiếu approver → Decision-B envelope (KHÔNG 417). Mã RIÊNG (không tái
    # dùng IMM04-BOARD-APPROVER-REQUIRED) vì mang context={missing:[...]} cho FE map
    # đúng control; entry cũ GIỮ NGUYÊN cho hook save-time validate_gate_g05_g06.
    IMM04_GATE_G06_APPROVER = "IMM04-GATE-G06-APPROVER"
    # BR-04-13 (ADR-IMM-04-05): gate G03 pre-check in-handler ở transition CR-bound
    # → Decision-B envelope (KHÔNG 417). Mã RIÊNG (không tái dùng IMM04-BASELINE-FAILED)
    # vì mang context={failed:[...]} cho FE map đúng dòng bảng kiểm; entry cũ GIỮ NGUYÊN
    # cho hook save-time (defense-in-depth VR-03b).
    IMM04_GATE_G03_BASELINE = "IMM04-GATE-G03-BASELINE"
    IMM04_CANCEL_ASSET_ACTIVE = "IMM04-CANCEL-ASSET-ACTIVE"

    # ── IMM-05 Registration / Document Repository ───────────────────────────────
    # Sprint chuẩn hoá thông báo vòng 5 — docs/imm-05 §11.3
    IMM05_DOC_NOT_FOUND = "IMM05-DOC-NOT-FOUND"
    IMM05_ASSET_NOT_FOUND = "IMM05-ASSET-NOT-FOUND"
    IMM05_FORBIDDEN_APPROVE = "IMM05-FORBIDDEN-APPROVE"
    IMM05_FORBIDDEN_EXEMPT = "IMM05-FORBIDDEN-EXEMPT"
    IMM05_FORBIDDEN_VIEW = "IMM05-FORBIDDEN-VIEW"
    IMM05_FILE_REQUIRED = "IMM05-FILE-REQUIRED"
    IMM05_REJECT_REASON_REQUIRED = "IMM05-REJECT-REASON-REQUIRED"
    IMM05_VALIDATION = "IMM05-VALIDATION"
    IMM05_SUCCESS = "IMM05-SUCCESS"
    # P1-E1 — phân loại TTBYT A/B/C/D (NĐ98 Đ4–Đ7)
    IMM05_DEVICE_CLASS_REQUIRED = "IMM05-DEVICE-CLASS-REQUIRED"
    IMM05_DEVICE_CLASS_INVALID = "IMM05-DEVICE-CLASS-INVALID"
    IMM05_CLASSIFICATION_BASIS_REQUIRED = "IMM05-CLASSIFICATION-BASIS-REQUIRED"
    IMM05_CLASSIFICATION_DOC_REQUIRED = "IMM05-CLASSIFICATION-DOC-REQUIRED"

    # ── IMM-08 Preventive Maintenance ────────────────────────────────────────────
    # Sprint chuẩn hoá thông báo 2026-05-29 vòng 3 — docs/imm-08 §11.2
    IMM08_WO_NOT_FOUND = "IMM08-WO-NOT-FOUND"
    IMM08_SCHEDULE_NOT_FOUND = "IMM08-SCHEDULE-NOT-FOUND"
    IMM08_TEMPLATE_NOT_FOUND = "IMM08-TEMPLATE-NOT-FOUND"
    IMM08_BAD_STATE = "IMM08-BAD-STATE"
    IMM08_ALREADY_SUBMITTED = "IMM08-ALREADY-SUBMITTED"
    IMM08_CHECKLIST_INCOMPLETE = "IMM08-CHECKLIST-INCOMPLETE"
    IMM08_CHECKLIST_EMPTY = "IMM08-CHECKLIST-EMPTY"
    IMM08_CHECKLIST_IDX_UNKNOWN = "IMM08-CHECKLIST-IDX-UNKNOWN"
    IMM08_DURATION_REQUIRED = "IMM08-DURATION-REQUIRED"
    IMM08_STICKER_REQUIRED = "IMM08-STICKER-REQUIRED"
    IMM08_PHOTO_REQUIRED = "IMM08-PHOTO-REQUIRED"
    IMM08_SOURCE_PM_REQUIRED = "IMM08-SOURCE-PM-REQUIRED"
    IMM08_SUBMIT_SUCCESS = "IMM08-SUBMIT-SUCCESS"
    # P1-E1 — chấm điểm EM / chương trình IPM (NT-12)
    IMM08_EM_NOT_FOUND = "IMM08-EM-NOT-FOUND"
    IMM08_EM_SCORE_REQUIRED = "IMM08-EM-SCORE-REQUIRED"
    IMM08_EM_DEVIATION_REASON_REQUIRED = "IMM08-EM-DEVIATION-REASON-REQUIRED"
    IMM08_EM_BAD_STATE = "IMM08-EM-BAD-STATE"
    IMM08_EM_RETURN_REASON_REQUIRED = "IMM08-EM-RETURN-REASON-REQUIRED"
    IMM08_EM_DELETE_FORBIDDEN = "IMM08-EM-DELETE-FORBIDDEN"
    IMM08_EM_LOW_FOR_CLASS = "IMM08-EM-LOW-FOR-CLASS"
    IMM08_EM_LOW_FOR_INSPECTION = "IMM08-EM-LOW-FOR-INSPECTION"
    IMM08_EM_NOT_IN_IPM = "IMM08-EM-NOT-IN-IPM"
    IMM08_EM_MISSING = "IMM08-EM-MISSING"
    IMM08_EM_DRAFT_SUGGESTED = "IMM08-EM-DRAFT-SUGGESTED"
    IMM08_EM_EXPIRING = "IMM08-EM-EXPIRING"

    # ── IMM-09 Repair ──────────────────────────────────────────────────────────
    IMM09_NOT_FOUND = "IMM09-NOT-FOUND"
    IMM09_BAD_STATE = "IMM09-BAD-STATE"
    IMM09_ASSET_LOCKED = "IMM09-ASSET-LOCKED"
    IMM09_SLA_EXPIRED = "IMM09-SLA-EXPIRED"
    IMM09_CREATE_SUCCESS = "IMM09-CREATE-SUCCESS"
    # Sprint chuẩn hoá thông báo 2026-05-29 — map CM-001..013 (docs/imm-09 §11.2)
    IMM09_SOURCE_REQUIRED = "IMM09-SOURCE-REQUIRED"
    IMM09_ASSET_HAS_OPEN_WO = "IMM09-ASSET-HAS-OPEN-WO"
    IMM09_SPARE_NO_STOCK_ENTRY = "IMM09-SPARE-NO-STOCK-ENTRY"
    IMM09_STOCK_ENTRY_NOT_FOUND = "IMM09-STOCK-ENTRY-NOT-FOUND"
    IMM09_FCR_REQUIRED = "IMM09-FCR-REQUIRED"
    IMM09_FCR_NOT_APPROVED = "IMM09-FCR-NOT-APPROVED"
    IMM09_CHECKLIST_INCOMPLETE = "IMM09-CHECKLIST-INCOMPLETE"
    IMM09_CHECKLIST_FAILED = "IMM09-CHECKLIST-FAILED"
    IMM09_ASSET_NOT_FOUND = "IMM09-ASSET-NOT-FOUND"
    IMM09_DEPT_HEAD_REQUIRED = "IMM09-DEPT-HEAD-REQUIRED"
    # CR-41 segregation-of-duties: người nghiệm thu (confirm_inspection) PHẢI khác
    # người đóng phiếu (close_work_order). http_status=403 → bucket FORBIDDEN.
    IMM09_SELF_INSPECT_FORBIDDEN = "IMM09-SELF-INSPECT-FORBIDDEN"
    # R25 dispatch-validation gate (assign_technician): technician không hợp lệ
    # (User không tồn tại / disabled / không có role repair-capable). Chặn ghi
    # dữ liệu rác qua ignore_links=True. Xem ADR-IMM09-VALIDATE-TECH (docs/imm-09/04 §3.3).
    IMM09_INVALID_TECHNICIAN = "IMM09-INVALID-TECHNICIAN"
    # R26 referential-integrity gate (create_work_order): 2 optional Link FK
    # (incident_report → Incident Report, source_pm_wo → PM Work Order) truyền
    # non-empty nhưng record không tồn tại. ignore_links=True bypass FK Frappe →
    # phải validate tường minh. Xem ADR-IMM09-CREATE-FK (docs/imm-09/04 §3.4).
    IMM09_INCIDENT_REPORT_NOT_FOUND = "IMM09-INCIDENT-REPORT-NOT-FOUND"
    IMM09_SOURCE_PM_WO_NOT_FOUND = "IMM09-SOURCE-PM-WO-NOT-FOUND"
    # Lifecycle precondition gate (create_work_order): asset KHÔNG ở trạng thái
    # cho phép chuyển sang Under Repair (vd Draft — chưa vận hành). Defense-in-depth
    # service-tier; chặn raw InvalidAssetTransition (state machine) bubble → HTTP 500.
    IMM09_ASSET_NOT_REPAIRABLE = "IMM09-ASSET-NOT-REPAIRABLE"
    # AC-CR-84 / BR-09-23 (05 §16.4): cổng ẢNH BẰNG CHỨNG NĐ98 (Class C/D) khi đóng
    # phiếu CM / nghiệm thu. Field-level (`nthrow(..., fields={"repair_checklist": …})`)
    # + context `missing_count`/`missing_idxs`. 422 IN-ENVELOPE trên HTTP-200 — KHÔNG
    # `nthrow_in_hook` (417 thô, ngoài envelope — bài học AC-CR-83).
    IMM09_EVIDENCE_PHOTO_REQUIRED = "IMM09-EVIDENCE-PHOTO-REQUIRED"

    # ── IMM-12 Incident / Corrective / RCA ──────────────────────────────────────
    # Sprint chuẩn hoá thông báo 2026-05-29 vòng 2 — docs/imm-12 §11.2
    IMM12_INCIDENT_NOT_FOUND = "IMM12-INCIDENT-NOT-FOUND"
    IMM12_RCA_NOT_FOUND = "IMM12-RCA-NOT-FOUND"
    IMM12_ASSET_NOT_FOUND = "IMM12-ASSET-NOT-FOUND"
    IMM12_CLINICAL_IMPACT_REQUIRED = "IMM12-CLINICAL-IMPACT-REQUIRED"
    IMM12_OCCURRED_DATETIME_FUTURE = "IMM12-OCCURRED-DATETIME-FUTURE"
    IMM12_RESOLUTION_NOTES_REQUIRED = "IMM12-RESOLUTION-NOTES-REQUIRED"
    IMM12_CANCEL_REASON_REQUIRED = "IMM12-CANCEL-REASON-REQUIRED"
    IMM12_REOPEN_REASON_REQUIRED = "IMM12-REOPEN-REASON-REQUIRED"
    # BR-12-24 (CR-WF-12-RCA-ENTRY): "Yêu cầu phân tích RCA" (Resolved → RCA
    # Required). BAD_STATE riêng ở 422 (KHÔNG dùng IMM12_BAD_STATE=409) — precondition
    # đọc doc.status (domain SSoT), KHÔNG _assert_transition.
    IMM12_REQUEST_RCA_BAD_STATE = "IMM12-REQUEST-RCA-BAD-STATE"
    IMM12_RCA_REASON_REQUIRED = "IMM12-RCA-REASON-REQUIRED"
    IMM12_RCA_ROOT_CAUSE_REQUIRED = "IMM12-RCA-ROOT-CAUSE-REQUIRED"
    IMM12_RCA_CORRECTIVE_REQUIRED = "IMM12-RCA-CORRECTIVE-REQUIRED"
    # AC-CR-83 (05 §22.4): 3 ràng buộc hồ sơ RCA hết thoát envelope thành HTTP-417
    # thô. 2 mã field-level đi kèm `fields` (nthrow(..., fields=…)); mã thứ 3 chỉ
    # phục vụ hook on_submit (đường Desk/doc.submit(), KHÔNG nằm trên đường API).
    IMM12_RCA_FIVE_WHY_INCOMPLETE = "IMM12-RCA-FIVE-WHY-INCOMPLETE"
    IMM12_RCA_ASSIGNEE_REQUIRED = "IMM12-RCA-ASSIGNEE-REQUIRED"
    IMM12_RCA_SUBMIT_NOT_COMPLETED = "IMM12-RCA-SUBMIT-NOT-COMPLETED"
    IMM12_RCA_ALREADY_EXISTS = "IMM12-RCA-ALREADY-EXISTS"
    IMM12_RCA_ALREADY_COMPLETED = "IMM12-RCA-ALREADY-COMPLETED"
    IMM12_BAD_STATE = "IMM12-BAD-STATE"
    IMM12_CLOSE_RCA_REQUIRED = "IMM12-CLOSE-RCA-REQUIRED"
    IMM12_CLOSE_RCA_INCOMPLETE = "IMM12-CLOSE-RCA-INCOMPLETE"
    IMM12_REPORT_SUCCESS = "IMM12-REPORT-SUCCESS"

    # ── IMM-06 Training & Competency (BR-06-08 anti nghiệm-thu-giả) ──────────────
    IMM06_SESSION_NO_SCORE = "IMM06-SESSION-NO-SCORE"
    IMM06_RESULT_UNKNOWN_USER = "IMM06-RESULT-UNKNOWN-USER"

    # ── IMM-11 Calibration ──────────────────────────────────────────────────────
    # Sprint chuẩn hoá thông báo 2026-05-29 vòng 4 — docs/imm-11 §11.2
    IMM11_CAL_NOT_FOUND = "IMM11-CAL-NOT-FOUND"
    IMM11_SCHEDULE_NOT_FOUND = "IMM11-SCHEDULE-NOT-FOUND"
    IMM11_ASSET_NOT_FOUND = "IMM11-ASSET-NOT-FOUND"
    IMM11_ASSET_BLOCKED = "IMM11-ASSET-BLOCKED"
    IMM11_NO_FIELDS = "IMM11-NO-FIELDS"
    IMM11_ALREADY_SUBMITTED = "IMM11-ALREADY-SUBMITTED"
    IMM11_SCHEDULE_HAS_SUBMITTED = "IMM11-SCHEDULE-HAS-SUBMITTED"
    IMM11_NOT_EXTERNAL = "IMM11-NOT-EXTERNAL"
    IMM11_SEND_LAB_BAD_STATE = "IMM11-SEND-LAB-BAD-STATE"
    IMM11_SEND_LAB_ALREADY_CERTIFIED = "IMM11-SEND-LAB-ALREADY-CERTIFIED"
    IMM11_RECEIVE_CERT_BAD_STATE = "IMM11-RECEIVE-CERT-BAD-STATE"
    IMM11_CERT_FIELDS_REQUIRED = "IMM11-CERT-FIELDS-REQUIRED"
    IMM11_CANCEL_REASON_REQUIRED = "IMM11-CANCEL-REASON-REQUIRED"
    IMM11_CANCEL_SUBMITTED = "IMM11-CANCEL-SUBMITTED"
    IMM11_ALREADY_CANCELLED = "IMM11-ALREADY-CANCELLED"
    IMM11_NO_MEASUREMENTS = "IMM11-NO-MEASUREMENTS"
    IMM11_MEASUREMENT_VALUE_REQUIRED = "IMM11-MEASUREMENT-VALUE-REQUIRED"
    IMM11_RESULT_REQUIRED = "IMM11-RESULT-REQUIRED"
    IMM11_LAB_REQUIRED = "IMM11-LAB-REQUIRED"
    IMM11_LAB_NOT_ACCREDITED = "IMM11-LAB-NOT-ACCREDITED"
    IMM11_CERT_FILE_REQUIRED = "IMM11-CERT-FILE-REQUIRED"
    IMM11_LAB_ACCRED_NUMBER_REQUIRED = "IMM11-LAB-ACCRED-NUMBER-REQUIRED"
    IMM11_REF_STANDARD_REQUIRED = "IMM11-REF-STANDARD-REQUIRED"
    IMM11_CERT_DATE_FUTURE = "IMM11-CERT-DATE-FUTURE"
    IMM11_CREATE_SUCCESS = "IMM11-CREATE-SUCCESS"
    IMM11_SUBMIT_SUCCESS = "IMM11-SUBMIT-SUCCESS"
    IMM11_SCHEDULE_CREATE_SUCCESS = "IMM11-SCHEDULE-CREATE-SUCCESS"
    IMM11_SEND_LAB_SUCCESS = "IMM11-SEND-LAB-SUCCESS"
    IMM11_CERT_RECEIVED_SUCCESS = "IMM11-CERT-RECEIVED-SUCCESS"
    IMM11_CANCEL_SUCCESS = "IMM11-CANCEL-SUCCESS"
    # AC-CR-86 (BR-11-19/BR-11-20) — dời lịch hiệu chuẩn. Trước CR, `scheduled_date`
    # KHÔNG nằm trong `_UPDATE_ALLOWED` ⇒ `update_calibration` NUỐT IM LẶNG khoá đó.
    IMM11_RESCHEDULE_BAD_STATE = "IMM11-RESCHEDULE-BAD-STATE"
    IMM11_RESCHEDULE_REASON_REQUIRED = "IMM11-RESCHEDULE-REASON-REQUIRED"
    IMM11_RESCHEDULE_DATE_INVALID = "IMM11-RESCHEDULE-DATE-INVALID"
    IMM11_RESCHEDULE_DATE_PAST = "IMM11-RESCHEDULE-DATE-PAST"
    IMM11_SCHEDULED_DATE_READONLY = "IMM11-SCHEDULED-DATE-READONLY"

    # ── IMM-15 Kiểm kê / Cycle Count (CR-WF-15-CC) ────────────────────────────
    IMM15_RECOUNT_REASON_REQUIRED = "IMM15-RECOUNT-REASON-REQUIRED"

    # ── IMM-14 Giải nhiệm thiết bị (Decommission Closure Gate) ───────────────
    # Cổng "Hồ sơ giải nhiệm": chặn asset vào Decommissioned nếu chưa có closure
    # record ký duyệt + xác nhận xử lý dữ liệu BN (WHO §3.6) + phương thức (NĐ98).
    IMM14_ASSET_NOT_FOUND = "IMM14-ASSET-NOT-FOUND"
    IMM14_RECORD_NOT_FOUND = "IMM14-RECORD-NOT-FOUND"
    IMM14_ALREADY_DECOMMISSIONED = "IMM14-ALREADY-DECOMMISSIONED"
    IMM14_DUPLICATE_ACTIVE = "IMM14-DUPLICATE-ACTIVE"
    IMM14_DISPOSAL_METHOD_REQUIRED = "IMM14-DISPOSAL-METHOD-REQUIRED"
    IMM14_DISPOSAL_METHOD_INVALID = "IMM14-DISPOSAL-METHOD-INVALID"
    IMM14_REASON_TOO_SHORT = "IMM14-REASON-TOO-SHORT"
    IMM14_RESPONSIBLE_REQUIRED = "IMM14-RESPONSIBLE-REQUIRED"
    IMM14_PATIENT_DATA_REQUIRED = "IMM14-PATIENT-DATA-REQUIRED"
    IMM14_GATE_NO_CLOSURE = "IMM14-GATE-NO-CLOSURE"
    IMM14_CREATE_SUCCESS = "IMM14-CREATE-SUCCESS"
    IMM14_APPROVE_SUCCESS = "IMM14-APPROVE-SUCCESS"
    # can_approve=0 reasons (server-driven CTA — GATE-8/LL-FE-51)
    IMM14_ALREADY_APPROVED = "IMM14-ALREADY-APPROVED"
    IMM14_NO_APPROVE_PERMISSION = "IMM14-NO-APPROVE-PERMISSION"
    # ── P1-E4 — Thanh lý, tiêu hủy (NĐ 186/2025) + bức xạ (docs/imm-14/02 §P1-E4) ──
    IMM14_DISPOSAL_TYPE_INVALID = "IMM14-DISPOSAL-TYPE-INVALID"
    IMM14_STEP_FIELDS_REQUIRED = "IMM14-STEP-FIELDS-REQUIRED"
    IMM14_DECISION_FIELDS_REQUIRED = "IMM14-DECISION-FIELDS-REQUIRED"
    IMM14_REPAIR_RATIO_TOO_LOW = "IMM14-REPAIR-RATIO-TOO-LOW"
    IMM14_REPAIR_BASE_MISSING = "IMM14-REPAIR-BASE-MISSING"
    IMM14_USEFUL_LIFE_NOT_REACHED = "IMM14-USEFUL-LIFE-NOT-REACHED"
    IMM14_AUTHORITY_RULE_MISSING = "IMM14-AUTHORITY-RULE-MISSING"
    IMM14_RADIATION_NOT_CLEARED = "IMM14-RADIATION-NOT-CLEARED"
    IMM14_RADIATION_OFFICER_ONLY = "IMM14-RADIATION-OFFICER-ONLY"
    IMM14_DECONTAMINATION_REQUIRED = "IMM14-DECONTAMINATION-REQUIRED"
    IMM14_CANCEL_NOT_ALLOWED_AFTER_EXECUTION = "IMM14-CANCEL-NOT-ALLOWED-AFTER-EXECUTION"
    IMM14_CANCEL_REASON_REQUIRED = "IMM14-CANCEL-REASON-REQUIRED"
    IMM14_REVOCATION_REQUIRED = "IMM14-REVOCATION-REQUIRED"
    IMM14_DELETE_DECIDED = "IMM14-DELETE-DECIDED"
    IMM14_OPEN_RECALL_ACTION = "IMM14-OPEN-RECALL-ACTION"
    IMM14_TRANSFER_REF_INVALID = "IMM14-TRANSFER-REF-INVALID"
    IMM14_INVALID_ACTION = "IMM14-INVALID-ACTION"
    IMM14_FORBIDDEN = "IMM14-FORBIDDEN"
    IMM14_NOT_EDITABLE = "IMM14-NOT-EDITABLE"
    IMM14_DOSSIER_EMPTY = "IMM14-DOSSIER-EMPTY"
    IMM14_DOSSIER_MIXED_STATE = "IMM14-DOSSIER-MIXED-STATE"
    IMM14_PRINT_TEMPLATE_INVALID = "IMM14-PRINT-TEMPLATE-INVALID"
    IMM14_CONTRACT_REF_DOCTYPE_INVALID = "IMM14-CONTRACT-REF-DOCTYPE-INVALID"
    IMM14_PARTS_RECEIPT_NOT_READY = "IMM14-PARTS-RECEIPT-NOT-READY"
    IMM14_RECEIPT_WAREHOUSE_INVALID = "IMM14-RECEIPT-WAREHOUSE-INVALID"
    IMM14_DECISION_OVERDUE = "IMM14-DECISION-OVERDUE"
    IMM14_EXECUTION_OVERDUE = "IMM14-EXECUTION-OVERDUE"
    IMM14_WRITEOFF_OVERDUE = "IMM14-WRITEOFF-OVERDUE"
    IMM14_RADIATION_CLEARANCE_REQUESTED = "IMM14-RADIATION-CLEARANCE-REQUESTED"
    IMM14_WRITEOFF_REQUESTED = "IMM14-WRITEOFF-REQUESTED"
    IMM14_MONTHLY_CANDIDATES = "IMM14-MONTHLY-CANDIDATES"

    # ── IMM-16 ∩ IMM-00 — Cổng hiệu quả CAPA (VR-06/VR-07, BR-00-26) ─────────
    # ServiceError(VALIDATION, message_code='FIN-007') khi đóng CAPA mà
    # effectiveness_check thiếu (VR-06) hoặc != 'Effective' (VR-07). Dùng CHUNG
    # cho 3 path đóng: close_capa (legacy), advance_capa_state, capa_record_validate.
    FIN_CAPA_NOT_EFFECTIVE = "FIN-007"

    # ── IMM-16 — Chuỗi audit có khoá (BR-16-AUD-04, Đợt 0 P1) ───────────────
    # utils.lifecycle._acquire_chain_lock: không lấy được named lock của chuỗi
    # audit trong _LOCK_TIMEOUT_S giây (một giao dịch khác đang ghi cùng chuỗi).
    IMM16_AUDIT_CHAIN_BUSY = "IMM16-AUDIT-CHAIN-BUSY"

    # ── IMM-00 Cấu hình — hồ sơ bệnh viện & bảng cấu hình pháp lý (P1 Đợt 0) ──
    IMM00_HOSPITAL_PROFILE_INCOMPLETE = "IMM00-HOSPITAL-PROFILE-INCOMPLETE"
    IMM00_HOSPITAL_PROFILE_COMPANY_NOT_FOUND = "IMM00-HOSPITAL-PROFILE-COMPANY-NOT-FOUND"
    # P1 (§11.1, Q6) — bảng hạn nộp báo cáo ``report_deadlines`` + job nhắc hằng ngày.
    IMM00_REPORT_DEADLINE_INVALID = "IMM00-REPORT-DEADLINE-INVALID"
    IMM00_REPORT_DEADLINE_DUPLICATE = "IMM00-REPORT-DEADLINE-DUPLICATE"
    IMM00_REPORT_DEADLINE_REMINDER = "IMM00-REPORT-DEADLINE-REMINDER"
    IMM00_LEGAL_CONFIG_NOT_FOUND = "IMM00-LEGAL-CONFIG-NOT-FOUND"
    IMM00_LEGAL_CONFIG_REFERENCE_REQUIRED = "IMM00-LEGAL-CONFIG-REFERENCE-REQUIRED"
    IMM00_LEGAL_CONFIG_EFFECTIVE_FROM_REQUIRED = "IMM00-LEGAL-CONFIG-EFFECTIVE-FROM-REQUIRED"
    IMM00_LEGAL_CONFIG_RANGE_INVALID = "IMM00-LEGAL-CONFIG-RANGE-INVALID"
    IMM00_LEGAL_CONFIG_OVERLAP = "IMM00-LEGAL-CONFIG-OVERLAP"

    # ── IMM-11 Kiểm định (P1-E2, BR-11-21…38) — docs/imm-11/05 §P1-E2.6 ──────
    IMM11_INSP_NOT_FOUND = "IMM11-INSP-NOT-FOUND"
    IMM11_INSP_FORBIDDEN = "IMM11-INSP-FORBIDDEN"
    IMM11_INSP_NOT_APPLICABLE = "IMM11-INSP-NOT-APPLICABLE"
    IMM11_INSP_CERT_REQUIRED = "IMM11-INSP-CERT-REQUIRED"
    IMM11_INSP_VALID_UNTIL_REQUIRED = "IMM11-INSP-VALID-UNTIL-REQUIRED"
    IMM11_INSP_VALID_UNTIL_INVALID = "IMM11-INSP-VALID-UNTIL-INVALID"
    IMM11_INSP_REPAIR_REQUIRED = "IMM11-INSP-REPAIR-REQUIRED"
    IMM11_INSP_CANCEL_NEWER_EXISTS = "IMM11-INSP-CANCEL-NEWER-EXISTS"
    IMM11_INSP_SELF_APPROVAL = "IMM11-INSP-SELF-APPROVAL"
    IMM11_INSP_RSO_ONLY_RADIATION = "IMM11-INSP-RSO-ONLY-RADIATION"
    IMM11_INSP_DEADLINE_RULE_OVERLAP = "IMM11-INSP-DEADLINE-RULE-OVERLAP"
    IMM11_INSP_DEADLINE_RULE_FIXED_DATE = "IMM11-INSP-DEADLINE-RULE-FIXED-DATE"
    IMM11_INSP_MAJOR_REPAIR_LOCKED = "IMM11-INSP-MAJOR-REPAIR-LOCKED"
    IMM11_INSP_STATE_FIELDS_REQUIRED = "IMM11-INSP-STATE-FIELDS-REQUIRED"
    IMM11_INSP_REASON_REQUIRED = "IMM11-INSP-REASON-REQUIRED"
    IMM11_INSP_DATE_IN_FUTURE = "IMM11-INSP-DATE-IN-FUTURE"
    IMM11_INSP_INVALID_ACTION = "IMM11-INSP-INVALID-ACTION"
    IMM11_INSP_NOT_EDITABLE = "IMM11-INSP-NOT-EDITABLE"
    IMM11_INSP_CYCLE_INVALID = "IMM11-INSP-CYCLE-INVALID"
    IMM11_INSP_REMINDER_DAYS_INVALID = "IMM11-INSP-REMINDER-DAYS-INVALID"
    IMM11_INSP_REGULATION_FORBIDDEN = "IMM11-INSP-REGULATION-FORBIDDEN"
    # ── P1-E5 — tham số pháp lý chung (IMM Legal Parameter, ADR-IMM00-E5-04) ──
    CFG_LEGAL_PARAM_MISSING = "CFG-LEGAL-PARAM-MISSING"
    CFG_LEGAL_PARAM_INVALID = "CFG-LEGAL-PARAM-INVALID"

    # ── P1-E5 — định mức TT 10/2026/TT-BYT (IMM-01, BR-01-12…24) ─────────────
    IMM01_NORM_MISSING = "IMM01-NORM-MISSING"
    IMM01_NORM_MISSING_WARNING = "IMM01-NORM-MISSING-WARNING"
    IMM01_NORM_EXCEEDED = "IMM01-NORM-EXCEEDED"
    IMM01_NORM_EXCEEDED_WARNING = "IMM01-NORM-EXCEEDED-WARNING"
    IMM01_NORM_OVERLAP = "IMM01-NORM-OVERLAP"
    IMM01_NORM_DECISION_REQUIRED = "IMM01-NORM-DECISION-REQUIRED"
    IMM01_NORM_PUBLICATION_REQUIRED = "IMM01-NORM-PUBLICATION-REQUIRED"
    IMM01_NORM_LINES_REQUIRED = "IMM01-NORM-LINES-REQUIRED"
    IMM01_NORM_LINES_TOO_MANY = "IMM01-NORM-LINES-TOO-MANY"
    IMM01_NORM_LINE_QTY_INVALID = "IMM01-NORM-LINE-QTY-INVALID"
    IMM01_NORM_VALIDITY_INVALID = "IMM01-NORM-VALIDITY-INVALID"
    IMM01_NORM_NOT_EDITABLE = "IMM01-NORM-NOT-EDITABLE"
    IMM01_NORM_NOT_FOUND = "IMM01-NORM-NOT-FOUND"
    IMM01_NORM_ACTION_INVALID = "IMM01-NORM-ACTION-INVALID"
    IMM01_EQUIPMENT_TYPE_REQUIRED = "IMM01-EQUIPMENT-TYPE-REQUIRED"
    IMM01_EQUIPMENT_TYPE_CYCLE = "IMM01-EQUIPMENT-TYPE-CYCLE"
    IMM01_EQUIPMENT_TYPE_NOT_FOUND = "IMM01-EQUIPMENT-TYPE-NOT-FOUND"

    # ── P1-E5 / P1-E6b — đối chiếu khi khoá đặc tả (IMM-02, BR-02-11…16) ─────
    IMM02_NORM_EXCEEDED = "IMM02-NORM-EXCEEDED"
    IMM02_QTY_OVER_NR = "IMM02-QTY-OVER-NR"
    IMM02_PRICE_OVER_NORM_ACK = "IMM02-PRICE-OVER-NORM-ACK"
    IMM02_PLACEMENT_TERMS_MISSING = "IMM02-PLACEMENT-TERMS-MISSING"
    IMM02_PLACEMENT_TERM_TOO_LONG = "IMM02-PLACEMENT-TERM-TOO-LONG"

    # ── P1-E6b — thiết bị đặt, mượn, thuê (IMM-03, BR-03-10…26) ─────────────
    IMM03_PEA_NOT_FOUND = "IMM03-PEA-NOT-FOUND"
    IMM03_PEA_TERM_EXCEEDED = "IMM03-PEA-TERM-EXCEEDED"
    IMM03_PEA_TERM_REASON_REQUIRED = "IMM03-PEA-TERM-REASON-REQUIRED"
    IMM03_PEA_JV_FILE_REQUIRED = "IMM03-PEA-JV-FILE-REQUIRED"
    IMM03_PEA_DATES_INVALID = "IMM03-PEA-DATES-INVALID"
    IMM03_PEA_UOM_REQUIRED = "IMM03-PEA-UOM-REQUIRED"
    IMM03_PEA_SUBMIT_INCOMPLETE = "IMM03-PEA-SUBMIT-INCOMPLETE"
    IMM03_PEA_ASSET_IN_OTHER_AGREEMENT = "IMM03-PEA-ASSET-IN-OTHER-AGREEMENT"
    IMM03_PEA_ASSET_NOT_ATTACHABLE = "IMM03-PEA-ASSET-NOT-ATTACHABLE"
    IMM03_PEA_NOT_ATTACHABLE = "IMM03-PEA-NOT-ATTACHABLE"
    IMM03_TT57_LICENCE_MISSING = "IMM03-TT57-LICENCE-MISSING"
    IMM03_TT57_GROUP_NOT_MET = "IMM03-TT57-GROUP-NOT-MET"
    IMM03_PEA_ACTION_INVALID = "IMM03-PEA-ACTION-INVALID"
    IMM03_PEA_OPEN_ASSETS = "IMM03-PEA-OPEN-ASSETS"
    IMM03_PEA_TERMINATION_REASON_REQUIRED = "IMM03-PEA-TERMINATION-REASON-REQUIRED"
    IMM03_PEA_HANDOVER_REQUIRED = "IMM03-PEA-HANDOVER-REQUIRED"
    IMM03_PEA_ACCOUNTANT_CONFIRM_REQUIRED = "IMM03-PEA-ACCOUNTANT-CONFIRM-REQUIRED"
    IMM03_PEA_HANDOVER_VALUE_MISMATCH = "IMM03-PEA-HANDOVER-VALUE-MISMATCH"
    IMM03_PEA_HANDOVER_SELF_CONFIRM = "IMM03-PEA-HANDOVER-SELF-CONFIRM"
    IMM03_PEA_PERIOD_INVALID = "IMM03-PEA-PERIOD-INVALID"
    IMM03_PEA_VOLUME_INVALID = "IMM03-PEA-VOLUME-INVALID"
    IMM03_PEA_COMMISSIONING_AGREEMENT_REQUIRED = "IMM03-PEA-COMMISSIONING-AGREEMENT-REQUIRED"
    IMM14_THIRD_PARTY_NO_DISPOSAL = "IMM14-THIRD-PARTY-NO-DISPOSAL"
    # ── P1-E8 — IMM-10 thu hồi đến từng thiết bị (BR-10-09…28) — docs/imm-10/05 §P1-E8 ──
    IMM10_RECALL_NOT_FOUND = "IMM10-RECALL-NOT-FOUND"
    IMM10_RECALL_ACTION_NOT_FOUND = "IMM10-RECALL-ACTION-NOT-FOUND"
    IMM10_RECALL_FORBIDDEN = "IMM10-RECALL-FORBIDDEN"
    IMM10_RECALL_NOT_EDITABLE = "IMM10-RECALL-NOT-EDITABLE"
    IMM10_RECALL_BAD_STATE = "IMM10-RECALL-BAD-STATE"
    IMM10_RECALL_INVALID_ACTION = "IMM10-RECALL-INVALID-ACTION"
    IMM10_RECALL_PRINT_INVALID = "IMM10-RECALL-PRINT-INVALID"  # #19 mẫu in không hợp lệ
    IMM10_RECALL_MODELS_REQUIRED = "IMM10-RECALL-MODELS-REQUIRED"
    IMM10_RECALL_MFG_RANGE_INVALID = "IMM10-RECALL-MFG-RANGE-INVALID"
    IMM10_RECALL_MATCH_REQUIRED = "IMM10-RECALL-MATCH-REQUIRED"
    IMM10_RECALL_REQUIRED_ACTION_MISSING = "IMM10-RECALL-REQUIRED-ACTION-MISSING"
    IMM10_RECALL_NO_MATCH = "IMM10-RECALL-NO-MATCH"
    IMM10_RECALL_NA_HAS_MATCH = "IMM10-RECALL-NA-HAS-MATCH"
    IMM10_RECALL_NA_EVIDENCE_REQUIRED = "IMM10-RECALL-NA-EVIDENCE-REQUIRED"
    IMM10_RECALL_OPEN_ACTIONS = "IMM10-RECALL-OPEN-ACTIONS"
    IMM10_RECALL_REPORT_FILE_REQUIRED = "IMM10-RECALL-REPORT-FILE-REQUIRED"
    IMM10_RECALL_DELETE_FORBIDDEN = "IMM10-RECALL-DELETE-FORBIDDEN"
    IMM10_RECALL_ACTION_DUPLICATE = "IMM10-RECALL-ACTION-DUPLICATE"
    IMM10_RECALL_ACTION_STATUS_INVALID = "IMM10-RECALL-ACTION-STATUS-INVALID"
    IMM10_RECALL_EVIDENCE_REQUIRED = "IMM10-RECALL-EVIDENCE-REQUIRED"
    IMM10_RECALL_INCIDENT_REQUIRED = "IMM10-RECALL-INCIDENT-REQUIRED"
    IMM10_RECALL_REPAIR_REQUIRED = "IMM10-RECALL-REPAIR-REQUIRED"
    IMM10_RECALL_BLOCK_NOT_ALLOWED = "IMM10-RECALL-BLOCK-NOT-ALLOWED"
    IMM10_RECALL_REASON_REQUIRED = "IMM10-RECALL-REASON-REQUIRED"
    IMM10_RECALL_ASSET_NOT_FOUND = "IMM10-RECALL-ASSET-NOT-FOUND"
    IMM10_RECALL_ASSET_DECOMMISSIONED = "IMM10-RECALL-ASSET-DECOMMISSIONED"
    IMM10_RECALL_CSV_INVALID = "IMM10-RECALL-CSV-INVALID"
    IMM10_RECALL_CSV_TOO_LARGE = "IMM10-RECALL-CSV-TOO-LARGE"
    IMM10_RECALL_IDENTITY_REQUIRED = "IMM10-RECALL-IDENTITY-REQUIRED"
    IMM10_RECALL_ACTIVATED = "IMM10-RECALL-ACTIVATED"
    IMM10_RECALL_ACTION_OVERDUE = "IMM10-RECALL-ACTION-OVERDUE"
    IMM10_RECALL_REPORT_DUE = "IMM10-RECALL-REPORT-DUE"
    IMM10_RECALL_MATCH_ON_INTAKE = "IMM10-RECALL-MATCH-ON-INTAKE"
    # ── P1-E3 — IMM-05 kiểm kê thiết bị + hồ sơ tài sản bị mất + BC-15 ──
    IMM05_STK_NOT_FOUND = "IMM05-STK-NOT-FOUND"
    IMM05_STK_DATES_INVALID = "IMM05-STK-DATES-INVALID"
    IMM05_STK_ACTION_INVALID = "IMM05-STK-ACTION-INVALID"
    IMM05_STK_NOT_OPEN = "IMM05-STK-NOT-OPEN"
    IMM05_STK_CODE_REQUIRED = "IMM05-STK-CODE-REQUIRED"
    IMM05_STK_ASSET_OUT_OF_SCOPE = "IMM05-STK-ASSET-OUT-OF-SCOPE"
    IMM05_STK_SCOPE_EMPTY = "IMM05-STK-SCOPE-EMPTY"
    IMM05_STK_SCOPE_OVERLAP = "IMM05-STK-SCOPE-OVERLAP"
    IMM05_STK_UNCHECKED_LINES = "IMM05-STK-UNCHECKED-LINES"
    IMM05_STK_UNRESOLVED_LINES = "IMM05-STK-UNRESOLVED-LINES"
    IMM05_STK_MINUTES_REQUIRED = "IMM05-STK-MINUTES-REQUIRED"
    IMM05_STK_SURPLUS_PHOTO_REQUIRED = "IMM05-STK-SURPLUS-PHOTO-REQUIRED"
    IMM05_STK_RESOLUTION_INVALID = "IMM05-STK-RESOLUTION-INVALID"
    IMM05_STK_RESOLUTION_NOTE_REQUIRED = "IMM05-STK-RESOLUTION-NOTE-REQUIRED"
    IMM05_STK_CONDITION_STATUS_INVALID = "IMM05-STK-CONDITION-STATUS-INVALID"
    IMM05_STK_SURPLUS_CATEGORY_REQUIRED = "IMM05-STK-SURPLUS-CATEGORY-REQUIRED"
    IMM05_STK_LINE_NOT_FOUND = "IMM05-STK-LINE-NOT-FOUND"
    IMM05_STK_TRANSFER_WARNING = "IMM05-STK-TRANSFER-WARNING"
    IMM05_STK_ADJUSTMENT_NOT_APPLICABLE = "IMM05-STK-ADJUSTMENT-NOT-APPLICABLE"
    IMM05_STK_ACCOUNTANT_ONLY = "IMM05-STK-ACCOUNTANT-ONLY"
    IMM05_ALC_NOT_FOUND = "IMM05-ALC-NOT-FOUND"
    IMM05_ALC_ACTION_INVALID = "IMM05-ALC-ACTION-INVALID"
    IMM05_ALC_DUPLICATE = "IMM05-ALC-DUPLICATE"
    IMM05_ALC_SUBMIT_INCOMPLETE = "IMM05-ALC-SUBMIT-INCOMPLETE"
    IMM05_ALC_DECISION_REQUIRED = "IMM05-ALC-DECISION-REQUIRED"
    IMM05_ALC_WRITEOFF_DATE_INVALID = "IMM05-ALC-WRITEOFF-DATE-INVALID"
    IMM05_ALC_FOUND_NOTE_REQUIRED = "IMM05-ALC-FOUND-NOTE-REQUIRED"
    IMM05_BC15_NOT_PUBLIC = "IMM05-BC15-NOT-PUBLIC"
    IMM05_BC15_PERIOD_INVALID = "IMM05-BC15-PERIOD-INVALID"
    IMM05_RPT_TEMPLATE_MISSING = "IMM05-RPT-TEMPLATE-MISSING"
    # ── P1-E7 tiếp nhận tài trợ (IMM-04, BR-04-30…53) ──
    DON_NOT_FOUND = "IMM04-DON-NOT-FOUND"
    DON_ACTION_INVALID = "IMM04-DON-ACTION-INVALID"
    DON_FIELD_LOCKED = "IMM04-DON-FIELD-LOCKED"
    DON_ITEMS_REQUIRED = "IMM04-DON-ITEMS-REQUIRED"
    DON_CRITICAL_FAIL_ACCEPT = "IMM04-DON-CRITICAL-FAIL-ACCEPT"
    DON_REMEDIATION_REQUIRED = "IMM04-DON-REMEDIATION-REQUIRED"
    DON_UNANSWERED_CRITERIA = "IMM04-DON-UNANSWERED-CRITERIA"
    DON_REGISTRATION_MISSING = "IMM04-DON-REGISTRATION-MISSING"
    DON_USED_EQUIPMENT_REPORT_REQUIRED = "IMM04-DON-USED-EQUIPMENT-REPORT-REQUIRED"
    DON_USED_EQUIPMENT_PERMIT_REQUIRED = "IMM04-DON-USED-EQUIPMENT-PERMIT-REQUIRED"
    DON_NORM_REASON_REQUIRED = "IMM04-DON-NORM-REASON-REQUIRED"
    DON_AUTHORITY_RULE_MISSING = "IMM04-DON-AUTHORITY-RULE-MISSING"
    DON_COMMITTEE_FIELDS_REQUIRED = "IMM04-DON-COMMITTEE-FIELDS-REQUIRED"
    DON_DECISION_FIELDS_REQUIRED = "IMM04-DON-DECISION-FIELDS-REQUIRED"
    DON_ALLOCATION_MISMATCH = "IMM04-DON-ALLOCATION-MISMATCH"
    DON_SERIAL_COUNT_MISMATCH = "IMM04-DON-SERIAL-COUNT-MISMATCH"
    DON_DECLINE_REASON_REQUIRED = "IMM04-DON-DECLINE-REASON-REQUIRED"
    DON_CANCEL_REASON_REQUIRED = "IMM04-DON-CANCEL-REASON-REQUIRED"
    DON_HANDOVER_REQUIRED = "IMM04-DON-HANDOVER-REQUIRED"
    DON_CONTRACT_REF_REQUIRED = "IMM04-DON-CONTRACT-REF-REQUIRED"
    DON_CANCEL_COMMISSIONING_STARTED = "IMM04-DON-CANCEL-COMMISSIONING-STARTED"
    DON_ASSET_ORIGIN_REQUIRES_OFFER = "IMM04-DON-ASSET-ORIGIN-REQUIRES-OFFER"
    DON_NOT_RECEIVED_YET = "IMM04-DON-NOT-RECEIVED-YET"
    DON_MANUAL_COMMISSIONING_FORBIDDEN = "IMM04-DON-MANUAL-COMMISSIONING-FORBIDDEN"
    DON_TEMPLATE_DEFAULT_OVERLAP = "IMM04-DON-TEMPLATE-DEFAULT-OVERLAP"
    DON_TEMPLATE_GROUP_MISSING = "IMM04-DON-TEMPLATE-GROUP-MISSING"
    DON_TEMPLATE_MISSING = "IMM04-DON-TEMPLATE-MISSING"
    DON_COMMITTEE_REVIEW = "IMM04-DON-COMMITTEE-REVIEW"
    DON_STALE_STEP = "IMM04-DON-STALE-STEP"
    DON_ACCEPTED_COMMISSIONINGS = "IMM04-DON-ACCEPTED-COMMISSIONINGS"
    DON_CLOSED = "IMM04-DON-CLOSED"
    # ── P1-E5 — chi phí vòng đời, hao mòn TT 141/2025, adapter kế toán (IMM-00) ──
    COST_MANUAL_ONLY_ENERGY = "COST-MANUAL-ONLY-ENERGY"
    COST_SOURCE_IMMUTABLE = "COST-SOURCE-IMMUTABLE"
    COST_AMOUNT_INVALID = "COST-AMOUNT-INVALID"
    COST_PERIOD_INVALID = "COST-PERIOD-INVALID"
    COST_SOURCE_UNSUPPORTED = "COST-SOURCE-UNSUPPORTED"
    COST_SOURCE_LOCKED = "COST-SOURCE-LOCKED"
    COST_SOURCE_NOT_FOUND = "COST-SOURCE-NOT-FOUND"
    COST_ASSET_NOT_FOUND = "COST-ASSET-NOT-FOUND"
    COST_REPORT_GROUP_INVALID = "COST-REPORT-GROUP-INVALID"
    DEP_WEAR_RULE_MISSING = "DEP-WEAR-RULE-MISSING"
    DEP_WEAR_RULE_NOT_FOUND = "DEP-WEAR-RULE-NOT-FOUND"
    DEP_WEAR_RULE_INVALID = "DEP-WEAR-RULE-INVALID"
    DEP_WEAR_REASON_REQUIRED = "DEP-WEAR-REASON-REQUIRED"
    DEP_WEAR_IMPORT_FILE_INVALID = "DEP-WEAR-IMPORT-FILE-INVALID"
    DEP_WEAR_IMPORT_ROW_REQUIRED = "DEP-WEAR-IMPORT-ROW-REQUIRED"
    DEP_WEAR_IMPORT_ROW_INVALID = "DEP-WEAR-IMPORT-ROW-INVALID"
    DEP_START_DATE_MISSING = "DEP-START-DATE-MISSING"
    ACC_PREV_PERIOD_DRAFT = "ACC-PREV-PERIOD-DRAFT"
    ACC_ADAPTER_DISABLED = "ACC-ADAPTER-DISABLED"
    ACC_POSTING_NOT_RETRYABLE = "ACC-POSTING-NOT-RETRYABLE"
    ACC_POSTING_NOT_FOUND = "ACC-POSTING-NOT-FOUND"
    ACC_MAPPING_NOT_FOUND = "ACC-MAPPING-NOT-FOUND"
    ACC_MAPPING_REQUIRED = "ACC-MAPPING-REQUIRED"


# ─────────────────────────────────────────────────────────────────────────────
# REGISTRY — câu chữ tiếng Việt, biên tập theo §5 miyano-error-framework.md
# ─────────────────────────────────────────────────────────────────────────────

MESSAGES: dict[str, MessageEntry] = {
    # ── System ────────────────────────────────────────────────────────────────
    MSG.SYS_500: {
        "title": "Lỗi hệ thống",
        "template": "Đã xảy ra sự cố không lường trước. Dữ liệu của bạn chưa bị mất.",
        "action_hint": "Vui lòng tải lại trang (F5). Nếu lỗi tiếp diễn, liên hệ bộ phận IT.",
        "severity": "error",
        "http_status": 500,
    },
    MSG.SYS_NETWORK: {
        "title": "Mất kết nối",
        "template": "Không thể kết nối tới máy chủ.",
        "action_hint": "Kiểm tra kết nối mạng và thử lại.",
        "severity": "error",
        "http_status": 500,
    },
    MSG.SYS_TIMEOUT: {
        "title": "Quá thời gian phản hồi",
        "template": "Máy chủ đang xử lý lâu hơn dự kiến.",
        "action_hint": "Thử lại sau vài phút. Nếu vẫn lỗi, liên hệ IT.",
        "severity": "warning",
        "http_status": 500,
    },
    MSG.SYS_MAINTENANCE: {
        "title": "Hệ thống đang bảo trì",
        "template": "Hệ thống tạm ngưng để bảo trì.",
        "action_hint": "Vui lòng quay lại sau. Thông tin chi tiết liên hệ quản trị.",
        "severity": "warning",
        "http_status": 500,
    },

    # ── Auth ─────────────────────────────────────────────────────────────────
    MSG.AUTH_UNAUTHORIZED: {
        "title": "Chưa đăng nhập",
        "template": "Phiên đăng nhập đã hết hạn hoặc bạn chưa đăng nhập.",
        "action_hint": "Vui lòng đăng nhập lại để tiếp tục.",
        "severity": "warning",
        "http_status": 401,
    },
    MSG.AUTH_FORBIDDEN: {
        "title": "Không đủ quyền",
        "template": "Bạn không có quyền thực hiện hành động này.",
        "action_hint": "Liên hệ quản trị hệ thống nếu cần cấp thêm quyền.",
        "severity": "warning",
        "http_status": 403,
    },
    MSG.AUTH_SESSION_EXPIRED: {
        "title": "Phiên đã hết hạn",
        "template": "Phiên làm việc của bạn đã kết thúc.",
        "action_hint": "Đang chuyển hướng đến trang đăng nhập...",
        "severity": "warning",
        "http_status": 401,
    },
    MSG.AUTH_LOGIN_FAILED: {
        "title": "Đăng nhập thất bại",
        "template": "Tên đăng nhập hoặc mật khẩu không đúng.",
        "action_hint": "Kiểm tra lại thông tin và thử lại. Quên mật khẩu? Liên hệ IT.",
        "severity": "warning",
        "http_status": 401,
    },

    # ── Validation chung ─────────────────────────────────────────────────────
    MSG.VAL_REQUIRED: {
        "title": "Thiếu thông tin bắt buộc",
        "template": "Trường {field} chưa được điền.",
        "action_hint": "Vui lòng điền đầy đủ trước khi lưu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.VAL_INVALID_FORMAT: {
        "title": "Định dạng không hợp lệ",
        "template": "Giá trị {field} không đúng định dạng yêu cầu.",
        "action_hint": "Tham khảo gợi ý ngay dưới ô nhập liệu để biết định dạng chuẩn.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.VAL_OUT_OF_RANGE: {
        "title": "Giá trị nằm ngoài giới hạn",
        "template": "Giá trị {field} ({value}) nằm ngoài giới hạn cho phép.",
        "action_hint": "Vui lòng điều chỉnh trong giới hạn {min} – {max}.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.VAL_DUPLICATE: {
        "title": "Trùng dữ liệu",
        "template": "{entity} '{value}' đã tồn tại trong hệ thống.",
        "action_hint": "Dùng chức năng tìm kiếm để tra cứu bản ghi cũ, hoặc đặt tên khác.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.VAL_INVALID_PARAMS: {
        "title": "Tham số không hợp lệ",
        "template": "Tham số {field} không hợp lệ.",
        "action_hint": "Vui lòng tải lại trang và thử lại. Nếu lỗi tiếp diễn, liên hệ IT.",
        "severity": "warning",
        "http_status": 400,
    },
    MSG.VAL_INVALID_FILTER_KEY: {
        "title": "Bộ lọc không hợp lệ",
        "template": ("Bộ lọc chứa khoá không được hỗ trợ: {invalid_keys}. "
                     "Các khoá hợp lệ: {allowed_keys}."),
        "action_hint": ("Bỏ các khoá lọc không hợp lệ rồi thử lại. Nếu bạn không tự "
                        "đặt bộ lọc này, hãy tải lại trang."),
        "severity": "warning",
        "http_status": 400,
    },

    # ── Business chung ───────────────────────────────────────────────────────
    MSG.BIZ_NOT_FOUND: {
        "title": "Không tìm thấy bản ghi",
        "template": "Không tìm thấy {entity} '{name}' trong hệ thống.",
        "action_hint": "Có thể bản ghi đã bị xoá hoặc bạn không có quyền xem.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.BIZ_BAD_STATE: {
        "title": "Trạng thái không cho phép",
        "template": "Không thể thực hiện hành động khi {entity} đang ở trạng thái '{state}'.",
        "action_hint": "Vui lòng kiểm tra lại trạng thái workflow.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.BIZ_CONFLICT: {
        "title": "Xung đột dữ liệu",
        "template": "Dữ liệu liên quan đã thay đổi từ lúc bạn mở. Vui lòng tải lại.",
        "action_hint": "Nhấn F5 để xem phiên bản mới nhất rồi thao tác lại.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.BIZ_COMPLIANCE_BLOCKED: {
        "title": "Bị chặn bởi tuân thủ",
        "template": "Không thể thực hiện vì tài sản {asset} có {issue_count} phát hiện/hành động khắc phục/phòng ngừa nghiêm trọng chưa đóng.",
        "action_hint": "Xử lý các phát hiện compliance trước, sau đó thử lại.",
        "severity": "critical",
        "http_status": 422,
    },

    # ── UI/UX thuần FE ───────────────────────────────────────────────────────
    MSG.UI_SAVE_SUCCESS: {
        "title": "Đã lưu",
        "template": "Đã lưu {entity} thành công.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    MSG.UI_DELETE_SUCCESS: {
        "title": "Đã xoá",
        "template": "Đã xoá {entity} thành công.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    MSG.UI_DRAFT_RESTORED: {
        "title": "Đã khôi phục bản nháp",
        "template": "Bản nháp của bạn đã được khôi phục từ phiên trước.",
        "action_hint": "Kiểm tra lại nội dung trước khi lưu.",
        "severity": "info",
        "http_status": 200,
    },
    MSG.UI_UNSAVED_CHANGES: {
        "title": "Có thay đổi chưa lưu",
        "template": "Bạn có thay đổi chưa lưu trên trang này.",
        "action_hint": "Lưu trước khi rời trang hoặc nhấn 'Huỷ' để bỏ qua.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.UI_FORM_HAS_ERRORS: {
        "title": "Biểu mẫu có lỗi",
        "template": "Có {count} trường chưa hợp lệ.",
        "action_hint": "Vui lòng kiểm tra các ô được tô đỏ và sửa trước khi tiếp tục.",
        "severity": "warning",
        "http_status": 422,
    },

    # ── IMM-03 Procurement Decision — phân nhóm TT 57/2025 ───────────────────
    MSG.IMM03_TT57_ITEMS_REQUIRED: {
        "title": "Thiếu dòng hàng hoá",
        "template": "Quyết định mua sắm {decision} chưa có dòng hàng hoá nào. "
                    "Gói thầu có kế hoạch LCNT duyệt từ {effective_from} phải phân nhóm "
                    "từng dòng theo TT 57/2025/TT-BYT.",
        "action_hint": "Thêm dòng hàng hoá ở mục 'Hàng hoá và phân nhóm TT 57/2025' trước khi chuyển bước.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_TT57_GROUP_REQUIRED: {
        "title": "Chưa phân nhóm TT 57/2025",
        "template": "Dòng {row} ({item}) chưa chọn nhóm. Gói thầu có kế hoạch LCNT duyệt từ "
                    "{effective_from} bắt buộc phân nhóm theo TT 57/2025/TT-BYT (Điều 4, Điều 6 khoản 2).",
        "action_hint": "Chọn Nhóm 1–6, hoặc 'Không phân nhóm' kèm lý do nếu hàng hoá không phải TBYT.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_TT57_EVIDENCE_REQUIRED: {
        "title": "Thiếu căn cứ tiêu chuẩn kỹ thuật",
        "template": "Dòng {row} ({item}) chọn {group} nhưng chưa có căn cứ tiêu chuẩn kỹ thuật "
                    "(TT 57/2025/TT-BYT Điều 4).",
        "action_hint": "Chọn loại căn cứ: chứng nhận hợp chuẩn, kết quả đánh giá sự phù hợp, hoặc tài liệu của chủ sở hữu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_TT57_EVIDENCE_NOT_ADMISSIBLE: {
        "title": "Căn cứ tiêu chuẩn không hợp lệ với nhóm",
        "template": "Dòng {row} ({item}): {group} không chấp nhận căn cứ '{evidence}' "
                    "(TT 57/2025/TT-BYT Điều 4).",
        "action_hint": "Nhóm 1–2 chỉ nhận chứng nhận hợp chuẩn; nhóm 3–4 nhận thêm kết quả đánh giá sự phù hợp; nhóm 5–6 nhận cả tài liệu của chủ sở hữu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_TT57_JUSTIFICATION_REQUIRED: {
        "title": "Thiếu lý do chọn nhóm",
        "template": "Dòng {row} ({item}) chọn {group} nhưng chưa ghi lý do.",
        "action_hint": "Ghi lý do chọn nhóm (nhu cầu chuyên môn, tiêu chuẩn kỹ thuật yêu cầu) vào cột 'Lý do chọn nhóm'.",
        "severity": "warning",
        "http_status": 422,
    },

    # ── IMM-04 Commissioning ─────────────────────────────────────────────────
    MSG.IMM04_NOT_FOUND: {
        "title": "Không tìm thấy Lệnh nghiệm thu",
        "template": "Không tìm thấy Asset Commissioning '{name}'.",
        "action_hint": "Có thể đã bị xoá. Kiểm tra danh sách nghiệm thu để xác nhận.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM04_BAD_STATE: {
        "title": "Sai trạng thái nghiệm thu",
        "template": "Không thể thực hiện khi nghiệm thu đang ở trạng thái '{state}'.",
        "action_hint": "Chỉ áp dụng khi nghiệm thu ở trạng thái {expected}.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM04_VENDOR_NOT_ASSIGNED: {
        "title": "Chưa gán nhà cung cấp",
        "template": "Lệnh nghiệm thu chưa có nhà cung cấp được gán.",
        "action_hint": "Chỉnh sửa và chọn NCC trước khi gửi nghiệm thu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM04_DEFECT_BLOCKED: {
        "title": "Còn lỗi chưa khắc phục",
        "template": "Còn {count} lỗi chưa được khắc phục trong lệnh nghiệm thu.",
        "action_hint": "Xử lý các lỗi trước khi đóng nghiệm thu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM04_SUBMIT_SUCCESS: {
        "title": "Đã gửi nghiệm thu",
        "template": "Đã gửi lệnh nghiệm thu {name} tới nhà cung cấp.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    MSG.IMM04_DUP_SERIAL: {
        "title": "Trùng số serial",
        "template": "VR-01: Serial '{serial}' đã được gán cho {ref}.",
        "action_hint": "Kiểm tra lại serial hoặc tra cứu bản ghi hiện hữu trước khi tiếp tục.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM04_LIFECYCLE_LOCKED: {
        "title": "Không sửa được nhật ký vòng đời",
        "template": "VR-06: Nhật ký sự kiện vòng đời không được chỉnh sửa (ISO 13485 §4.2.5).",
        "action_hint": "Tạo bản ghi mới thay vì sửa dòng nhật ký đã ghi.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM04_DOC_EXPIRED: {
        "title": "Tài liệu đã hết hạn",
        "template": "Tài liệu '{doc_type}' đã hết hạn vào {expiry}.",
        "action_hint": "Cập nhật tài liệu còn hiệu lực trước khi tiếp tục nghiệm thu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM04_DOCS_INCOMPLETE: {
        "title": "Thiếu tài liệu bắt buộc",
        "template": "VR-02 (Gate G01): Chưa đủ tài liệu bắt buộc. Còn thiếu: {missing}.",
        "action_hint": "Bổ sung tài liệu, hoặc đánh dấu 'Thiếu hồ sơ — vẫn cho phép duyệt' kèm kế hoạch bổ sung.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM04_BASELINE_FAILED: {
        "title": "Thông số baseline không đạt",
        "template": "VR-03 (Gate G03): Các thông số sau không đạt: {failed}.",
        "action_hint": "Đo kiểm lại các thông số chưa đạt trước khi Clinical Release.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM04_OPEN_NC: {
        "title": "Còn sự không phù hợp chưa đóng",
        "template": "VR-04 (Gate G05): Còn {count} sự không phù hợp chưa đóng.",
        "action_hint": "Đóng toàn bộ Non-Conformance trước khi Clinical Release.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM04_BOARD_APPROVER_REQUIRED: {
        "title": "Chưa chọn người phê duyệt",
        "template": "Gate G06: Cần chọn Người Phê Duyệt Ban Giám Đốc.",
        "action_hint": "Chọn Người Phê Duyệt Ban Giám Đốc rồi gửi lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM04_GATE_G06_APPROVER: {
        "title": "Chưa chọn người phê duyệt Ban Giám đốc",
        "template": "Gate G06: Phải chọn Người Phê duyệt Ban Giám đốc (board_approver) "
                    "trước khi Phát hành Lâm sàng.",
        "action_hint": "Chọn người phê duyệt Ban Giám đốc rồi gửi lại yêu cầu phát hành.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM04_GATE_G03_BASELINE: {
        "title": "Chưa đạt cổng đo kiểm cơ sở",
        "template": "Gate G03: Không thể phát hành lâm sàng — thông số chưa đạt: {failed}.",
        "action_hint": "Chuyển phiếu sang Tái kiểm (nút “Báo cáo lỗi baseline”), đo lại các "
                       "thông số chưa đạt rồi phê duyệt.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM04_CANCEL_ASSET_ACTIVE: {
        "title": "Không thể hủy nghiệm thu",
        "template": "Không thể hủy vì Tài sản '{asset}' đã được kích hoạt.",
        "action_hint": "Ngừng/điều chuyển tài sản trước nếu cần hủy hồ sơ nghiệm thu.",
        "severity": "warning",
        "http_status": 409,
    },

    # ── IMM-05 Registration / Document Repository ──────────────────────────────
    MSG.IMM05_DOC_NOT_FOUND: {
        "title": "Không tìm thấy tài liệu",
        "template": "Không tìm thấy tài liệu: {name}.",
        "action_hint": "Tải lại danh sách hồ sơ để kiểm tra.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM05_ASSET_NOT_FOUND: {
        "title": "Không tìm thấy tài sản",
        "template": "Không tìm thấy Tài sản: {asset}.",
        "action_hint": "Kiểm tra mã tài sản hoặc chọn lại từ danh sách.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM05_FORBIDDEN_APPROVE: {
        "title": "Không đủ quyền duyệt",
        "template": "Bạn không có quyền duyệt/từ chối tài liệu này.",
        "action_hint": "Liên hệ Tổ HC-QLCL để được cấp quyền duyệt hồ sơ.",
        "severity": "error",
        "http_status": 403,
    },
    MSG.IMM05_FORBIDDEN_EXEMPT: {
        "title": "Không đủ quyền miễn trừ",
        "template": "Bạn không có quyền đánh dấu Miễn NĐ98.",
        "action_hint": "Chỉ vai trò quản lý chất lượng mới được đánh dấu miễn trừ.",
        "severity": "error",
        "http_status": 403,
    },
    MSG.IMM05_FORBIDDEN_VIEW: {
        "title": "Không đủ quyền xem",
        "template": "Bạn không có quyền xem tài liệu này.",
        "action_hint": "Liên hệ quản trị nếu cần quyền truy cập hồ sơ.",
        "severity": "error",
        "http_status": 403,
    },
    MSG.IMM05_FILE_REQUIRED: {
        "title": "Thiếu file tài liệu",
        "template": "VR-03: Vui lòng upload file tài liệu trước khi gửi duyệt.",
        "action_hint": "Đính kèm file hồ sơ rồi gửi duyệt lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_REJECT_REASON_REQUIRED: {
        "title": "Thiếu lý do từ chối",
        "template": "VR-06: Lý do từ chối là bắt buộc.",
        "action_hint": "Nhập lý do từ chối để người nộp biết cách khắc phục.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_VALIDATION: {
        "title": "Dữ liệu chưa hợp lệ",
        "template": "{detail}",
        "action_hint": "Kiểm tra lại thông tin đã nhập rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_SUCCESS: {
        "title": "Thành công",
        "template": "Thao tác hồ sơ đã hoàn tất.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    MSG.IMM05_DEVICE_CLASS_REQUIRED: {
        "title": "Thiếu loại TTBYT",
        "template": "Model {model} chưa có loại TTBYT A/B/C/D theo NĐ 98/2021/NĐ-CP Đ4–Đ7.",
        "action_hint": "Chọn loại A, B, C hoặc D theo kết quả phân loại của chủ sở hữu số lưu hành.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_DEVICE_CLASS_INVALID: {
        "title": "Loại TTBYT không hợp lệ",
        "template": "Loại TTBYT '{value}' không hợp lệ — chỉ nhận A, B, C, D theo NĐ 98/2021/NĐ-CP Đ4–Đ7.",
        "action_hint": "Chọn lại loại A, B, C hoặc D.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_CLASSIFICATION_BASIS_REQUIRED: {
        "title": "Thiếu căn cứ phân loại",
        "template": "Thiết bị loại {cls} phải ghi căn cứ phân loại theo NĐ 98/2021/NĐ-CP Đ4–Đ7.",
        "action_hint": "Nhập quy tắc phân loại đã áp, ví dụ: Quy tắc 8, Phụ lục I NĐ98.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_CLASSIFICATION_DOC_REQUIRED: {
        "title": "Thiếu kết quả phân loại",
        "template": "Thiết bị loại {cls} bắt buộc đính kèm bản kết quả phân loại theo NĐ 98/2021/NĐ-CP Đ4–Đ7.",
        "action_hint": "Tải lên bản kết quả phân loại do chủ sở hữu số lưu hành cung cấp.",
        "severity": "warning",
        "http_status": 422,
    },

    # ── IMM-08 Preventive Maintenance ─────────────────────────────────────────
    MSG.IMM08_WO_NOT_FOUND: {
        "title": "Không tìm thấy lệnh bảo trì định kỳ",
        "template": "Không tìm thấy lệnh bảo trì định kỳ: {name}.",
        "action_hint": "Kiểm tra lại mã lệnh bảo trì định kỳ trong danh sách.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM08_SCHEDULE_NOT_FOUND: {
        "title": "Không tìm thấy lịch bảo trì định kỳ",
        "template": "Không tìm thấy lịch bảo trì định kỳ: {name}.",
        "action_hint": "Kiểm tra lại mã lịch bảo trì định kỳ trong danh sách.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM08_TEMPLATE_NOT_FOUND: {
        "title": "Không tìm thấy mẫu checklist",
        "template": "Không tìm thấy mẫu checklist bảo trì định kỳ: {name}.",
        "action_hint": "Kiểm tra lại mã mẫu trong danh sách.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM08_BAD_STATE: {
        "title": "Sai trạng thái lệnh bảo trì định kỳ",
        "template": "Không thể thực hiện hành động khi lệnh bảo trì định kỳ đang ở trạng thái '{state}'.",
        "action_hint": "Chỉ thực hiện hành động hợp lệ với trạng thái hiện tại.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM08_ALREADY_SUBMITTED: {
        "title": "Lệnh bảo trì định kỳ đã chốt",
        "template": "Lệnh bảo trì định kỳ này đã được hoàn thành và chốt.",
        "action_hint": "Không cần thao tác lại — lệnh bảo trì định kỳ đã chốt.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM08_CHECKLIST_INCOMPLETE: {
        "title": "Checklist chưa hoàn tất",
        "template": "Tất cả mục checklist phải có kết quả trước khi hoàn thành bảo trì định kỳ. Mục '{item}' chưa điền.",
        "action_hint": "Điền kết quả cho mọi mục checklist rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM08_CHECKLIST_EMPTY: {
        "title": "Bảng kiểm chưa có mục nào",
        "template": (
            "Không thể hoàn thành bảo trì định kỳ: bảng kiểm chưa có mục nào "
            "(thiếu bảng kiểm mẫu). Vui lòng gắn bảng kiểm mẫu trước khi nghiệm thu."
        ),
        "action_hint": "Gắn bảng kiểm mẫu (checklist template) cho lịch bảo trì, tạo lại lệnh rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM08_CHECKLIST_IDX_UNKNOWN: {
        "title": "Mục bảng kiểm không hợp lệ",
        "template": (
            "Kết quả gửi lên tham chiếu mục bảng kiểm không tồn tại trong lệnh bảo trì "
            "(thứ tự: {bad_idx}). Không thể ghi nhận để tránh bỏ sót kết quả."
        ),
        "action_hint": "Tải lại lệnh bảo trì để lấy đúng danh sách mục bảng kiểm rồi gửi lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM08_DURATION_REQUIRED: {
        "title": "Thiếu thời gian thực hiện",
        "template": "Thời gian thực hiện (phút) phải lớn hơn 0 trước khi hoàn thành bảo trì định kỳ.",
        "action_hint": "Nhập thời gian thực hiện rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM08_STICKER_REQUIRED: {
        "title": "Chưa gắn tem bảo trì",
        "template": "Phải xác nhận đã gắn tem bảo trì trước khi hoàn thành bảo trì định kỳ.",
        "action_hint": "Gắn tem bảo trì và tích xác nhận rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM08_PHOTO_REQUIRED: {
        "title": "Thiếu ảnh bằng chứng",
        "template": "Thiết bị nguy cơ cao ({risk_class}) bắt buộc đính kèm ảnh trước/sau bảo trì định kỳ.",
        "action_hint": "Đính kèm ảnh bằng chứng rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM08_SOURCE_PM_REQUIRED: {
        "title": "Thiếu lệnh bảo trì định kỳ gốc",
        "template": "Lệnh khắc phục phải tham chiếu lệnh bảo trì định kỳ gốc.",
        "action_hint": "Chọn lệnh bảo trì định kỳ gốc rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM08_SUBMIT_SUCCESS: {
        "title": "Đã hoàn thành bảo trì định kỳ",
        "template": "Đã ghi nhận kết quả bảo trì định kỳ {name}.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    MSG.IMM08_EM_NOT_FOUND: {
        "title": "Không tìm thấy bản chấm điểm EM",
        "template": "Không tìm thấy bản chấm điểm EM {name}.",
        "action_hint": "Kiểm tra lại mã bản chấm điểm.",
        "severity": "error",
        "http_status": 404,
    },
    MSG.IMM08_EM_SCORE_REQUIRED: {
        "title": "Thiếu điểm thành phần",
        "template": "Bản chấm điểm EM thiếu: {missing}.",
        "action_hint": "Chọn đủ 4 điểm thành phần rồi lưu lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM08_EM_DEVIATION_REASON_REQUIRED: {
        "title": "Thiếu lý do chênh lệch",
        "template": "Chu kỳ duyệt {approved} tháng dài hơn chu kỳ đề xuất {suggested} tháng — bắt buộc ghi lý do chênh lệch.",
        "action_hint": "Ghi lý do chênh lệch hoặc chọn chu kỳ không dài hơn đề xuất.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM08_EM_BAD_STATE: {
        "title": "Trạng thái không cho phép",
        "template": "Bản chấm điểm {name} đang ở trạng thái {state} — không thể {action}.",
        "action_hint": "Tải lại trang để xem trạng thái mới nhất.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM08_EM_RETURN_REASON_REQUIRED: {
        "title": "Thiếu lý do trả lại",
        "template": "Trả lại bản chấm điểm EM bắt buộc ghi lý do.",
        "action_hint": "Nhập lý do trả lại rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM08_EM_DELETE_FORBIDDEN: {
        "title": "Không được xoá",
        "template": "Bản chấm điểm EM {name} đã duyệt hoặc đã thay thế — không được xoá để giữ truy vết.",
        "action_hint": "Tạo bản chấm điểm mới nếu cần thay đổi.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM08_EM_LOW_FOR_CLASS: {
        "title": "Điểm EM thấp so với loại thiết bị",
        "template": "Model {model} loại {cls} có điểm EM {em} dưới 12 — đề nghị người duyệt xem lại.",
        "action_hint": "Kiểm tra lại các điểm thành phần trước khi duyệt.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.IMM08_EM_LOW_FOR_INSPECTION: {
        "title": "Điểm EM thấp cho thiết bị phải kiểm định",
        "template": "Model {model} thuộc danh mục phải kiểm định ({regulation}) có điểm EM {em} dưới 12 — thiết bị sẽ không có lịch bảo trì định kỳ; đề nghị người duyệt xem lại.",
        "action_hint": "Kiểm tra lại các điểm thành phần; thiết bị phải kiểm định thường cần bảo trì định kỳ.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.IMM08_EM_NOT_IN_IPM: {
        "title": "Thiết bị không thuộc chương trình IPM",
        "template": "Thiết bị {asset} không thuộc chương trình IPM (EM dưới 12) — không tạo lịch bảo trì định kỳ.",
        "action_hint": "Thiết bị chỉ sửa khi hỏng; chấm điểm EM lại nếu cần đưa vào chương trình.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM08_EM_MISSING: {
        "title": "Chưa chấm điểm EM",
        "template": "Chưa chấm điểm EM cho model {model} — chu kỳ PM tính theo các nguồn còn lại.",
        "action_hint": "Chấm điểm EM cho model để chu kỳ PM theo đúng chương trình IPM.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.IMM08_EM_DRAFT_SUGGESTED: {
        "title": "Gợi ý chấm điểm EM mới",
        "template": "Dữ liệu sửa chữa thực tế gợi ý hệ số lịch sử hỏng {history} cho model {model} — đã tạo bản nháp {name}.",
        "action_hint": "Mở bản nháp, kiểm tra rồi gửi duyệt.",
        "severity": "info",
        "http_status": 200,
    },
    MSG.IMM08_EM_EXPIRING: {
        "title": "Bản chấm điểm EM sắp hết hạn",
        "template": "Bản chấm điểm EM {name} của model {model} hết hạn đánh giá ngày {valid_until}.",
        "action_hint": "Đánh giá lại điểm EM trước ngày hết hạn.",
        "severity": "info",
        "http_status": 200,
    },

    # ── IMM-09 Repair ────────────────────────────────────────────────────────
    MSG.IMM09_NOT_FOUND: {
        "title": "Không tìm thấy Lệnh sửa chữa",
        "template": "Không tìm thấy Asset Repair '{name}'.",
        "action_hint": "Có thể đã bị xoá hoặc đổi tên. Kiểm tra danh sách lệnh sửa chữa.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM09_BAD_STATE: {
        "title": "Sai trạng thái lệnh sửa chữa",
        "template": "Không thể thực hiện khi lệnh sửa chữa đang ở trạng thái '{state}'.",
        "action_hint": "Chỉ áp dụng khi lệnh đang ở trạng thái {expected}.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM09_ASSET_LOCKED: {
        "title": "Tài sản đang bị khoá",
        "template": "Tài sản {asset} đang được khoá bởi một lệnh khác.",
        "action_hint": "Đợi lệnh kia đóng hoặc liên hệ quản lý bảo trì định kỳ.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM09_SLA_EXPIRED: {
        "title": "Vượt cam kết dịch vụ",
        "template": "Lệnh sửa chữa {name} đã quá thời hạn cam kết dịch vụ ({hours_overdue} giờ).",
        "action_hint": "Liên hệ quản lý để giải trình và cập nhật tiến độ.",
        "severity": "critical",
        "http_status": 422,
    },
    MSG.IMM09_CREATE_SUCCESS: {
        "title": "Đã tạo lệnh sửa chữa",
        "template": "Đã tạo lệnh sửa chữa {name} cho tài sản {asset}.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    # Sprint chuẩn hoá thông báo 2026-05-29 — đồng bộ docs/imm-09 §11.2
    MSG.IMM09_SOURCE_REQUIRED: {
        "title": "Thiếu nguồn lệnh sửa chữa",
        "template": "Lệnh sửa chữa nguồn {source_type} yêu cầu liên kết {required_doc}.",
        "action_hint": "Chọn bản ghi nguồn tương ứng trước khi tạo lệnh.",
        "severity": "warning",
        "http_status": 400,
    },
    MSG.IMM09_ASSET_HAS_OPEN_WO: {
        "title": "Thiết bị đang có lệnh mở",
        "template": "Thiết bị đang có lệnh sửa chữa đang mở: {existing}.",
        "action_hint": "Đóng lệnh sửa chữa hiện tại trước khi tạo lệnh mới.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM09_SPARE_NO_STOCK_ENTRY: {
        "title": "Vật tư thiếu phiếu xuất kho",
        "template": "Vật tư '{item_name}' (dòng {idx}) chưa có phiếu xuất kho.",
        "action_hint": "Tạo phiếu xuất kho cho vật tư này rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM09_STOCK_ENTRY_NOT_FOUND: {
        "title": "Phiếu xuất kho không tồn tại",
        "template": "Phiếu xuất kho '{stock_entry_ref}' không tồn tại.",
        "action_hint": "Kiểm tra lại mã phiếu xuất kho.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM09_FCR_REQUIRED: {
        "title": "Cần yêu cầu đổi firmware",
        "template": "Cập nhật firmware yêu cầu phải có Yêu cầu đổi Firmware được phê duyệt.",
        "action_hint": "Tạo và phê duyệt yêu cầu thay đổi firmware trước khi hoàn thành lệnh.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM09_FCR_NOT_APPROVED: {
        "title": "Yêu cầu thay đổi firmware chưa được phê duyệt",
        "template": "Yêu cầu thay đổi firmware '{fcr}' chưa được phê duyệt (trạng thái: {status}).",
        "action_hint": "Chờ yêu cầu thay đổi firmware được phê duyệt rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM09_CHECKLIST_INCOMPLETE: {
        "title": "Checklist chưa hoàn tất",
        "template": "Mục kiểm tra #{idx} '{test_description}' chưa điền kết quả.",
        "action_hint": "Điền đầy đủ kết quả các mục kiểm tra trước khi hoàn thành.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM09_CHECKLIST_FAILED: {
        "title": "Có mục kiểm tra chưa đạt",
        "template": "Mục kiểm tra #{idx} '{test_description}' chưa Pass — không thể hoàn thành.",
        "action_hint": "Khắc phục và đánh giá lại mục kiểm tra này trước khi hoàn thành.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM09_ASSET_NOT_FOUND: {
        "title": "Không tìm thấy thiết bị",
        "template": "Không tìm thấy thiết bị: {asset}.",
        "action_hint": "Kiểm tra lại mã thiết bị trong danh mục tài sản.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM09_DEPT_HEAD_REQUIRED: {
        "title": "Thiếu người nghiệm thu",
        "template": "Cần nhập tên trưởng khoa/phòng nghiệm thu khi đóng lệnh hoàn thành.",
        "action_hint": "Nhập tên người nghiệm thu rồi thử lại.",
        "severity": "warning",
        "http_status": 400,
    },
    # CR-41 segregation-of-duties (phân tách trách nhiệm): người nghiệm thu PHẢI
    # khác người đóng phiếu (close_work_order). http_status=403 ⇒ _HTTP_TO_BUCKET →
    # ErrorCode.FORBIDDEN ⇒ envelope code='FORBIDDEN'. Người-đóng đọc từ Asset
    # Lifecycle Event 'repair_pending_inspection' (AC3 migrate-free).
    MSG.IMM09_SELF_INSPECT_FORBIDDEN: {
        "title": "Không thể tự nghiệm thu",
        "template": "Người nghiệm thu phải khác người đóng phiếu.",
        "action_hint": "Yêu cầu người khác (có quyền nghiệm thu) thực hiện bước nghiệm thu.",
        "severity": "error",
        "http_status": 403,
    },
    # R25 dispatch-validation gate — chặn giao việc cho kỹ thuật viên không hợp lệ
    # (User không tồn tại / disabled / không có quyền sửa chữa). http_status=422 (đầu
    # vào không hợp lệ — field-level). Service gọi nthrow(..., error_code=VALIDATION_ERROR)
    # ⇒ envelope code='VALIDATION_ERROR' + http_status=422. Xem ADR-IMM09-VALIDATE-TECH.
    MSG.IMM09_INVALID_TECHNICIAN: {
        "title": "Kỹ thuật viên không hợp lệ",
        "template": "Không thể giao việc cho '{technician}' — tài khoản không tồn tại, đã bị khoá, hoặc không có quyền sửa chữa.",
        "action_hint": "Chọn kỹ thuật viên từ danh sách gợi ý (tài khoản đang hoạt động + có quyền sửa chữa).",
        "severity": "warning",
        "http_status": 422,
    },
    # R26 referential-integrity gate (create_work_order) — chặn ghi 2 optional Link
    # FK rác qua ignore_links=True. http_status=422 (đầu vào không hợp lệ — field-level).
    # Service gọi nthrow(..., error_code=VALIDATION_ERROR) ⇒ envelope code='VALIDATION_ERROR'
    # + http_status=422. Xem ADR-IMM09-CREATE-FK (docs/imm-09/04 §3.4).
    MSG.IMM09_INCIDENT_REPORT_NOT_FOUND: {
        "title": "Không tìm thấy báo cáo sự cố",
        "template": "Không tìm thấy báo cáo sự cố nguồn: {incident_report}.",
        "action_hint": "Chọn báo cáo sự cố từ danh sách, hoặc để trống nếu tạo phiếu sửa chữa độc lập.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM09_SOURCE_PM_WO_NOT_FOUND: {
        "title": "Không tìm thấy lệnh bảo trì nguồn",
        "template": "Không tìm thấy lệnh bảo trì định kỳ nguồn: {source_pm_wo}.",
        "action_hint": "Chọn lệnh bảo trì từ danh sách, hoặc để trống nếu tạo phiếu sửa chữa độc lập.",
        "severity": "warning",
        "http_status": 422,
    },
    # Lifecycle precondition gate (create_work_order) — asset KHÔNG ở trạng thái cho
    # phép chuyển sang Under Repair (vd Draft — chưa vận hành). Service gọi
    # nthrow(..., error_code=VALIDATION_ERROR) ⇒ envelope code='VALIDATION_ERROR' +
    # http_status=422. {status} là nhãn VI (_lifecycle_vi) — no EN-leak.
    # AC-CR-84 / BR-09-23 (05 §16.4) — cổng ảnh bằng chứng NĐ98 (Class C/D). Nguồn nhóm
    # nguy cơ là `AC Asset.risk_classification` {High, Critical}; template CỐ Ý KHÔNG nội
    # suy giá trị enum EN vào câu tiếng Việt (INV-CMEVID-8 — đối lập tiền lệ
    # IMM08-PHOTO-REQUIRED đang chèn `{risk_class}` thô, backlog B-CR84-4).
    # `missing_idxs` đi kèm context (client dẫn người dùng tới đúng mục) nhưng KHÔNG
    # vào template — câu hiển thị giữ ngắn, danh sách mục nằm ở `fields.repair_checklist`.
    MSG.IMM09_EVIDENCE_PHOTO_REQUIRED: {
        "title": "Thiếu ảnh bằng chứng nghiệm thu",
        "template": "Thiết bị thuộc nhóm nguy cơ cao — còn {missing_count} mục nghiệm thu chưa có ảnh bằng chứng.",
        "action_hint": "Đính ảnh cho từng mục còn thiếu rồi thực hiện lại thao tác.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM09_ASSET_NOT_REPAIRABLE: {
        "title": "Thiết bị chưa thể sửa chữa",
        "template": "Không thể tạo phiếu sửa chữa cho thiết bị {asset} ở trạng thái '{status}'. Thiết bị phải đang vận hành (Đang hoạt động / Đang bảo trì) hoặc Ngừng sử dụng.",
        "action_hint": "Đưa thiết bị vào vận hành (nghiệm thu) trước, hoặc chọn thiết bị đang hoạt động.",
        "severity": "warning",
        "http_status": 422,
    },

    # ── IMM-12 Incident / Corrective / RCA ─────────────────────────────────────
    # Sprint chuẩn hoá thông báo 2026-05-29 vòng 2 — đồng bộ docs/imm-12 §11.2
    MSG.IMM12_INCIDENT_NOT_FOUND: {
        "title": "Không tìm thấy sự cố",
        "template": "Không tìm thấy báo cáo sự cố: {name}.",
        "action_hint": "Kiểm tra lại mã sự cố trong danh sách.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM12_RCA_NOT_FOUND: {
        "title": "Không tìm thấy phân tích nguyên nhân gốc",
        "template": "Không tìm thấy bản phân tích nguyên nhân gốc: {name}.",
        "action_hint": "Kiểm tra lại mã phân tích nguyên nhân gốc trong danh sách.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM12_ASSET_NOT_FOUND: {
        "title": "Không tìm thấy thiết bị",
        "template": "Không tìm thấy thiết bị: {asset}.",
        "action_hint": "Kiểm tra lại mã thiết bị trong danh mục tài sản.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM12_CLINICAL_IMPACT_REQUIRED: {
        "title": "Thiếu mô tả tác động lâm sàng",
        "template": "Sự cố mức Critical bắt buộc mô tả tác động lâm sàng.",
        "action_hint": "Nhập tác động lâm sàng trước khi báo cáo sự cố nghiêm trọng.",
        "severity": "critical",
        "http_status": 422,
    },
    MSG.IMM12_OCCURRED_DATETIME_FUTURE: {
        "title": "Thời điểm xảy ra không hợp lệ",
        "template": "Thời điểm xảy ra sự cố không được ở tương lai.",
        "action_hint": "Chọn lại thời điểm bằng hoặc trước thời điểm hiện tại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM12_RESOLUTION_NOTES_REQUIRED: {
        "title": "Thiếu ghi chú giải quyết",
        "template": "Cần nhập ghi chú giải quyết khi chuyển sự cố sang Đã xử lý.",
        "action_hint": "Nhập ghi chú giải quyết rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM12_CANCEL_REASON_REQUIRED: {
        "title": "Thiếu lý do hủy",
        "template": "Cần nhập lý do khi hủy sự cố.",
        "action_hint": "Nhập lý do hủy rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM12_REOPEN_REASON_REQUIRED: {
        "title": "Thiếu lý do mở lại",
        "template": "Vui lòng nhập lý do mở lại điều tra.",
        "action_hint": "Nhập lý do mở lại rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM12_REQUEST_RCA_BAD_STATE: {
        "title": "Chưa thể yêu cầu phân tích RCA",
        "template": ("Chỉ có thể yêu cầu phân tích nguyên nhân gốc (RCA) khi sự cố "
                     "đã ở trạng thái Đã xử lý."),
        "action_hint": "Đưa sự cố về trạng thái Đã xử lý trước khi yêu cầu phân tích RCA.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM12_RCA_REASON_REQUIRED: {
        "title": "Thiếu lý do yêu cầu RCA",
        "template": "Vui lòng nhập lý do yêu cầu phân tích nguyên nhân gốc.",
        "action_hint": "Nhập lý do yêu cầu RCA rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM15_RECOUNT_REASON_REQUIRED: {
        "title": "Thiếu lý do đếm lại",
        "template": "Vui lòng nhập lý do gửi phiếu về đếm lại.",
        "action_hint": "Nhập lý do gửi về đếm lại rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM12_RCA_ROOT_CAUSE_REQUIRED: {
        "title": "Thiếu nguyên nhân gốc rễ",
        "template": "Cần nhập nguyên nhân gốc rễ để hoàn thành phân tích nguyên nhân gốc.",
        "action_hint": "Nhập nguyên nhân gốc rễ rồi gửi lại phân tích nguyên nhân gốc.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM12_RCA_CORRECTIVE_REQUIRED: {
        "title": "Thiếu hành động khắc phục",
        "template": "Cần nhập hành động khắc phục để hoàn thành phân tích nguyên nhân gốc.",
        "action_hint": "Nhập hành động khắc phục rồi gửi lại phân tích nguyên nhân gốc.",
        "severity": "warning",
        "http_status": 422,
    },
    # ── AC-CR-83 (05 §22.4) — 3 ràng buộc hồ sơ RCA ────────────────────────────
    # `{detail}` do predicate SSoT `validate_five_why_payload` dựng (thiếu bước ⇒
    # nêu số bước hiện có; bước khuyết ⇒ liệt kê số hiệu bước). Chi tiết field-level
    # đi kèm envelope qua `fields` — mã này KHÔNG thay thế `fields`, mà tóm tắt.
    MSG.IMM12_RCA_FIVE_WHY_INCOMPLETE: {
        "title": "Hồ sơ 5 Whys chưa đầy đủ",
        "template": "Phân tích 5 Whys chưa đầy đủ: {detail}.",
        "action_hint": "Điền đủ 5 bước (câu hỏi và câu trả lời) rồi gửi lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM12_RCA_ASSIGNEE_REQUIRED: {
        "title": "Chưa phân công người phụ trách",
        "template": ("Phải gán người phụ trách phân tích nguyên nhân gốc trước khi "
                     "tiến hành."),
        "action_hint": "Chọn người phụ trách hồ sơ phân tích nguyên nhân gốc rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    # CHỈ dùng cho hook on_submit (đường Desk/doc.submit()) — không nằm trên đường
    # API submit_rca (API chốt hồ sơ bằng chính hành động hoàn thành).
    MSG.IMM12_RCA_SUBMIT_NOT_COMPLETED: {
        "title": "Chưa thể chốt hồ sơ",
        "template": ("Chỉ chốt được hồ sơ phân tích nguyên nhân gốc khi đã hoàn "
                     "thành. Hiện tại: {status}."),
        "action_hint": "Hoàn thành phân tích nguyên nhân gốc trước khi chốt hồ sơ.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM12_RCA_ALREADY_EXISTS: {
        "title": "Sự cố đã có phân tích nguyên nhân gốc",
        "template": "Sự cố này đã có bản phân tích nguyên nhân gốc: {rca}.",
        "action_hint": "Mở phân tích nguyên nhân gốc hiện có thay vì tạo mới.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM12_RCA_ALREADY_COMPLETED: {
        "title": "Phân tích nguyên nhân gốc đã hoàn thành",
        "template": "Bản phân tích nguyên nhân gốc này đã hoàn thành.",
        "action_hint": "Không cần gửi lại — phân tích nguyên nhân gốc đã chốt.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM12_BAD_STATE: {
        "title": "Sai trạng thái sự cố",
        "template": "Không thể chuyển sự cố từ '{from_state}' sang '{to_state}'.",
        "action_hint": "Chỉ thực hiện hành động hợp lệ với trạng thái hiện tại.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM12_CLOSE_RCA_REQUIRED: {
        "title": "Chưa thể đóng sự cố",
        "template": "Sự cố mức {severity} bắt buộc có phân tích nguyên nhân gốc hoàn tất trước khi đóng.",
        "action_hint": "Tạo và hoàn thành hồ sơ phân tích nguyên nhân gốc trước khi đóng sự cố.",
        "severity": "critical",
        "http_status": 422,
    },
    MSG.IMM12_CLOSE_RCA_INCOMPLETE: {
        "title": "Chưa thể đóng sự cố",
        "template": "Không thể đóng sự cố mức {severity} khi phân tích nguyên nhân gốc ({rca}) chưa hoàn thành.",
        "action_hint": "Hoàn thành hồ sơ phân tích nguyên nhân gốc liên kết trước khi đóng sự cố.",
        "severity": "critical",
        "http_status": 422,
    },
    MSG.IMM12_REPORT_SUCCESS: {
        "title": "Đã ghi nhận sự cố",
        "template": "Đã ghi nhận báo cáo sự cố {name}.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },

    # ── IMM-06 Training & Competency (BR-06-08 anti nghiệm-thu-giả) ──────────────
    # message FROZEN theo docs/imm-06/05_API_Specification.md §B.5 guard (a)/(b).
    MSG.IMM06_SESSION_NO_SCORE: {
        "title": "Chưa chấm điểm học viên",
        "template": ("Phải chấm điểm ít nhất 1 học viên trước khi hoàn thành "
                     "buổi học (BR-06-08)"),
        "action_hint": ("Nhập điểm lý thuyết/thực hành cho ít nhất một học viên "
                        "rồi bấm Hoàn thành."),
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM06_RESULT_UNKNOWN_USER: {
        "title": "Học viên không thuộc buổi học",
        "template": ("Học viên {user} không thuộc buổi đào tạo này — không thể "
                     "chấm điểm (BR-06-08)"),
        "action_hint": ("Chỉ chấm điểm cho học viên đã ghi danh vào buổi học này. "
                        "Gỡ người không thuộc buổi khỏi danh sách kết quả."),
        "severity": "warning",
        "http_status": 422,
    },

    # ── IMM-11 Calibration ─────────────────────────────────────────────────────
    # Sprint chuẩn hoá thông báo 2026-05-29 vòng 4 — đồng bộ docs/imm-11 §11.2
    MSG.IMM11_CAL_NOT_FOUND: {
        "title": "Không tìm thấy phiếu hiệu chuẩn",
        "template": "Không tìm thấy phiếu hiệu chuẩn: {name}.",
        "action_hint": "Kiểm tra lại mã phiếu trong danh sách hiệu chuẩn.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM11_SCHEDULE_NOT_FOUND: {
        "title": "Không tìm thấy lịch hiệu chuẩn",
        "template": "Không tìm thấy lịch hiệu chuẩn: {name}.",
        "action_hint": "Kiểm tra lại mã lịch trong danh sách.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM11_ASSET_NOT_FOUND: {
        "title": "Không tìm thấy thiết bị",
        "template": "Thiết bị không tồn tại trong danh mục tài sản.",
        "action_hint": "Kiểm tra lại mã thiết bị.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM11_ASSET_BLOCKED: {
        "title": "Thiết bị không thể hiệu chuẩn",
        "template": "Thiết bị đang ở trạng thái không cho phép tạo phiếu hiệu chuẩn (CAL-008).",
        "action_hint": "Chuyển thiết bị về trạng thái hoạt động hoặc dùng tái hiệu chuẩn.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM11_NO_FIELDS: {
        "title": "Không có thay đổi",
        "template": "Không có trường hợp lệ nào để cập nhật.",
        "action_hint": "Chọn ít nhất một trường để cập nhật rồi thử lại.",
        "severity": "warning",
        "http_status": 400,
    },
    MSG.IMM11_ALREADY_SUBMITTED: {
        "title": "Phiếu hiệu chuẩn đã chốt",
        "template": "Phiếu hiệu chuẩn này đã được chốt — không thể thao tác lại.",
        "action_hint": "Không cần thao tác lại — dùng Amend nếu cần điều chỉnh.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM11_SCHEDULE_HAS_SUBMITTED: {
        "title": "Lịch còn phiếu đã chốt",
        "template": "Không thể xoá lịch hiệu chuẩn đang có phiếu đã chốt.",
        "action_hint": "Huỷ hoặc lưu trữ các phiếu liên quan trước khi xoá lịch.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM11_NOT_EXTERNAL: {
        "title": "Chỉ áp dụng cho hiệu chuẩn ngoài",
        "template": "Thao tác này chỉ áp dụng cho phiếu hiệu chuẩn External (gửi lab).",
        "action_hint": "Chọn phiếu có loại hiệu chuẩn External rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_SEND_LAB_BAD_STATE: {
        "title": "Không thể gửi lab",
        "template": "Không thể gửi lab khi phiếu đang ở trạng thái '{state}'.",
        "action_hint": "Chỉ gửi lab khi phiếu ở trạng thái Đã lên lịch hoặc Đang xử lý.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM11_SEND_LAB_ALREADY_CERTIFIED: {
        "title": "Không thể gửi lại lab",
        "template": "Phiếu đã có chứng chỉ hiệu chuẩn — không thể gửi lại lab (bảo toàn ngày gửi gốc, vết NĐ98).",
        "action_hint": "Phiếu này đã nhận chứng chỉ từ lab. Hãy tiếp tục nhập kết quả đo và chốt phiếu, không gửi lại lab.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM11_RECEIVE_CERT_BAD_STATE: {
        "title": "Không thể nhận chứng chỉ",
        "template": "Chỉ nhận chứng chỉ khi phiếu ở trạng thái Đã gửi lab.",
        "action_hint": "Gửi phiếu cho lab trước khi nhận chứng chỉ.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM11_CERT_FIELDS_REQUIRED: {
        "title": "Thiếu thông tin chứng chỉ",
        "template": "Cần đủ tệp chứng chỉ, số chứng chỉ và ngày cấp.",
        "action_hint": "Điền đủ ba thông tin chứng chỉ rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_CANCEL_REASON_REQUIRED: {
        "title": "Thiếu lý do huỷ",
        "template": "Bắt buộc nhập lý do khi huỷ phiếu hiệu chuẩn.",
        "action_hint": "Nhập lý do huỷ rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_CANCEL_SUBMITTED: {
        "title": "Không thể huỷ phiếu đã chốt",
        "template": "Phiếu hiệu chuẩn đã chốt — không thể huỷ (BR-11-05).",
        "action_hint": "Dùng chức năng Amend để điều chỉnh phiếu đã chốt.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM11_ALREADY_CANCELLED: {
        "title": "Phiếu đã huỷ",
        "template": "Phiếu hiệu chuẩn này đã được huỷ trước đó.",
        "action_hint": "Không cần thao tác lại.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM11_NO_MEASUREMENTS: {
        "title": "Thiếu tham số đo",
        "template": "Phải nhập ít nhất một tham số đo trước khi gửi duyệt (CAL-005).",
        "action_hint": "Thêm tham số đo rồi gửi duyệt lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_MEASUREMENT_VALUE_REQUIRED: {
        "title": "Thiếu giá trị đo",
        "template": "Tham số '{parameter}' chưa có giá trị đo (CAL-004).",
        "action_hint": "Nhập giá trị đo cho mọi tham số rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_RESULT_REQUIRED: {
        "title": "Thiếu kết quả tổng",
        "template": "Phiếu hiệu chuẩn phải có kết quả tổng trước khi gửi duyệt (CAL-006).",
        "action_hint": "Hoàn tất nhập đo để hệ thống tính kết quả rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_LAB_REQUIRED: {
        "title": "Chưa chọn lab hiệu chuẩn",
        "template": "Hiệu chuẩn ngoài bắt buộc chọn lab hiệu chuẩn (VR-11-01).",
        "action_hint": "Chọn lab hiệu chuẩn rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_LAB_NOT_ACCREDITED: {
        "title": "Lab chưa đủ điều kiện",
        "template": "Lab phải có loại 'Calibration Lab' và chứng chỉ ISO/IEC 17025 còn hạn (VR-11-02).",
        "action_hint": "Chọn lab khác hoặc cập nhật chứng chỉ ISO/IEC 17025.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_CERT_FILE_REQUIRED: {
        "title": "Thiếu tệp chứng chỉ",
        "template": "Vui lòng tải lên chứng chỉ hiệu chuẩn (VR-11-03).",
        "action_hint": "Đính kèm tệp chứng chỉ rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_LAB_ACCRED_NUMBER_REQUIRED: {
        "title": "Thiếu số công nhận",
        "template": "Vui lòng nhập số công nhận ISO/IEC 17025 (VR-11-04).",
        "action_hint": "Nhập số công nhận của lab rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_REF_STANDARD_REQUIRED: {
        "title": "Thiếu thiết bị chuẩn",
        "template": "Hiệu chuẩn nội bộ bắt buộc nhập serial thiết bị chuẩn (VR-11-06).",
        "action_hint": "Nhập serial thiết bị chuẩn rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_CERT_DATE_FUTURE: {
        "title": "Ngày chứng chỉ không hợp lệ",
        "template": "Ngày cấp chứng chỉ không thể nằm trong tương lai (VR-11-07).",
        "action_hint": "Chọn lại ngày cấp chứng chỉ.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_CREATE_SUCCESS: {
        "title": "Đã tạo phiếu hiệu chuẩn",
        "template": "Đã tạo phiếu hiệu chuẩn {name} cho thiết bị {asset}.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    MSG.IMM11_SUBMIT_SUCCESS: {
        "title": "Đã chốt phiếu hiệu chuẩn",
        "template": "Đã ghi nhận kết quả hiệu chuẩn {name}.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    MSG.IMM11_SCHEDULE_CREATE_SUCCESS: {
        "title": "Đã tạo lịch hiệu chuẩn",
        "template": "Đã tạo lịch hiệu chuẩn cho thiết bị, đến hạn {next_due_date}.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    MSG.IMM11_SEND_LAB_SUCCESS: {
        "title": "Đã gửi lab",
        "template": "Đã gửi phiếu {name} tới lab hiệu chuẩn.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    MSG.IMM11_CERT_RECEIVED_SUCCESS: {
        "title": "Đã nhận chứng chỉ",
        "template": "Đã nhận chứng chỉ #{certificate_number} cho phiếu {name}.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    MSG.IMM11_CANCEL_SUCCESS: {
        "title": "Đã huỷ phiếu",
        "template": "Đã huỷ phiếu hiệu chuẩn {name}.",
        "action_hint": "",
        "severity": "success",
        "http_status": 200,
    },
    # ── AC-CR-86 · BR-11-19/BR-11-20 — Dời lịch hiệu chuẩn ───────────────────
    MSG.IMM11_RESCHEDULE_BAD_STATE: {
        "title": "Không thể dời lịch",
        "template": "Không thể dời lịch khi phiếu đang ở trạng thái '{state}'.",
        "action_hint": "Chỉ dời lịch được phiếu ở trạng thái Đã lên lịch hoặc Đang thực hiện và chưa chốt.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM11_RESCHEDULE_REASON_REQUIRED: {
        "title": "Thiếu lý do dời lịch",
        "template": "Cần nêu lý do dời lịch (tối thiểu 5 ký tự).",
        "action_hint": "Nhập lý do dời lịch để lưu vào hồ sơ hiệu chuẩn của thiết bị.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_RESCHEDULE_DATE_INVALID: {
        "title": "Ngày hẹn mới không hợp lệ",
        "template": "Ngày hẹn mới không hợp lệ.",
        "action_hint": "Chọn ngày hẹn mới theo định dạng ngày hợp lệ rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_RESCHEDULE_DATE_PAST: {
        "title": "Ngày hẹn mới ở quá khứ",
        "template": "Ngày hẹn mới không được ở quá khứ.",
        "action_hint": "Chọn ngày hẹn từ hôm nay trở đi — lùi ngày sẽ tạo ra phiếu quá hạn không có thật.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_SCHEDULED_DATE_READONLY: {
        "title": "Không sửa trực tiếp ngày hẹn",
        "template": "Ngày hẹn hiệu chuẩn không sửa trực tiếp được.",
        "action_hint": "Dùng chức năng «Dời lịch hiệu chuẩn» để đổi ngày hẹn kèm lý do và lưu vết.",
        "severity": "warning",
        "http_status": 422,
    },
    # ── IMM-16 ∩ IMM-00 — Cổng hiệu quả CAPA (VR-06/VR-07) ───────────────────
    MSG.FIN_CAPA_NOT_EFFECTIVE: {
        "title": "Không thể đóng hành động khắc phục/phòng ngừa",
        "template": "Chưa xác minh hiệu quả — không thể đóng hành động khắc phục/phòng ngừa.",
        "action_hint": "Thực hiện xác minh hiệu quả và đạt kết quả \"Hiệu quả\" trước khi đóng (VR-06/VR-07).",
        "severity": "warning",
        "http_status": 422,
    },
    # ── IMM-16 — Chuỗi audit có khoá (BR-16-AUD-04) ──────────────────────────
    MSG.IMM16_AUDIT_CHAIN_BUSY: {
        "title": "Nhật ký kiểm toán đang bận",
        "template": "Hệ thống đang ghi nhật ký kiểm toán cho {asset} từ một thao tác khác — thao tác của bạn chưa được lưu.",
        "action_hint": "Đợi vài giây rồi thực hiện lại.",
        "severity": "warning",
        "http_status": 409,
    },

    # ── IMM-14 Giải nhiệm thiết bị (Decommission Closure Gate) ───────────────
    MSG.IMM14_ASSET_NOT_FOUND: {
        "title": "Không tìm thấy thiết bị",
        "template": "Không tìm thấy thiết bị: {asset}.",
        "action_hint": "Kiểm tra lại mã thiết bị trong danh sách tài sản.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM14_RECORD_NOT_FOUND: {
        "title": "Không tìm thấy hồ sơ giải nhiệm",
        "template": "Không tìm thấy hồ sơ giải nhiệm: {name}.",
        "action_hint": "Tải lại danh sách hồ sơ giải nhiệm và thử lại.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM14_ALREADY_DECOMMISSIONED: {
        "title": "Thiết bị đã giải nhiệm",
        "template": "Thiết bị {asset} đã được giải nhiệm — không thể tạo hoặc duyệt hồ sơ giải nhiệm khác.",
        "action_hint": "Thiết bị đã ở trạng thái cuối vòng đời. Không cần thao tác thêm.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM14_DUPLICATE_ACTIVE: {
        "title": "Đã có hồ sơ giải nhiệm",
        "template": "Thiết bị {asset} đã có hồ sơ giải nhiệm đang xử lý ({existing}).",
        "action_hint": "Mở hồ sơ đang xử lý để tiếp tục hoặc huỷ trước khi tạo hồ sơ mới.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM14_DISPOSAL_METHOD_REQUIRED: {
        "title": "Thiếu phương thức xử lý",
        "template": "Vui lòng chọn phương thức xử lý thiết bị.",
        "action_hint": "Chọn một trong: Huỷ, Điều chuyển/Donation, Bán/Trade-in, Lưu trữ.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_DISPOSAL_METHOD_INVALID: {
        "title": "Phương thức xử lý không hợp lệ",
        "template": "Phương thức xử lý \"{value}\" không hợp lệ.",
        "action_hint": "Chọn một trong: Huỷ, Điều chuyển/Donation, Bán/Trade-in, Lưu trữ.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_REASON_TOO_SHORT: {
        "title": "Lý do giải nhiệm quá ngắn",
        "template": "Lý do giải nhiệm phải có ít nhất {min} ký tự.",
        "action_hint": "Mô tả rõ căn cứ giải nhiệm (hết khấu hao, hỏng không kinh tế, có quyết định thanh lý…).",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_RESPONSIBLE_REQUIRED: {
        "title": "Thiếu người chịu trách nhiệm",
        "template": "Vui lòng chỉ định người chịu trách nhiệm (người ký duyệt).",
        "action_hint": "Chọn người chịu trách nhiệm trước khi duyệt hồ sơ.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_PATIENT_DATA_REQUIRED: {
        "title": "Chưa xác nhận xử lý dữ liệu bệnh nhân",
        "template": "Thiết bị phân loại {risk} (C/D) bắt buộc xác nhận đã xử lý dữ liệu bệnh nhân (WHO §3.6) trước khi duyệt.",
        "action_hint": "Hoàn tất xoá/huỷ dữ liệu bệnh nhân trên thiết bị rồi tích xác nhận đã xử lý.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_GATE_NO_CLOSURE: {
        "title": "Chưa có hồ sơ giải nhiệm đã duyệt",
        "template": "Chỉ được giải nhiệm thiết bị {asset} qua Hồ sơ giải nhiệm đã duyệt.",
        "action_hint": "Tạo và duyệt Hồ sơ giải nhiệm cho thiết bị trước khi chuyển sang trạng thái Đã thanh lý.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM14_CREATE_SUCCESS: {
        "title": "Đã tạo hồ sơ giải nhiệm",
        "template": "Đã tạo hồ sơ giải nhiệm {name} cho thiết bị {asset}.",
        "action_hint": "Kiểm tra thông tin và duyệt hồ sơ để hoàn tất giải nhiệm.",
        "severity": "success",
        "http_status": 200,
    },
    MSG.IMM14_APPROVE_SUCCESS: {
        "title": "Đã giải nhiệm thiết bị",
        "template": "Thiết bị {asset} đã được giải nhiệm theo hồ sơ {name}.",
        "action_hint": "Thiết bị đã chuyển sang trạng thái Đã thanh lý.",
        "severity": "success",
        "http_status": 200,
    },
    MSG.IMM14_ALREADY_APPROVED: {
        "title": "Hồ sơ đã được duyệt",
        "template": "Hồ sơ giải nhiệm này đã được duyệt.",
        "action_hint": "Thiết bị đã hoàn tất giải nhiệm — không cần duyệt lại.",
        "severity": "info",
        "http_status": 409,
    },
    MSG.IMM14_NO_APPROVE_PERMISSION: {
        "title": "Không đủ quyền duyệt",
        "template": "Bạn không đủ quyền duyệt hồ sơ giải nhiệm.",
        "action_hint": "Liên hệ người có quyền duyệt (Quản lý lắp đặt / Quản lý tuân thủ / Quản trị viên).",
        "severity": "warning",
        "http_status": 403,
    },
    # ── P1-E4 — Thanh lý, tiêu hủy + bức xạ ─────────────────────────────────
    MSG.IMM14_DISPOSAL_TYPE_INVALID: {
        "title": "Hình thức xử lý không hợp lệ",
        "template": "Hình thức xử lý \"{value}\" không thuộc NĐ 186/2025 (Thanh lý, Tiêu hủy, Bán, Điều chuyển, Chuyển giao nguồn bức xạ).",
        "action_hint": "Chọn lại hình thức xử lý. Tặng cho đơn vị khác dùng Điều chuyển; đổi cũ lấy mới dùng Bán.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_STEP_FIELDS_REQUIRED: {
        "title": "Thiếu thông tin cho bước này",
        "template": "Bước \"{state}\" cần: {missing}. Căn cứ: {legal}.",
        "action_hint": "Nhập đủ các trường còn thiếu rồi thực hiện lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_DECISION_FIELDS_REQUIRED: {
        "title": "Thiếu thông tin quyết định",
        "template": "Chưa đủ thông tin quyết định xử lý tài sản ({missing}) — NĐ 186/2025 Đ29.",
        "action_hint": "Nhập số quyết định, ngày quyết định, tải tệp quyết định và chọn kết quả.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_REPAIR_RATIO_TOO_LOW: {
        "title": "Chưa đủ căn cứ thanh lý do hư hỏng",
        "template": "Chi phí sửa ước tính bằng {ratio}% nguyên giá, không vượt {threshold}% — chưa đủ căn cứ thanh lý theo NĐ 186/2025 Đ28.",
        "action_hint": "Cân nhắc tiếp tục sửa chữa, hoặc chọn căn cứ thanh lý khác.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_REPAIR_BASE_MISSING: {
        "title": "Thiếu nguyên giá để tính tỷ lệ",
        "template": "Thiết bị chưa có nguyên giá và chưa nhập giá thiết bị mới tương đương — không tính được tỷ lệ chi phí sửa (NĐ 186/2025 Đ28).",
        "action_hint": "Nhập giá thiết bị mới tương đương rồi lưu lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_USEFUL_LIFE_NOT_REACHED: {
        "title": "Chưa hết thời gian sử dụng theo chế độ",
        "template": "Thiết bị mới dùng {years} năm, chưa đủ {useful_life} năm theo chế độ (TT 141/2025/TT-BTC Phụ lục 1).",
        "action_hint": "Ghi rõ lý do đề nghị thanh lý trước hạn vào ô giải trình căn cứ.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_AUTHORITY_RULE_MISSING: {
        "title": "Chưa khai báo phân cấp thẩm quyền",
        "template": "Chưa khai báo phân cấp thẩm quyền cho hình thức {disposal_type}, giá trị {value} (NĐ 186/2025 Đ28–Đ33).",
        "action_hint": "Nhờ quản trị dữ liệu nền thêm dòng phân cấp vào Hồ sơ bệnh viện theo quyết định của cơ quan chủ quản.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_RADIATION_NOT_CLEARED: {
        "title": "Chưa xử lý nguồn bức xạ",
        "template": "Thiết bị bức xạ chưa được xử lý nguồn và chưa thông báo cơ quan quản lý an toàn bức xạ — không được bán hoặc phá dỡ (Luật Năng lượng nguyên tử 94/2025/QH15, NĐ 332/2025).",
        "action_hint": "Hoàn tất xử lý nguồn hoặc tải văn bản thông báo cơ quan quản lý trước.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_RADIATION_OFFICER_ONLY: {
        "title": "Cần người phụ trách an toàn bức xạ",
        "template": "Chỉ người phụ trách an toàn bức xạ được xác nhận bước này (Luật Năng lượng nguyên tử 94/2025/QH15).",
        "action_hint": "Chuyển hồ sơ cho người phụ trách an toàn bức xạ xác nhận.",
        "severity": "warning",
        "http_status": 403,
    },
    MSG.IMM14_DECONTAMINATION_REQUIRED: {
        "title": "Chưa khử nhiễm thiết bị",
        "template": "Thiết bị phải được khử nhiễm trước khi xử lý (WHO Decommissioning medical devices §4).",
        "action_hint": "Khử nhiễm thiết bị, ghi chú cách thực hiện rồi tích xác nhận.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_CANCEL_NOT_ALLOWED_AFTER_EXECUTION: {
        "title": "Không thể huỷ hồ sơ",
        "template": "Hồ sơ {name} đã qua bước thực hiện xử lý — không được huỷ (NĐ 186/2025 Đ29).",
        "action_hint": "Nếu có sai sót, sửa đổi hồ sơ (amend) thay vì huỷ.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM14_CANCEL_REASON_REQUIRED: {
        "title": "Thiếu lý do",
        "template": "Vui lòng nhập lý do rút hoặc huỷ hồ sơ (ít nhất {min} ký tự).",
        "action_hint": "Nhập lý do rồi thực hiện lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_REVOCATION_REQUIRED: {
        "title": "Thiếu văn bản thu hồi quyết định",
        "template": "Hồ sơ đã có quyết định chấp thuận — huỷ cần văn bản thu hồi quyết định của cấp có thẩm quyền.",
        "action_hint": "Tải văn bản thu hồi quyết định rồi huỷ lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_DELETE_DECIDED: {
        "title": "Không thể xoá hồ sơ",
        "template": "Hồ sơ {name} đã có quyết định hoặc đã rời bước nháp — không được xoá, chỉ được rút hoặc huỷ có lý do.",
        "action_hint": "Dùng chức năng rút hoặc huỷ hồ sơ.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM14_OPEN_RECALL_ACTION: {
        "title": "Thiết bị đang trong đợt thu hồi",
        "template": "Thiết bị còn thao tác thu hồi chưa đóng ({recall}) — phải xử lý theo thông báo thu hồi trước khi xử lý tài sản (BR-10-14).",
        "action_hint": "Đóng thao tác thu hồi của thiết bị rồi xác nhận thực hiện.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM14_TRANSFER_REF_INVALID: {
        "title": "Phiếu điều chuyển không hợp lệ",
        "template": "Phiếu điều chuyển {ref} không phải phiếu điều chuyển ra ngoài của thiết bị {asset} (NĐ 186/2025 Đ20–Đ21).",
        "action_hint": "Chọn phiếu điều chuyển ra ngoài đúng thiết bị.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_INVALID_ACTION: {
        "title": "Thao tác không hợp lệ",
        "template": "Không thể thực hiện \"{action}\" với hồ sơ xử lý ở trạng thái hiện tại.",
        "action_hint": "Tải lại hồ sơ để xem các thao tác được phép.",
        "severity": "error",
        "http_status": 409,
    },
    MSG.IMM14_FORBIDDEN: {
        "title": "Không đủ quyền",
        "template": "Bạn không có quyền với hồ sơ xử lý tài sản này.",
        "action_hint": "Liên hệ trưởng phòng Vật tư - TTBYT nếu cần quyền.",
        "severity": "warning",
        "http_status": 403,
    },
    MSG.IMM14_NOT_EDITABLE: {
        "title": "Hồ sơ đã chốt",
        "template": "Hồ sơ {name} ở trạng thái \"{state}\" — không sửa được trường {field}.",
        "action_hint": "Chỉ sửa các trường của bước hiện tại.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM14_DOSSIER_EMPTY: {
        "title": "Không có hồ sơ trong bộ",
        "template": "Không có hồ sơ xử lý nào thuộc bộ hồ sơ {dossier_no}.",
        "action_hint": "Kiểm tra lại số hồ sơ gom.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM14_DOSSIER_MIXED_STATE: {
        "title": "Bộ hồ sơ lệch trạng thái",
        "template": "Các hồ sơ trong bộ {dossier_no} không cùng trạng thái — không thể xử lý đồng loạt.",
        "action_hint": "Đưa các hồ sơ về cùng bước rồi thực hiện lại.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM14_PRINT_TEMPLATE_INVALID: {
        "title": "Mẫu in không hợp lệ",
        "template": "Mẫu in \"{template}\" không áp dụng cho hồ sơ này.",
        "action_hint": "Chọn mẫu 01/TSC-XLTS (bộ hồ sơ tài sản công), 02/TSC-BBGN hoặc báo cáo ngừng sử dụng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_CONTRACT_REF_DOCTYPE_INVALID: {
        "title": "Loại chứng từ không hợp lệ",
        "template": "«{doctype}» không dùng làm gói thầu / hợp đồng liên quan (BR-14-32).",
        "action_hint": "Chọn đơn mua hàng (AC Purchase) hoặc quyết định mua sắm (IMM Procurement Decision).",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_PARTS_RECEIPT_NOT_READY: {
        "title": "Chưa lập được phiếu nhập kho",
        "template": "Hồ sơ {name} chưa thực hiện xong hoặc không còn dòng phụ tùng «Nhập kho dùng tiếp» chưa có phiếu nhập (BR-14-16).",
        "action_hint": "Phiếu nhập chỉ lập sau bước thực hiện, cho dòng có mã phụ tùng và số lượng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_RECEIPT_WAREHOUSE_INVALID: {
        "title": "Kho nhận không hợp lệ",
        "template": "Kho {warehouse} không phải kho đang hoạt động được chọn cho hồ sơ {name}.",
        "action_hint": "Chọn một kho đang hoạt động của khoa trong danh sách.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_DECISION_OVERDUE: {
        "title": "Quá hạn quyết định xử lý",
        "template": "Hồ sơ {name} ({asset}) đã quá hạn quyết định {due} (20 ngày làm việc — NĐ 186/2025 Đ29).",
        "action_hint": "Đôn đốc cấp có thẩm quyền ra quyết định.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.IMM14_EXECUTION_OVERDUE: {
        "title": "Quá hạn thực hiện xử lý",
        "template": "Hồ sơ {name} ({asset}) đã quá hạn thực hiện xử lý {due} (30 ngày — NĐ 186/2025 Đ29).",
        "action_hint": "Hoàn tất xử lý và cập nhật hồ sơ.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.IMM14_WRITEOFF_OVERDUE: {
        "title": "Quá hạn ghi giảm tài sản",
        "template": "Hồ sơ {name} ({asset}) đã quá hạn ghi giảm {due} (30 ngày — NĐ 186/2025 Đ29).",
        "action_hint": "Ghi giảm tài sản trên sổ kế toán.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.IMM14_RADIATION_CLEARANCE_REQUESTED: {
        "title": "Cần xác nhận an toàn bức xạ",
        "template": "Hồ sơ {name} ({asset}) chờ xác nhận an toàn bức xạ.",
        "action_hint": "Kiểm tra việc xử lý nguồn và xác nhận trên hồ sơ.",
        "severity": "info",
        "http_status": 200,
    },
    MSG.IMM14_WRITEOFF_REQUESTED: {
        "title": "Cần ghi giảm tài sản",
        "template": "Hồ sơ {name} ({asset}) đã thực hiện xử lý — chờ ghi giảm.",
        "action_hint": "Ghi giảm tài sản trong 30 ngày.",
        "severity": "info",
        "http_status": 200,
    },
    MSG.IMM14_MONTHLY_CANDIDATES: {
        "title": "Gợi ý lập hồ sơ xử lý",
        "template": "Có {count} thiết bị nên xem xét lập hồ sơ xử lý (hết thời gian sử dụng hoặc ngừng sử dụng kéo dài).",
        "action_hint": "Mở danh sách gợi ý để lập hồ sơ.",
        "severity": "info",
        "http_status": 200,
    },
    # ── IMM-00 Cấu hình — hồ sơ bệnh viện & bảng cấu hình pháp lý (P1 Đợt 0) ──
    MSG.IMM00_HOSPITAL_PROFILE_INCOMPLETE: {
        "title": "Chưa khai báo hồ sơ bệnh viện",
        "template": "Chức năng này cần hồ sơ bệnh viện (loại hình sở hữu, chế độ kế toán, "
                    "cơ quan chủ quản) để áp đúng quy định pháp lý.",
        "action_hint": "Nhờ quản trị dữ liệu nền khai báo đủ Hồ sơ bệnh viện rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM00_REPORT_DEADLINE_INVALID: {
        "title": "Hạn nộp báo cáo không hợp lệ",
        "template": "Dòng hạn nộp \"{report}\": {detail}",
        "action_hint": "Sửa ngày/tháng hạn nộp rồi lưu lại hồ sơ.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM00_REPORT_DEADLINE_DUPLICATE: {
        "title": "Trùng hạn nộp báo cáo",
        "template": "Báo cáo \"{report}\" kỳ {frequency} đã có một dòng hạn nộp.",
        "action_hint": "Giữ một dòng cho mỗi báo cáo và kỳ nộp.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM00_REPORT_DEADLINE_REMINDER: {
        "title": "Sắp đến hạn nộp báo cáo",
        "template": "Báo cáo \"{report}\" ({code}) phải nộp trước ngày {due_date} — còn {days} ngày.",
        "action_hint": "Mở báo cáo, kiểm tra số liệu và lập hồ sơ nộp.",
        "severity": "info",
        "http_status": 200,
    },
    MSG.IMM00_HOSPITAL_PROFILE_COMPANY_NOT_FOUND: {
        "title": "Không tìm thấy công ty kế toán",
        "template": "Công ty \"{company}\" chưa có trong phân hệ kế toán ERPNext.",
        "action_hint": "Nhập đúng tên Company trong ERPNext, hoặc để trống nếu chưa nối kế toán.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM00_LEGAL_CONFIG_NOT_FOUND: {
        "title": "Chưa có cấu hình pháp lý hiệu lực",
        "template": "Chưa có dòng \"{doctype}\" nào có hiệu lực vào ngày {on_date}.",
        "action_hint": "Nhờ quản trị bổ sung cấu hình theo văn bản pháp lý đang áp dụng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM00_LEGAL_CONFIG_REFERENCE_REQUIRED: {
        "title": "Thiếu căn cứ pháp lý",
        "template": "Mỗi dòng cấu hình pháp lý phải ghi văn bản và điều khoản làm căn cứ.",
        "action_hint": "Điền \"Căn cứ pháp lý\" (ví dụ: TT 57/2025/TT-BYT, Điều 4).",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM00_LEGAL_CONFIG_EFFECTIVE_FROM_REQUIRED: {
        "title": "Thiếu ngày hiệu lực",
        "template": "Dòng cấu hình pháp lý chưa có ngày bắt đầu hiệu lực.",
        "action_hint": "Điền \"Hiệu lực từ\" theo ngày văn bản có hiệu lực.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM00_LEGAL_CONFIG_RANGE_INVALID: {
        "title": "Khoảng hiệu lực không hợp lệ",
        "template": "Ngày hết hiệu lực {effective_to} đứng trước ngày bắt đầu {effective_from}.",
        "action_hint": "Sửa \"Hiệu lực đến\" bằng hoặc sau \"Hiệu lực từ\", hoặc để trống nếu còn hiệu lực.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM00_LEGAL_CONFIG_OVERLAP: {
        "title": "Trùng khoảng hiệu lực",
        "template": "Khoảng hiệu lực trùng với dòng {other} cùng loại.",
        "action_hint": "Đặt \"Hiệu lực đến\" cho dòng cũ trước ngày dòng mới bắt đầu.",
        "severity": "warning",
        "http_status": 422,
    },
    # ── IMM-11 Kiểm định (P1-E2) ─────────────────────────────────────────────
    MSG.IMM11_INSP_NOT_FOUND: {
        "title": "Không tìm thấy phiếu kiểm định",
        "template": "Không tìm thấy phiếu kiểm định {name}.",
        "action_hint": "Kiểm tra lại mã phiếu hoặc tải lại danh sách.",
        "severity": "error",
        "http_status": 404,
    },
    MSG.IMM11_INSP_FORBIDDEN: {
        "title": "Không có quyền xem phiếu kiểm định",
        "template": "Bạn không có quyền xem phiếu kiểm định này.",
        "action_hint": "Liên hệ phòng Vật tư - TTBYT nếu cần xem hồ sơ kiểm định.",
        "severity": "error",
        "http_status": 403,
    },
    MSG.IMM11_INSP_NOT_APPLICABLE: {
        "title": "Thiết bị không thuộc danh mục phải kiểm định",
        "template": "Thiết bị {asset} không thuộc danh mục phải kiểm định đang có hiệu lực.",
        "action_hint": "Kiểm tra \"Loại thiết bị phải kiểm định\" trên model của thiết bị.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM11_INSP_CERT_REQUIRED: {
        "title": "Thiếu giấy chứng nhận kiểm định",
        "template": "Kết quả Đạt phải có số giấy chứng nhận và file giấy chứng nhận kiểm định.",
        "action_hint": "Nhập số giấy chứng nhận và tải lên file giấy chứng nhận trước khi xác nhận.",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_VALID_UNTIL_REQUIRED: {
        "title": "Thiếu hạn kiểm định",
        "template": "Kết quả Đạt phải có ngày hết hạn kiểm định (theo giấy chứng nhận).",
        "action_hint": "Nhập \"Hạn kiểm định\" đúng ngày ghi trên giấy chứng nhận.",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_VALID_UNTIL_INVALID: {
        "title": "Hạn kiểm định không hợp lệ",
        "template": "Hạn kiểm định {valid_until} phải sau ngày kiểm định {inspection_date}.",
        "action_hint": "Sửa \"Hạn kiểm định\" theo giấy chứng nhận.",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_REPAIR_REQUIRED: {
        "title": "Thiếu phiếu sửa chữa",
        "template": "Kiểm định sau sửa chữa phải liên kết phiếu sửa chữa.",
        "action_hint": "Chọn phiếu sửa chữa liên quan.",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_CANCEL_NEWER_EXISTS: {
        "title": "Không thể huỷ kết quả kiểm định",
        "template": "Không thể huỷ: thiết bị đã có kết quả kiểm định mới hơn ({newer}).",
        "action_hint": "Chỉ huỷ được kết quả kiểm định mới nhất của thiết bị.",
        "severity": "error",
        "http_status": 409,
    },
    MSG.IMM11_INSP_SELF_APPROVAL: {
        "title": "Không được tự xác nhận",
        "template": "Người nhập kết quả không được tự xác nhận.",
        "action_hint": "Nhờ Trưởng phòng VT-TTBYT khác xác nhận kết quả.",
        "severity": "error",
        "http_status": 403,
    },
    MSG.IMM11_INSP_RSO_ONLY_RADIATION: {
        "title": "Ngoài phạm vi an toàn bức xạ",
        "template": "Cán bộ an toàn bức xạ chỉ xác nhận kiểm định thiết bị bức xạ.",
        "action_hint": "Kết quả này do Trưởng phòng VT-TTBYT xác nhận.",
        "severity": "error",
        "http_status": 403,
    },
    MSG.IMM11_INSP_DEADLINE_RULE_OVERLAP: {
        "title": "Lộ trình giao nhau",
        "template": "Các dòng lộ trình có khoảng ngày nghiệm thu giao nhau.",
        "action_hint": "Sửa \"Nghiệm thu từ/đến ngày\" để các dòng không chồng lên nhau.",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_DEADLINE_RULE_FIXED_DATE: {
        "title": "Thiếu hạn cố định",
        "template": "Dòng lộ trình loại \"Trước ngày cố định\" phải có hạn cố định (dòng {row}).",
        "action_hint": "Nhập \"Hạn cố định\" theo văn bản lộ trình.",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_MAJOR_REPAIR_LOCKED: {
        "title": "Không bỏ được đánh dấu sửa chữa lớn",
        "template": "Phiếu sửa đã hoàn tất, không bỏ được đánh dấu sửa chữa lớn.",
        "action_hint": "Thiết bị phải kiểm định sau sửa chữa trước khi dùng lại.",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_STATE_FIELDS_REQUIRED: {
        "title": "Thiếu thông tin kiểm định",
        "template": "Cần nhập {missing} trước khi chuyển sang \"{state}\".",
        "action_hint": "Bổ sung các ô được đánh dấu rồi thử lại.",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_REASON_REQUIRED: {
        "title": "Thiếu lý do",
        "template": "Phải nhập lý do (ít nhất 5 ký tự) để {action}.",
        "action_hint": "Ghi rõ lý do để lưu vào hồ sơ kiểm định.",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_DATE_IN_FUTURE: {
        "title": "Ngày kiểm định không hợp lệ",
        "template": "Ngày kiểm định {inspection_date} không được sau hôm nay.",
        "action_hint": "Nhập đúng ngày ghi trên biên bản kiểm định.",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_INVALID_ACTION: {
        "title": "Thao tác không hợp lệ",
        "template": "Không thể thực hiện \"{action}\" với phiếu kiểm định ở trạng thái hiện tại.",
        "action_hint": "Tải lại phiếu để xem các thao tác được phép.",
        "severity": "error",
        "http_status": 409,
    },
    MSG.IMM11_INSP_NOT_EDITABLE: {
        "title": "Phiếu kiểm định đã chốt",
        "template": "Phiếu kiểm định {name} đã xác nhận hoặc đã huỷ, không sửa được.",
        "action_hint": "Huỷ kết quả (nếu là bản mới nhất) rồi lập phiếu mới.",
        "severity": "error",
        "http_status": 409,
    },
    MSG.IMM11_INSP_CYCLE_INVALID: {
        "title": "Chu kỳ kiểm định không hợp lệ",
        "template": "Chu kỳ kiểm định phải là số tháng ≥ 1 và có căn cứ chu kỳ.",
        "action_hint": "Nhập chu kỳ theo quy trình kiểm định do Bộ Y tế ban hành kèm số quyết định.",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_REMINDER_DAYS_INVALID: {
        "title": "Mốc nhắc không hợp lệ",
        "template": "Mốc nhắc trước hạn phải là các số ngày dương, cách nhau bằng dấu phẩy (ví dụ 60,30,7).",
        "action_hint": "Sửa \"Mốc nhắc trước hạn\".",
        "severity": "error",
        "http_status": 422,
    },
    MSG.IMM11_INSP_REGULATION_FORBIDDEN: {
        "title": "Không có quyền sửa danh mục",
        "template": "Chỉ Trưởng phòng VT-TTBYT được sửa danh mục thiết bị phải kiểm định.",
        "action_hint": "Liên hệ Trưởng phòng VT-TTBYT.",
        "severity": "error",
        "http_status": 403,
    },
    # ── P1-E5 — tham số pháp lý chung ─────────────────────────────────────────
    MSG.CFG_LEGAL_PARAM_MISSING: {
        "title": "Thiếu tham số pháp lý",
        "template": "Chưa có tham số pháp lý \"{code}\" còn hiệu lực vào ngày {on_date}.",
        "action_hint": "Nhờ quản trị khai báo tham số này trong danh mục Tham số pháp lý.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.CFG_LEGAL_PARAM_INVALID: {
        "title": "Giá trị tham số không hợp lệ",
        "template": "Tham số \"{code}\" có giá trị \"{value}\" không đúng kiểu {value_type}.",
        "action_hint": "Sửa giá trị: số, phần trăm, ngày (YYYY-MM-DD) hoặc các số cách nhau bằng dấu phẩy.",
        "severity": "warning",
        "http_status": 422,
    },
    # ── P1-E5 — định mức TT 10/2026/TT-BYT (IMM-01) ──────────────────────────
    MSG.IMM01_NORM_MISSING: {
        "title": "Chưa có định mức",
        "template": "Chưa có tiêu chuẩn định mức cho chủng loại này theo TT 10/2026 "
                    "(chủng loại: {equipment_type}).",
        "action_hint": "Đề nghị phòng Vật tư - Thiết bị y tế bổ sung định mức trước khi lập đề xuất.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM01_NORM_MISSING_WARNING: {
        "title": "Chưa có định mức",
        "template": "Chưa có tiêu chuẩn định mức cho chủng loại này theo TT 10/2026 "
                    "(chủng loại: {equipment_type}). Bệnh viện không bắt buộc kiểm tra định mức "
                    "nên đề xuất vẫn được lưu.",
        "action_hint": "Có thể nhập định mức nội bộ để theo dõi.",
        "severity": "info",
        "http_status": 200,
    },
    MSG.IMM01_NORM_EXCEEDED: {
        "title": "Vượt tiêu chuẩn định mức",
        "template": "Vượt tiêu chuẩn định mức (TT 10/2026/TT-BYT Đ5: định mức là mức tối đa). "
                    "Cần lý do và quyết định điều chỉnh định mức để duyệt. "
                    "Định mức {norm_max_qty}, hiện có {current_qty}, đang mua {in_procurement_qty}, "
                    "đề xuất {quantity}.",
        "action_hint": "Nhập \"Lý do vượt định mức\" và đính kèm \"Quyết định điều chỉnh định mức\".",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM01_NORM_EXCEEDED_WARNING: {
        "title": "Vượt định mức",
        "template": "Đề xuất vượt tiêu chuẩn định mức (TT 10/2026/TT-BYT Đ5: định mức là mức tối đa). "
                    "Định mức {norm_max_qty}, hiện có {current_qty}, đang mua {in_procurement_qty}, "
                    "đề xuất {quantity}.",
        "action_hint": "Bổ sung lý do vượt và quyết định điều chỉnh định mức trước bước duyệt cuối.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.IMM01_NORM_OVERLAP: {
        "title": "Trùng dòng định mức",
        "template": "Chủng loại {equipment_type} ({scope}) có hơn một dòng định mức còn hiệu lực "
                    "trong cùng khoảng thời gian (quyết định {decision_no}).",
        "action_hint": "Gộp thành một dòng cho mỗi chủng loại và khoa phòng.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM01_NORM_DECISION_REQUIRED: {
        "title": "Thiếu quyết định ban hành",
        "template": "Chỉ ban hành định mức khi có đủ số quyết định, ngày quyết định và tệp quyết định "
                    "đã ký (thiếu: {missing}).",
        "action_hint": "Bổ sung thông tin quyết định rồi bấm Ban hành lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM01_NORM_PUBLICATION_REQUIRED: {
        "title": "Thiếu thông tin công khai",
        "template": "Định mức phải công khai theo TT 10/2026/TT-BYT Điều 9: cần ngày công khai và "
                    "nơi công khai (thiếu: {missing}).",
        "action_hint": "Nhập ngày và đường dẫn nơi công khai rồi bấm Công khai lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM01_NORM_LINES_REQUIRED: {
        "title": "Chưa có dòng định mức",
        "template": "Quyết định định mức phải có ít nhất một dòng chủng loại.",
        "action_hint": "Thêm dòng chủng loại, khoa phòng và số lượng tối đa.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM01_NORM_LINES_TOO_MANY: {
        "title": "Quá nhiều dòng định mức",
        "template": "Một lần lưu nhận tối đa {limit} dòng định mức (đang gửi {count}).",
        "action_hint": "Chia quyết định thành nhiều lần nhập.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM01_NORM_LINE_QTY_INVALID: {
        "title": "Số lượng tối đa không hợp lệ",
        "template": "Dòng {idx}: số lượng tối đa phải lớn hơn 0.",
        "action_hint": "Sửa số lượng tối đa của dòng này.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM01_NORM_VALIDITY_INVALID: {
        "title": "Khoảng hiệu lực không hợp lệ",
        "template": "Ngày hết hiệu lực {valid_to} đứng trước ngày bắt đầu {valid_from}.",
        "action_hint": "Sửa \"Hiệu lực đến\" bằng hoặc sau \"Hiệu lực từ\".",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM01_NORM_NOT_EDITABLE: {
        "title": "Định mức đã ban hành",
        "template": "Định mức {name} đã ban hành, không sửa trực tiếp được.",
        "action_hint": "Lập bản sửa đổi hoặc quyết định định mức mới.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM01_NORM_NOT_FOUND: {
        "title": "Không tìm thấy định mức",
        "template": "Không tìm thấy quyết định định mức {name}.",
        "action_hint": "Kiểm tra lại mã hoặc tải lại danh sách.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.IMM01_NORM_ACTION_INVALID: {
        "title": "Thao tác không hợp lệ",
        "template": "Không thể \"{action}\" định mức đang ở trạng thái {state}.",
        "action_hint": "Tải lại trang để thấy các thao tác còn được phép.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM01_EQUIPMENT_TYPE_REQUIRED: {
        "title": "Chưa xác định chủng loại",
        "template": "Đề xuất chưa xác định được chủng loại định mức. Chọn chủng loại khi đề xuất theo "
                    "nhóm thiết bị chưa có model.",
        "action_hint": "Chọn \"Chủng loại định mức\" trên phiếu đề xuất.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM01_EQUIPMENT_TYPE_CYCLE: {
        "title": "Nhóm cha không hợp lệ",
        "template": "Chủng loại {type_code} không thể có nhóm cha là chính nó hoặc nhóm con của nó.",
        "action_hint": "Chọn nhóm cha khác.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM01_EQUIPMENT_TYPE_NOT_FOUND: {
        "title": "Không tìm thấy chủng loại",
        "template": "Không tìm thấy chủng loại thiết bị {name}.",
        "action_hint": "Kiểm tra lại mã chủng loại.",
        "severity": "warning",
        "http_status": 404,
    },
    # ── P1-E5 / P1-E6b — đối chiếu khi khoá đặc tả (IMM-02) ──────────────────
    MSG.IMM02_NORM_EXCEEDED: {
        "title": "Vượt định mức khi khoá đặc tả",
        "template": "Không khoá được đặc tả: số lượng nay vượt tiêu chuẩn định mức (TT 10/2026/TT-BYT "
                    "Đ5: định mức là mức tối đa) mà đề xuất {needs_request} chưa có lý do vượt và quyết "
                    "định điều chỉnh. Định mức {norm_max_qty}, hiện có {current_qty}, đang mua "
                    "{in_procurement_qty}, đặc tả {quantity}.",
        "action_hint": "Bổ sung lý do và quyết định điều chỉnh định mức trên đề xuất nguồn, hoặc giảm số lượng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM02_QTY_OVER_NR: {
        "title": "Số lượng vượt đề xuất",
        "template": "Số lượng đặc tả ({quantity}) lớn hơn số lượng của đề xuất nguồn {needs_request} "
                    "({nr_quantity}).",
        "action_hint": "Giảm số lượng đặc tả hoặc lập đề xuất bổ sung.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM02_PRICE_OVER_NORM_ACK: {
        "title": "Giá vượt đơn giá tối đa",
        "template": "Giá ước tính theo khảo sát thị trường ({benchmark_median_price}) cao hơn đơn giá "
                    "tối đa của định mức ({max_unit_price}).",
        "action_hint": "Đánh dấu \"Đã xem xét giá vượt đơn giá tối đa\" rồi khoá lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM02_PLACEMENT_TERMS_MISSING: {
        "title": "Thiếu điều kiện đặt máy",
        "template": "Hình thức \"{contract_model}\" cần đủ yêu cầu nhóm \"Điều kiện đặt máy\" trước "
                    "khi khoá đặc tả. Còn thiếu: {missing}.",
        "action_hint": "Thêm các yêu cầu còn thiếu vào bảng yêu cầu kỹ thuật, nhóm Điều kiện đặt máy.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM02_PLACEMENT_TERM_TOO_LONG: {
        "title": "Thời hạn hợp đồng quá dài",
        "template": "Thời hạn hợp đồng theo khối lượng dịch vụ ({years} năm) vượt mức tối đa "
                    "{max_years} năm (Luật Đấu thầu 60/2026/QH16 Đ35).",
        "action_hint": "Sửa thời hạn trong yêu cầu \"Thời hạn hợp đồng\".",
        "severity": "warning",
        "http_status": 422,
    },
    # ── P1-E6b — thiết bị đặt, mượn, thuê ──────────────────────────────────
    MSG.IMM03_PEA_NOT_FOUND: {
        "title": "Không tìm thấy hợp đồng",
        "template": "Không tìm thấy hợp đồng đặt, mượn thiết bị {name}.",
        "action_hint": "Kiểm tra lại mã hợp đồng hoặc tải lại danh sách.",
        "severity": "error",
        "http_status": 404,
    },
    MSG.IMM03_PEA_TERM_EXCEEDED: {
        "title": "Thời hạn hợp đồng vượt mức cho phép",
        "template": "Luật Đấu thầu 60/2026/QH16 Đ35: hợp đồng theo khối lượng dịch vụ tối đa {max_years} năm. Hợp đồng này kéo dài {years} năm.",
        "action_hint": "Rút ngắn thời hạn hoặc sửa ngày kết thúc để không vượt {max_years} năm.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_TERM_REASON_REQUIRED: {
        "title": "Thiếu lý do ký trước ngày Luật có hiệu lực",
        "template": "Hợp đồng theo khối lượng dịch vụ ký ngày {sign_date}, trước ngày Luật Đấu thầu 60/2026/QH16 có hiệu lực ({effective}). Cần ghi lý do.",
        "action_hint": "Nhập lý do vào ô \"Lý do ký trước khi Luật 60/2026 có hiệu lực\".",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_JV_FILE_REQUIRED: {
        "title": "Thiếu đề án liên doanh, liên kết",
        "template": "Hợp đồng liên doanh, liên kết cần đề án được duyệt trước khi duyệt hợp đồng (NĐ 186/2025/NĐ-CP Đ55).",
        "action_hint": "Đính kèm đề án liên doanh, liên kết đã được phê duyệt.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_DATES_INVALID: {
        "title": "Ngày hợp đồng không hợp lệ",
        "template": "Ngày kết thúc ({end_date}) phải sau hoặc bằng ngày bắt đầu ({start_date}).",
        "action_hint": "Sửa lại ngày bắt đầu hoặc ngày kết thúc.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_UOM_REQUIRED: {
        "title": "Thiếu đơn vị khối lượng",
        "template": "Đã nhập khối lượng cam kết nhưng chưa chọn đơn vị khối lượng.",
        "action_hint": "Chọn đơn vị khối lượng, ví dụ số xét nghiệm hoặc số ca.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_SUBMIT_INCOMPLETE: {
        "title": "Hợp đồng chưa đủ thông tin để duyệt",
        "template": "Hợp đồng cần ít nhất một thiết bị và tệp hợp đồng trước khi duyệt. Còn thiếu: {missing}.",
        "action_hint": "Bổ sung các mục còn thiếu rồi gửi duyệt lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_ASSET_IN_OTHER_AGREEMENT: {
        "title": "Thiết bị đã thuộc hợp đồng khác",
        "template": "Thiết bị {asset} đang thuộc hợp đồng {other} còn hiệu lực. Một thiết bị chỉ thuộc một hợp đồng đặt, mượn.",
        "action_hint": "Trả thiết bị hoặc kết thúc hợp đồng {other} trước khi gắn vào hợp đồng mới.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM03_PEA_ASSET_NOT_ATTACHABLE: {
        "title": "Không gắn được thiết bị",
        "template": "Không gắn được thiết bị {asset}: {reason}.",
        "action_hint": "Chọn thiết bị khác hoặc kiểm tra trạng thái thiết bị.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM03_PEA_NOT_ATTACHABLE: {
        "title": "Hợp đồng không nhận thêm thiết bị",
        "template": "Hợp đồng {name} đang ở trạng thái {state}, không gắn thêm thiết bị được.",
        "action_hint": "Chỉ gắn thiết bị vào hợp đồng đang soạn hoặc còn hiệu lực.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM03_TT57_LICENCE_MISSING: {
        "title": "Chưa có giấy phép lưu hành của hàng trúng thầu",
        "template": "Đơn hàng {purchase} thuộc gói phân nhóm theo TT 57/2025 nhưng chưa khai giấy phép lưu hành nào.",
        "action_hint": "Nhập giấy phép lưu hành (cơ quan, số giấy phép, bản giấy phép) trên đơn hàng rồi nghiệm thu lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_TT57_GROUP_NOT_MET: {
        "title": "Hàng trúng thầu chưa đáp ứng điều kiện nhóm",
        "template": "Đơn hàng {purchase}: giấy phép lưu hành chưa đáp ứng điều kiện {group} theo TT 57/2025.",
        "action_hint": "Bổ sung giấy phép phù hợp hoặc nhập xác nhận của tổ thẩm định trên đơn hàng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_ACTION_INVALID: {
        "title": "Thao tác không hợp lệ",
        "template": "Không thực hiện được \"{action}\" khi hợp đồng đang ở trạng thái {state}.",
        "action_hint": "Tải lại trang để xem các thao tác được phép.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_OPEN_ASSETS: {
        "title": "Còn thiết bị đang sử dụng",
        "template": "Hợp đồng {name} còn {count} thiết bị đang sử dụng. Chỉ chấm dứt hoặc đóng hợp đồng khi mọi thiết bị đã trả hoặc đã chuyển giao.",
        "action_hint": "Lập phiếu trả lại (Asset Transfer loại Return) cho các thiết bị còn lại.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM03_PEA_TERMINATION_REASON_REQUIRED: {
        "title": "Thiếu lý do chấm dứt",
        "template": "Chấm dứt hợp đồng trước hạn cần ghi lý do.",
        "action_hint": "Nhập lý do chấm dứt rồi thực hiện lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_HANDOVER_REQUIRED: {
        "title": "Thiếu thông tin chuyển giao",
        "template": "Chuyển giao thiết bị cho bệnh viện cần ngày biên bản, tệp biên bản và giá trị của từng thiết bị. Còn thiếu: {missing}.",
        "action_hint": "Bổ sung thông tin biên bản chuyển giao.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_ACCOUNTANT_CONFIRM_REQUIRED: {
        "title": "Cần kế toán xác nhận",
        "template": "Chuyển giao cho bệnh viện làm tăng tài sản nên cần người giữ vai trò kế toán tài sản xác nhận.",
        "action_hint": "Nhờ kế toán tài sản xác nhận chuyển giao.",
        "severity": "warning",
        "http_status": 403,
    },
    MSG.IMM03_PEA_HANDOVER_VALUE_MISMATCH: {
        "title": "Giá trị khác với kế toán đã xác nhận",
        "template": "Giá trị chuyển giao của thiết bị {asset} khác với giá trị kế toán tài sản đã xác nhận.",
        "action_hint": "Dùng đúng giá trị kế toán đã xác nhận, hoặc nhờ kế toán xác nhận lại.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM03_PEA_HANDOVER_SELF_CONFIRM: {
        "title": "Không tự xác nhận rồi tự chuyển giao",
        "template": "Người xác nhận giá trị (kế toán) và người thực hiện chuyển giao phải là hai người khác nhau.",
        "action_hint": "Nhờ người quản lý mua sắm khác thực hiện chuyển giao.",
        "severity": "warning",
        "http_status": 403,
    },
    MSG.IMM03_PEA_PERIOD_INVALID: {
        "title": "Kỳ khối lượng không hợp lệ",
        "template": "Kỳ \"{period}\" không đúng dạng năm-tháng (YYYY-MM).",
        "action_hint": "Nhập kỳ theo dạng 2027-01.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_VOLUME_INVALID: {
        "title": "Khối lượng không hợp lệ",
        "template": "Khối lượng đã dùng phải lớn hơn hoặc bằng 0.",
        "action_hint": "Nhập lại khối lượng đã dùng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM03_PEA_COMMISSIONING_AGREEMENT_REQUIRED: {
        "title": "Thiếu hợp đồng đặt, mượn",
        "template": "Thiết bị của bên thứ ba phải gắn với một hợp đồng đặt, mượn khi nghiệm thu.",
        "action_hint": "Chọn hợp đồng đặt, mượn ở mục Chủ sở hữu thiết bị.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM14_THIRD_PARTY_NO_DISPOSAL: {
        "title": "Không thanh lý thiết bị của bên thứ ba",
        "template": "Thiết bị thuộc sở hữu bên thứ ba theo hợp đồng {contract_no}: chỉ được trả lại (Asset Transfer loại Return), không thanh lý.",
        "action_hint": "Lập phiếu trả lại thiết bị cho chủ sở hữu.",
        "severity": "warning",
        "http_status": 422,
    },
    # ── IMM-10 thu hồi (P1-E8) ────────────────────────────────────────────────
    MSG.IMM10_RECALL_NOT_FOUND: {
        "title": "Không tìm thấy thông báo thu hồi",
        "template": "Không tìm thấy thông báo thu hồi {name}.",
        "action_hint": "Tải lại danh sách thông báo thu hồi.",
        "severity": "error",
        "http_status": 404,
    },
    MSG.IMM10_RECALL_ACTION_NOT_FOUND: {
        "title": "Không tìm thấy dòng xử lý",
        "template": "Không tìm thấy dòng xử lý thu hồi {name}.",
        "action_hint": "Tải lại chi tiết thông báo thu hồi.",
        "severity": "error",
        "http_status": 404,
    },
    MSG.IMM10_RECALL_FORBIDDEN: {
        "title": "Không có quyền thao tác thu hồi",
        "template": "Bạn không có quyền thực hiện thao tác này trên thông báo hoặc dòng xử lý thu hồi.",
        "action_hint": "Liên hệ Trưởng phòng VT-TTBYT nếu cần được phân quyền.",
        "severity": "error",
        "http_status": 403,
    },
    MSG.IMM10_RECALL_NOT_EDITABLE: {
        "title": "Không sửa được phạm vi thu hồi",
        "template": "Thông báo đang ở trạng thái \"{state}\" nên không sửa được phạm vi (model, serial, lô, ngày sản xuất, phần mềm, hành động yêu cầu).",
        "action_hint": "Muốn đổi phạm vi, Trưởng phòng trả thông báo về Nháp trước khi kích hoạt.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM10_RECALL_BAD_STATE: {
        "title": "Thông báo không ở trạng thái phù hợp",
        "template": "Thông báo {name} đang ở trạng thái \"{state}\" nên không thực hiện được thao tác này.",
        "action_hint": "Tải lại thông báo để xem trạng thái hiện tại.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM10_RECALL_INVALID_ACTION: {
        "title": "Thao tác không hợp lệ",
        "template": "Thao tác \"{action}\" không có trong quy trình thông báo thu hồi.",
        "action_hint": "Chọn một nút thao tác hiển thị trên màn chi tiết.",
        "severity": "error",
        "http_status": 400,
    },
    MSG.IMM10_RECALL_PRINT_INVALID: {
        "title": "Mẫu in không hợp lệ",
        "template": "Mẫu in \"{template}\" không thuộc thông báo thu hồi.",
        "action_hint": "Chọn «Danh sách thiết bị theo khoa» hoặc «Báo cáo kết quả thu hồi».",
        "severity": "error",
        "http_status": 400,
    },
    MSG.IMM10_RECALL_MODELS_REQUIRED: {
        "title": "Thiếu model bị ảnh hưởng",
        "template": "Thông báo thu hồi phải có ít nhất một model thiết bị bị ảnh hưởng.",
        "action_hint": "Thêm model vào mục \"Model bị ảnh hưởng\".",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_MFG_RANGE_INVALID: {
        "title": "Khoảng ngày sản xuất sai",
        "template": "Ngày sản xuất \"từ\" phải trước hoặc bằng ngày sản xuất \"đến\".",
        "action_hint": "Sửa lại khoảng ngày sản xuất.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_MATCH_REQUIRED: {
        "title": "Chưa đối chiếu thiết bị",
        "template": "Phải chạy \"Đối chiếu thiết bị\" ít nhất một lần trước khi gửi duyệt phạm vi.",
        "action_hint": "Bấm \"Đối chiếu thiết bị\" rồi gửi duyệt lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_REQUIRED_ACTION_MISSING: {
        "title": "Thiếu hành động yêu cầu",
        "template": "Chọn hành động yêu cầu (ngừng sử dụng, cách ly, khắc phục tại chỗ…) trước khi gửi duyệt.",
        "action_hint": "Chọn \"Hành động yêu cầu\" theo văn bản thu hồi.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_NO_MATCH: {
        "title": "Không có thiết bị bị ảnh hưởng",
        "template": "Thông báo chưa có thiết bị nào bị ảnh hưởng nên không kích hoạt được.",
        "action_hint": "Nếu bệnh viện không có thiết bị bị ảnh hưởng, chọn \"Không áp dụng\" và lưu bằng chứng đã kiểm tra.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_NA_HAS_MATCH: {
        "title": "Còn thiết bị bị ảnh hưởng",
        "template": "Thông báo có thiết bị bị ảnh hưởng nên không chọn \"Không áp dụng\" được.",
        "action_hint": "Kích hoạt thông báo để xử lý từng thiết bị.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_NA_EVIDENCE_REQUIRED: {
        "title": "Thiếu bằng chứng đã kiểm tra",
        "template": "Chọn \"Không áp dụng\" phải ghi bằng chứng đã kiểm tra (mô tả hoặc tệp) — NĐ 98/2021 Đ33–Đ39.",
        "action_hint": "Nhập bằng chứng đã kiểm tra rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_OPEN_ACTIONS: {
        "title": "Còn thiết bị chưa xử lý xong",
        "template": "Còn {count} thiết bị chưa xử lý xong (Chờ xử lý, Đã cách ly hoặc Đang khắc phục): {assets}. Chưa thể lập báo cáo hoặc đóng thông báo — NĐ 98/2021 Đ33–Đ39.",
        "action_hint": "Xử lý xong các thiết bị trên rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_REPORT_FILE_REQUIRED: {
        "title": "Thiếu báo cáo kết quả",
        "template": "Thông báo có hạn báo cáo nên phải đính kèm báo cáo kết quả trước khi đóng — NĐ 98/2021 Đ33–Đ39.",
        "action_hint": "Tải lên tệp báo cáo kết quả rồi đóng lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_DELETE_FORBIDDEN: {
        "title": "Không xoá được thông báo",
        "template": "Chỉ xoá được thông báo thu hồi ở trạng thái Nháp.",
        "action_hint": "Thông báo đã gửi duyệt phải đi hết quy trình (Không áp dụng hoặc Đóng).",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM10_RECALL_ACTION_DUPLICATE: {
        "title": "Thiết bị đã có trong thông báo",
        "template": "Thiết bị {asset} đã có dòng xử lý trong thông báo này.",
        "action_hint": "Mở dòng xử lý đã có để cập nhật.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM10_RECALL_ACTION_STATUS_INVALID: {
        "title": "Không chuyển được trạng thái xử lý",
        "template": "Không chuyển được dòng xử lý từ \"{from_status}\" sang \"{to_status}\".",
        "action_hint": "Dòng đã đóng không mở lại được; trạng thái chỉ đi tiếp, không lùi.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_EVIDENCE_REQUIRED: {
        "title": "Thiếu bằng chứng",
        "template": "Chuyển sang \"{status}\" phải đính kèm bằng chứng (biên bản, ảnh, phiếu dịch vụ) — NĐ 98/2021 Đ33–Đ39.",
        "action_hint": "Tải lên bằng chứng rồi lưu lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_INCIDENT_REQUIRED: {
        "title": "Thiếu báo cáo sự cố",
        "template": "Đã đánh dấu có ảnh hưởng người bệnh nên phải liên kết báo cáo sự cố — NĐ 98/2021 Đ33–Đ39.",
        "action_hint": "Chọn hoặc tạo báo cáo sự cố cho thiết bị này.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_REPAIR_REQUIRED: {
        "title": "Thiếu phiếu sửa chữa",
        "template": "Khắc phục tại chỗ phải có phiếu sửa chữa liên kết.",
        "action_hint": "Bấm \"Tạo phiếu sửa chữa\" hoặc chọn phiếu đã có.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_BLOCK_NOT_ALLOWED: {
        "title": "Không khoá tay được",
        "template": "Không khoá tay được dòng {name}: thông báo phải đang hiệu lực, dòng còn mở và chưa bị khoá.",
        "action_hint": "Hành động \"Ngừng sử dụng và trả lại\" hoặc \"Cách ly chờ khắc phục\" đã tự khoá khi kích hoạt.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM10_RECALL_REASON_REQUIRED: {
        "title": "Thiếu lý do khoá",
        "template": "Khoá tay thiết bị phải ghi lý do.",
        "action_hint": "Nhập lý do khoá rồi thử lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_ASSET_NOT_FOUND: {
        "title": "Không tìm thấy thiết bị",
        "template": "Không tìm thấy thiết bị {asset}.",
        "action_hint": "Chọn thiết bị từ danh sách.",
        "severity": "error",
        "http_status": 404,
    },
    MSG.IMM10_RECALL_ASSET_DECOMMISSIONED: {
        "title": "Thiết bị đã thanh lý",
        "template": "Thiết bị {asset} đã thanh lý nên không thêm vào thông báo thu hồi.",
        "action_hint": "Chọn thiết bị khác.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_CSV_INVALID: {
        "title": "Tệp serial không đọc được",
        "template": "Không đọc được danh sách serial từ tệp đã chọn (CSV, cột đầu là serial).",
        "action_hint": "Kiểm tra tệp CSV rồi tải lên lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_CSV_TOO_LARGE: {
        "title": "Tệp serial quá lớn",
        "template": "Tệp serial vượt giới hạn {limit_kb} KB.",
        "action_hint": "Tách tệp nhỏ hơn rồi nạp nhiều lần.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_IDENTITY_REQUIRED: {
        "title": "Thiếu dữ liệu định danh sản xuất",
        "template": "Thiết bị loại {risk_class} phải có đủ số serial, số lô, ngày sản xuất, phiên bản phần mềm khi nghiệm thu để đối chiếu thu hồi (BR-10-17, NĐ 98/2021 Đ33–Đ39). Còn thiếu: {missing}.",
        "action_hint": "Nhập các trường còn thiếu ở mục \"Định danh sản xuất\" của phiếu nghiệm thu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM10_RECALL_ACTIVATED: {
        "title": "Thiết bị của khoa bị thu hồi",
        "template": "Thông báo thu hồi {notice} \"{title}\" đã có hiệu lực. Thiết bị bị ảnh hưởng tại khoa {department}: {assets}. Việc phải làm: {required_action}. Hạn xử lý: {deadline}.",
        "action_hint": "Xác nhận cách ly hoặc bàn giao thiết bị cho phòng VT-TTBYT.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.IMM10_RECALL_ACTION_OVERDUE: {
        "title": "Dòng thu hồi quá hạn xử lý",
        "template": "Thiết bị {asset} trong thông báo thu hồi {notice} đã quá hạn xử lý (dòng {action}).",
        "action_hint": "Cập nhật trạng thái xử lý của thiết bị.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.IMM10_RECALL_REPORT_DUE: {
        "title": "Sắp đến hạn báo cáo thu hồi",
        "template": "Thông báo thu hồi {notice} \"{title}\" đến hạn báo cáo kết quả ngày {due}.",
        "action_hint": "Lập báo cáo kết quả và đính kèm trước hạn.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.IMM10_RECALL_MATCH_ON_INTAKE: {
        "title": "Thiết bị thuộc diện thu hồi",
        "template": "Thiết bị {asset} khớp thông báo thu hồi đang hiệu lực: {notices}. Hệ thống đã thêm dòng xử lý cho thiết bị này.",
        "action_hint": "Xem thông báo thu hồi trước khi đưa thiết bị vào sử dụng.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.IMM05_STK_NOT_FOUND: {
        "title": "Không tìm thấy phiên kiểm kê",
        "template": "Không tìm thấy phiên kiểm kê {name}.",
        "action_hint": "Kiểm tra lại mã phiên hoặc tải lại danh sách.",
        "severity": "error",
        "http_status": 404,
    },
    MSG.IMM05_STK_DATES_INVALID: {
        "title": "Ngày kiểm kê không hợp lệ",
        "template": "Ngày kết thúc ({end}) phải sau hoặc bằng ngày bắt đầu ({start}).",
        "action_hint": "Sửa lại ngày bắt đầu hoặc ngày kết thúc.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_STK_ACTION_INVALID: {
        "title": "Thao tác không hợp lệ",
        "template": "Không thể «{action}» khi phiên kiểm kê đang ở trạng thái {state}.",
        "action_hint": "Tải lại trang để xem các thao tác còn được phép.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM05_STK_NOT_OPEN: {
        "title": "Phiên chưa mở quét",
        "template": "Phiên kiểm kê {name} đang ở trạng thái {state}: chỉ ghi nhận kết quả khi phiên «Đang kiểm kê» (hoặc «Đang đối chiếu» với thiết bị tìm thấy sau).",
        "action_hint": "Đề nghị Trưởng ban kiểm kê bắt đầu hoặc mở lại phiên quét.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM05_STK_CODE_REQUIRED: {
        "title": "Chưa có mã thiết bị",
        "template": "Chưa quét hoặc nhập mã thiết bị.",
        "action_hint": "Quét nhãn QR hoặc nhập mã tài sản, số serial.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_STK_ASSET_OUT_OF_SCOPE: {
        "title": "Thiết bị ngoài phạm vi phiên",
        "template": "Thiết bị {asset} không có trên sổ của phiên kiểm kê {name} (khác khoa hoặc nhóm trong phạm vi).",
        "action_hint": "Nếu thiết bị thực sự đang ở đây, ghi nhận thành dòng «Thừa» kèm ảnh.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_STK_SCOPE_EMPTY: {
        "title": "Phạm vi không có thiết bị",
        "template": "Phạm vi phiên kiểm kê không có thiết bị nào trên sổ.",
        "action_hint": "Kiểm tra lại khoa phòng, nhóm tài sản trong phạm vi.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_STK_SCOPE_OVERLAP: {
        "title": "Thiết bị đang thuộc phiên kiểm kê khác",
        "template": "Các thiết bị {assets} đang thuộc một phiên kiểm kê khác chưa đóng. Mỗi thiết bị chỉ được kiểm trong một phiên đang mở.",
        "action_hint": "Đóng phiên đang mở hoặc thu hẹp phạm vi phiên này.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM05_STK_UNCHECKED_LINES: {
        "title": "Còn thiết bị chưa kiểm",
        "template": "Còn {count} thiết bị «Chưa kiểm»: {assets}. Theo TT 141/2025/TT-BTC Đ5, mọi tài sản trên sổ phải có kết quả kiểm kê trước khi lập biên bản.",
        "action_hint": "Quét tiếp, hoặc để Hội đồng chuyển các dòng chưa kiểm thành «Không tìm thấy».",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM05_STK_UNRESOLVED_LINES: {
        "title": "Còn chênh lệch chưa xử lý",
        "template": "Còn {count} dòng chênh lệch chưa có hướng xử lý: {assets}.",
        "action_hint": "Chọn hướng xử lý cho từng dòng ở thẻ «Chênh lệch» rồi đóng phiên.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM05_STK_MINUTES_REQUIRED: {
        "title": "Thiếu biên bản kiểm kê",
        "template": "Phải đính kèm biên bản kiểm kê đã ký trước khi đóng phiên.",
        "action_hint": "In biên bản, lấy chữ ký Hội đồng rồi tải tệp lên.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_STK_SURPLUS_PHOTO_REQUIRED: {
        "title": "Thiếu ảnh hoặc mô tả thiết bị thừa",
        "template": "Dòng «Thừa» bắt buộc có ảnh chụp và mô tả thiết bị (model, số serial).",
        "action_hint": "Chụp ảnh thiết bị và nhập mô tả.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_STK_RESOLUTION_INVALID: {
        "title": "Hướng xử lý không phù hợp",
        "template": "Hướng xử lý «{resolution}» không áp dụng cho chênh lệch «{discrepancy}».",
        "action_hint": "Chọn một hướng xử lý trong danh sách gợi ý của dòng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_STK_RESOLUTION_NOTE_REQUIRED: {
        "title": "Thiếu ghi chú xử lý",
        "template": "Hướng xử lý «{resolution}» cần ghi chú giải trình.",
        "action_hint": "Nhập ghi chú rồi lưu lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_STK_CONDITION_STATUS_INVALID: {
        "title": "Không đổi được trạng thái tài sản",
        "template": "Không chuyển tài sản {asset} từ «{from_status}» sang «{to_status}»: {reason}.",
        "action_hint": "Xử lý phiếu đang mở của tài sản (sửa chữa, bảo trì, hiệu chuẩn, khoá ngừng sử dụng) rồi chọn lại hướng xử lý.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_STK_SURPLUS_CATEGORY_REQUIRED: {
        "title": "Thiếu nhóm tài sản",
        "template": "Ghi tăng thiết bị thừa cần nhóm tài sản và tên thiết bị.",
        "action_hint": "Chọn nhóm tài sản, nhập tên thiết bị.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_STK_LINE_NOT_FOUND: {
        "title": "Không tìm thấy dòng kiểm kê",
        "template": "Không tìm thấy dòng kiểm kê {name}.",
        "action_hint": "Tải lại danh sách dòng kiểm kê.",
        "severity": "error",
        "http_status": 404,
    },
    MSG.IMM05_STK_TRANSFER_WARNING: {
        "title": "Thiết bị đang được kiểm kê",
        "template": "Thiết bị {asset} đang thuộc phiên kiểm kê {stocktakes} chưa đóng. Điều chuyển lúc này có thể làm lệch kết quả kiểm kê.",
        "action_hint": "Báo Ban kiểm kê để cập nhật khoa thực tế của thiết bị.",
        "severity": "info",
        "http_status": 200,
    },
    MSG.IMM05_STK_ADJUSTMENT_NOT_APPLICABLE: {
        "title": "Không cần duyệt điều chỉnh",
        "template": "Dòng {name} không có điều chỉnh giá trị chờ kế toán duyệt (chỉ dòng Thiếu/Thừa đã có hướng xử lý).",
        "action_hint": "Chọn dòng Thiếu hoặc Thừa đã xử lý.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM05_STK_ACCOUNTANT_ONLY: {
        "title": "Chỉ kế toán tài sản được duyệt",
        "template": "Điều chỉnh giá trị sau kiểm kê do kế toán tài sản duyệt (TT 141/2025/TT-BTC Đ5).",
        "action_hint": "Đề nghị kế toán tài sản duyệt dòng này.",
        "severity": "warning",
        "http_status": 403,
    },
    MSG.IMM05_ALC_NOT_FOUND: {
        "title": "Không tìm thấy hồ sơ",
        "template": "Không tìm thấy hồ sơ tài sản bị mất {name}.",
        "action_hint": "Kiểm tra lại mã hồ sơ.",
        "severity": "error",
        "http_status": 404,
    },
    MSG.IMM05_ALC_ACTION_INVALID: {
        "title": "Thao tác không hợp lệ",
        "template": "Không thể «{action}» khi hồ sơ đang ở trạng thái {state}.",
        "action_hint": "Tải lại trang để xem các thao tác còn được phép.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM05_ALC_DUPLICATE: {
        "title": "Đã có hồ sơ mất cho thiết bị",
        "template": "Thiết bị {asset} đã có hồ sơ tài sản bị mất {other} đang xử lý.",
        "action_hint": "Mở hồ sơ {other} để tiếp tục.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM05_ALC_SUBMIT_INCOMPLETE: {
        "title": "Hồ sơ chưa đủ để trình",
        "template": "Theo NĐ 186/2025/NĐ-CP Đ35, hồ sơ trình cấp có thẩm quyền phải có: {missing}.",
        "action_hint": "Bổ sung các mục còn thiếu rồi trình lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_ALC_DECISION_REQUIRED: {
        "title": "Thiếu quyết định xử lý",
        "template": "Ghi nhận quyết định xử lý tài sản bị mất cần: {missing}.",
        "action_hint": "Nhập số, ngày và đính kèm quyết định.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_ALC_WRITEOFF_DATE_INVALID: {
        "title": "Ngày ghi giảm không hợp lệ",
        "template": "Ngày ghi giảm sổ phải có và không trước ngày quyết định ({decision_date}) — NĐ 186/2025/NĐ-CP Đ35.",
        "action_hint": "Nhập ngày ghi giảm sổ hợp lệ.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_ALC_FOUND_NOTE_REQUIRED: {
        "title": "Thiếu ghi chú tìm thấy",
        "template": "Đóng hồ sơ vì đã tìm thấy tài sản cần ghi rõ nơi, thời điểm tìm thấy.",
        "action_hint": "Nhập ghi chú tìm thấy.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_BC15_NOT_PUBLIC: {
        "title": "Không áp dụng báo cáo tài sản công",
        "template": "Báo cáo kê khai tài sản công (NĐ 186/2025/NĐ-CP) chỉ áp dụng cho đơn vị công lập. Hồ sơ bệnh viện đang tắt «Áp dụng quy định tài sản công».",
        "action_hint": "Kiểm tra cấu hình Hồ sơ bệnh viện.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.IMM05_BC15_PERIOD_INVALID: {
        "title": "Kỳ báo cáo không hợp lệ",
        "template": "Kỳ báo cáo không hợp lệ: từ ngày {period_from} đến ngày {period_to}.",
        "action_hint": "Chọn lại kỳ báo cáo (từ ngày ≤ đến ngày).",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.IMM05_RPT_TEMPLATE_MISSING: {
        "title": "Chưa có biểu mẫu",
        "template": "Chưa có biểu mẫu «{report_code}» hiệu lực cho chế độ kế toán «{regime}».",
        "action_hint": "Khai báo biểu mẫu trong IMM Report Template.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_NOT_FOUND: {
        "title": "Không tìm thấy đề nghị tài trợ",
        "template": "Không tìm thấy đề nghị tài trợ {name}.",
        "action_hint": "Tải lại danh sách đề nghị tài trợ.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.DON_ACTION_INVALID: {
        "title": "Thao tác không hợp lệ",
        "template": "Không thực hiện được \"{action}\" khi đề nghị tài trợ đang ở trạng thái {state}.",
        "action_hint": "Tải lại trang để xem các thao tác được phép.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_FIELD_LOCKED: {
        "title": "Không sửa được ở bước này",
        "template": "Không sửa được {fields} khi đề nghị tài trợ đang ở trạng thái {state}.",
        "action_hint": "Chỉ sửa các trường của bước hiện tại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_ITEMS_REQUIRED: {
        "title": "Chưa có thiết bị",
        "template": "Đề nghị tài trợ phải có ít nhất một dòng thiết bị, số lượng từ 1 trở lên.",
        "action_hint": "Thêm thiết bị vào bảng Thiết bị.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_CRITICAL_FAIL_ACCEPT: {
        "title": "Có tiêu chí bắt buộc không đạt",
        "template": "Có tiêu chí bắt buộc không đạt ({criteria}). Hội đồng chỉ được chọn Từ chối hoặc Chấp nhận có điều kiện kèm biện pháp khắc phục (WHO Medical device donations, Phụ lục 1).",
        "action_hint": "Chọn Từ chối, hoặc Chấp nhận có điều kiện và ghi biện pháp khắc phục.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_REMEDIATION_REQUIRED: {
        "title": "Thiếu biện pháp khắc phục",
        "template": "Kết luận \"Chấp nhận có điều kiện\" phải ghi biện pháp khắc phục.",
        "action_hint": "Nhập Biện pháp khắc phục.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_UNANSWERED_CRITERIA: {
        "title": "Chưa chấm đủ tiêu chí",
        "template": "Còn {count} câu chưa đạt yêu cầu chấm: {detail}.",
        "action_hint": "Trả lời mọi câu; câu Không đạt phải có ghi chú; câu bắt buộc không được chọn Không áp dụng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_REGISTRATION_MISSING: {
        "title": "Thiếu số lưu hành / giấy phép nhập khẩu",
        "template": "Thiết bị {rows} chưa có số lưu hành hoặc giấy phép nhập khẩu tại Việt Nam (NĐ 98/2021/NĐ-CP; TT 05/2022/TT-BYT Đ6). Tiêu chí pháp lý lưu hành được đặt Không đạt.",
        "action_hint": "Bổ sung số lưu hành hoặc số giấy phép nhập khẩu, rồi chấm lại.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_USED_EQUIPMENT_REPORT_REQUIRED: {
        "title": "Thiếu hồ sơ thiết bị đã qua sử dụng",
        "template": "Thiết bị đã qua sử dụng ({rows}) phải có biên bản kiểm tra tình trạng và xác nhận đã khử nhiễm trước khi trình hội đồng.",
        "action_hint": "Đính kèm biên bản kiểm tra và đánh dấu Đã khử nhiễm.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_USED_EQUIPMENT_PERMIT_REQUIRED: {
        "title": "Thiếu văn bản cho phép",
        "template": "Đề nghị có thiết bị đã qua sử dụng: chỉ được chấp nhận khi có văn bản cho phép của cơ quan có thẩm quyền (NĐ 98/2021/NĐ-CP; tài liệu COO Q10).",
        "action_hint": "Đính kèm văn bản cho phép tiếp nhận thiết bị đã qua sử dụng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_NORM_REASON_REQUIRED: {
        "title": "Vượt định mức",
        "template": "Thiết bị {rows} vượt định mức theo TT 10/2026/TT-BYT. Phải ghi lý do trước khi trình hội đồng.",
        "action_hint": "Nhập Lý do vượt định mức.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_AUTHORITY_RULE_MISSING: {
        "title": "Chưa có phân cấp thẩm quyền",
        "template": "Chưa có quy định thẩm quyền tiếp nhận còn hiệu lực cho hình thức \"{form}\" với giá trị {value}.",
        "action_hint": "Bổ sung bảng Thẩm quyền tiếp nhận tài trợ trong hồ sơ bệnh viện.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_COMMITTEE_FIELDS_REQUIRED: {
        "title": "Thiếu kết luận hội đồng",
        "template": "Thiếu {missing} của hội đồng thiết bị.",
        "action_hint": "Nhập kết luận và đính kèm biên bản họp hội đồng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_DECISION_FIELDS_REQUIRED: {
        "title": "Thiếu thông tin quyết định tiếp nhận",
        "template": "Chưa đủ điều kiện tiếp nhận: thiếu {missing}.",
        "action_hint": "Bổ sung các thông tin còn thiếu trước khi ghi quyết định tiếp nhận.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_ALLOCATION_MISMATCH: {
        "title": "Phân bổ giá trị không khớp",
        "template": "Tổng giá trị ghi sổ từng chiếc ({allocated}) khác giá trị ghi sổ của đề nghị ({total}).",
        "action_hint": "Sửa giá trị ghi sổ từng chiếc hoặc để trống để hệ thống phân bổ theo tỷ lệ kê khai.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_SERIAL_COUNT_MISMATCH: {
        "title": "Số serial không khớp số lượng",
        "template": "Dòng {row}: có {serials} số serial nhưng số lượng là {qty}.",
        "action_hint": "Nhập đủ mỗi chiếc một số serial, hoặc để trống.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_DECLINE_REASON_REQUIRED: {
        "title": "Thiếu lý do từ chối",
        "template": "Từ chối tiếp nhận phải ghi lý do.",
        "action_hint": "Nhập Lý do từ chối.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_CANCEL_REASON_REQUIRED: {
        "title": "Thiếu lý do",
        "template": "Rút hoặc huỷ đề nghị tài trợ phải ghi lý do.",
        "action_hint": "Nhập lý do.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_HANDOVER_REQUIRED: {
        "title": "Thiếu thông tin bàn giao",
        "template": "Xác nhận bàn giao phải có ngày nhận thiết bị và biên bản bàn giao.",
        "action_hint": "Nhập ngày nhận và đính kèm biên bản bàn giao.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_CONTRACT_REF_REQUIRED: {
        "title": "Thiếu hợp đồng kèm theo",
        "template": "Bên tặng là nhà thầu tặng kèm hợp đồng: phải chọn hợp đồng / đơn mua kèm theo.",
        "action_hint": "Chọn hợp đồng hoặc đơn mua liên quan.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_CANCEL_COMMISSIONING_STARTED: {
        "title": "Không huỷ được đề nghị tài trợ",
        "template": "Phiếu nghiệm thu {commissionings} đã bắt đầu. Không huỷ được cả đề nghị; xử lý trả lại từng thiết bị trong phiếu nghiệm thu.",
        "action_hint": "Dùng thao tác Trả lại nhà cung cấp trên từng phiếu nghiệm thu.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.DON_ASSET_ORIGIN_REQUIRES_OFFER: {
        "title": "Thiếu đề nghị tài trợ",
        "template": "Tài sản có nguồn hình thành \"Tài trợ, viện trợ, tặng cho\" phải liên kết một đề nghị tài trợ đã có quyết định tiếp nhận.",
        "action_hint": "Tạo tài sản qua đề nghị tài trợ và phiếu nghiệm thu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_NOT_RECEIVED_YET: {
        "title": "Chưa bàn giao từ bên tặng",
        "template": "Phiếu nghiệm thu thuộc đề nghị tài trợ {offer} chỉ tiếp tục khi bên tặng đã bàn giao thiết bị (trạng thái hiện tại: {state}).",
        "action_hint": "Xác nhận bàn giao trên đề nghị tài trợ trước.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_MANUAL_COMMISSIONING_FORBIDDEN: {
        "title": "Không tạo tay phiếu nguồn tài trợ",
        "template": "Phiếu nghiệm thu nguồn tài trợ chỉ được sinh từ đề nghị tài trợ đã chấp nhận.",
        "action_hint": "Ghi quyết định tiếp nhận trên đề nghị tài trợ để hệ thống sinh phiếu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_TEMPLATE_DEFAULT_OVERLAP: {
        "title": "Trùng template mặc định",
        "template": "Template mặc định {other} đang có hiệu lực chồng thời gian.",
        "action_hint": "Đặt ngày hết hiệu lực cho template cũ hoặc bỏ cờ Mặc định.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_TEMPLATE_GROUP_MISSING: {
        "title": "Template thiếu nhóm tiêu chí",
        "template": "Template phải có ít nhất một câu cho mỗi nhóm; còn thiếu: {groups}.",
        "action_hint": "Bổ sung câu hỏi cho các nhóm còn thiếu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_TEMPLATE_MISSING: {
        "title": "Chưa có bộ tiêu chí",
        "template": "Chưa có template bộ tiêu chí tài trợ mặc định còn hiệu lực.",
        "action_hint": "Tạo hoặc đặt mặc định một template bộ tiêu chí.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DON_COMMITTEE_REVIEW: {
        "title": "Đề nghị tài trợ chờ hội đồng",
        "template": "Đề nghị tài trợ {name} ({donor}) đã chuyển hội đồng thiết bị xem xét.",
        "action_hint": "Mở đề nghị tài trợ để xem kết quả đánh giá.",
        "severity": "info",
        "http_status": 200,
    },
    MSG.DON_STALE_STEP: {
        "title": "Đề nghị tài trợ đứng lâu ở một bước",
        "template": "Đề nghị tài trợ {name} ({donor}) đã ở bước {state} {days} ngày.",
        "action_hint": "Xử lý bước hiện tại hoặc ghi lý do chậm.",
        "severity": "warning",
        "http_status": 200,
    },
    MSG.DON_ACCEPTED_COMMISSIONINGS: {
        "title": "Đã sinh phiếu nghiệm thu thiết bị tài trợ",
        "template": "Đề nghị tài trợ {name} đã được tiếp nhận; hệ thống sinh {count} phiếu nghiệm thu.",
        "action_hint": "Lập kế hoạch lắp đặt, nghiệm thu khi thiết bị được bàn giao.",
        "severity": "info",
        "http_status": 200,
    },
    MSG.DON_CLOSED: {
        "title": "Đề nghị tài trợ hoàn tất",
        "template": "Đề nghị tài trợ {name}: mọi phiếu nghiệm thu đã kết thúc ({released} đưa vào sử dụng, {returned} trả lại).",
        "action_hint": "Kế toán kiểm tra ghi tăng tài sản.",
        "severity": "info",
        "http_status": 200,
    },
    MSG.COST_MANUAL_ONLY_ENERGY: {
        "title": "Chỉ nhập tay chi phí năng lượng, vận hành",
        "template": "Chỉ được nhập tay dòng chi phí «Năng lượng, vận hành». Các loại chi phí khác do chứng từ nguồn sinh tự động.",
        "action_hint": "Nhập chi phí trên phiếu bảo trì, sửa chữa, hiệu chuẩn hoặc kiểm định tương ứng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.COST_SOURCE_IMMUTABLE: {
        "title": "Không sửa được dòng chi phí",
        "template": "Dòng chi phí {name} do chứng từ {source} sinh ra nên không sửa, không xoá được.",
        "action_hint": "Sửa hoặc huỷ chứng từ nguồn; dòng chi phí sẽ cập nhật theo.",
        "severity": "warning",
        "http_status": 403,
    },
    MSG.COST_AMOUNT_INVALID: {
        "title": "Số tiền không hợp lệ",
        "template": "Số tiền chi phí phải lớn hơn 0 (nhận được: {amount}).",
        "action_hint": "Nhập số tiền dương.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.COST_PERIOD_INVALID: {
        "title": "Kỳ chi phí không hợp lệ",
        "template": "Cần nhập đủ từ ngày và đến ngày, và đến ngày không được trước từ ngày.",
        "action_hint": "Kiểm tra lại kỳ chi phí.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.COST_SOURCE_UNSUPPORTED: {
        "title": "Chứng từ không có trường chi phí",
        "template": "Loại chứng từ {doctype} không ghi nhận chi phí vòng đời.",
        "action_hint": "Chỉ phiếu bảo trì, sửa chữa, hiệu chuẩn và kiểm định có ô chi phí.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.COST_SOURCE_LOCKED: {
        "title": "Phiếu đã hoàn thành",
        "template": "Phiếu {name} đã hoàn thành hoặc đã huỷ nên không sửa chi phí được nữa.",
        "action_hint": "Chi phí phải nhập trước khi hoàn thành phiếu.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.COST_SOURCE_NOT_FOUND: {
        "title": "Không tìm thấy phiếu",
        "template": "Không tìm thấy phiếu {name}.",
        "action_hint": "Tải lại trang rồi thử lại.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.COST_ASSET_NOT_FOUND: {
        "title": "Không tìm thấy thiết bị",
        "template": "Không tìm thấy thiết bị {asset}.",
        "action_hint": "Chọn lại thiết bị.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.COST_REPORT_GROUP_INVALID: {
        "title": "Cách nhóm không hợp lệ",
        "template": "Báo cáo chỉ nhóm theo thiết bị, model hoặc khoa.",
        "action_hint": "Chọn lại cách nhóm.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DEP_WEAR_RULE_MISSING: {
        "title": "Chưa cấu hình tỷ lệ hao mòn TT 141/2025",
        "template": "Thiết bị {asset} chưa có tỷ lệ hao mòn TT 141/2025 còn hiệu lực cho loại tài sản của nó nên chưa sinh lịch hao mòn — hệ thống không áp tỷ lệ mặc định.",
        "action_hint": "Kế toán nhập tỷ lệ theo Phụ lục 1 TT 141/2025 và gán cho nhóm tài sản của thiết bị.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DEP_WEAR_RULE_NOT_FOUND: {
        "title": "Không tìm thấy luật hao mòn",
        "template": "Không tìm thấy luật hao mòn {rule}.",
        "action_hint": "Chọn luật hao mòn trong danh mục.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.DEP_WEAR_RULE_INVALID: {
        "title": "Luật hao mòn không hợp lệ",
        "template": "Số năm sử dụng phải lớn hơn 0 và tỷ lệ hao mòn trong khoảng 0–100% (nhận được: {years} năm, {rate}%).",
        "action_hint": "Nhập đúng số năm và tỷ lệ theo Phụ lục 1 TT 141/2025.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DEP_WEAR_IMPORT_FILE_INVALID: {
        "title": "File tỷ lệ hao mòn không đọc được",
        "template": "Không đọc được file {filename}: {reason}.",
        "action_hint": "Dùng file mẫu tải từ màn «Luật hao mòn TT 141/2025» (.xlsx hoặc .csv, tối đa 2 MB).",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DEP_WEAR_IMPORT_ROW_REQUIRED: {
        "title": "Thiếu dữ liệu bắt buộc",
        "template": "Thiếu «{field}».",
        "action_hint": "Điền đủ các cột bắt buộc theo file mẫu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DEP_WEAR_IMPORT_ROW_INVALID: {
        "title": "Giá trị không hợp lệ",
        "template": "«{field}» không hợp lệ: {value}.",
        "action_hint": "Sửa giá trị theo hướng dẫn ở dòng 4 của file mẫu.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DEP_WEAR_REASON_REQUIRED: {
        "title": "Cần lý do đổi luật hao mòn",
        "template": "Đổi luật hao mòn của thiết bị đã chạy hao mòn phải có lý do.",
        "action_hint": "Nhập lý do đổi luật.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.DEP_START_DATE_MISSING: {
        "title": "Thiếu ngày bắt đầu hao mòn",
        "template": "Thiết bị {asset} chưa có ngày nghiệm thu, ngày đưa vào sử dụng hay ngày mua nên chưa sinh lịch hao mòn.",
        "action_hint": "Bổ sung ngày nghiệm thu hoặc ngày đưa vào sử dụng.",
        "severity": "warning",
        "http_status": 422,
    },
    MSG.ACC_PREV_PERIOD_DRAFT: {
        "title": "Kỳ trước còn bút toán nháp",
        "template": "Kỳ trước còn {count} bút toán hao mòn nháp trên ERPNext chưa được duyệt nên chưa chạy hao mòn kỳ mới.",
        "action_hint": "Kế toán soát và submit Journal Entry kỳ trước rồi chạy lại.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.ACC_ADAPTER_DISABLED: {
        "title": "Chưa nối sổ kế toán ERPNext",
        "template": "Chưa nối sổ kế toán ERPNext: {reason}.",
        "action_hint": "Quản trị bật kết nối và khai báo ánh xạ tài khoản.",
        "severity": "info",
        "http_status": 409,
    },
    MSG.ACC_POSTING_NOT_RETRYABLE: {
        "title": "Không chạy lại được",
        "template": "Bút toán {name} đang ở trạng thái {status}; chỉ chạy lại bút toán bị bỏ qua hoặc lỗi.",
        "action_hint": "Tải lại danh sách.",
        "severity": "warning",
        "http_status": 409,
    },
    MSG.ACC_POSTING_NOT_FOUND: {
        "title": "Không tìm thấy bút toán",
        "template": "Không tìm thấy bút toán {name}.",
        "action_hint": "Tải lại danh sách.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.ACC_MAPPING_NOT_FOUND: {
        "title": "Không tìm thấy ánh xạ",
        "template": "Không tìm thấy ánh xạ tài khoản {name}.",
        "action_hint": "Tải lại danh sách.",
        "severity": "warning",
        "http_status": 404,
    },
    MSG.ACC_MAPPING_REQUIRED: {
        "title": "Thiếu thông tin ánh xạ",
        "template": "Cần nhập company và nhóm tài sản cho ánh xạ tài khoản.",
        "action_hint": "Bổ sung company và nhóm tài sản.",
        "severity": "warning",
        "http_status": 422,
    },
}


# ─────────────────────────────────────────────────────────────────────────────
# LOOKUP / FORMAT HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def lookup_message(code: str) -> MessageEntry:
    """Tra cứu entry trong registry — fallback an toàn về SYS-500 nếu không thấy.

    Args:
        code: MSG.XXX string. Không cần truyền instance MSG, dùng string thẳng cũng OK.

    Returns:
        MessageEntry (title, template, action_hint, severity, http_status).

    Note (Phase 2):
        Phase 2 sẽ query Redis cache + DocType `Notification Template` trước,
        rồi fallback xuống MESSAGES dict ở đây làm offline-first guard.
    """
    entry = MESSAGES.get(code)
    if entry is None:
        return MESSAGES[MSG.SYS_500]
    return entry


def format_message(
    code: str,
    context: dict | None = None,
) -> tuple[str, str, MessageEntry]:
    """Render template với context — trả về (title, message, entry).

    Args:
        code: MSG.XXX
        context: dict biến cho `{var}` placeholders trong template.

    Returns:
        Tuple (title, rendered_message, full_entry).

    Behavior khi context thiếu key:
        - KHÔNG raise — log warning qua frappe (nếu Frappe available) và trả raw template
          với placeholder `[var]` để dev nhận biết.
        - Đảm bảo flow chính KHÔNG bị crash bởi lỗi templating.
    """
    entry = lookup_message(code)
    ctx = context or {}
    template = entry["template"]
    try:
        message = template.format(**ctx)
    except (KeyError, IndexError) as e:
        # Format-safe fallback: replace mỗi {var} bằng giá trị ctx hoặc `[var]`
        message = _safe_format(template, ctx)
        _log_template_error(code, str(e))
    return entry["title"], message, entry


_PLACEHOLDER_RE = None  # lazy compile to avoid import-time work in non-frappe env


def _safe_format(template: str, ctx: dict) -> str:
    """Render template thay {var} → ctx[var] nếu có, ngược lại giữ '[var]'.

    KHÔNG raise KeyError như str.format. Dùng làm fallback khi format() fail.
    """
    import re
    global _PLACEHOLDER_RE
    if _PLACEHOLDER_RE is None:
        _PLACEHOLDER_RE = re.compile(r"\{(\w+)\}")

    def _sub(match: "re.Match[str]") -> str:
        key = match.group(1)
        if key in ctx:
            return str(ctx[key])
        return f"[{key}]"

    return _PLACEHOLDER_RE.sub(_sub, template)


def _log_template_error(code: str, detail: str) -> None:
    """Log template format error qua frappe (nếu khả dụng), không crash khi Frappe
    chưa load (vd: chạy unit test ngoài bench)."""
    try:
        import frappe
        frappe.log_error(
            message=f"notification template format error for {code}: {detail}",
            title="notification_framework.format_message",
        )
    except Exception:
        # Frappe chưa import được → bỏ qua. KHÔNG được làm crash flow chính.
        pass
