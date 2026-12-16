// Copyright (c) 2026, AssetCore Team
// API client cho Module IMM-10 — Thu hồi thiết bị (P1-E8, docs/imm-10/05 §P1-E8).
// Mirror BE `assetcore.api.imm10` — route `/recalls/*`, capability `recall.*`.

import type { ReportPrint } from '@/types/reportPrint'
import { frappeGet, frappePost } from './helpers'

const BASE = '/api/method/assetcore.api.imm10'

export type RecallState =
  | 'Draft' | 'Under Review' | 'Active' | 'Reporting' | 'Closed' | 'Not Applicable'

export type RecallTransitionKey =
  | 'submit' | 'return' | 'activate' | 'not_applicable' | 'start_reporting' | 'close'

export type RequiredAction =
  | 'Ngừng sử dụng và trả lại'
  | 'Cách ly chờ khắc phục'
  | 'Khắc phục tại chỗ'
  | 'Tiếp tục sử dụng có lưu ý'
  | 'Kiểm tra và báo cáo'

export type RecallActionStatus =
  | 'Chờ xử lý' | 'Đã cách ly' | 'Đang khắc phục'
  | 'Đã khắc phục' | 'Đã trả lại' | 'Không bị ảnh hưởng (đã kiểm tra)'

export type MatchBasis =
  | 'Serial' | 'Lô' | 'Khoảng ngày sản xuất' | 'Phiên bản phần mềm'
  | 'Model (chưa đủ dữ liệu xác định)' | 'Thêm tay'

export type DeadlineStatus = '' | 'Trong hạn' | 'Đúng hạn' | 'Trễ hạn' | 'Quá hạn'

export interface RecallAffectedModel {
  device_model: string
  udi_di?: string | null
  model_name?: string | null
}

/** Trường sửa được — mirror BE `recall.NOTICE_WRITABLE` + `affected_models`. */
export interface RecallNoticeInput {
  title?: string
  source?: string
  severity?: string | null
  published_date?: string | null
  reference_no?: string | null
  action_required?: string | null
  scope_note?: string | null
  notice_type?: string | null
  recall_level?: string | null
  required_action?: RequiredAction | '' | null
  action_deadline?: string | null
  byt_decision_no?: string | null
  byt_decision_file?: string | null
  report_due_date?: string | null
  report_file?: string | null
  serial_list?: string | null
  lot_list?: string | null
  mfg_date_from?: string | null
  mfg_date_to?: string | null
  software_versions?: string | null
  not_applicable_evidence?: string | null
  not_applicable_file?: string | null
  affected_models?: RecallAffectedModel[]
}

export interface RecallNoticeListItem {
  name: string
  title: string
  source: string
  notice_type: string | null
  required_action: RequiredAction | null
  workflow_state: RecallState
  status: 'Draft' | 'Active' | 'Closed'
  published_date: string | null
  action_deadline: string | null
  report_due_date: string | null
  matched_count: number
  closed_count: number
  open_count: number
  device_model: string | null
  modified: string
}

export interface RecallAction {
  name: string
  recall_notice: string
  asset: string
  asset_name: string | null
  match_basis: MatchBasis
  department: string | null
  department_name: string
  location: string | null
  action_status: RecallActionStatus
  is_blocked: 0 | 1
  action_taken: string | null
  performed_by: string | null
  performed_on: string | null
  evidence: string | null
  linked_repair: string | null
  linked_transfer: string | null
  patient_impact_reported: 0 | 1
  incident_report: string | null
  action_deadline: string | null
  deadline_status: DeadlineStatus | null
  closed_on: string | null
  is_open: boolean
  needs_manual_check: boolean
  /** Chỉ có ở `list_recall_actions`. */
  notice_title?: string
  required_action?: RequiredAction | ''
  notice_state?: RecallState | ''
}

export interface RecallAllowedAction {
  action: RecallTransitionKey
  label: string
  next_state: RecallState
}

export interface RecallNoticeDetail extends Required<Omit<RecallNoticeInput, 'affected_models'>> {
  name: string
  workflow_state: RecallState
  status: 'Draft' | 'Active' | 'Closed'
  device_model: string | null
  match_run_on: string | null
  match_run_by: string | null
  matched_count: number
  closed_count: number
  modified: string
  affected_models: RecallAffectedModel[]
  unmatched_serials: string[]
  serial_count: number
  actions: RecallAction[]
  counts: Record<string, number>
  allowed_actions: RecallAllowedAction[]
  can_edit: boolean
  can_match: boolean
  can_add_action: boolean
  can_block: boolean
  auto_block: boolean
  report_required: boolean
}

export interface RecallMatchResult {
  matched: number
  created: number
  skipped: number
  removed: number
  unmatched_serials: string[]
  matched_count: number
}

export interface RecallActionPatch {
  action_status?: RecallActionStatus
  action_taken?: string | null
  evidence?: string | null
  linked_repair?: string | null
  patient_impact_reported?: 0 | 1
  incident_report?: string | null
  /** 1 ⇒ BE tạo phiếu Asset Repair khắc phục tại chỗ (BR-10-23). */
  create_repair?: 0 | 1
}

export interface RecallResultReport {
  notice: string
  title: string
  workflow_state: RecallState
  source: string
  notice_type: string | null
  required_action: RequiredAction | null
  reference_no: string | null
  byt_decision_no: string | null
  match_run_on: string | null
  summary: {
    affected: number; isolated: number; fixing: number; fixed: number; returned: number
    not_affected: number; pending: number; on_time: number; late: number
    avg_processing_days: number | null
  }
  by_status: Record<string, number>
  by_department: { department: string; department_name: string; total: number; open: number; closed: number }[]
  rows: Pick<RecallAction, 'name' | 'asset' | 'asset_name' | 'department' | 'match_basis'
    | 'action_status' | 'action_taken' | 'closed_on' | 'deadline_status' | 'linked_repair'
    | 'linked_transfer'>[]
  serial_count: number
  unmatched_serials: string[]
}

export interface OpenRecallsWidget {
  items: (Pick<RecallNoticeListItem, 'name' | 'title' | 'workflow_state' | 'required_action'
    | 'action_deadline' | 'report_due_date' | 'matched_count' | 'closed_count' | 'open_count'>
    & { overdue_count: number })[]
  totals: {
    notices: number; under_review: number; open_actions: number
    overdue_actions: number; blocked_assets: number
  }
}

export interface Paged<T> {
  items: T[]
  pagination: { page: number; page_size: number; total: number }
}

export interface RecallNoticeFilters {
  workflow_state?: string
  notice_type?: string
  source?: string
  required_action?: string
  device_model?: string
  search?: string
}

export interface RecallActionFilters {
  recall_notice?: string
  department?: string
  action_status?: string
  asset?: string
  match_basis?: string
  open_only?: 0 | 1
  live_only?: 0 | 1
}

/** R-01 — danh sách thông báo thu hồi. */
export async function listRecallNotices(filters: RecallNoticeFilters = {}, page = 1, pageSize = 20) {
  return frappeGet<Paged<RecallNoticeListItem>>(`${BASE}.list_recall_notices`, {
    filters: JSON.stringify(filters), page, page_size: pageSize,
  })
}

/** R-02 — chi tiết + số đếm + `allowed_actions` (server quyết định nút workflow). */
export async function getRecallNotice(name: string) {
  return frappeGet<RecallNoticeDetail>(`${BASE}.get_recall_notice`, { name })
}

/** R-03 — tạo thông báo (Draft). */
export async function createRecallNotice(data: RecallNoticeInput) {
  return frappePost<RecallNoticeDetail>(`${BASE}.create_recall_notice`, { data: JSON.stringify(data) })
}

/** R-04 — sửa thông báo (phạm vi chỉ sửa ở Draft / Under Review). */
export async function updateRecallNotice(name: string, data: RecallNoticeInput) {
  return frappePost<RecallNoticeDetail>(`${BASE}.update_recall_notice`, {
    name, data: JSON.stringify(data),
  })
}

/** R-05 — nạp CSV serial (cột đầu) từ tệp đã tải lên. */
export async function importRecallSerials(name: string, fileUrl: string) {
  return frappePost<{ imported: number; added: number; total: number }>(
    `${BASE}.import_recall_serials`, { name, file_url: fileUrl },
  )
}

/** R-06 — "Đối chiếu thiết bị". */
export async function runRecallMatch(name: string) {
  return frappePost<RecallMatchResult>(`${BASE}.run_recall_match`, { name })
}

/** R-07 — chuyển trạng thái (kèm bằng chứng "Không áp dụng" / tệp báo cáo khi cần). */
export async function transitionRecallNotice(
  name: string, action: RecallTransitionKey, data: RecallNoticeInput = {},
) {
  return frappePost<RecallNoticeDetail>(`${BASE}.transition_recall_notice`, {
    name, action, data: JSON.stringify(data),
  })
}

/** R-08 — dòng xử lý (server lọc theo khoa / nhà cung cấp). */
export async function listRecallActions(filters: RecallActionFilters = {}, page = 1, pageSize = 50) {
  return frappeGet<Paged<RecallAction>>(`${BASE}.list_recall_actions`, {
    filters: JSON.stringify(filters), page, page_size: pageSize,
  })
}

/** R-09 — thêm tay 1 thiết bị vào thông báo. */
export async function addRecallAction(recallNotice: string, asset: string) {
  return frappePost<RecallAction>(`${BASE}.add_recall_action`, { recall_notice: recallNotice, asset })
}

/** R-10 — cập nhật dòng xử lý. */
export async function updateRecallAction(name: string, data: RecallActionPatch) {
  return frappePost<RecallAction>(`${BASE}.update_recall_action`, { name, data: JSON.stringify(data) })
}

/** R-11 — Recall Manager khoá tay 1 thiết bị (BR-10-24). */
export async function blockRecallAction(name: string, reason: string) {
  return frappePost<RecallAction>(`${BASE}.block_recall_action`, { name, reason })
}

/** R-12 — "Báo cáo kết quả thực hiện thu hồi". */
export async function getRecallResultReport(name: string) {
  return frappeGet<RecallResultReport>(`${BASE}.get_recall_result_report`, { name })
}

/** R-13 — widget "Thông báo thu hồi đang mở". */
export async function getOpenRecallsWidget() {
  return frappeGet<OpenRecallsWidget>(`${BASE}.get_open_recalls_widget`)
}

/** #19 — mã mẫu in E8 (IMM Report Template.report_code). */
export type RecallPrintCode = 'RECALL_AFFECTED_BY_DEPT' | 'RECALL_RESULT'

/** #19 — bản in E8: danh sách thiết bị theo khoa | báo cáo kết quả (mẫu in chung). */
export async function getRecallPrint(name: string, reportCode: RecallPrintCode, department = '') {
  return frappeGet<ReportPrint>(`${BASE}.get_recall_print`, {
    name, report_code: reportCode, ...(department ? { department } : {}),
  })
}
