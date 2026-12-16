export type DocStatus = 'Draft' | 'Pending Review' | 'Approved' | 'Rejected' | 'Expired' | 'Superseded'

export interface DocumentKPIs {
  total_active: number
  expiring_90d: number
  expired_not_renewed: number
  assets_missing_docs: number
}

export type { AssetDocumentItem, AssetDocumentDetail, DocumentFilters, DocumentRequest, DashboardStats } from '@/api/imm05'

// ─── P1-E3 — Kiểm kê thiết bị, hồ sơ tài sản bị mất, BC-15 (docs/imm-05/05 §P1-E3) ─────
// Hình dạng theo CODE BE (services/imm05_stocktake.py, imm05_public_asset.py) — chỗ lệch
// với bảng doc 05 §P1-E3 đã ghi chú tại từng khoá.

export type StocktakeType = 'Định kỳ năm' | 'Đột xuất' | 'Bàn giao' | 'Theo yêu cầu kiểm toán'
export type StocktakeState = 'Draft' | 'Approved' | 'In Progress' | 'Reconciling' | 'Closed' | 'Cancelled'
export type ScanStatus = 'Chưa kiểm' | 'Có' | 'Không tìm thấy' | 'Thừa'
export type ActualCondition = 'Tốt' | 'Hoạt động nhưng cần sửa' | 'Hỏng' | 'Không sử dụng' | 'Chờ thanh lý'
export type ScanMethod = 'QR' | 'Nhập tay' | 'Hội đồng xác nhận'
export type DiscrepancyType = 'Không' | 'Thiếu' | 'Thừa' | 'Sai vị trí' | 'Sai tình trạng'
export type LineResolution = 'Cập nhật vị trí' | 'Cập nhật tình trạng' | 'Ghi tăng tài sản'
  | 'Tài sản của bên khác' | 'Lập hồ sơ thiếu mất' | 'Tìm thấy sau'
export type LossCaseState = 'Draft' | 'Investigating' | 'Submitted to Authority' | 'Decided' | 'Written Off' | 'Found'
export type AuthorityLevel = 'Đơn vị tự quyết' | 'Cơ quan cấp trên' | 'Bộ, UBND tỉnh'
export type CommitteeRole = 'Chủ tịch hội đồng' | 'Thành viên hội đồng' | 'Thư ký' | 'Tổ kiểm kê' | 'Kế toán tài sản'

export interface WorkflowTransition { action: string; next_state: string }

/** Danh sách có phân trang — BE trả `{items, pagination}` (doc ghi `{items,total,page,page_size}`). */
export interface StocktakePage<T> {
  items: T[]
  pagination: { page: number; page_size: number; total: number }
}

/** S-01 item. */
export interface StocktakeListItem {
  name: string
  title: string
  stocktake_type: StocktakeType
  reference_date: string | null
  start_date: string | null
  end_date: string | null
  workflow_state: StocktakeState | null
  status: StocktakeState
  book_count: number
  checked_count: number
  found_count: number
  missing_count: number
  surplus_count: number
  mislocated_count: number
  location_rate: number
}

/** Bộ lọc S-01 — khoá `status` (doc ghi `workflow_state`). */
export interface StocktakeListFilters {
  status?: string
  stocktake_type?: string
  year?: string | number
  search?: string
}

export interface StocktakeCommitteeMember {
  user: string | null
  full_name?: string | null
  committee_role: CommitteeRole | string
  department?: string | null
}

export interface StocktakeProgressRow {
  department: string | null
  department_name: string | null
  total: number
  checked: number
  found: number
  missing: number
}

/** S-02 — doc + số đếm (trường `*_count` trên doc, KHÔNG có object `counts`) + cờ. */
/** S-02 `close_blocker` — lý do chưa đóng được phiên (BE `close_blockers`). */
export interface StocktakeCloseBlocker {
  code: string
  title: string
  message: string
}

export interface StocktakeDoc {
  name: string
  title: string
  stocktake_type: StocktakeType
  reference_date: string | null
  start_date: string | null
  end_date: string | null
  decision_no: string | null
  decision_file: string | null
  minutes_file: string | null
  notes: string | null
  workflow_state: StocktakeState | null
  status: StocktakeState
  docstatus: number
  accounting_regime?: string | null
  opened_at?: string | null
  closed_at?: string | null
  scope_departments: { department: string; department_name: string }[]
  scope_categories: { asset_category: string; category_name: string }[]
  committee: StocktakeCommitteeMember[]
  book_count: number
  checked_count: number
  found_count: number
  missing_count: number
  surplus_count: number
  mislocated_count: number
  wrong_condition_count: number
  unchecked_count: number
  location_rate: number
  progress_by_department: StocktakeProgressRow[]
  allowed_transitions: WorkflowTransition[]
  can_edit: 0 | 1
  can_scan: 0 | 1
  can_resolve: 0 | 1
  can_mark_missing: 0 | 1
  can_upload_minutes: 0 | 1
  can_approve_adjustment: 0 | 1
  /** Câu tiếng Việt vì sao chưa đóng được phiên (chỉ khi Reconciling), hoặc null. */
  /** Chỉ có khi Reconciling; null = đóng được. `message` hiển thị cho người dùng. */
  close_blocker: StocktakeCloseBlocker | null
}

export interface StocktakePayload {
  title?: string
  stocktake_type?: string
  reference_date?: string | null
  start_date?: string | null
  end_date?: string | null
  decision_no?: string | null
  decision_file?: string | null
  notes?: string | null
  minutes_file?: string | null
  scope_departments?: string[]
  scope_categories?: string[]
  committee?: StocktakeCommitteeMember[]
}

/** S-05 item (`_line_payload` + tên khoa). */
export interface StocktakeLine {
  name: string
  stocktake: string
  asset: string | null
  asset_code: string | null
  asset_name: string | null
  asset_category?: string | null
  is_third_party: 0 | 1
  book_department: string | null
  book_department_name?: string | null
  book_location: string | null
  book_lifecycle_status?: string | null
  actual_department: string | null
  actual_department_name?: string | null
  actual_location: string | null
  actual_condition: ActualCondition | null
  scan_status: ScanStatus
  scan_method?: ScanMethod | null
  discrepancy_type: DiscrepancyType
  condition_mismatch: 0 | 1
  scan_count: number
  scanned_by: string | null
  scanned_at: string | null
  photo: string | null
  surplus_description: string | null
  surplus_serial: string | null
  resolution: LineResolution | null
  resolution_ref_doctype: string | null
  resolution_ref: string | null
  resolution_note: string | null
  accounting_approved: 0 | 1
  book_value: number
  book_accumulated_wear: number
  book_residual_value: number
  /** BR-05-E3-14 — hướng xử lý hợp lệ cho loại chênh lệch của dòng. */
  allowed_resolutions: LineResolution[]
}

/** Bộ lọc S-05 — code dùng `discrepancy_only`/`unresolved_only` (doc ghi `unresolved`). */
export interface StocktakeLineFilters {
  scan_status?: string
  discrepancy_type?: string
  department?: string
  discrepancy_only?: 0 | 1
  unresolved_only?: 0 | 1
  search?: string
}

/** S-06 — `not_found` là KẾT QUẢ (không phải lỗi) ⇒ mở form dòng thừa. */
export type ScanResult =
  | { result: 'found'; duplicate: 0 | 1; line: StocktakeLine }
  | { result: 'not_found'; code: string; can_record_surplus: 0 | 1 }

/** S-07 payload — khoá theo code (`department`/`location`/`condition`/`serial`). */
export interface SurplusPayload {
  photo: string
  surplus_description: string
  serial?: string
  code?: string
  department: string
  location?: string
  condition?: string
  method?: ScanMethod
}

export interface StocktakeMinutes {
  html: string
  template: { name: string; report_name: string; form_no: string; version: string }
  regime: string
  totals: Record<string, number>
  row_count: number
}

export interface LocationRateTrendRow {
  year: number
  stocktake: string
  title: string
  book_count: number
  found_count: number
  missing_count: number
  location_rate: number
}

/** L-01 item. */
export interface LossCaseListItem {
  name: string
  asset: string
  asset_name: string | null
  department: string | null
  department_name: string | null
  source_stocktake: string | null
  discovered_date: string | null
  investigation_deadline: string | null
  days_to_deadline: number | null
  workflow_state: LossCaseState | null
  status: LossCaseState
  book_value: number
  decision_no: string | null
}

export interface LossResponsiblePerson {
  person_name: string
  user?: string | null
  position?: string | null
  liability_amount?: number | null
}

/** L-02. */
export interface LossCaseDoc {
  name: string
  asset: string
  asset_name: string | null
  department: string | null
  department_name: string | null
  source_stocktake: string | null
  stocktake_title: string | null
  source_line: string | null
  discovered_date: string | null
  investigation_deadline: string | null
  writeoff_deadline: string | null
  book_value: number
  book_accumulated_wear: number
  book_residual_value: number
  cause: string | null
  responsible_persons: LossResponsiblePerson[]
  compensation_amount: number | null
  proposal_form_file: string | null
  authority_level: AuthorityLevel | '' | null
  found_note: string | null
  decision_no: string | null
  decision_date: string | null
  decision_file: string | null
  book_writeoff_date: string | null
  workflow_state: LossCaseState | null
  status: LossCaseState
  docstatus: number
  allowed_transitions: WorkflowTransition[]
  can_edit: 0 | 1
  days_to_deadline: number | null
}

export interface PublicAssetColumn { key: string; label: string; fmt: 'Tiền' | 'Số' | 'Ngày' | 'Text' | string }
export interface PublicAssetMovementGroup { reason: string; count: number; original_cost: number }

/** R-01 — code trả `increases`/`decreases` (doc ghi `movements{increase,decrease}`). */
export interface PublicAssetReport {
  period_from: string
  period_to: string
  template: { name: string; report_name: string; form_no: string; version: string }
  columns: PublicAssetColumn[]
  rows: Record<string, unknown>[]
  totals: Record<string, number>
  count: number
  increases: PublicAssetMovementGroup[]
  decreases: PublicAssetMovementGroup[]
  excluded_note?: string
  /** Hạn nộp kỳ này theo Hồ sơ bệnh viện `report_deadlines`; null = chưa khai (Q6). */
  deadline?: string | null
  /** Tổng theo nguồn vốn (`funding_source` rỗng = chưa ghi nguồn vốn). */
  by_funding_source: PublicAssetFundingGroup[]
  /** Giá trị lọc đọc từ Select `AC Asset` (BE). */
  filter_options: { funding_source?: string[]; asset_origin?: string[] }
}

/** P1 #17 R-04 — công khai tài sản công NĐ 186/2025 Đ104–Đ105: một phần (mẫu có phiên bản). */
export interface PublicDisclosureSection {
  template: { name: string; report_name: string; form_no: string; version: string;
    columns: PublicAssetColumn[]; form_confirmed: boolean }
  rows: Record<string, unknown>[]
  totals: Record<string, number>
  count: number
}

export type PublicDisclosureKey = 'formation' | 'usage' | 'disposal'

export interface PublicDisclosureReport {
  period_from: string
  period_to: string
  legal_basis: string
  excluded_note?: string
  sections: Record<PublicDisclosureKey, PublicDisclosureSection>
}

export interface PublicAssetFundingGroup {
  funding_source: string
  count: number
  original_cost: number
  accumulated_wear: number
  residual_value: number
}

export interface PublicAssetReportFilters {
  period_from: string
  period_to: string
  department?: string
  category?: string
  funding_source?: string
  asset_origin?: string
}

// ─── P1-E1 #22 — Danh mục thiết bị theo loại A/B/C/D (NĐ98, BR-05-34) ─────────

export interface DeviceClassRegisterFilters {
  byt_device_class?: string
  department?: string
  asset_category?: string
  /** Rỗng ⇒ BE bỏ tài sản đã thanh lý. */
  lifecycle_status?: string
}

export interface DeviceClassRegisterRow {
  byt_device_class: string
  department: string
  department_name: string
  device_model: string
  model_name: string
  manufacturer: string
  asset_count: number
  registration_no: string
  registration_expiry: string
  registration_source: '' | 'Asset Document' | 'Device Model'
}

export interface DeviceClassSummary {
  byt_device_class: string
  asset_count: number
  model_count: number
  department_count: number
}

export interface DeviceClassRegister {
  rows: DeviceClassRegisterRow[]
  totals: Record<string, number>
  total_assets: number
  by_class: DeviceClassSummary[]
}
