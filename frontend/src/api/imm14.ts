// Copyright (c) 2026, AssetCore Team — IMM-14 Giải nhiệm thiết bị (Decommission)
//
// API client cho cổng "Hồ sơ giải nhiệm" (Asset Decommission closure record).
// Naming contract khớp BE: path = `assetcore.api.imm14.<function_name>`
// (refer docs/imm-14/05_API_Specification.md §6 — MVP 2 endpoint CHỐT).
//
// frappeGet/frappePost ĐÃ unwrap envelope { message: { success, data } } và throw
// ApiError khi success=false → return type là Promise<T>, KHÔNG Promise<ApiResponse<T>>.
import { frappeGet, frappeGetBinary, frappePost, type BinaryFile } from './helpers'

const BASE = '/api/method/assetcore.api.imm14'

/**
 * Phương thức xử lý thiết bị khi giải nhiệm (WHO §3.8 / NĐ98).
 * Union literal PHẢI khớp EXACT Select options của DocType `Asset Decommission`
 * (disposal_method). KHÔNG dùng `as any`.
 */
export type DisposalMethod =
  | 'Huỷ'
  | 'Điều chuyển/Donation'
  | 'Bán/Trade-in'
  | 'Lưu trữ'

/**
 * Trạng thái workflow của hồ sơ giải nhiệm (mirror BE DocType `Asset Decommission`
 * field `workflow_state` Select: Draft / Approved / Cancelled). Render qua
 * StatusBadge (translateStatus) — KHÔNG render raw EN ra UI.
 */
export type DecommissionState =
  | 'Draft' | 'Technical Assessment' | 'Committee Review' | 'Proposal Submitted'
  | 'Awaiting Superior Decision' | 'Decided' | 'Approved' | 'Executing'
  | 'Radiation Clearance' | 'Executed' | 'Written Off' | 'Completed'
  | 'Rejected' | 'Withdrawn' | 'Cancelled'

/** P1-E4 — hình thức xử lý (Select `disposal_type`, giá trị đã tiếng Việt). */
export type DisposalType =
  | 'Thanh lý' | 'Tiêu hủy' | 'Bán' | 'Điều chuyển' | 'Chuyển giao nguồn bức xạ'

/** 1 action workflow người gọi làm được — server-driven (services/imm14_disposal.get_transition_actions). */
export interface DecommissionAction {
  /** Mã ổn định gửi lại BE (send_assessment, record_decision…). */
  action: string
  /** Nhãn tiếng Việt từ workflow — hiển thị trực tiếp. */
  label: string
  to_state: DecommissionState
  /** Trường của bước — hộp thoại nhập, BE vẫn là nơi kiểm tra cuối. */
  required_fields: string[]
  /** Lý do bị chặn không phụ thuộc dữ liệu nhập (thẩm quyền, thu hồi…). */
  blocked_reason: string | null
}

/** Meta hiển thị trường bước (get_decommission.field_meta) — FE không chép schema DocType. */
export interface DecommissionFieldMeta {
  label: string
  fieldtype: string
  /** Select ⇒ danh sách giá trị; Link ⇒ tên DocType. */
  options: string[] | string
}

export interface DecommissionDeadlines {
  decision_due_date: string | null
  execution_due_date: string | null
  writeoff_due_date: string | null
  /** 'decision' | 'execution' | 'writeoff' */
  overdue: string[]
}

export interface DecommissionHold {
  name: string
  source_doctype: string
  source_name: string
  reason: string | null
  label: string
}

export interface DecommissionRecord {
  name: string
  asset: string
  /** Trường cũ (ẩn) — giữ để đọc hồ sơ trước P1-E4. */
  disposal_method?: DisposalMethod | null
  disposal_type?: DisposalType | null
  procedure_type?: string | null
  dossier_no?: string | null
  liquidation_form?: string | null
  liquidation_ground?: string | null
  original_cost?: number | null
  /** Hao mòn luỹ kế chụp lúc tạo hồ sơ (BR-14-14). */
  accumulated_wear?: number | null
  net_book_value?: number | null
  repair_cost_ratio?: number | null
  revalued_amount?: number | null
  sale_method?: string | null
  authority_level?: string | null
  decision_no?: string | null
  decision_date?: string | null
  decision_outcome?: string | null
  is_radiation_device?: number
  radiation_officer_name?: string | null
  radiation_cleared_on?: string | null
  cancel_reason?: string | null
  allowed_actions?: DecommissionAction[]
  field_meta?: Record<string, DecommissionFieldMeta>
  deadlines?: DecommissionDeadlines
  asset_holds?: DecommissionHold[]
  can_cancel?: number
  can_edit?: number
  recovered_parts?: RecoveredPart[]
  /** Options Select của bảng phụ tùng thu hồi (BE `recovered_part_meta`). */
  recovered_part_meta?: { condition?: string[]; handling?: string[] }
  parts_receipt?: PartsReceiptInfo
  [key: string]: unknown
  decommission_reason: string
  // BE lưu int (0/1); render qua truthiness, KHÔNG so === true.
  patient_data_sanitized: boolean | number
  responsible: string
  sanitization_note?: string
  workflow_state: DecommissionState
  docstatus: number
  // ── Enrich do get_decommission trả (BE) — hiển thị tên, KHÔNG rò id/email ──
  /** Tên thiết bị (asset_name_snapshot ưu tiên) — KHÔNG render `asset` id thô. */
  asset_name?: string | null
  /** full_name người chịu trách nhiệm — KHÔNG rò `responsible` (email/User-id). */
  responsible_name?: string | null
  /** lifecycle_status hiện tại của asset (để refresh badge sau duyệt). */
  lifecycle_status?: string | null
  /** Snapshot lúc lập hồ sơ (materialize before_insert). */
  asset_name_snapshot?: string
  risk_classification_snapshot?: string
  decommissioned_on?: string | null
  // ── Cổng duyệt server-driven (GATE-8/LL-FE-51) — SoT ở BE get_decommission ──
  /**
   * 1 ⇔ user có decommission.approve AND docstatus==0 AND gate tiền-điều-kiện đạt.
   * Dẫn xuất từ CÙNG SoT mà approve_decommission enforce (KHÔNG duplicate ở FE).
   * FE gate CTA `can_approve === 1` — KHÔNG hardcode docstatus/workflow_state===.
   * Optional: BE chưa emit ⇒ undefined ⇒ CTA ẩn (degrade an toàn, no dead-control).
   */
  can_approve?: number
  /** Lý do (tiếng Việt) khi can_approve=0 — rỗng khi không bị chặn. */
  approve_blocked_reason?: string
}

/** Payload tạo hồ sơ giải nhiệm — mirror body BE create_decommission. */
export interface CreateDecommissionPayload {
  asset: string
  /** P1-E4 — ưu tiên; thiếu thì BE quy đổi từ disposal_method cũ. */
  disposal_type?: DisposalType
  disposal_method?: DisposalMethod
  dossier_no?: string
  decommission_reason: string
  patient_data_sanitized: boolean
  responsible: string
  sanitization_note?: string
}

/** Response create_decommission (docstatus=0, asset GIỮ NGUYÊN lifecycle). */
export interface CreateDecommissionResult {
  name: string
  asset: string
  workflow_state: DecommissionState
  docstatus: number
}

/**
 * Response approve_decommission — sau khi duyệt, asset chuyển Decommissioned.
 * lifecycle_status trả về để FE refresh badge (qua label map, KHÔNG render raw EN).
 */
export interface ApproveDecommissionResult {
  name: string
  asset: string
  workflow_state: DecommissionState
  docstatus: number
  lifecycle_status: string
  decommissioned_on: string | null
}

/**
 * POST create_decommission — tạo hồ sơ giải nhiệm docstatus=0.
 * KHÔNG đổi lifecycle_status asset (chỉ tạo record).
 * Lỗi: BAD_STATE (asset đã Decommissioned), CONFLICT (đã có record active),
 * BUSINESS_RULE (thiếu/sai field bắt buộc), NOT_FOUND.
 */
export function createDecommission(
  payload: CreateDecommissionPayload,
): Promise<CreateDecommissionResult> {
  // BE nhận patient_data_sanitized: int (0/1) — gửi int rõ ràng thay vì boolean.
  return frappePost(`${BASE}.create_decommission`, {
    asset: payload.asset,
    disposal_type: payload.disposal_type ?? '',
    disposal_method: payload.disposal_method ?? '',
    dossier_no: payload.dossier_no ?? '',
    decommission_reason: payload.decommission_reason,
    patient_data_sanitized: payload.patient_data_sanitized ? 1 : 0,
    responsible: payload.responsible,
    sanitization_note: payload.sanitization_note ?? '',
  })
}

/**
 * POST approve_decommission — validate đủ field + submit (docstatus 0→1) →
 * hook gọi transition_asset_status(asset, Decommissioned). Atomic: nếu gate/NEG-09
 * raise → roll-back, lifecycle_status GIỮ NGUYÊN.
 * Lỗi: BUSINESS_RULE (sanitization gate C/D), BAD_STATE (NEG-09 / terminal).
 */
export function approveDecommission(name: string): Promise<ApproveDecommissionResult> {
  return frappePost(`${BASE}.approve_decommission`, { name })
}

/** GET get_decommission — lấy chi tiết hồ sơ giải nhiệm của 1 record. */
export function getDecommission(name: string): Promise<DecommissionRecord> {
  return frappeGet(`${BASE}.get_decommission`, { name })
}

// ─── Danh sách "Biên bản giải nhiệm" (list_decommissions) ────────────────────

/**
 * 1 dòng trong bảng "Biên bản giải nhiệm" — mirror EXACT field BE
 * `list_decommissions` trả (services/imm14.py::_DECOM_LIST_FIELDS + enrich).
 * `responsible_name` = full_name (User) do BE enrich — KHÔNG rò email
 * (LL-FE-53 / user_source policy); có thể null nếu User không có full_name.
 */
export interface DecommissionRow {
  name: string
  asset: string
  asset_name_snapshot: string
  risk_classification_snapshot: string
  workflow_state: DecommissionState
  disposal_method?: DisposalMethod | null
  disposal_type?: DisposalType | null
  procedure_type?: string | null
  dossier_no?: string | null
  /** Mốc quá hạn ('decision' | 'execution' | 'writeoff') — BE tính. */
  overdue?: string[]
  next_due_date?: string | null
  decommissioned_on: string | null
  responsible: string
  responsible_name: string | null
}

/** Bộ lọc đo được cho list — khớp whitelist BE (_DECOM_FILTER_KEYS). */
export interface DecommissionListFilters {
  workflow_state?: DecommissionState | ''
  disposal_method?: DisposalMethod | ''
  disposal_type?: DisposalType | ''
  dossier_no?: string
  /** 1 ⇒ chỉ hồ sơ quá hạn. */
  overdue?: 0 | 1
  asset?: string
}

/** Metadata phân trang (mirror utils/pagination.paginate). */
export interface DecommissionPagination {
  page: number
  page_size: number
  total: number
  total_pages: number
  offset?: number
}

/** Envelope {data, pagination} — mirror list_compliance_findings/imm16. */
export interface DecommissionListResult {
  data: DecommissionRow[]
  pagination: DecommissionPagination
}

/**
 * GET list_decommissions — danh sách hồ sơ giải nhiệm (read-only, RBAC-scoped).
 * BE áp DocPerm 'Asset Decommission' (KHÔNG ignore_permissions); user thiếu
 * decommission.read → 403 (axios redirect). Sort mặc định decommissioned_on desc
 * (fallback creation desc). `filters` gửi dạng JSON (frappeGet stringify hộ dict
 * lồng KHÔNG an toàn → tự JSON.stringify, khớp signature BE `filters: str`).
 */
export function listDecommissions(
  filters: DecommissionListFilters = {},
  page = 1,
  pageSize = 20,
): Promise<DecommissionListResult> {
  return frappeGet(`${BASE}.list_decommissions`, {
    filters: JSON.stringify(filters),
    page,
    page_size: pageSize,
  })
}

// ─── P1-E4 — workflow xử lý tài sản (docs/imm-14/05 §P1-E4) ───────────────────

/** Kết quả chuyển bước — bản ghi sau khi BE áp action. */
export interface DecommissionTransitionResult {
  name: string
  workflow_state: DecommissionState
  docstatus: number
  [key: string]: unknown
}

/** POST transition_decommission — áp action + giá trị bước (nguyên khối). */
export function transitionDecommission(
  name: string, action: string, values: Record<string, unknown> = {},
): Promise<DecommissionTransitionResult> {
  return frappePost(`${BASE}.transition_decommission`, {
    name, action, values: JSON.stringify(values),
  })
}

/** POST update_decommission — lưu giá trị (không đổi trạng thái). */
export function updateDecommission(
  name: string, values: Record<string, unknown>,
): Promise<DecommissionTransitionResult> {
  return frappePost(`${BASE}.update_decommission`, { name, values: JSON.stringify(values) })
}

/** BR-14-32 — loại chứng từ dùng làm gói thầu / hợp đồng liên quan. */
export type ContractRefDoctype = 'AC Purchase' | 'IMM Procurement Decision'

export interface ContractRefOption { value: string; label: string; description: string }

/** GET search_contract_refs — tìm đơn mua hàng / quyết định mua sắm (theo quyền đọc). */
export function searchContractRefs(
  doctype: ContractRefDoctype, query = '', limit = 20,
): Promise<ContractRefOption[]> {
  return frappeGet(`${BASE}.search_contract_refs`, { doctype, query, limit })
}

/** Dòng phụ tùng thu hồi (IMM Disposal Recovered Part) — BR-14-16. */
export interface RecoveredPart {
  name?: string
  spare_part?: string | null
  part_description?: string | null
  qty?: number | null
  condition?: string | null
  estimated_value?: number | null
  handling?: string | null
  stock_entry_ref?: string | null
}

/** Cờ BE: số dòng «Nhập kho dùng tiếp» chưa có phiếu + người gọi lập phiếu được không. */
export interface PartsReceiptInfo { pending: number; can_create: number }

export interface ReceiptWarehouse { name: string; label: string; department: string }

/** GET list_parts_receipt_warehouses — kho chọn được cho phiếu nhập phụ tùng thu hồi. */
export function listPartsReceiptWarehouses(name: string): Promise<ReceiptWarehouse[]> {
  return frappeGet(`${BASE}.list_parts_receipt_warehouses`, { name })
}

/** POST create_parts_receipt — lập phiếu nhập kho nháp, kho do người dùng chọn. */
export function createPartsReceipt(
  name: string, warehouse: string,
): Promise<{ stock_movement: string | null }> {
  return frappePost(`${BASE}.create_parts_receipt`, { name, warehouse })
}

/** POST cancel_decommission — trước quyết định = rút; sau quyết định cần file thu hồi. */
export function cancelDecommission(
  name: string, reason: string, revocationFile = '',
): Promise<DecommissionTransitionResult> {
  return frappePost(`${BASE}.cancel_decommission`, {
    name, reason, revocation_file: revocationFile,
  })
}

/** Thiết bị nên xem xét lập hồ sơ (BR-14-38). */
export interface DisposalCandidate {
  asset: string
  asset_name: string
  department: string | null
  lifecycle_status: string
  [key: string]: unknown
}

/** GET list_disposal_candidates. */
export function listDisposalCandidates(): Promise<DisposalCandidate[]> {
  return frappeGet(`${BASE}.list_disposal_candidates`, {})
}

/** Mẫu in: 01/TSC-XLTS (theo dossier_no), 02/TSC-BBGN · W-DECOM (theo name). */
export type DossierTemplate = '01/TSC-XLTS' | '02/TSC-BBGN' | 'W-DECOM'

export interface DossierPrint {
  template: DossierTemplate
  html: string
  count: number
  template_info?: DossierTemplateInfo
}

/** GET download_dossier_pdf — tệp PDF cùng nội dung bản in (P1 #18). */
export function downloadDossierPdf(
  template: DossierTemplate, opts: { dossier_no?: string; name?: string },
): Promise<BinaryFile> {
  const key = opts.name || opts.dossier_no || 'ho-so'
  return frappeGetBinary(`${BASE}.download_dossier_pdf`, {
    template, dossier_no: opts.dossier_no ?? '', name: opts.name ?? '',
  }, `${template.replace(/\//g, '-')}-${key}.pdf`)
}

/** Bản ghi mẫu (IMM Report Template) đã dùng để in — số hiệu, phiên bản là dữ liệu cấu hình. */
export interface DossierTemplateInfo {
  name: string
  report_name: string
  form_no: string | null
  version: string
}

/** GET get_dossier_print — HTML để in từ trình duyệt. */
export function getDossierPrint(
  template: DossierTemplate, opts: { dossier_no?: string; name?: string },
): Promise<DossierPrint> {
  return frappeGet(`${BASE}.get_dossier_print`, {
    template, dossier_no: opts.dossier_no ?? '', name: opts.name ?? '',
  })
}

// ── P1-E4 #20 — sổ tiền thu, widget hạn, xem trước luật, chuyển hàng loạt ─────

/** 1 dòng sổ theo dõi tiền thu thanh lý (RP-E4-01). */
export interface DisposalProceedsRow {
  name: string
  asset: string
  asset_name_snapshot: string | null
  disposal_type: DisposalType | null
  execution_done_date: string | null
  proceeds_amount: number | null
  disposal_cost: number | null
  proceeds_handling: string | null
  buyer: string | null
  workflow_state: DecommissionState
}

export interface DisposalProceedsRegister {
  items: DisposalProceedsRow[]
  total_proceeds: number
  total_cost: number
  net: number
}

/** GET get_disposal_proceeds_register — lọc theo ngày thực hiện xong (YYYY-MM-DD). */
export function getDisposalProceedsRegister(
  fromDate = '', toDate = '',
): Promise<DisposalProceedsRegister> {
  return frappeGet(`${BASE}.get_disposal_proceeds_register`, {
    from_date: fromDate, to_date: toDate,
  })
}

/** Widget hạn xử lý (RP-E4-02): hồ sơ mở theo trạng thái + số quá hạn từng mốc. */
export interface DisposalDeadlineWidget {
  open_total: number
  by_state: Partial<Record<DecommissionState, number>>
  overdue: { decision: number; execution: number; writeoff: number }
}

/** GET get_disposal_deadline_widget. */
export function getDisposalDeadlineWidget(): Promise<DisposalDeadlineWidget> {
  return frappeGet(`${BASE}.get_disposal_deadline_widget`, {})
}

export interface DisposalRulesPreviewInput {
  asset: string
  disposal_type: DisposalType
  liquidation_form?: string
  liquidation_ground?: string
  estimated_repair_cost?: number | null
  revalued_amount?: number | null
  reference_new_price?: number | null
}

/** Kết quả xem trước quy tắc (BR-14-12/13/15/17) — không ghi DB. */
export interface DisposalRulesPreview {
  procedure_type: string
  original_cost: number
  net_book_value: number
  repair_cost_ratio: number | null
  repair_ratio_threshold: number
  ratio_ok: boolean | null
  years_in_use: number
  useful_life_years: number
  useful_life_reached: boolean | null
  sale_method: string | null
  authority_level: string | null
  legal_reference: string | null
  authority_missing: boolean
  is_radiation_device: 0 | 1
}

/** GET preview_disposal_rules. */
export function previewDisposalRules(p: DisposalRulesPreviewInput): Promise<DisposalRulesPreview> {
  return frappeGet(`${BASE}.preview_disposal_rules`, {
    asset: p.asset,
    disposal_type: p.disposal_type,
    liquidation_form: p.liquidation_form ?? '',
    liquidation_ground: p.liquidation_ground ?? '',
    estimated_repair_cost: p.estimated_repair_cost ?? '',
    revalued_amount: p.revalued_amount ?? '',
    reference_new_price: p.reference_new_price ?? '',
  })
}

export interface BulkTransitionResult {
  dossier_no: string
  count: number
  items: DecommissionTransitionResult[]
}

/** POST bulk_transition_decommissions — mọi hồ sơ cùng số, tất cả hoặc không. */
export function bulkTransitionDecommissions(
  dossierNo: string, action: string, values: Record<string, unknown> = {},
): Promise<BulkTransitionResult> {
  return frappePost(`${BASE}.bulk_transition_decommissions`, {
    dossier_no: dossierNo, action, values: JSON.stringify(values),
  })
}
