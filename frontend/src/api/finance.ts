// Copyright (c) 2026, AssetCore Team
// API — P1-E5 tài chính tài sản (mirror BE `assetcore/api/finance.py`, docs/imm-00/05 §P1-E5).

import { frappeGet, frappePost } from './helpers'
import type {
  AccountingMapping, AccountingMappingList, AccountingPosting, AccountingPostingList,
  AccountingStatus, AssetTco, CostEntryList, CostSourceDoctype, PublicAssetDeclaration,
  Reconciliation, SourceCosts, TcoReport, WearRateRule, WearRateRuleList, WearRateRulePayload,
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

export function changeAssetWearRule(asset: string, wear_rate_rule: string, reason: string):
  Promise<{ asset: string; wear_rate_rule: string; regenerated_periods: number; kept_executed: number }> {
  return frappePost(`${BASE}.change_asset_wear_rule`, { asset, wear_rate_rule, reason })
}

// ─── Kê khai tài sản công (F-12) ─────────────────────────────────────────────

export function getPublicAssetDeclaration(params: {
  year?: number; department?: string; asset_category?: string; funding_source?: string; asset_origin?: string
} = {}): Promise<PublicAssetDeclaration> {
  return frappeGet(`${BASE}.get_public_asset_declaration`, params)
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
