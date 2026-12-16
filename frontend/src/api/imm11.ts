// Copyright (c) 2026, AssetCore Team
// API client cho Module IMM-11 — Calibration

import { frappeGet, frappePost } from './helpers'
import type { ReportPrint } from '@/types/reportPrint'

export interface CalibrationSchedule {
  name: string
  asset: string
  asset_name?: string
  device_model: string
  calibration_type: 'External' | 'In-House'
  interval_days: number
  last_calibration_date: string | null
  next_due_date: string | null
  preferred_lab: string | null
  is_active: 0 | 1
}

export interface CalibrationMeasurement {
  idx?: number
  parameter_name: string
  unit: string
  nominal_value: number
  tolerance_positive: number
  tolerance_negative: number
  measured_value: number | null
  out_of_tolerance?: 0 | 1
  pass_fail?: 'Pass' | 'Fail' | null
}

/**
 * Raw measurement fields KTV nhập — tập DUY NHẤT được gửi lên BE khi lưu phiếu.
 * `pass_fail` / `out_of_tolerance` do SERVER tính (SSoT = controller cha
 * `_compute_measurement_results`, imm_asset_calibration.py) → FE KHÔNG BAO GIỜ gửi
 * hai field này (không tin payload client), chỉ render lại sau khi reload. Dùng
 * `Pick` để lệ thuộc DUY NHẤT nguồn field CalibrationMeasurement.
 */
export type CalibrationMeasurementInput = Pick<
  CalibrationMeasurement,
  'parameter_name' | 'unit' | 'nominal_value'
  | 'tolerance_positive' | 'tolerance_negative' | 'measured_value'
>

/**
 * Patch cho update_calibration — CHỈ field scalar editable (mirror BE
 * `_UPDATE_ALLOWED`) + `measurements` child-diff (raw-only). CÓ key `measurements`
 * ⇒ BE replace-set theo parameter_name/idx + tính lại pass_fail server-side;
 * VẮNG key ⇒ backward-compat scalar-only (hành vi cũ, 0 regression caller cũ).
 * Transport: `updateCalibration` JSON.stringify `measurements` theo convention
 * imm08/imm09 (BE `parse_json`).
 */
export interface CalibrationUpdatePatch {
  status?: AssetCalibration['status']
  actual_date?: string | null
  lab_supplier?: string | null
  lab_accreditation_number?: string | null
  lab_contract_ref?: string | null
  sent_date?: string | null
  certificate_number?: string | null
  certificate_date?: string | null
  reference_standard_serial?: string | null
  traceability_reference?: string | null
  technician_notes?: string | null
  amendment_reason?: string | null
  measurements?: CalibrationMeasurementInput[]
}

export interface AssetCalibration {
  name: string
  asset: string
  asset_name?: string
  device_model: string
  calibration_schedule: string | null
  calibration_type: 'External' | 'In-House'
  status: 'Scheduled' | 'Sent to Lab' | 'In Progress' | 'Certificate Received' | 'Passed' | 'Failed' | 'Conditionally Passed' | 'Cancelled'
  scheduled_date: string
  actual_date: string | null
  technician: string
  technician_name?: string
  assigned_by: string | null
  lab_supplier: string | null
  lab_accreditation_number: string | null
  lab_contract_ref: string | null
  sent_date: string | null
  sent_by: string | null
  certificate_file: string | null
  certificate_date: string | null
  certificate_number: string | null
  next_calibration_date: string | null
  overall_result: 'Passed' | 'Failed' | 'Conditionally Passed' | null
  reference_standard_serial: string | null
  traceability_reference: string | null
  measurements: CalibrationMeasurement[]
  pm_work_order: string | null
  capa_record: string | null
  is_recalibration: 0 | 1
  calibration_sticker_attached: 0 | 1
  sticker_photo: string | null
  technician_notes: string | null
  amendment_reason: string | null
  docstatus?: 0 | 1 | 2
  // SoT server-driven CTA: tập trạng-thái-kế hợp lệ per status từ BE
  // (_CAL_VALID_TRANSITIONS, imm11.py:1033). FE gate nút workflow theo list này —
  // KHÔNG hardcode status→button client-side (anti-pattern dead-gate/flow-drift).
  allowed_transitions?: string[]
  // Cờ hạn hiệu chuẩn derive SERVER-SIDE (CR-02 · server-flag SSoT). list_calibrations
  // + get_calibration emit is_overdue/is_due_soon (int 0/1) qua CHUNG helper BE
  // is_calibration_overdue / is_calibration_due_soon (services/imm11.py). Consumer CHỈ
  // render cờ (calFlagBadge), KHÔNG so next_calibration_date với client-clock. Overdue
  // ưu tiên due_soon; None/chưa-có-hạn → cả hai 0. INV parity list==detail (INV-SLA-5).
  is_overdue?: 0 | 1
  is_due_soon?: 0 | 1
}

export interface CalibrationKpis {
  kpis: {
    total_this_month: number
    completed: number
    failed: number
    pass_rate_pct: number
    overdue_assets: number
    due_soon_assets: number
  }
}

const BASE = '/api/method/assetcore.api.imm11'

export async function listCalibrationSchedules(filters = {}, page = 1, pageSize = 20) {
  // Tier 2 service trả {data, pagination}
  return frappeGet<{ data: CalibrationSchedule[]; pagination: Record<string, number> }>(
    `${BASE}.list_calibration_schedules`, { filters: JSON.stringify(filters), page, page_size: pageSize },
  )
}

export async function getCalibrationSchedule(name: string) {
  return frappeGet<CalibrationSchedule>(`${BASE}.get_calibration_schedule`, { name })
}

export async function createCalibrationSchedule(payload: Partial<CalibrationSchedule>) {
  return frappePost<{ name: string; next_due_date: string }>(`${BASE}.create_calibration_schedule`, payload as Record<string, unknown>)
}

export async function updateCalibrationSchedule(name: string, data: Partial<CalibrationSchedule>) {
  return frappePost<{ name: string }>(`${BASE}.update_calibration_schedule`, { name, ...data } as Record<string, unknown>)
}

export async function deleteCalibrationSchedule(name: string) {
  return frappePost<{ name: string; deleted: boolean }>(`${BASE}.delete_calibration_schedule`, { name })
}

export async function listCalibrations(filters = {}, page = 1, pageSize = 20) {
  // Tier 2 service trả {data, pagination}
  return frappeGet<{ data: AssetCalibration[]; pagination: Record<string, number> }>(
    `${BASE}.list_calibrations`, { filters: JSON.stringify(filters), page, page_size: pageSize },
  )
}

export async function getCalibration(name: string) {
  return frappeGet<AssetCalibration>(`${BASE}.get_calibration`, { name })
}

export async function createCalibration(payload: {
  asset: string
  calibration_type: string
  scheduled_date: string
  technician: string
  calibration_schedule?: string
  lab_supplier?: string
  is_recalibration?: number
}) {
  return frappePost<{ name: string; status: string }>(`${BASE}.create_calibration`, payload as Record<string, unknown>)
}

export async function updateCalibration(name: string, data: CalibrationUpdatePatch) {
  // Serialize child-diff theo convention imm08/imm09: nested-array param = JSON string,
  // BE `parse_json`. CHỈ stringify khi CÓ key `measurements` ⇒ giữ backward-compat
  // (vắng key = scalar-only, không đụng bảng con) — caller scalar (vd doStartCal chỉ gửi
  // {status}) KHÔNG kèm `measurements`, đi đúng nhánh cũ.
  const body: Record<string, unknown> = { name, ...data }
  if (data.measurements !== undefined) {
    body.measurements = JSON.stringify(data.measurements)
  }
  return frappePost<{ name: string; status: string }>(`${BASE}.update_calibration`, body)
}

export async function submitCalibration(name: string) {
  return frappePost<{ name: string; status: string; overall_result: string; next_calibration_date: string }>(
    `${BASE}.submit_calibration`, { name },
  )
}

export async function getCalibrationKpis(year?: number, month?: number) {
  return frappeGet<CalibrationKpis>(`${BASE}.get_calibration_kpis`, { year, month })
}

export async function getAssetCalibrationHistory(asset: string, limit = 10) {
  return frappeGet<{ asset: string; history: AssetCalibration[] }>(
    `${BASE}.get_asset_calibration_history`, { asset, limit },
  )
}

export async function sendToLab(name: string, payload: {
  sent_date?: string; lab_supplier?: string; lab_contract_ref?: string
} = {}) {
  return frappePost<{ name: string; status: string; sent_date: string }>(
    `${BASE}.send_to_lab`, { name, ...payload } as Record<string, unknown>,
  )
}

export async function receiveCertificate(name: string, payload: {
  certificate_file: string
  certificate_number: string
  certificate_date: string
  traceability_reference?: string
  reference_standard_serial?: string
}) {
  return frappePost<{ name: string; status: string; certificate_number: string }>(
    `${BASE}.receive_certificate`, { name, ...payload } as Record<string, unknown>,
  )
}

export async function cancelCalibration(name: string, reason: string) {
  return frappePost<{ name: string; status: string }>(
    `${BASE}.cancel_calibration`, { name, reason },
  )
}

// ─── AC-CR-86 · Dời lịch hiệu chuẩn (reschedule) ────────────────────────────
/**
 * Trạng thái CHO PHÉP dời lịch — MIRROR hằng SSoT BE `RESCHEDULE_CAL_STATES`
 * (module-level trong `services/imm11.py`, guard AC3). Đây là **một nguồn duy nhất**
 * cho việc gate nút «Dời lịch hiệu chuẩn» ở FE — TUYỆT ĐỐI KHÔNG rải
 * `status === 'Scheduled'` trong view/test.
 *
 * ⚠️ Dời lịch **KHÔNG phải transition**: `status` GIỮ NGUYÊN sau khi dời (khác
 * `reschedule_pm` của IMM-08). Vì vậy nút này KHÔNG gate bằng `allowed_transitions`
 * (GATE-8/LL-FE-51 chỉ áp cho nút CHUYỂN trạng thái) mà gate bằng hằng này +
 * capability `calibration.write` (mirror cap-gate service, AC5) + `docstatus !== 1`.
 */
export const RESCHEDULE_CAL_STATES: readonly AssetCalibration['status'][] = [
  'Scheduled', 'In Progress',
] as const

/** True khi `status` nằm trong tập cho phép dời lịch (guard null-safe cho view/test). */
export function isRescheduleCalStatus(status?: string | null): boolean {
  return !!status && (RESCHEDULE_CAL_STATES as readonly string[]).includes(status)
}

/**
 * Body của `reschedule_calibration` — ĐÚNG 3 field, khớp EXACT signature BE
 * `assetcore.api.imm11.reschedule_calibration(name, new_date, reason)` và schema OAS
 * `RescheduleCalibrationRequest` (`additionalProperties: false`). Dùng `type` (không
 * `interface`) để assignable với `Record<string, unknown>` của frappePost.
 */
export type RescheduleCalibrationRequest = {
  name: string
  new_date: string
  reason: string
}

/**
 * `data` trả về khi dời lịch thành công. `status` GIỮ NGUYÊN giá trị trước khi dời —
 * FE dùng để khẳng định "không đổi trạng thái" trong thông báo/refetch.
 */
export interface RescheduleCalibrationResponse {
  name: string
  old_date: string
  new_date: string
  status: AssetCalibration['status']
}

/**
 * Dời lịch hiệu chuẩn (giữ nguyên phiếu + trạng thái, có vết audit ở BE).
 *
 * Thay cho đường vòng cũ "hủy phiếu + tạo lại" (đẻ phiếu `Cancelled` rác vào hồ sơ
 * tuân thủ NĐ98) và cho `update_calibration({scheduled_date})` — khoá đó KHÔNG nằm
 * trong `_UPDATE_ALLOWED` nên BE nay báo lỗi in-envelope `fields=['scheduled_date']`
 * thay vì nuốt im lặng (AC6).
 *
 * Lỗi đều IN-ENVELOPE (HTTP-200 + `success:false`) → `frappePost` throw `ApiError`
 * với `code` (`BAD_STATE` / `VALIDATION*` / `FORBIDDEN`) + `fields` (ô lỗi).
 */
export async function rescheduleCalibration(
  name: string,
  newDate: string,
  reason: string,
): Promise<RescheduleCalibrationResponse> {
  const body: RescheduleCalibrationRequest = { name, new_date: newDate, reason }
  return frappePost<RescheduleCalibrationResponse>(`${BASE}.reschedule_calibration`, body)
}

export interface DueCalibrationItem {
  name: string
  asset_name: string
  device_model: string
  location: string | null
  next_calibration_date: string | null
  calibration_status: string | null
  days_left: number | null
}

/**
 * Danh sách phiếu hiệu chuẩn đến hạn (≤ `days`). Hợp đồng cắt danh sách TRUNG THỰC
 * (CR-43/46/47): `total` = COUNT thật trên đúng filter set TRƯỚC khi cắt (guard
 * `next_calibration_date is set` nằm trong CẢ filter lẫn count); `truncated` = int
 * 0/1 = `len(items) >= limit ∧ total > limit` (parity CR-01, KHÔNG bool). Cả hai
 * OPTIONAL — worker BE chưa reload trả shape cũ thiếu 2 khoá → backward-compatible.
 * `items`/`threshold_days` GIỮ NGUYÊN.
 */
export async function getDueCalibrations(days = 30, limit = 50) {
  return frappeGet<{ items: DueCalibrationItem[]; threshold_days: number; total?: number; truncated?: number }>(
    `${BASE}.get_due_calibrations`, { days, limit },
  )
}

// ═══════════════════════════════════════════════════════════════════════════
// P1-E2 — Kiểm định thiết bị (pháp lý) — 12 endpoint I-01…I-12
// (docs/imm-11/05 §P1-E2). Phân hệ riêng với hiệu chuẩn (ADR-IMM11-15): route
// `/inspection/*`, capability `inspection.*`, cùng module BE `assetcore.api.imm11`.
// ═══════════════════════════════════════════════════════════════════════════

export type InspectionState =
  'Planned' | 'Scheduled' | 'Performed' | 'Rejected' | 'Verified' | 'Cancelled'
export type InspectionResult = '' | 'Đạt' | 'Không đạt'
export type InspectionType = 'Lần đầu' | 'Định kỳ' | 'Sau sửa chữa' | 'Đột xuất'
export type AssetInspectionStatus =
  'Chưa kiểm định' | 'Đạt' | 'Không đạt' | 'Quá hạn' | 'Không áp dụng'

export interface InspectionFinding {
  name?: string
  item: string
  measured_value?: string | null
  limit_value?: string | null
  unit?: string | null
  passed: 0 | 1
  note?: string | null
}

export interface InspectionListItem {
  name: string
  asset: string
  asset_name?: string | null
  department?: string | null
  regulation: string
  device_type_name?: string | null
  inspection_type: InspectionType
  workflow_state: InspectionState
  docstatus: 0 | 1 | 2
  planned_date?: string | null
  inspection_date?: string | null
  result?: InspectionResult | null
  valid_until?: string | null
  inspection_org?: string | null
  is_overdue_plan?: boolean
}

export interface InspectionTransition { action: string; next_state: InspectionState }

export interface InspectionDetail extends InspectionListItem {
  device_model?: string | null
  regime?: string | null
  org_registration_no?: string | null
  result_by?: string | null
  certificate_no?: string | null
  certificate_file?: string | null
  stamp_no?: string | null
  linked_repair?: string | null
  suggested_repair?: string | null
  cost?: number | null
  rejection_reason?: string | null
  cancel_reason?: string | null
  auto_generated?: 0 | 1
  legal_reference?: string | null
  valid_until_suggested?: string | null
  /** P1 #9 — loại thiết bị đã có chu kỳ kiểm định (Q3) hay chưa. */
  cycle_configured?: boolean
  findings: InspectionFinding[]
  allowed_transitions: InspectionTransition[]
  can_cancel_submitted: boolean
  can_edit: boolean
}

/** Trường sửa được khi phiếu còn nháp — mirror BE `inspection._EDITABLE`. */
export interface InspectionPatch {
  inspection_org?: string | null
  org_registration_no?: string | null
  planned_date?: string | null
  inspection_date?: string | null
  result?: InspectionResult | null
  certificate_no?: string | null
  certificate_file?: string | null
  stamp_no?: string | null
  valid_until?: string | null
  cost?: number | null
  linked_repair?: string | null
  rejection_reason?: string | null
  cancel_reason?: string | null
  findings?: InspectionFinding[]
}

export interface InspectionTransitionResult {
  name: string
  workflow_state: InspectionState
  docstatus: 0 | 1 | 2
  asset_lifecycle_status?: string | null
  inspection_status?: AssetInspectionStatus | null
  suggested_repair?: string | null
  holds: string[]
}

export interface AssetInspectionStatusInfo {
  asset: string
  requires_inspection: boolean
  inspection_status: AssetInspectionStatus | null
  inspection_legal_deadline: string | null
  deadline_type: string | null
  legal_reference: string | null
  regulation: string | null
  device_type_name: string | null
  last_inspection_date: string | null
  next_inspection_due: string | null
  purchase_date_basis: string | null
  warning: 'red' | 'yellow' | null
  is_locked: boolean
  lock_reasons: string[]
  open_inspection: string | null
}

export interface InspectionDeadlineRule {
  purchased_from?: string | null
  purchased_to?: string | null
  deadline_type: 'Trước khi đưa vào sử dụng' | 'Trước ngày cố định'
  fixed_deadline?: string | null
  legal_reference: string
}

export interface InspectionRegulation {
  name: string
  code: string
  device_type_name: string
  regime: string
  legal_reference: string
  inspection_procedure_ref?: string | null
  cycle_months?: number | null
  cycle_source?: string | null
  required_before_first_use?: 0 | 1
  required_after_major_repair?: 0 | 1
  reminder_days?: string | null
  plan_lead_days?: number | null
  effective_from: string
  effective_to?: string | null
  is_effective?: boolean
  model_count?: number
  asset_count?: number
  deadline_rule: InspectionDeadlineRule[]
  /** P1 #9 — chu kỳ đã cấu hình (> 0 tháng) + vết đổi chu kỳ (Version), mới nhất trước. */
  cycle_configured?: boolean
  cycle_history?: InspectionCycleChange[]
}

export interface InspectionCycleChange {
  at: string
  by: string
  by_name?: string | null
  field: 'cycle_months' | 'cycle_source'
  old: string | number | null
  new: string | number | null
}

export interface InspectionPlanRow {
  asset: string
  asset_name: string | null
  department: string | null
  regulation: string | null
  device_type_name: string | null
  due_date: string
  inspection_status: AssetInspectionStatus | null
  planned_org: string | null
  estimated_cost: number | null
  open_inspection: string | null
}
export interface InspectionPlan {
  year: number
  items: InspectionPlanRow[]
  cost_by_department: { department: string; estimated_cost: number }[]
  total_estimated_cost: number
}

export interface RoadmapRow {
  department: string | null
  /** Tên khoa để hiển thị (BE); `department` (mã) chỉ dùng để lọc/drill. */
  department_name?: string | null
  total: number
  passed: number
  not_inspected: number
  failed: number
  overdue: number
  remaining: number
  completion_pct: number
}
export interface RoadmapProgress {
  as_of: string
  deadline: string | null
  days_left: number | null
  by_department: RoadmapRow[]
  total: RoadmapRow
}

export interface InspectionKpis {
  total: number
  passed: number
  due_soon: number
  overdue: number
  failed: number
  not_inspected: number
  insp001_pct: number | null
  due_60_days: { asset: string; asset_name: string | null; department: string | null; due_date: string }[]
}

export interface InspectionListFilters {
  asset?: string
  department?: string
  regulation?: string
  workflow_state?: string
  result?: string
  inspection_type?: string
  status?: 'overdue'
  from_date?: string
  to_date?: string
}

/** I-01 — danh sách phiếu (quyền + phạm vi khoa do server lọc). */
export async function listInspections(
  filters: InspectionListFilters = {}, scope: 'all' | 'mine' = 'all', page = 1, pageSize = 20,
) {
  return frappeGet<{ items: InspectionListItem[]; total: number; page: number; page_size: number }>(
    `${BASE}.list_inspections`,
    { filters: JSON.stringify(filters), scope, page, page_size: pageSize },
  )
}

/** I-02 — chi tiết + `allowed_transitions[]` (server quyết định nút workflow). */
export async function getInspection(name: string) {
  return frappeGet<InspectionDetail>(`${BASE}.get_inspection`, { name })
}

/** I-03 — lập phiếu Planned (idempotent theo tài sản + loại còn mở). */
export async function createInspection(body: {
  asset: string
  inspection_type: InspectionType
  planned_date?: string
  inspection_org?: string
  linked_repair?: string
}) {
  return frappePost<{ name: string; duplicated: boolean }>(`${BASE}.create_inspection`, body)
}

/** I-04 — sửa trường nháp; `findings` có mặt ⇒ thay toàn bộ bảng hạng mục. */
export async function updateInspection(name: string, data: InspectionPatch) {
  return frappePost<InspectionDetail>(`${BASE}.update_inspection`, {
    name, data: JSON.stringify(data),
  })
}

/** I-05 — thực hiện action workflow (kèm trường cần cho bước đó, vd lý do trả lại). */
export async function transitionInspection(name: string, action: string, data: InspectionPatch = {}) {
  return frappePost<InspectionTransitionResult>(`${BASE}.transition_inspection`, {
    name, action, data: JSON.stringify(data),
  })
}

/** I-06 — huỷ kết quả đã xác nhận (BR-11-30). */
export async function cancelInspection(name: string, reason: string) {
  return frappePost<{ name: string; docstatus: 2; inspection_status: AssetInspectionStatus | null }>(
    `${BASE}.cancel_inspection`, { name, reason },
  )
}

/** I-07 — trạng thái kiểm định của 1 tài sản (khối trên chi tiết tài sản / mobile). */
export async function getAssetInspectionStatus(asset: string) {
  return frappeGet<AssetInspectionStatusInfo>(`${BASE}.get_asset_inspection_status`, { asset })
}

/** I-08 — danh mục phải kiểm định + cờ hiệu lực hôm nay. */
export async function listRegulations() {
  return frappeGet<InspectionRegulation[]>(`${BASE}.list_regulations`)
}

/** I-09 — tạo/sửa danh mục (Inspection Manager). */
export async function saveRegulation(data: Partial<InspectionRegulation>) {
  return frappePost<{ name: string; recompute_enqueued: boolean }>(`${BASE}.save_regulation`, {
    data: JSON.stringify(data),
  })
}

/** I-10 — báo cáo "Kế hoạch kiểm định năm". */
export async function getInspectionPlan(year: number, department = '', regulation = '') {
  return frappeGet<InspectionPlan>(`${BASE}.get_inspection_plan`, { year, department, regulation })
}

/** I-11 — báo cáo "Tiến độ lộ trình TT 24/2026". */
export async function getRoadmapProgress(asOf = '', department = '') {
  return frappeGet<RoadmapProgress>(`${BASE}.get_roadmap_progress`, { as_of: asOf, department })
}

/** I-12 — thẻ dashboard kiểm định. */
export async function getInspectionKpis() {
  return frappeGet<InspectionKpis>(`${BASE}.get_inspection_kpis`)
}

/** I-13 — #19 bản in "Sổ theo dõi kiểm định" của 1 thiết bị (mẫu in chung). */
export async function getInspectionLogPrint(asset: string) {
  return frappeGet<ReportPrint>(`${BASE}.get_inspection_log_print`, { asset })
}
