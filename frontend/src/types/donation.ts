// Copyright (c) 2026, AssetCore Team
// Kiểu dữ liệu — IMM-04 §P1-E7 Tiếp nhận thiết bị tài trợ, viện trợ, tặng cho.
// SSoT hình dạng: `assetcore/services/donation.py` (`get_donation_offer`,
// `list_donation_offers`, `allowed_actions`, `_allocation_preview`, `_criterion_dict`).
// Tên trường khớp DocType `IMM Donation Offer` / `IMM Donation Item` /
// `IMM Donation Criterion` / `IMM Donation Cost`.

/** `workflow_state` của «IMM-04 Donation Offer Workflow» (services/donation.py `DonState`). */
export type DonationState =
  | 'Received' | 'Technical Assessment' | 'Committee Review' | 'Pending Decision'
  | 'Accepted' | 'Received in Hospital' | 'Closed' | 'Declined' | 'Withdrawn' | 'Cancelled'

/** Khoá API của `transition_donation_offer.action` (`ACTION_KEYS`) + `cancel` (BR-04-49). */
export type DonationActionKey =
  | 'send_assessment' | 'withdraw' | 'submit_committee' | 'return_assessment' | 'decline'
  | 'submit_decision' | 'decline_decision' | 'accept' | 'confirm_received' | 'cancel'

export interface DonationListItem {
  name: string
  donor_name: string
  donor_type: string
  donation_form: string
  receiving_department: string
  receiving_department_name?: string | null
  workflow_state: DonationState
  docstatus: number
  recognized_value: number
  unit_count: number
  has_used_equipment: 0 | 1
  assessment_score: number
  critical_fail: 0 | 1
  commissioning_count: number
  commissioning_closed_count: number
  creation?: string | null
}

export interface DonationListResult {
  items: DonationListItem[]
  pagination: { page: number; page_size: number; total: number }
}

export interface DonationListFilters {
  workflow_state?: string
  donor_type?: string
  donation_form?: string
  receiving_department?: string
  year?: number | string
  search?: string
}

export interface DonationItem {
  name?: string
  idx?: number
  device_model?: string | null
  device_model_name?: string | null
  model_description?: string | null
  qty: number
  condition: string
  manufacture_year?: number | null
  serial_nos?: string | null
  registration_no?: string | null
  import_permit_no?: string | null
  declared_unit_value?: number | null
  recognized_unit_value?: number | null
  condition_report_file?: string | null
  decontamination_confirmed?: 0 | 1 | null
  remaining_life_years?: number | null
  /** Kết quả đối chiếu định mức (chỉ đọc, BR-04-36). */
  norm_status?: string | null
}

export interface DonationCriterion {
  name: string
  idx: number
  criterion_group: string
  question: string
  is_critical: 0 | 1
  answer: '' | 'Đạt' | 'Không đạt' | 'Không áp dụng'
  evidence?: string | null
  note?: string | null
  template_item?: string | null
  /** 1 = câu pháp lý lưu hành bị khoá Không đạt vì thiếu số lưu hành/GPNK (BR-04-34). */
  locked: 0 | 1
}

export interface DonationFailedCriterion {
  idx: number
  question: string
  is_critical: 0 | 1
  criterion_group: string
  note?: string | null
}

export interface DonationCost {
  cost_type: string
  amount: number
  note?: string | null
}

export interface DonationCommissioning {
  name: string
  workflow_state: string
  docstatus: number
  final_asset?: string | null
  donation_unit_index?: number | null
  donation_item_row?: string | null
  vendor_serial_no?: string | null
  purchase_price?: number | null
}

export interface DonationAllowedAction {
  action: DonationActionKey
  /** Nhãn hành động workflow (tiếng Việt, đúng chuỗi BE). */
  label: string
  to_state: DonationState
  /** Có giá trị ⇒ chưa đủ điều kiện; nút hiện xám + tooltip lý do. */
  blocked_reason: string | null
}

export interface DonationAllocationUnit {
  row: string
  idx: number
  unit: number
  device_model?: string | null
  value: number
}

export interface DonationAllocationPreview {
  units: DonationAllocationUnit[]
  total?: number
  error: string | null
}

export interface DonationOfferDoc {
  name: string
  docstatus: number
  workflow_state: DonationState
  donor_name: string
  donor_type: string
  donor_country?: string | null
  donor_contact?: string | null
  contract_ref?: string | null
  donation_form: string
  program_name?: string | null
  linked_needs_request?: string | null
  receiving_department: string
  receiving_department_name?: string | null
  conditions_attached?: string | null
  items: DonationItem[]
  has_used_equipment?: 0 | 1
  checklist_template?: string | null
  assessment_score?: number | null
  critical_fail?: 0 | 1
  used_equipment_permit_file?: string | null
  norm_exceed_reason?: string | null
  assessment: DonationCriterion[]
  failed_criteria: DonationFailedCriterion[]
  committee_conclusion?: string | null
  remediation_plan?: string | null
  committee_minutes_file?: string | null
  authority_level?: string | null
  authority_rule_ref?: string | null
  decision_no?: string | null
  decision_date?: string | null
  decision_file?: string | null
  valuation_method?: string | null
  recognized_value?: number | null
  valuation_file?: string | null
  hospital_costs?: DonationCost[]
  received_date?: string | null
  handover_minutes?: string | null
  commissioning_count?: number | null
  commissioning_closed_count?: number | null
  decline_reason?: string | null
  cancel_reason?: string | null
  state_changed_on?: string | null
  amended_from?: string | null
  // ── Trường tính của `get_donation_offer` ──
  commissionings: DonationCommissioning[]
  allowed_actions: DonationAllowedAction[]
  can_edit: 0 | 1
  can_answer: 0 | 1
  editable_fields: string[]
  allocation_preview: DonationAllocationPreview
  days_in_state: number | null
}

export interface DonationAnswer {
  row: string
  answer?: string
  note?: string
  evidence?: string
}

export interface DonationAnswerResult {
  name: string
  assessment_score: number
  critical_fail: 0 | 1
  assessment: DonationCriterion[]
}

export interface DonationPrint {
  title: string
  html: string
}

export type DonationPrintTemplate = 'assessment_sheet' | 'decline_letter'

/** `preview_donation_rules` — xem trước, không ghi. */
export interface DonationRulesPreview {
  norm: { idx: number; exceeds_norm: 0 | 1; has_norm: boolean; norm_status?: string; message?: string }[]
  authority_level: string | null
  legal_reference: string | null
  authority_error: string | null
  allocation: DonationAllocationPreview
}

/** Một nhóm bên tặng của `get_annual_donation_report` (RP-E7-01). */
export interface DonationAnnualRow {
  donor_name: string
  donor_type: string
  donation_form: string
  offers: number
  accepted: number
  declined: number
  units_accepted: number
  recognized_value: number
  /** % chấp nhận trên số hồ sơ đã có kết luận; `null` khi chưa hồ sơ nào kết luận. */
  acceptance_rate: number | null
}

/** `get_annual_donation_report` — tài trợ theo năm (NĐ 186/2025 Đ104). */
export interface DonationAnnualReport {
  year: number
  rows: DonationAnnualRow[]
  totals: Omit<DonationAnnualRow, 'donor_name' | 'donor_type' | 'donation_form'>
}
