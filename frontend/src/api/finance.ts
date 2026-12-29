// Copyright (c) 2026, AssetCore Team
// API — P1-E5 tài chính tài sản (mirror BE `assetcore/api/finance.py`, docs/imm-00/05 §P1-E5).

import { frappeGet, frappePost } from './helpers'
import type {
  AccountingMapping, AccountingMappingList, AccountingPosting, AccountingPostingList,
  AccountingStatus, AssetTco, CostEntryList, CostSourceDoctype,
  Reconciliation, SourceCosts, TcoReport, WearRateImportResult, WearRateRule, WearRateRuleList,
  WearRateRulePayload,
} from '@/types/finance'

const BASE = '/api/method/assetcore.api.finance'

// ─── Chi phí vòng đời (F-01…F-04, F-13, F-14) ─────────────────────────────────

export function getAssetTco(asset: string, from_date = '', to_date = ''): Promise<AssetTco> {
  return frappeGet(`${BASE}.get_asset_tco`, { asset, from_date, to_date })
}

export function listCostEntries(
  filters: Record<string, unknown> = {}, page = 1, page_size = 20,
): Promise<CostEntryList> {
  return frappeGet(`${BASE}.list_cost_entries`, { ...filters, page, page_size })
}

export function createManualCostEntry(payload: {
  asset: string; amount: number; period_from: string; period_to: string; note?: string
}): Promise<{ name: string }> {
  return frappePost(`${BASE}.create_manual_cost_entry`, payload)
}

export function getTcoReport(params: {
  group_by: string; from_date?: string; to_date?: string; department?: string
}): Promise<TcoReport> {
  return frappeGet(`${BASE}.get_tco_report`, params)
}

export function getSourceCosts(doctype: CostSourceDoctype, name: string): Promise<SourceCosts> {
  return frappeGet(`${BASE}.get_source_costs`, { doctype, name })
}

export function setSourceCosts(
  doctype: CostSourceDoctype, name: string, costs: Record<string, unknown>,
): Promise<SourceCosts> {
  return frappePost(`${BASE}.set_source_costs`, { doctype, name, costs: JSON.stringify(costs) })
}

// ─── Hao mòn TT 141/2025 (F-05, F-06) ────────────────────────────────────────

export function listWearRateRules(include_expired = false): Promise<WearRateRuleList> {
  return frappeGet(`${BASE}.list_wear_rate_rules`, { include_expired: include_expired ? 1 : 0 })
}

export function saveWearRateRule(payload: WearRateRulePayload): Promise<WearRateRule> {
  return frappePost(`${BASE}.save_wear_rate_rule`, { payload: JSON.stringify(payload) })
}

/** F-05b — kiểm tra (`dryRun`) hoặc nhập bảng tỷ lệ TT 141 từ file .xlsx/.csv (gửi base64). */
export function importWearRateRules(filename: string, contentBase64: string, dryRun: boolean):
  Promise<WearRateImportResult> {
  return frappePost(`${BASE}.import_wear_rate_rules`, {
    filename, content: contentBase64, dry_run: dryRun ? 1 : 0,
  })
}

/** F-05b — đường dẫn tải file mẫu (chỉ hướng dẫn, không có tỷ lệ). */
export const WEAR_RATE_TEMPLATE_URL = `${BASE}.download_wear_rate_template`

export function changeAssetWearRule(asset: string, wear_rate_rule: string, reason: string):
  Promise<{ asset: string; wear_rate_rule: string; regenerated_periods: number; kept_executed: number }> {
  return frappePost(`${BASE}.change_asset_wear_rule`, { asset, wear_rate_rule, reason })
}

// ─── Kế toán ERPNext (F-07…F-11) ─────────────────────────────────────────────

export function getAccountingStatus(): Promise<AccountingStatus> {
  return frappeGet(`${BASE}.get_accounting_status`)
}

export function listAccountingPostings(
  filters: { status?: string; event_type?: string; period?: string } = {}, page = 1, page_size = 20,
): Promise<AccountingPostingList> {
  return frappeGet(`${BASE}.list_accounting_postings`, { ...filters, page, page_size })
}

export function retryPosting(name: string): Promise<AccountingPosting> {
  return frappePost(`${BASE}.retry_posting`, { name })
}

export function getReconciliation(period = ''): Promise<Reconciliation> {
  return frappeGet(`${BASE}.get_reconciliation`, { period })
}

export function listAccountingMappings(): Promise<AccountingMappingList> {
  return frappeGet(`${BASE}.list_accounting_mappings`)
}

export function saveAccountingMapping(payload: AccountingMapping): Promise<AccountingMapping> {
  return frappePost(`${BASE}.save_accounting_mapping`, { payload: JSON.stringify(payload) })
}

// ── Hạn mức và duyệt chi sửa chữa (G6-15) ───────────────────────────────────
export interface ApprovalLimit {
  name: string; role: string; unlimited: number; max_amount: number; legal_reference: string
  effective_from: string; effective_to: string | null
}
export interface RepairCostRequest {
  name: string; repair: string; asset: string; asset_name: string; amount: number; reason: string
  quotation: string | null; status: 'Chờ duyệt' | 'Đã duyệt' | 'Từ chối'; requested_by_name: string
  decided_by_name: string; decided_at: string | null; decision_note: string | null; creation: string
  can_decide: number; over_my_limit: number
}
export interface RepairCostStatus {
  enabled: number; cost: number; my_limit: number | null; approved_amount: number
  needs_approval: number; can_request: number; requests: RepairCostRequest[]
}

export function listApprovalLimits(): Promise<{ items: ApprovalLimit[]; roles: string[] }> {
  return frappeGet(`${BASE}.list_approval_limits`)
}
export function saveApprovalLimit(payload: Partial<ApprovalLimit>): Promise<{ name: string }> {
  return frappePost(`${BASE}.save_approval_limit`, { payload: JSON.stringify(payload) })
}
export function getRepairCostStatus(repair: string): Promise<RepairCostStatus> {
  return frappeGet(`${BASE}.get_repair_cost_status`, { repair })
}
export function listRepairCostRequests(status = '', page = 1, page_size = 20): Promise<{
  items: RepairCostRequest[]; pagination: import('@/types/common').PaginationMeta; enabled: number
}> {
  return frappeGet(`${BASE}.list_repair_cost_requests`, { status, page, page_size })
}
export function requestRepairCost(repair: string, amount: number, reason: string, quotation = ''): Promise<{ name: string }> {
  return frappePost(`${BASE}.request_repair_cost`, { repair, amount, reason, quotation })
}
export function decideRepairCost(name: string, approve: 0 | 1, note = ''): Promise<{ name: string; status: string }> {
  return frappePost(`${BASE}.decide_repair_cost`, { name, approve, note })
}
