// Copyright (c) 2026, AssetCore Team
// Types — IMM-03 Vendor Eval & Procurement Decision

export type EvalState = 'Draft' | 'Open RFQ' | 'Quotation Received' | 'Evaluated' | 'Cancelled'
export type DecisionState =
  | 'Draft' | 'Method Selected' | 'Negotiation' | 'Award Recommended'
  | 'Pending Approval' | 'Awarded' | 'Contract Signed' | 'PO Issued' | 'Cancelled'
export type AvlState = 'Draft' | 'Approved' | 'Conditional' | 'Suspended' | 'Expired'

export type ProcurementMethod =
  | 'Chỉ định thầu' | 'Chào hàng cạnh tranh' | 'Đấu thầu rộng rãi'
  | 'Mua sắm trực tiếp' | 'Mua sắm tập trung'

export interface VendorEvalCandidate {
  name?: string
  idx?: number
  supplier: string
  supplier_name?: string
  in_avl?: 0 | 1
  sign_off_non_avl?: string
  scores?: string  // JSON
  weighted_score?: number
  notes?: string
}

export interface VendorQuotationLine {
  name?: string; idx?: number
  candidate_supplier: string
  candidate_supplier_name?: string
  quotation_no?: string
  quotation_date?: string
  quotation_validity: string
  price: number
  currency?: string
  payment_terms?: string
  delivery_days?: number
  warranty_months?: number
  attachment?: string
}

export interface EvalListItem {
  name: string
  spec_ref: string
  draft_date: string
  workflow_state: EvalState
  recommended_candidate?: string
  vendor_name?: string
  tech_spec_ref_name?: string
}

export interface EvalDoc {
  name?: string
  spec_ref: string
  draft_date: string
  weighting_scheme?: string
  candidates: VendorEvalCandidate[]
  quotations: VendorQuotationLine[]
  criteria: { group: string; criterion: string; weight_pct: number; scorer_role?: string }[]
  recommended_candidate?: string
  // INV-VE-TIE (§IV.7): BE đặt cờ khi ≥2 candidate đồng hạng nhất (cùng weighted_score
  // tối đa) ⇒ recommended_candidate rỗng. `tied_candidates` = CSV supplier (sorted asc).
  // FE chỉ ĐỌC verbatim 2 field này, KHÔNG tự tính tie từ điểm.
  has_top_tie?: 0 | 1
  tied_candidates?: string
  workflow_state?: EvalState
  docstatus?: 0 | 1 | 2
  // Server-driven CTA (GATE-8 / LL-FE-51): tập ACTION workflow hợp lệ cho state
  // hiện tại (SoT = BE `_EVAL_VALID_TRANSITIONS`, parity get_decision). FE gate nút
  // CTA theo tập này, KHÔNG hardcode client-map TRANSITIONS_BY_STATE. Optional: BE
  // cũ chưa reload → undefined → degrade an toàn (0 nút transition).
  allowed_transitions?: string[]
}

export interface AvlListItem {
  name: string
  supplier: string
  vendor_name?: string
  device_category: string
  device_category_name?: string
  workflow_state: AvlState
  valid_from: string
  valid_to: string
  // Server-driven CTA (GATE-8 / LL-FE-51): tập ACTION workflow hợp lệ cho state
  // hiện tại — SoT = BE `_AVL_VALID_TRANSITIONS` (parity get_decision/get_evaluation),
  // đã LỌC theo capability/role của caller. FE gate nút Phê duyệt / Đình chỉ /
  // Phục hồi Approved theo tập này — KHÔNG hardcode `workflow_state === 'X'`.
  // Optional: BE cũ chưa reload → undefined → degrade an toàn (0 nút, không dead-control).
  allowed_transitions?: string[]
}

export interface DecisionListItem {
  name: string
  spec_ref: string
  winner_supplier?: string
  winner_supplier_name?: string
  vendor_name?: string
  awarded_price?: number
  envelope_check_pct?: number
  workflow_state: DecisionState
  ac_purchase_ref?: string
  creation: string
}

/** Nhóm TBYT theo TT 57/2025/TT-BYT — value khớp `options` DocType IMM Procurement Item. */
export type Tt57Group =
  | 'Nhóm 1' | 'Nhóm 2' | 'Nhóm 3' | 'Nhóm 4' | 'Nhóm 5' | 'Nhóm 6' | 'Không phân nhóm'
export type Tt57Evidence =
  | 'Chứng nhận hợp chuẩn' | 'Kết quả đánh giá sự phù hợp' | 'Tài liệu của chủ sở hữu'
export type ProcurementContractModel =
  | 'Mua đứt' | 'Đặt thiết bị' | 'Hợp đồng theo khối lượng dịch vụ' | 'Thuê'

/** Dòng hàng hoá của Quyết định mua sắm (child `IMM Procurement Item`). */
export interface ProcurementItem {
  name?: string
  device_model?: string
  /** Loại TTBYT A–D lấy từ model (fetch, chỉ đọc — P1 #25). */
  byt_device_class?: string
  item_description: string
  quantity?: number
  contract_model?: ProcurementContractModel | ''
  tt57_group?: Tt57Group | ''
  standard_evidence_type?: Tt57Evidence | ''
  technical_standards?: string
  group_justification?: string
  grouping_doc?: string
}

export interface DecisionDoc extends DecisionListItem {
  evaluation_ref: string
  procurement_method?: ProcurementMethod
  method_legal_basis?: string
  plan_ref?: string
  plan_line?: string
  quantity?: number
  funding_source?: string
  funding_evidence?: string
  board_approver?: string
  contract_no?: string
  contract_doc?: string
  awarded_date?: string
  docstatus?: 0 | 1 | 2
  /** Dòng hàng hoá + phân nhóm TT 57/2025 (BR-03-TT57). */
  items?: ProcurementItem[]
  // Server-driven CTA (GATE-8 / LL-FE-51): tập ACTION workflow hợp lệ cho state
  // hiện tại (SoT = BE `_DECISION_VALID_TRANSITIONS`). FE gate nút theo tập này,
  // KHÔNG hardcode `workflow_state === 'X'`. Optional: BE cũ chưa reload → undefined.
  allowed_transitions?: string[]
}

export interface DashboardKpis {
  eval_states: Record<string, number>
  decision_states: Record<string, number>
  avl_active: number
  avl_expiring_30d: number
}

// ─── P1-E6b — Thiết bị đặt, mượn, thuê (docs/imm-03/05 §P1-E6b) ───────────────
// Giá trị enum = chuỗi BE (services/imm03_placed.py) — nhãn hiển thị ở constants/labels.ts.

export type PlacedAgreementState =
  | 'Draft' | 'Pending Approval' | 'Active' | 'Expiring' | 'Expired'
  | 'Returned' | 'Transferred' | 'Renewed' | 'Terminated'

export interface PlacedTransition { action: string; next_state: PlacedAgreementState }

export interface PlacedAgreementListItem {
  name: string
  agreement_type: string
  supplier: string
  supplier_name: string
  contract_no: string
  department?: string | null
  department_name?: string | null
  start_date?: string | null
  end_date?: string | null
  status: PlacedAgreementState
  asset_count: number
  days_to_end?: number | null
  maintenance_responsibility?: string | null
}

export interface PlacedAgreementAssetLine {
  name: string
  idx: number
  asset: string
  asset_name?: string | null
  lifecycle_status?: string | null
  serial_snapshot?: string | null
  received_date?: string | null
  line_status: string
  return_transfer?: string | null
  handover_value?: number | null
}

export interface PlacedConsumableLine {
  name?: string
  idx?: number
  item_code?: string | null
  description?: string | null
  uom?: string | null
  committed_qty?: number | null
}

export interface PlacedVolumeLine { name: string; period: string; used_volume: number; note?: string | null }

export interface PlacedVolumeSummary {
  committed_volume: number
  used_volume: number
  elapsed_ratio: number
  expected_volume: number
  deviation_pct: number | null
}

export interface PlacedTermWarning { code: string; message: string }

export interface PlacedAccountantConfirmation {
  by: string
  by_name: string
  on: string | null
  /** Giá trị kế toán đã chốt cho từng thiết bị đang dùng (tài sản → VND). */
  values: Record<string, number>
}

export interface PlacedAgreementDoc {
  name: string
  docstatus: 0 | 1 | 2
  workflow_state?: PlacedAgreementState
  status?: PlacedAgreementState
  agreement_type: string
  supplier: string
  supplier_name: string
  contract_no: string
  sign_date?: string | null
  department?: string | null
  department_name?: string | null
  procurement_decision?: string | null
  tender_package_ref?: string | null
  contract_file?: string | null
  start_date?: string | null
  end_date?: string | null
  max_term_years?: number | null
  original_start_date?: string | null
  term_warning_reason?: string | null
  committed_volume?: number | null
  volume_uom?: string | null
  maintenance_responsibility?: string | null
  calibration_inspection_responsibility?: string | null
  insurance_responsibility?: string | null
  end_of_term_action?: string | null
  jv_approval_file?: string | null
  handover_date?: string | null
  handover_value?: number | null
  handover_minutes?: string | null
  termination_reason?: string | null
  amended_from?: string | null
  assets: PlacedAgreementAssetLine[]
  linked_consumables: PlacedConsumableLine[]
  volume_log: PlacedVolumeLine[]
  allowed_transitions: PlacedTransition[]
  can_edit: 0 | 1
  can_attach_asset: 0 | 1
  can_record_volume: 0 | 1
  can_transfer_to_hospital: 0 | 1
  /** BR-03-21 — kế toán đã xác nhận chuyển giao ở bước riêng (null = chưa). */
  accountant_confirmation?: PlacedAccountantConfirmation | null
  /** Người xem là kế toán và hợp đồng đang hiệu lực, chưa xác nhận. */
  can_confirm_handover?: 0 | 1
  warnings: PlacedTermWarning[]
  volume_summary: PlacedVolumeSummary
  days_to_end?: number | null
  renewed_to?: string | null
}

export interface PlacedEquipmentReportRow {
  agreement: string
  contract_no: string
  agreement_type: string
  supplier: string
  supplier_name: string
  department?: string | null
  department_name?: string | null
  end_date?: string | null
  days_to_end?: number | null
  status: PlacedAgreementState
  maintenance_responsibility?: string | null
  calibration_inspection_responsibility?: string | null
  asset: string
  asset_name?: string | null
  serial?: string | null
  lifecycle_status?: string | null
  inspection_status?: string | null
  next_inspection_due?: string | null
  next_calibration_date?: string | null
}

export interface PlacedHandoverValue { asset: string; handover_value: number }

/** Khoá bổ sung trong `imm00.get_asset` (05 §P1-E6b — `asset_ownership_payload`). */
export interface AssetOwnershipInfo {
  ownership?: string
  placed_agreement?: string | null
  placed_agreement_status?: PlacedAgreementState | null
  placed_agreement_end_date?: string | null
  placed_agreement_contract_no?: string | null
  placed_agreement_supplier_name?: string | null
  can_create_decommission?: 0 | 1
  can_create_return?: 0 | 1
}

/** P1 #25 — báo cáo "Phân nhóm TT 57 theo gói thầu" (BE `get_tt57_grouping_report`). */
export interface Tt57ReportItem {
  idx: number
  device_model?: string | null
  byt_device_class?: string | null
  item_description: string
  quantity?: number | null
  contract_model?: string | null
  tt57_group?: string | null
  standard_evidence_type?: string | null
  grouping_doc?: string | null
}

export interface Tt57ReportPackage {
  decision: string
  plan_ref?: string | null
  plan_approved_date?: string | null
  applies: boolean
  workflow_state?: string | null
  procurement_method?: string | null
  winner_supplier?: string | null
  winner_supplier_name?: string | null
  items_count: number
  by_group: Record<string, number>
  missing_group: number
  missing_doc: number
  items: Tt57ReportItem[]
}

export interface Tt57GroupingReport {
  groups: string[]
  effective_from: string
  packages: Tt57ReportPackage[]
  totals: { packages: number; items: number; missing_group: number; missing_doc: number; by_group: Record<string, number> }
}
