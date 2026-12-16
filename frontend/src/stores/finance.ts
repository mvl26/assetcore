// Copyright (c) 2026, AssetCore Team
// Store — P1-E5 tài chính tài sản (docs/imm-00/06 §P1-E5). Mỗi khối state tách riêng để
// màn này lỗi không làm trắng màn khác; hành động ghi giữ `lastApiError` cho useNotify.

import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as api from '@/api/finance'
import { ApiError, toApiError } from '@/api/errors'
import type {
  AccountingMapping, AccountingPosting, AccountingStatus, AssetTco, CostEntry,
  PublicAssetDeclaration, Reconciliation, TcoReport, WearRateRule, WearRateRuleList,
  WearRateRulePayload,
} from '@/types/finance'

function msg(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

export const useFinanceStore = defineStore('finance', () => {
  const error = ref<string | null>(null)
  const lastApiError = ref<ApiError | null>(null)
  const saving = ref(false)

  // ── Chi phí vòng đời 1 thiết bị ────────────────────────────────────────────
  const tco = ref<AssetTco | null>(null)
  const entries = ref<CostEntry[]>([])
  const entriesTotal = ref(0)
  const tcoLoading = ref(false)
  const tcoError = ref<string | null>(null)

  async function fetchAssetCost(asset: string, opts: { includeCancelled?: boolean; page?: number } = {}): Promise<void> {
    tcoLoading.value = true; tcoError.value = null
    try {
      const page = opts.page ?? 1
      const [t, list] = await Promise.all([
        api.getAssetTco(asset),
        api.listCostEntries({ asset, include_cancelled: opts.includeCancelled ? 1 : 0 }, page, 20),
      ])
      tco.value = t
      entries.value = page > 1 ? [...entries.value, ...list.rows] : list.rows
      entriesTotal.value = list.pagination.total
    } catch (e: unknown) { tcoError.value = msg(e) } finally { tcoLoading.value = false }
  }

  // ── Báo cáo chi phí vòng đời (BC-09) ───────────────────────────────────────
  const report = ref<TcoReport | null>(null)
  const reportLoading = ref(false)

  async function fetchTcoReport(params: { group_by: string; from_date?: string; to_date?: string; department?: string }): Promise<void> {
    reportLoading.value = true; error.value = null
    try { report.value = await api.getTcoReport(params) }
    catch (e: unknown) { error.value = msg(e) }
    finally { reportLoading.value = false }
  }

  // ── Luật hao mòn ───────────────────────────────────────────────────────────
  const rules = ref<WearRateRule[]>([])
  const rulesMeta = ref<Omit<WearRateRuleList, 'rows'> | null>(null)
  const rulesLoading = ref(false)
  const rulesError = ref<string | null>(null)

  async function fetchRules(includeExpired = false): Promise<void> {
    rulesLoading.value = true; rulesError.value = null
    try {
      const { rows, ...meta } = await api.listWearRateRules(includeExpired)
      rules.value = rows
      rulesMeta.value = meta
    } catch (e: unknown) { rulesError.value = msg(e) } finally { rulesLoading.value = false }
  }

  // ── Kế toán ERPNext ────────────────────────────────────────────────────────
  const accStatus = ref<AccountingStatus | null>(null)
  const postings = ref<AccountingPosting[]>([])
  const postingsTotal = ref(0)
  const postingsLoading = ref(false)
  const postingsError = ref<string | null>(null)
  const mappings = ref<AccountingMapping[]>([])
  const reconciliation = ref<Reconciliation | null>(null)

  async function fetchAccountingStatus(): Promise<void> {
    try { accStatus.value = await api.getAccountingStatus() }
    catch (e: unknown) { accStatus.value = null; postingsError.value = msg(e) }
  }

  async function fetchPostings(filters: { status?: string; event_type?: string; period?: string } = {}, page = 1, pageSize = 20): Promise<void> {
    postingsLoading.value = true; postingsError.value = null
    try {
      const res = await api.listAccountingPostings(filters, page, pageSize)
      postings.value = res.rows
      postingsTotal.value = res.pagination.total
    } catch (e: unknown) { postingsError.value = msg(e) } finally { postingsLoading.value = false }
  }

  async function fetchMappings(): Promise<void> {
    try { mappings.value = (await api.listAccountingMappings()).rows }
    catch (e: unknown) { lastApiError.value = toApiError(e) }
  }

  async function fetchReconciliation(period = ''): Promise<boolean> {
    lastApiError.value = null
    try { reconciliation.value = await api.getReconciliation(period); return true }
    catch (e: unknown) { reconciliation.value = null; lastApiError.value = toApiError(e); return false }
  }

  // ── Kê khai tài sản công ──────────────────────────────────────────────────
  const declaration = ref<PublicAssetDeclaration | null>(null)
  const declarationLoading = ref(false)

  async function fetchDeclaration(params: Parameters<typeof api.getPublicAssetDeclaration>[0] = {}): Promise<void> {
    declarationLoading.value = true; error.value = null
    try { declaration.value = await api.getPublicAssetDeclaration(params) }
    catch (e: unknown) { error.value = msg(e) }
    finally { declarationLoading.value = false }
  }

  // ── Hành động ghi: lỗi → lastApiError, trả null ───────────────────────────
  async function _act<T>(fn: () => Promise<T>): Promise<T | null> {
    saving.value = true; lastApiError.value = null
    try { return await fn() }
    catch (e: unknown) { lastApiError.value = toApiError(e); return null }
    finally { saving.value = false }
  }

  const createManualCost = (p: Parameters<typeof api.createManualCostEntry>[0]) => _act(() => api.createManualCostEntry(p))
  const saveRule = (p: WearRateRulePayload) => _act(() => api.saveWearRateRule(p))
  const changeWearRule = (asset: string, rule: string, reason: string) => _act(() => api.changeAssetWearRule(asset, rule, reason))
  const retry = (name: string) => _act(() => api.retryPosting(name))
  const saveMapping = (m: AccountingMapping) => _act(() => api.saveAccountingMapping(m))

  return {
    error, lastApiError, saving,
    tco, entries, entriesTotal, tcoLoading, tcoError, fetchAssetCost,
    report, reportLoading, fetchTcoReport,
    rules, rulesMeta, rulesLoading, rulesError, fetchRules,
    accStatus, postings, postingsTotal, postingsLoading, postingsError, mappings, reconciliation,
    fetchAccountingStatus, fetchPostings, fetchMappings, fetchReconciliation,
    declaration, declarationLoading, fetchDeclaration,
    createManualCost, saveRule, changeWearRule, retry, saveMapping,
  }
})
