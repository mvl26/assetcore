// Copyright (c) 2026, AssetCore Team
// Types — P1-E5 tài chính tài sản (docs/imm-00/05 §P1-E5, F-01…F-14).
// Khoá khớp đúng payload BE: services/cost_ledger.py, depreciation_tt141.py,
// asset_finance.py, accounting/erpnext_adapter.py.

export type CostType =
  | 'Mua sắm' | 'Lắp đặt, vận chuyển' | 'Đào tạo' | 'Bảo trì dự phòng' | 'Sửa chữa'
  | 'Phụ tùng, vật tư' | 'Hiệu chuẩn' | 'Kiểm định' | 'Hợp đồng dịch vụ'
  | 'Năng lượng, vận hành' | 'Xử lý cuối đời' | 'Thu từ thanh lý'

export type CostBearer = 'Bệnh viện' | 'Nhà cung cấp' | 'Theo hợp đồng dịch vụ'

export interface Pagination { page: number; page_size: number; total: number }

/** F-01 `get_asset_tco`. */
export interface AssetTco {
  asset: string
  gross: number
  by_cost_type: Partial<Record<CostType, number>>
  total: number
  cosr_pct: number | null
  tco_5y_estimate: number | null
  tco_5y_gap: number | null
  has_entries: boolean
  can_create_manual: boolean
}

/** F-02 `list_cost_entries` — 1 dòng sổ chi phí. */
export interface CostEntry {
  name: string
  asset: string
  posting_date: string
  cost_type: CostType
  amount: number
  parts_component: number
  status: 'Active' | 'Cancelled'
  source_doctype: string
  source_name: string
  is_manual: 0 | 1
  department?: string | null
  device_model?: string | null
  funding_source?: string | null
  period_from?: string | null
  period_to?: string | null
  note?: string | null
  cancelled_on?: string | null
  cancel_reason?: string | null
}

export interface CostEntryList { rows: CostEntry[]; pagination: Pagination }

/** F-04 `get_tco_report` — 1 nhóm (thiết bị / model / khoa). */
export interface TcoReportRow {
  key: string
  label: string
  gross: number
  total: number
  cosr_pct: number | null
  by_cost_type: Partial<Record<CostType, number>>
  /** P1 #26 — so `tco_5y` ước tính (chỉ các thiết bị truy được tới đề xuất nhu cầu). */
  asset_count?: number
  tco_5y_asset_count?: number
  tco_5y_estimate?: number | null
  tco_5y_actual?: number | null
  tco_5y_gap?: number | null
}

export interface TcoReport {
  group_by: 'asset' | 'device_model' | 'department'
  cost_types: CostType[]
  rows: TcoReportRow[]
  totals: Record<string, number>
}

/** F-13/F-14 — ô chi phí trên phiếu nguồn. */
export type CostSourceDoctype = 'PM Work Order' | 'Asset Repair' | 'IMM Asset Calibration' | 'IMM Asset Inspection'

export interface SourceCosts {
  doctype: CostSourceDoctype
  name: string
  total_field?: string
  input_fields?: string[]
  cost_bearer?: CostBearer | null
  can_edit_costs: boolean
  [field: string]: unknown
}

/** F-05 — luật hao mòn TT 141/2025. */
export interface WearRateRule {
  name: string
  rule_code: string
  asset_class_name: string
  applies_to_regime?: string | null
  useful_life_years: number
  annual_wear_rate: number
  legal_reference: string
  effective_from: string
  effective_to?: string | null
  description?: string | null
  is_effective?: boolean
  category_count?: number
  /** P1 #11 — thứ tự phiên bản trong (loại tài sản, chế độ kế toán), theo «hiệu lực từ». */
  version_no?: number
  version_count?: number
}

export interface WearRateRuleList {
  rows: WearRateRule[]
  can_configure: boolean
  regime?: string | null
  applies: boolean
  /** P1 #11 — nhóm tài sản chưa gán tỷ lệ ⇒ không sinh hao mòn (không áp mặc định). */
  unconfigured_category_count?: number
  unconfigured_categories?: string[]
}

/** P1 #11 F-05b — kết quả kiểm tra / nhập bảng tỷ lệ từ Excel (từng dòng). */
export interface WearRateImportRow {
  row: number | null
  rule_code: string | null
  asset_class_name: string | null
  action: 'created' | 'updated' | null
  superseded: string | null
  errors: string[]
}

export interface WearRateImportResult {
  rows: WearRateImportRow[]
  total: number
  error_count: number
  dry_run: boolean
  committed: boolean
}

export interface WearRateRulePayload {
  name?: string
  rule_code?: string
  asset_class_name: string
  applies_to_regime?: string
  useful_life_years: number | null
  annual_wear_rate?: number | null
  legal_reference: string
  effective_from: string
  effective_to?: string | null
  description?: string
  categories?: string[]
}

/** F-07 `get_accounting_status`. */
export interface AccountingStatus {
  enabled: boolean
  reason: string | null
  company?: string | null
  erpnext_installed: boolean
  mapping_count: number
  can_configure: boolean
}

export type PostingStatus = 'Pending' | 'Drafted' | 'Submitted' | 'Cancelled' | 'Skipped' | 'Failed'

export interface AccountingPosting {
  name: string
  event_type: string
  status: PostingStatus
  period?: string | null
  amount: number
  source_doctype: string
  source_name: string
  company?: string | null
  journal_entry?: string | null
  message?: string | null
  attempts?: number
  creation?: string
  can_retry: boolean
}

export interface AccountingPostingList { rows: AccountingPosting[]; pagination: Pagination }

export interface AccountingMapping {
  name?: string
  company: string
  accounting_regime?: string | null
  asset_category: string
  funding_source?: string | null
  is_active: 0 | 1
  asset_account?: string | null
  accumulated_wear_account?: string | null
  wear_expense_account?: string | null
  offset_account_on_increase?: string | null
  donation_offset_account?: string | null
  disposal_loss_account?: string | null
  disposal_income_account?: string | null
  proceeds_payable_account?: string | null
  proceeds_receivable_account?: string | null
  surplus_offset_account?: string | null
  account_errors?: { field: string; value: string }[]
}

export interface AccountingMappingList {
  rows: AccountingMapping[]
  can_configure: boolean
  erpnext_installed: boolean
}

export interface ReconciliationRow {
  account: string
  funding_source: string
  assetcore_amount: number
  gl_balance: number
  diff: number
}

export interface Reconciliation {
  company: string
  period: string
  rows: ReconciliationRow[]
  has_diff: boolean
}

