// Copyright (c) 2026, AssetCore Team
// TypeScript interfaces — IMM-01 Đánh giá nhu cầu & dự toán (Wave 2)

export type RequestType = 'New' | 'Replacement' | 'Upgrade' | 'Add-on'
export type PriorityClass = '' | 'P1' | 'P2' | 'P3' | 'P4'
export type FundingSource = '' | 'NSNN' | 'Tài trợ' | 'Xã hội hóa' | 'BHYT' | 'Khác'

export type NeedsRequestState =
  | 'Draft' | 'Submitted' | 'Reviewing' | 'Prioritized'
  | 'Budgeted' | 'Pending Approval' | 'Approved' | 'Rejected'

export type ProcurementPlanState = 'Draft' | 'Approved' | 'Active' | 'Closed'

export type ScoringCriterion =
  | 'clinical_impact' | 'risk' | 'utilization_gap'
  | 'replacement_signal' | 'compliance_gap' | 'budget_fit'

export interface NeedsPriorityScoringRow {
  name?: string
  idx?: number
  criterion: ScoringCriterion
  score: number  // 1-5
  weight_pct?: number
  weighted?: number
  evidence?: string
}

export interface BudgetEstimateLineRow {
  name?: string
  idx?: number
  budget_section: 'CAPEX' | 'OPEX'
  line_type: string
  year_offset?: number
  qty?: number
  unit_cost: number
  amount?: number
  benchmark_source?: string
  notes?: string
}

export interface NeedsRequestListItem {
  name: string
  request_type: RequestType
  device_model_ref: string
  requesting_department: string
  replacement_for_asset?: string
  owner?: string
  quantity: number
  weighted_score?: number
  priority_class?: PriorityClass
  workflow_state: NeedsRequestState
  request_date: string
  total_capex?: number
  tco_5y?: number
  // Overdue (server-flag SSoT — BE tính theo server-clock, FE chỉ render)
  age_days?: number | null
  is_overdue?: boolean
  // Display names (BE-DC-01-01)
  department_name?: string
  device_model_name?: string
  target_asset_name?: string
  requester_name?: string
}

export interface NeedsRequestListResponse {
  items: NeedsRequestListItem[]
  total: number
  page: number
  page_size: number
}

export interface NeedsRequestDoc {
  name?: string
  request_type: RequestType
  request_date: string
  requesting_department: string
  requesting_department_name?: string
  clinical_head: string
  device_category: string
  device_model_ref?: string
  quantity: number
  target_year: number
  priority_class?: PriorityClass
  weighted_score?: number
  clinical_justification: string
  replacement_for_asset?: string
  utilization_pct_12m?: number
  downtime_hr_12m?: number
  compliance_driven?: 0 | 1
  scoring_rows: NeedsPriorityScoringRow[]
  budget_lines: BudgetEstimateLineRow[]
  total_capex?: number
  total_opex_5y?: number
  tco_5y?: number
  funding_source?: FundingSource
  funding_evidence?: string
  board_approver?: string
  approval_date?: string
  rejection_reason?: string
  procurement_plan?: string
  workflow_state?: NeedsRequestState
  docstatus?: 0 | 1 | 2
  /** Server-driven CTA gating (GATE-8 / LL-FE-51): action-string workflow user
   *  hiện tại được phép (dedupe). Nguồn từ `get_needs_request` — FE gate nút
   *  Phê duyệt/Bác đề xuất theo list này, KHÔNG theo role hardcode. */
  allowed_transitions?: string[]
  // P1-E5 — đối chiếu định mức TT 10/2026/TT-BYT (BE tính, chỉ đọc trừ 3 trường cuối)
  equipment_type?: string | null
  norm_ref?: string | null
  norm_max_qty?: number | null
  current_qty?: number | null
  in_procurement_qty?: number | null
  remaining_norm?: number | null
  exceeds_norm?: 0 | 1
  norm_checked_on?: string | null
  norm_exception_reason?: string | null
  norm_adjustment_file?: string | null
}

export interface NeedsRequestFilters {
  workflow_state?: NeedsRequestState | NeedsRequestState[]
  requesting_department?: string
  request_type?: RequestType
  priority_class?: PriorityClass
  target_year?: number
  /** SSoT overdue: BE lọc phiếu treo > 30 ngày ở Submitted/Reviewing (server-clock). */
  overdue?: 0 | 1
}

export interface ProcurementPlanLineRow {
  name?: string
  idx?: number
  needs_request: string
  priority_rank?: number
  weighted_score?: number
  allocated_budget: number
  target_quarter?: '' | 'Q1' | 'Q2' | 'Q3' | 'Q4'
  status?: 'Pending Spec' | 'In Spec' | 'In Procurement' | 'Awarded' | 'Cancelled'
}

export interface ProcurementPlanListItem {
  name: string
  plan_period: 'Q1' | 'Q2' | 'Q3' | 'Q4' | 'Annual'
  plan_year: number
  budget_envelope: number
  allocated_capex?: number
  utilization_pct?: number
  workflow_state: ProcurementPlanState
}

export interface DemandForecastItem {
  name: string
  forecast_year: number
  horizon_years: number
  device_category?: string
  projected_qty?: number
  projected_capex?: number
  accuracy_prev?: number
}

export interface DashboardKpis {
  backlog_over_30d: number
  by_state: Record<string, number>
  g01_pass_rate: number
  envelope_utilization: number
}

// ─── P1-E5 — Tiêu chuẩn định mức (TT 10/2026/TT-BYT) ──────────────────────────
// Khớp services/imm01_norm.py (NormState / NormAction / evaluate / get_norm).

export type NormState =
  | 'Draft' | 'Pending Approval' | 'Issued' | 'Published' | 'Superseded' | 'Expired'

export interface NormEvaluationLine {
  scope: 'department' | 'hospital'
  norm_ref: string
  norm_line: string
  decision_no: string
  department: string | null
  norm_max_qty: number
  current_qty: number
  in_procurement_qty: number
  remaining_norm: number
  exceeds_norm: 0 | 1
  max_unit_price: number | null
}

export interface NormEvaluation {
  equipment_type: string | null
  norm_ref: string | null
  norm_line: string | null
  norm_max_qty: number | null
  current_qty: number
  in_procurement_qty: number
  remaining_norm: number | null
  exceeds_norm: 0 | 1
  message: string | null
  message_code: string | null
  scope: 'department' | 'hospital' | null
  has_norm: boolean
  check_enabled: boolean
  max_unit_price: number | null
  lines: NormEvaluationLine[]
}

export interface EquipmentType {
  name: string
  type_code: string
  type_name: string
  parent_type?: string | null
  parent_type_name?: string | null
  is_active: 0 | 1
  description?: string | null
  model_count?: number
  asset_count?: number
}

export interface EquipmentTypeListResponse {
  items: EquipmentType[]
  pagination: { page: number; page_size: number; total: number }
  /** false khi IMM Device Model chưa có trường chủng loại (chờ E1). */
  model_link_available: boolean
}

export interface EquipmentNormLine {
  name?: string
  idx?: number
  equipment_type: string
  equipment_type_name?: string
  department?: string | null
  department_name?: string | null
  max_quantity: number
  max_unit_price?: number | null
  basis_note?: string | null
}

export interface EquipmentNormListItem {
  name: string
  decision_no: string
  decision_date?: string | null
  valid_from: string
  valid_to?: string | null
  workflow_state: NormState
  status?: string
  published_on?: string | null
  superseded_by?: string | null
  line_count: number
}

export interface EquipmentNormListResponse {
  items: EquipmentNormListItem[]
  pagination: { page: number; page_size: number; total: number }
}

export interface NormOverlap {
  norm: string
  decision_no: string
  equipment_type: string
  department: string | null
}

export interface EquipmentNormDoc {
  name: string
  decision_no: string
  decision_date?: string | null
  issued_by?: string | null
  decision_file?: string | null
  legal_reference?: string | null
  valid_from: string
  valid_to?: string | null
  workflow_state: NormState
  docstatus: 0 | 1 | 2
  published_on?: string | null
  publication_url?: string | null
  superseded_by?: string | null
  lines: EquipmentNormLine[]
  allowed_transitions: { action: string; next_state: NormState }[]
  can_edit: boolean
  can_publish_edit: boolean
  overlaps: NormOverlap[]
}

export type EquipmentNormPayload = Partial<Pick<EquipmentNormDoc,
  'decision_no' | 'decision_date' | 'issued_by' | 'decision_file' | 'legal_reference'
  | 'valid_from' | 'valid_to' | 'published_on' | 'publication_url'>> & {
  lines?: EquipmentNormLine[]
}

export interface NormStatusRow {
  norm_ref: string
  decision_no: string
  equipment_type: string
  equipment_type_name: string
  department: string | null
  department_name: string | null
  max_quantity: number
  max_unit_price: number | null
  basis_note: string | null
  current_qty?: number
  in_procurement_qty?: number
  remaining?: number
}

export interface NormStatusReport {
  on_date: string
  public: boolean
  rows: NormStatusRow[]
}
