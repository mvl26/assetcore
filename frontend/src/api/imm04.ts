// Copyright (c) 2026, AssetCore Team
// API calls cho Module IMM-04 — wrapping Frappe whitelist methods

import { frappeGet, frappePost } from './helpers'
import type {
  CommissioningDoc,
  CommissioningListResponse,
  CommissioningFilters,
  DashboardStats,
  QrLabelData,
  BarcodeLookupResult,
  SaveResponse,
  PoDetails,
} from '@/types/imm04'

// ─────────────────────────────────────────────────────────────────────────────
// BASE URL
// ─────────────────────────────────────────────────────────────────────────────

const BASE = '/api/method/assetcore.api.imm04'

// ─────────────────────────────────────────────────────────────────────────────
// 1. GET FORM CONTEXT
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Lấy toàn bộ dữ liệu form + workflow state + allowed transitions.
 */
export async function getFormContext(name: string): Promise<CommissioningDoc> {
  return frappeGet<CommissioningDoc>(`${BASE}.get_form_context`, { name })
}

// ─────────────────────────────────────────────────────────────────────────────
// 2. LIST COMMISSIONING
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Paginated list với filters.
 */
export async function listCommissioning(
  filters: CommissioningFilters = {},
  page: number = 1,
  pageSize: number = 20,
): Promise<CommissioningListResponse> {
  return frappeGet<CommissioningListResponse>(`${BASE}.list_commissioning`, {
    filters: JSON.stringify(filters),
    page,
    page_size: pageSize,
  })
}

// ─────────────────────────────────────────────────────────────────────────────
// 3. TRANSITION STATE
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Thực hiện workflow transition.
 *
 * CR-54 §1 — deadlock board_approver: một số action dẫn tới 'Clinical Release'
 * (Phê duyệt phát hành / Phê duyệt sau tái kiểm / Gỡ giữ lâm sàng) đòi
 * `board_approver` (gate G06 · 4-eyes NĐ98). Truyền `boardApprover` để BE set
 * người ký NGAY trong cùng transition (1 call) thay vì save trước (bị gate chặn).
 *
 * `board_approver` CHỈ được đưa vào body khi có giá trị → transition không-phát-hành
 * và caller cũ (không truyền tham số) gửi body y hệt trước đây (backward-compat;
 * BE bỏ qua param cho action không dẫn tới Clinical Release).
 */
export async function transitionState(
  name: string,
  action: string,
  boardApprover?: string,
): Promise<{ name: string; action_applied: string; new_state: string; docstatus: number; message: string }> {
  const body: Record<string, unknown> = { name, action }
  if (boardApprover) body.board_approver = boardApprover
  return frappePost(`${BASE}.transition_state`, body)
}

// ─────────────────────────────────────────────────────────────────────────────
// 4. GENERATE QR LABEL
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Lấy dữ liệu QR để frontend render label.
 */
export async function generateQrLabel(name: string): Promise<QrLabelData> {
  return frappeGet<QrLabelData>(`${BASE}.generate_qr_label`, { name })
}

// ─────────────────────────────────────────────────────────────────────────────
// 5. SUBMIT COMMISSIONING
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Submit phiếu commissioning (chỉ IMM Operations Manager / IMM Workshop Lead).
 */
export async function submitCommissioning(
  name: string,
): Promise<{ name: string; docstatus: number; final_asset: string; message: string }> {
  return frappePost(`${BASE}.submit_commissioning`, { name })
}

// ─────────────────────────────────────────────────────────────────────────────
// 6. BARCODE LOOKUP
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Tìm thiết bị theo barcode hoặc QR.
 */
export async function getBarcodeLookup(barcode: string): Promise<BarcodeLookupResult> {
  return frappeGet<BarcodeLookupResult>(`${BASE}.get_barcode_lookup`, { barcode })
}

// ─────────────────────────────────────────────────────────────────────────────
// 7. DASHBOARD STATS
// ─────────────────────────────────────────────────────────────────────────────

/**
 * KPIs và danh sách gần nhất cho Dashboard.
 */
export async function getDashboardStats(): Promise<DashboardStats> {
  return frappeGet<DashboardStats>(`${BASE}.get_dashboard_stats`)
}

// ─────────────────────────────────────────────────────────────────────────────
// 8. SAVE COMMISSIONING (Inline edit)
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Lưu thay đổi inline trên phiếu Commissioning.
 */
export async function saveCommissioning(
  name: string,
  fields: Record<string, unknown>,
): Promise<SaveResponse> {
  return frappePost(`${BASE}.save_commissioning`, { name, fields: JSON.stringify(fields) })
}

// ─────────────────────────────────────────────────────────────────────────────
// 9. CREATE COMMISSIONING
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Tạo phiếu Commissioning mới.
 */
export async function createCommissioning(
  data: Record<string, unknown>,
): Promise<SaveResponse> {
  return frappePost(`${BASE}.create_commissioning`, { data: JSON.stringify(data) })
}

// ─────────────────────────────────────────────────────────────────────────────
// 10. GET PO DETAILS (Auto-fill)
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Lấy thông tin PO để auto-fill vendor/model.
 */
export async function getPoDetails(poName: string): Promise<PoDetails> {
  return frappeGet<PoDetails>(`${BASE}.get_po_details`, { po_name: poName })
}

// ─────────────────────────────────────────────────────────────────────────────
// 11. CHECK SN UNIQUE
// ─────────────────────────────────────────────────────────────────────────────
export async function checkSnUnique(
  vendorSn: string,
  excludeName: string = '',
): Promise<{ is_unique: boolean; existing_commissioning?: string; item?: string }> {
  return frappeGet(`${BASE}.check_sn_unique`, { vendor_sn: vendorSn, exclude_name: excludeName })
}

// ─────────────────────────────────────────────────────────────────────────────
// 12. REPORT NON-CONFORMANCE
// ─────────────────────────────────────────────────────────────────────────────
export async function reportNonConformance(
  commissioningName: string,
  ncData: { nc_type: string; severity: string; description: string },
): Promise<{ name: string; nc_type: string; severity: string }> {
  return frappePost(`${BASE}.report_nonconformance`, {
    commissioning_name: commissioningName,
    nc_data: JSON.stringify(ncData),
  })
}

// ─────────────────────────────────────────────────────────────────────────────
// 13. ASSIGN IDENTIFICATION
// ─────────────────────────────────────────────────────────────────────────────
export async function assignIdentification(
  name: string,
  vendorSerialNo: string,
  internalTagQr: string = '',
  customMohCode: string = '',
): Promise<{ name: string; vendor_serial_no: string; internal_tag_qr: string }> {
  return frappePost(`${BASE}.assign_identification`, {
    name,
    vendor_serial_no: vendorSerialNo,
    internal_tag_qr: internalTagQr,
    custom_moh_code: customMohCode,
  })
}

// ─────────────────────────────────────────────────────────────────────────────
// 13b. GENERATE INTERNAL QR (BUG-009) — idempotent
// ─────────────────────────────────────────────────────────────────────────────
export async function generateInternalQr(
  name: string,
): Promise<{ name: string; internal_tag_qr: string; generated: boolean }> {
  return frappePost(`${BASE}.generate_internal_qr`, { name })
}

// ─────────────────────────────────────────────────────────────────────────────
// 14. SUBMIT BASELINE CHECKLIST
// ─────────────────────────────────────────────────────────────────────────────
/** Một dòng kết quả đo kiểm baseline gửi lên gate Nghiệm thu ban đầu. */
export interface BaselineResultInput {
  parameter: string
  test_result: string
  measured_val?: string | number
  fail_note?: string
}

/**
 * Kết quả tổng của bảng kiểm baseline do SERVER quyết (SSoT).
 * 'Fail' = còn ≥1 phép đo không đạt — phiếu vẫn LƯU được để đi tiếp sang Tái kiểm.
 */
export type BaselineOverallResult = 'Pass' | 'Fail'

/**
 * Phản hồi từ gate nộp bảng kiểm baseline.
 * `tests_recorded` = SỐ DÒNG THỰC ghi test_result (server đếm, KHÔNG mù len(payload)).
 * `overall_result` chỉ 'Pass' khi `tests_recorded > 0` VÀ không còn dòng 'Fail'
 *   — đóng false-success (silent-completion).
 * `failed_parameters` = tên các thông số KHÔNG ĐẠT (CR-54 §2) để FE nêu đích danh
 *   trong thông báo; rỗng/absent khi `overall_result === 'Pass'`.
 */
export interface BaselineSubmitResult {
  name: string
  overall_result: BaselineOverallResult
  tests_recorded: number
  clinical_hold_required: boolean
  failed_parameters?: string[]
}

export async function submitBaselineChecklist(
  name: string,
  results: BaselineResultInput[],
): Promise<BaselineSubmitResult> {
  return frappePost(`${BASE}.submit_baseline_checklist`, {
    name,
    results: JSON.stringify(results),
  })
}

// ─────────────────────────────────────────────────────────────────────────────
// 15. CLEAR CLINICAL HOLD
// ─────────────────────────────────────────────────────────────────────────────
export async function clearClinicalHold(
  name: string,
  licenseNo: string = '',
): Promise<{ name: string; license_no: string }> {
  return frappePost(`${BASE}.clear_clinical_hold`, { name, license_no: licenseNo })
}

// ─────────────────────────────────────────────────────────────────────────────
// 16. APPROVE CLINICAL RELEASE
// ─────────────────────────────────────────────────────────────────────────────
export async function approveClinicalRelease(
  commissioning: string,
  boardApprover: string,
  approvalRemarks: string = '',
): Promise<{ commissioning: string; new_status: string; asset_ref: string; commissioning_date: string }> {
  return frappePost(`${BASE}.approve_clinical_release`, {
    commissioning,
    board_approver: boardApprover,
    approval_remarks: approvalRemarks,
  })
}

// ─────────────────────────────────────────────────────────────────────────────
// 17. UPLOAD DOCUMENT (commissioning document row)
// ─────────────────────────────────────────────────────────────────────────────
export async function uploadCommissioningDocument(
  commissioning: string,
  docIndex: number,
  fileUrl: string,
  options: { expiry_date?: string; doc_number?: string } = {},
): Promise<{ commissioning: string; doc_index: number; all_mandatory_received: boolean }> {
  return frappePost(`${BASE}.upload_document`, {
    commissioning,
    doc_index: docIndex,
    file_url: fileUrl,
    expiry_date: options.expiry_date || '',
    doc_number: options.doc_number || '',
  })
}

// ─────────────────────────────────────────────────────────────────────────────
// 18. CLOSE NON-CONFORMANCE
// ─────────────────────────────────────────────────────────────────────────────
export async function closeNonConformance(
  ncName: string,
  rootCause: string,
  correctiveAction: string,
): Promise<{ name: string; status: string }> {
  return frappePost(`${BASE}.close_nonconformance`, {
    nc_name: ncName,
    root_cause: rootCause,
    corrective_action: correctiveAction,
  })
}

// ─────────────────────────────────────────────────────────────────────────────
// 20. DELETE COMMISSIONING (Draft only)
// ─────────────────────────────────────────────────────────────────────────────
export async function deleteCommissioning(
  name: string,
): Promise<{ deleted: string }> {
  return frappePost(`${BASE}.delete_commissioning`, { name })
}

// ─────────────────────────────────────────────────────────────────────────────
// 21. CANCEL COMMISSIONING (Submitted → Cancelled, role-gated)
// ─────────────────────────────────────────────────────────────────────────────
export async function cancelCommissioning(
  name: string,
): Promise<{ name: string; docstatus: number; cancelled_by: string }> {
  return frappePost(`${BASE}.cancel_commissioning`, { name })
}

// ─────────────────────────────────────────────────────────────────────────────
// 19. GENERATE HANDOVER PDF
// ─────────────────────────────────────────────────────────────────────────────
export async function generateHandoverPdf(
  name: string,
): Promise<{ pdf_url: string; name: string }> {
  return frappeGet(`${BASE}.generate_handover_pdf`, { name })
}

// ─────────────────────────────────────────────────────────────────────────────
// 22. GET USERS BY ROLE
// ─────────────────────────────────────────────────────────────────────────────
export const getUsersByRole = (role: string, search = '', limit = 20) =>
  frappeGet<Array<{ name: string; full_name: string; email: string; user_image?: string }>>(
    '/api/method/assetcore.api.imm04.get_users_by_role', { role, search, limit }
  )

// ─────────────────────────────────────────────────────────────────────────────
// 23. GET GATE STATUS
// ─────────────────────────────────────────────────────────────────────────────
/**
 * Trạng thái 6 cổng nghiệm thu G01–G06 (CR-76).
 *
 * NGỮ NGHĨA = BLOCKING-PARITY, KHÔNG phải "đã hoàn tất":
 * `true` = cổng đó KHÔNG chặn phát hành lâm sàng (predicate enforcement tương ứng
 * ở `services/imm04.py` cho phiếu đi qua); `false` = đang chặn.
 * - `g01_docs`  ⟺ `validate_gate_g01(doc)` không chặn (kể cả khi phiếu không có
 *   hồ sơ bắt buộc nào, hoặc thiếu hồ sơ NHƯNG đã có giải trình được ghi nhận).
 * - `g01_waived` = khoá BỔ SUNG (additive, optional để không vỡ khi backend chưa
 *   nạp lại): `true` khi G01 qua được NHỜ giải trình thiếu hồ sơ
 *   (`documents_incomplete` + ghi chú), KHÔNG phải vì đã đủ hồ sơ.
 * - `g02_facility` = cổng THAM KHẢO — hiện KHÔNG có enforcement nào chặn theo nó.
 * - `g03_baseline` ⟺ tiền kiểm BR-04-13 không chặn · `g05_nc` ⟺ 0 phiếu không phù
 *   hợp đang mở · `g06_approver` ⟺ đã chỉ định người phê duyệt BGĐ.
 */
export interface GateStatus {
  g01_docs: boolean
  /** Additive (CR-76) — `undefined` khi backend chưa nạp phiên bản mới. */
  g01_waived?: boolean
  g02_facility: boolean
  g03_baseline: boolean
  g04_radiation: boolean
  /**
   * Additive (AC-CR-85) — cổng G04 CÓ áp dụng cho phiếu này hay không, tính bằng
   * CHÍNH predicate mà validator VR-07 dùng để chặn
   * (`services/imm04.py::gate_g04_applies` = phiếu bức xạ — `is_radiation_device`;
   * P1-E1 bỏ giá trị `risk_class='Radiation'`).
   *
   * `false` ⇒ hiển thị «Không áp dụng», TUYỆT ĐỐI không hiển thị «Đạt» và không
   * tính vào các cổng đang chặn. `undefined` = backend chưa nạp phiên bản mới ⇒
   * rơi về hành vi cũ (suy từ `doc.is_radiation_device`), xem
   * `components/commissioning/g04Gate.ts`.
   */
  g04_applicable?: boolean
  g05_nc: boolean
  g06_approver: boolean
}

export const getGateStatus = (name: string) =>
  frappeGet<GateStatus>('/api/method/assetcore.api.imm04.get_gate_status', { name })

// ─── Submit-for-approval flow ────────────────────────────────────────────────

export interface PendingApprovalRow {
  name: string
  workflow_state: string
  master_item: string
  vendor: string
  vendor_name?: string
  clinical_dept: string
  approval_stage: string
  approval_submitted_at: string
  approval_remarks: string
  owner: string
  modified: string
}

export const submitForApproval = (commissioning: string, approver: string,
                                   stage = '', remarks = '') =>
  frappePost<{ name: string; pending_approver: string; approval_stage: string; approval_submitted_at: string }>(
    '/api/method/assetcore.api.imm04.submit_for_approval',
    { commissioning, approver, stage, remarks }
  )

export const approvePending = (commissioning: string, decision: 'Approve' | 'Reject', remarks = '') =>
  frappePost<{ name: string; decision: string; workflow_state: string }>(
    '/api/method/assetcore.api.imm04.approve_pending',
    { commissioning, decision, remarks }
  )

export const listMyPendingApprovals = () =>
  frappeGet<PendingApprovalRow[]>('/api/method/assetcore.api.imm04.list_my_pending_approvals')

// ─── Purchase → Commissioning linkage (Wave 1) ────────────────────────────────

export const createCommissioningFromPurchase = (purchase_name: string, device_idx: number) =>
  frappePost<{ name: string; workflow_state: string; purchase: string }>(
    '/api/method/assetcore.api.imm04.create_from_purchase',
    { purchase_name, device_idx }
  )

export interface CommissioningOrigin {
  asset: string
  commissioning: null | {
    name: string
    workflow_state: string
    po_reference: string
    vendor: string
    master_item: string
    reception_date: string
    commissioning_date: string
    vendor_serial_no: string
    purchase_price: number
    warranty_expiry_date: string
    commissioned_by: string
    transferred_doc_count: number
  }
}

export const getCommissioningOrigin = (asset_name: string) =>
  frappeGet<CommissioningOrigin>(
    '/api/method/assetcore.api.imm04.get_commissioning_origin', { asset_name }
  )
