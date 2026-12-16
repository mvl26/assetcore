// Copyright (c) 2026, AssetCore Team
// TypeScript types cho IMM-00 foundation module

export type LifecycleStatus =
  | 'Draft' | 'Commissioned' | 'Active' | 'Under Maintenance'
  | 'Under Repair' | 'Calibrating' | 'Out of Service' | 'Decommissioned'

export type RiskClass = 'Low' | 'Medium' | 'High' | 'Critical'
export type Priority = 'P1' | 'P2' | 'P3' | 'P4'
/** Class I–III quốc tế — trường cũ đã ẩn (P1-E1), chỉ còn để đối chiếu. */
export type MedicalDeviceClass = 'Class I' | 'Class II' | 'Class III'
/** Loại TTBYT theo NĐ 98/2021 Đ4–Đ7 (P1-E1, BR-05-26). */
export type BytDeviceClass = 'A' | 'B' | 'C' | 'D'
export type CapaSeverity = 'Minor' | 'Major' | 'Critical'
export type CapaStatus = 'Open' | 'In Progress' | 'Pending Verification' | 'Closed' | 'Overdue'
export type IncidentSeverity = 'Low' | 'Medium' | 'High' | 'Critical'

export interface PaginatedResponse<T> {
  pagination: {
    page: number
    page_size: number
    total: number
    total_pages: number
    offset: number
  }
  items: T[]
}

// ─── AC Asset ─────────────────────────────────────────────────────────────────

export interface AcAssetListItem {
  name: string
  asset_name: string
  asset_code?: string
  lifecycle_status: LifecycleStatus
  asset_category?: string
  category_name?: string
  asset_category_name?: string
  location?: string
  gmdn_code?: string
  gmdn_term?: string
  location_name?: string
  department?: string
  department_name?: string
  responsible_technician?: string
  next_pm_date?: string
  next_calibration_date?: string
  byt_reg_expiry?: string
  // Depreciation summary (also in list)
  gross_purchase_amount?: number
  accumulated_depreciation?: number
  current_book_value?: number
}

export interface AcAsset extends AcAssetListItem {
  naming_series?: string
  item_code?: string
  image?: string
  status?: string
  custodian?: string
  supplier?: string
  supplier_name?: string
  purchase_date?: string
  gross_purchase_amount?: number
  // CR-38 (parity BẢO HÀNH với get_asset_scan_info): get_asset chuẩn-hoá
  // warranty_expiry_date qua _date_str_or_none → str 'YYYY-MM-DD' | null (KHÔNG
  // leak datetime thô). null khi rỗng/None → FE render placeholder, KHÔNG vỡ.
  warranty_expiry_date?: string | null
  device_model?: string
  device_model_name?: string
  responsible_technician_name?: string
  // Depreciation fields (canonical rules inherited from Asset Category)
  depreciation_method?: '' | 'Straight Line' | 'Double Declining' | 'Units of Production'
  total_depreciation_months?: number
  depreciation_frequency?: 'Monthly' | 'Quarterly' | 'Yearly'
  depreciation_start_date?: string
  useful_life_years?: number
  residual_value?: number
  accumulated_depreciation?: number
  current_book_value?: number
  in_service_date?: string
  medical_device_class?: MedicalDeviceClass
  /** P1-E1 — chỉ đọc, fetch từ model (BR-05-28). */
  byt_device_class?: BytDeviceClass | ''
  /** P1-E1 — bản EM Approved mới nhất của model (BR-08-31); chỉ đọc. */
  em_number?: number
  in_ipm_program?: 0 | 1
  risk_classification?: RiskClass
  manufacturer_sn?: string
  udi_code?: string
  gmdn_code?: string
  byt_reg_no?: string
  commissioning_date?: string
  commissioning_ref?: string
  calibration_status?: string
  is_pm_required?: 0 | 1
  pm_interval_days?: number
  last_pm_date?: string
  is_calibration_required?: 0 | 1
  calibration_interval_days?: number
  last_calibration_date?: string
  uptime_pct?: number
  mtbf_days?: number
  mttr_hours?: number
  pm_compliance_pct?: number
  total_repair_cost?: number
  notes?: string
  authorized_technicians?: AcAuthorizedTechnician[]
  spare_parts?: ImmDeviceSparePart[]
  // SSoT overdue (server-flag) — get_asset derive bằng CHÍNH deriver tz-safe của
  // BE (exempt Out of Service / Decommissioned). FE CHỈ render cờ cho ô
  // next_pm_date / next_calibration_date — TUYỆT ĐỐI KHÔNG so ngày bằng client
  // clock (tz-drift). Cùng kết luận overdue với màn quét-QR (AssetScanInfo).
  pm_overdue?: boolean
  calibration_overdue?: boolean
  // CR-38 — Cờ HẾT BẢO HÀNH derive SERVER-SIDE (timezone-safe) qua CHÍNH
  // _is_warranty_expired (SSoT chung get_asset_scan_info). true ⟺
  // warranty_expiry_date quá khứ (STRICT < NGÀY server); null/hôm-nay/tương-lai
  // → false. ĐỘC LẬP lifecycle_status (KHÁC pm/cal overdue — bảo hành là sự kiện
  // HỢP ĐỒNG: Out of Service / Decommissioned VẪN có thể còn/hết bảo hành). FE
  // CHỈ render cờ — TUYỆT ĐỐI KHÔNG so ngày bằng client clock (tz-drift).
  warranty_expired?: boolean
  // Server-driven CTA lifecycle (CR-WF-00-LIFECYCLE-SURFACE, Trục A). get_asset
  // emit tập trạng-thái-đích CTA-surfaceable (SSoT BE asset_allowed_transitions:
  // _VALID_ASSET_TRANSITIONS − EXCEPTION − terminal Decommissioned) đã LỌC theo
  // capability caller (asset.write). FE dựng nút chuyển-trạng-thái CHỈ từ field này
  // (KHÔNG bảng TRANSITION_MAP hardcode). Rỗng ([]) = read-only / terminal → ẩn khối
  // CTA. Thanh lý (→Decommissioned) KHÔNG bao giờ ở đây — đi qua cổng IMM-14 riêng.
  allowed_transitions?: LifecycleStatus[]
  // P1-E8 (IMM-10 Thu hồi, BR-10-12/17/27): định danh sản xuất + cờ thu hồi (read-only, BE tính).
  lot_no?: string | null
  manufacturing_date?: string | null
  software_version?: string | null
  udi_di?: string | null
  udi_pi?: string | null
  internal_tag_qr?: string | null
  open_recall?: 0 | 1
  recall_block_use?: 0 | 1
  // #30 (§10.1): khoá ngừng sử dụng theo nguồn — đang hiệu lực trước, rồi lịch sử (BE get_asset).
  service_holds?: AssetServiceHold[]
}

/** Mã lý do ngừng sử dụng có cấu trúc — khớp Select `AC Asset Service Hold.reason_code`. */
export type HoldReasonCode =
  | 'Breakdown' | 'Repair' | 'Preventive Maintenance' | 'Calibration' | 'Inspection'
  | 'Recall' | 'Pending Disposal' | 'Manual' | 'Other'

/** Một khoá ngừng sử dụng (`AC Asset Service Hold`); nhãn VI do server trả. */
export interface AssetServiceHold {
  name: string
  is_active: 0 | 1
  source_doctype: string
  source_name: string
  source_label: string
  reason_code: HoldReasonCode
  reason_label: string
  reason?: string | null
  placed_at?: string | null
  placed_by?: string | null
  released_at?: string | null
  released_by?: string | null
  release_note?: string | null
}

export interface AcAuthorizedTechnician {
  technician: string
  technician_name?: string
  certification?: string
  expiry_date?: string
}

export interface ImmDeviceSparePart {
  part_name: string
  part_number?: string
  quantity?: number
  unit?: string
}

export interface AssetKpi {
  name: string
  lifecycle_status: LifecycleStatus
  uptime_pct?: number
  mtbf_days?: number
  mttr_hours?: number
  pm_compliance_pct?: number
  total_repair_cost?: number
  next_pm_date?: string
  next_calibration_date?: string
  byt_reg_expiry?: string
  gmdn_code?: string
}

export interface AssetListParams {
  page?: number
  page_size?: number
  lifecycle_status?: string
  department?: string
  location?: string
  asset_category?: string
  search?: string
  gmdn_code?: string
  /** NĐ98 drill (BR-00-17): 'expiring' | 'expired' — số ĐK lưu hành BYT sắp/đã
   *  hết hạn. KHỚP signature BE list_assets(byt_status). Giá trị khác → BE no-op. */
  byt_status?: 'expiring' | 'expired'
}

// ─── AC Supplier ──────────────────────────────────────────────────────────────

export type VendorType = 'Manufacturer' | 'Distributor' | 'Service Provider' | 'Calibration Lab'

export interface AcSupplier {
  name: string
  supplier_name: string
  supplier_code?: string
  supplier_group?: string
  vendor_type?: VendorType
  country?: string
  tax_id?: string
  website?: string
  address?: string
  phone?: string
  mobile_no?: string
  email_id?: string
  technical_email?: string
  support_hotline?: string
  local_representative?: string
  iso_17025_cert?: string
  iso_17025_expiry?: string
  iso_13485_cert?: string
  iso_13485_expiry?: string
  contract_start?: string
  contract_end?: string
  contract_value?: number
  is_active?: 0 | 1
}

// ─── AC Location / Department / Category ─────────────────────────────────────

export interface AcLocation {
  name: string
  location_name: string
  location_code?: string
  parent_location?: string
  is_group?: 0 | 1
  clinical_area_type?: string
  infection_control_level?: string
  power_backup_available?: 0 | 1
  dept_head?: string
  contact_phone?: string
  notes?: string
}

export interface AcDepartment {
  name: string
  department_name: string
  department_code?: string
  parent_department?: string
  is_group?: 0 | 1
  dept_head?: string
  phone?: string
  email?: string
  is_active?: 0 | 1
}

export interface AcAssetCategory {
  name: string
  category_name: string
  category_code?: string
  description?: string
  // GMDN — canonical code at category level, inherited down to Model → Asset
  gmdn_code?: string
  gmdn_term?: string
  // PM / Calibration defaults
  default_pm_required?: 0 | 1
  default_pm_interval_days?: number
  default_calibration_required?: 0 | 1
  default_calibration_interval_days?: number
  // Depreciation / Finance defaults (Tier 1 rules — canonical)
  default_depreciation_method?: '' | 'Straight Line' | 'Double Declining' | 'Units of Production'
  total_depreciation_months?: number
  depreciation_frequency?: 'Monthly' | 'Quarterly' | 'Yearly'
  default_residual_value_pct?: number
  has_radiation?: 0 | 1
  is_active?: 0 | 1
}

// ─── IMM Device Model ─────────────────────────────────────────────────────────

export interface ImmDeviceModel {
  name: string
  model_name: string
  model_version?: string
  manufacturer: string
  asset_category: string
  country_of_origin?: string
  power_supply?: string
  expected_lifespan_years?: number
  /** Đã ẩn (P1-E1) — chỉ đối chiếu. */
  medical_device_class?: MedicalDeviceClass | ''
  /** P1-E1 — loại A–D theo NĐ98, bắt buộc (BR-05-26). */
  byt_device_class: BytDeviceClass | ''
  /** P1-E2 (#8, BR-11-21): loại thiết bị thuộc danh mục phải kiểm định (`IMM Inspection Regulation`). */
  inspection_regulation?: string | null
  /** Căn cứ phân loại — bắt buộc mọi loại (BR-05-27). */
  classification_basis?: string
  /** Tệp kết quả phân loại — bắt buộc loại C/D (BR-05-27). */
  classification_doc?: string
  is_ivd?: 0 | 1
  intl_class?: string
  registration_no?: string
  registration_expiry?: string
  stores_patient_data?: 0 | 1
  manufacturer_pm_interval_days?: number
  risk_classification?: RiskClass
  gmdn_code?: string
  registration_required?: 0 | 1
  is_radiation_device?: 0 | 1
  is_pm_required?: 0 | 1
  pm_interval_days?: number
  pm_alert_days?: number
  is_calibration_required?: 0 | 1
  calibration_interval_days?: number
  calibration_alert_days?: number
  default_calibration_type?: string
  // Tier 2 media + technical specs
  model_image?: string
  catalog_file?: string
  specifications?: string
  dimensions?: string
  weight_kg?: number
  notes?: string
}

// ─── IMM SLA Policy ───────────────────────────────────────────────────────────

export interface ImmSlaPolicy {
  name: string
  policy_name: string
  priority: string
  risk_class?: RiskClass
  is_default?: 0 | 1
  response_time_minutes: number
  resolution_time_hours: number
  escalation_l1_user?: string
  escalation_l1_hours?: number
  escalation_l2_user?: string
  escalation_l2_hours?: number
  effective_date?: string
  expiry_date?: string
  is_active?: 0 | 1
}

// ─── IMM Audit Trail ──────────────────────────────────────────────────────────

export interface ImmAuditTrail {
  name: string
  asset: string
  asset_name?: string
  event_type: string
  actor: string
  change_summary: string
  from_status?: string
  to_status?: string
  ref_doctype?: string
  ref_name?: string
  timestamp: string
  event_timestamp?: string  // legacy alias
  hash?: string
}

export interface ChainVerifyResult {
  valid: boolean
  count: number
  broken_at?: string
}

// ─── IMM CAPA Record ──────────────────────────────────────────────────────────

export interface ImmCapaRecord {
  name: string
  capa_type?: string
  status: CapaStatus
  asset: string
  asset_name?: string
  title?: string
  severity: CapaSeverity
  due_date?: string
  owner?: string
  creation?: string
  description?: string
  source_type?: string
  source_ref?: string
  workflow_state?: string
  root_cause?: string
  corrective_action?: string
  preventive_action?: string
  effectiveness_check?: 'Effective' | 'Partially Effective' | 'Not Effective' | null
  imm_root_cause_method?: string
  imm_compliance_finding_ref?: string | null
  imm_risk_level?: string
  imm_reopen_count?: number
  closed_date?: string
}

// ─── Asset Lifecycle Event ────────────────────────────────────────────────────

export interface AssetLifecycleEvent {
  name: string
  event_type: string
  actor: string
  // CR-60: full_name của actor (User.full_name). BE fallback == raw actor (email)
  // khi User∄; == '' cho event hệ thống (actor rỗng). FE render actor_name ?? actor
  // để KHÔNG bao giờ lộ email thô trên tab Lịch sử vòng đời. Optional: degrade an
  // toàn khi BE chưa reload (undefined → fallback event.actor).
  actor_name?: string
  from_status?: string
  to_status?: string
  timestamp: string
  event_timestamp?: string  // legacy alias
  // CR-60: nguồn sự kiện (parity DocType Asset Lifecycle Event root_*). Có nguồn ⇒
  // root_doctype == DocType nguồn (vd 'Asset Repair'), root_record == mã phiếu nguồn
  // ⇒ deep-link chạm-sự-kiện → hồ-sơ-gốc (detailRouteForDoctype). Event legacy: '' cả 2.
  root_doctype?: string
  root_record?: string
  notes?: string
}

// ─── Asset Transfer ───────────────────────────────────────────────────────────

export type TransferType = 'Internal' | 'Loan' | 'External' | 'Return'

export interface AssetTransfer {
  name: string
  asset: string
  asset_name?: string
  transfer_date: string
  transfer_type: TransferType
  status?: string
  from_location?: string
  from_department?: string
  from_custodian?: string
  to_location: string
  to_department?: string
  to_custodian?: string
  // Denorm display names (BE _enrich SSoT, coalesce '' — parity list_assets.location_name).
  // Optional: degrade an toàn khi BE chưa reload (undefined → fallback '—' ở view,
  // KHÔNG render Link-id thô AC-DEPT-…/ER-…/user@…).
  from_location_name?: string
  to_location_name?: string
  from_department_name?: string
  to_department_name?: string
  from_custodian_name?: string
  to_custodian_name?: string
  reason: string
  approved_by?: string
  approval_date?: string
  received_by?: string
  received_date?: string
  expected_return_date?: string
  notes?: string
  // Server-driven CTA authz (CR-WF-00-TRANSFER-AUTHZ + EDIT-AUTHZ + CANCEL-AUTHZ).
  // get_transfer_full emit int 0/1 từ services.imm00.transfer_cta_flags — dẫn xuất từ
  // CÙNG SoT (rbac.can) mà approve/receive/cancel/update_transfer enforce ⇒ nút/ô-nhập
  // FE hiển thị ⇔ hành động thực sự được phép (bỏ dead-control, fail-closed khi undefined).
  // FE gate bằng `!!flag` (0/undefined → false), TUYỆT ĐỐI KHÔNG suy từ status thô.
  can_approve?: number
  can_receive?: number
  can_cancel?: number
  // can_edit=1 CHỈ khi status=='Pending Approval' AND rbac.can(commissioning.write).
  // isEditable bind !!can_edit — KHÔNG isPending status thô (status-gate 422 vẫn giữ ở BE).
  can_edit?: number
}

// ─── Service Contract ─────────────────────────────────────────────────────────

export type ServiceContractType =
  | 'Preventive Maintenance' | 'Calibration' | 'Repair'
  | 'Full Service' | 'Warranty Extension'

export interface ServiceContractAsset {
  asset: string
  asset_name?: string
  coverage_note?: string
}

export interface ServiceContract {
  name: string
  contract_code?: string
  contract_title: string
  supplier: string
  supplier_name?: string
  contract_type: ServiceContractType
  sign_date?: string
  contract_start: string
  contract_end: string
  contract_value?: number
  amount_in_words?: string
  auto_renew?: 0 | 1
  sla_response_hours?: number
  coverage_description?: string
  notes?: string
  covered_assets?: ServiceContractAsset[]
}

// ─── Incident Report ──────────────────────────────────────────────────────────

export interface IncidentReport {
  name: string
  severity: IncidentSeverity
  status?: string
  asset: string
  asset_name?: string
  incident_type?: string
  description: string
  reported_at: string
  immediate_action?: string
  patient_affected?: 0 | 1
  patient_impact_description?: string
  reported_to_byt?: 0 | 1
  byt_report_date?: string
  linked_repair_wo?: string
  linked_capa?: string
  root_cause_summary?: string
  resolution_notes?: string
  closed_date?: string
}
