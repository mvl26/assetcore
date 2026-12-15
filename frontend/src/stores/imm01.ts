// Copyright (c) 2026, AssetCore Team
// Pinia store — IMM-01 Đánh giá nhu cầu & dự toán

import { defineStore } from 'pinia'
import { ref } from 'vue'
import {
  listNeedsRequests, getNeedsRequest, createNeedsRequest, updateNeedsRequest,
  scoreNeedsRequest, submitBudgetEstimate, transitionWorkflow,
  approveNeedsRequest, rejectNeedsRequest,
  listProcurementPlans, getDashboardKpis,
  listEquipmentTypes, saveEquipmentType, listNorms, getNorm, createNorm, updateNorm,
  transitionNorm, evaluateNeedsRequest, getNormStatusReport,
  type NormEvaluateParams,
} from '@/api/imm01'
import type {
  NeedsRequestDoc, NeedsRequestListItem, NeedsRequestFilters,
  ProcurementPlanListItem, DashboardKpis,
  NeedsPriorityScoringRow, BudgetEstimateLineRow, FundingSource,
  EquipmentType, EquipmentNormDoc, EquipmentNormListItem, EquipmentNormPayload,
  NormEvaluation, NormState, NormStatusReport,
} from '@/types/imm01'
import { ApiError, toApiError } from '@/api/errors'

export const useImm01Store = defineStore('imm01', () => {
  // ─── Needs Request state ────────────────────────────────────────────────────
  const needsRequests = ref<NeedsRequestListItem[]>([])
  const total = ref(0)
  const page = ref(1)
  const pageSize = ref(20)
  const filters = ref<NeedsRequestFilters>({})
  const loading = ref(false)
  const error = ref<string | null>(null)

  const currentDoc = ref<NeedsRequestDoc | null>(null)

  // Procurement Plan
  const plans = ref<ProcurementPlanListItem[]>([])
  // KPIs
  const kpis = ref<DashboardKpis | null>(null)

  function clearError() { error.value = null }

  function _setError(e: unknown) {
    error.value = e instanceof ApiError ? e.message : (e instanceof Error ? e.message : String(e))
  }

  async function fetchNeedsRequests(f: NeedsRequestFilters = {}, p = 1, ps = 20) {
    loading.value = true; error.value = null
    try {
      const res = await listNeedsRequests(f, p, ps)
      needsRequests.value = res.items
      total.value = res.total
      page.value = res.page
      pageSize.value = res.page_size
      filters.value = f
    } catch (e) {
      _setError(e)
    } finally {
      loading.value = false
    }
  }

  async function fetchOne(name: string) {
    loading.value = true; error.value = null
    try {
      currentDoc.value = await getNeedsRequest(name)
    } catch (e) {
      _setError(e); throw e
    } finally {
      loading.value = false
    }
  }

  async function create(payload: Partial<NeedsRequestDoc>) {
    loading.value = true; error.value = null
    try {
      const res = await createNeedsRequest(payload)
      return res
    } catch (e) {
      _setError(e); throw e
    } finally {
      loading.value = false
    }
  }

  async function update(name: string, payload: Partial<NeedsRequestDoc>) {
    return updateNeedsRequest(name, payload)
  }

  async function score(name: string, rows: NeedsPriorityScoringRow[]) {
    return scoreNeedsRequest(name, rows)
  }

  async function submitBudget(
    name: string, lines: BudgetEstimateLineRow[],
    funding_source?: FundingSource, evidence?: string,
  ) {
    return submitBudgetEstimate(name, lines, funding_source, evidence)
  }

  async function transition(name: string, action: string) {
    return transitionWorkflow(name, action)
  }

  async function approve(name: string, board_approver: string, remarks = '') {
    return approveNeedsRequest(name, board_approver, remarks)
  }

  async function reject(name: string, rejection_reason: string) {
    return rejectNeedsRequest(name, rejection_reason)
  }

  async function fetchPlans(filters: Record<string, unknown> = {}, p = 1, ps = 50) {
    try {
      const res = await listProcurementPlans(filters, p, ps)
      plans.value = res.items
    } catch (e) { _setError(e) }
  }

  async function fetchKpis() {
    try {
      kpis.value = await getDashboardKpis()
    } catch (e) { _setError(e) }
  }

  // ─── P1-E5 — Tiêu chuẩn định mức ────────────────────────────────────────────
  const equipmentTypes = ref<EquipmentType[]>([])
  const equipmentTypeTotal = ref(0)
  const modelLinkAvailable = ref(true)
  const norms = ref<EquipmentNormListItem[]>([])
  const normTotal = ref(0)
  const currentNorm = ref<EquipmentNormDoc | null>(null)
  const normLoading = ref(false)
  const normError = ref<string | null>(null)
  const lastApiError = ref<ApiError | null>(null)

  function _captureError(e: unknown): void {
    const err = toApiError(e)
    lastApiError.value = err
    normError.value = err.message
  }

  async function _guard<T>(fn: () => Promise<T>, track = true): Promise<T | null> {
    if (track) { normLoading.value = true; normError.value = null }
    lastApiError.value = null
    try {
      return await fn()
    } catch (e: unknown) {
      _captureError(e)
      return null
    } finally {
      if (track) normLoading.value = false
    }
  }

  async function fetchEquipmentTypes(q = '', isActive: '' | '0' | '1' = '', p = 1, ps = 20) {
    const res = await _guard(() => listEquipmentTypes({ q, is_active: isActive, page: p, page_size: ps }))
    if (res) {
      equipmentTypes.value = res.items
      equipmentTypeTotal.value = res.pagination.total
      modelLinkAvailable.value = res.model_link_available
    }
    return res
  }

  async function saveType(payload: Partial<EquipmentType>) {
    const res = await _guard(() => saveEquipmentType(payload), false)
    if (res) typeOptions.value = []
    return res
  }

  /** Chủng loại đang dùng cho ô chọn (≤ 100, nạp 1 lần — không làm trắng trang nếu lỗi). */
  const typeOptions = ref<EquipmentType[]>([])
  async function ensureTypeOptions(): Promise<EquipmentType[]> {
    if (typeOptions.value.length) return typeOptions.value
    try {
      const res = await listEquipmentTypes({ is_active: '1', page: 1, page_size: 100 })
      typeOptions.value = res.items
    } catch (e: unknown) {
      _captureError(e)
    }
    return typeOptions.value
  }
  function typeName(code?: string | null): string {
    if (!code) return '—'
    return typeOptions.value.find(t => t.name === code)?.type_name || code
  }

  async function fetchNorms(status: NormState | '' = '', validOn = '', p = 1, ps = 20) {
    const res = await _guard(() => listNorms({ status, valid_on: validOn, page: p, page_size: ps }))
    if (res) { norms.value = res.items; normTotal.value = res.pagination.total }
    return res
  }

  async function fetchNorm(name: string) {
    const res = await _guard(() => getNorm(name))
    if (res) currentNorm.value = res
    return res
  }

  async function saveNorm(name: string | null, payload: EquipmentNormPayload) {
    const res = await _guard(() => (name ? updateNorm(name, payload) : createNorm(payload)), false)
    if (res) currentNorm.value = res
    return res
  }

  function applyNormAction(name: string, action: string) {
    return _guard(() => transitionNorm(name, action), false)
  }

  function evaluateNorm(params: NormEvaluateParams): Promise<NormEvaluation | null> {
    return _guard(() => evaluateNeedsRequest(params), false)
  }

  function fetchNormStatusReport(params: { equipment_type?: string; department?: string; on_date?: string } = {}):
      Promise<NormStatusReport | null> {
    return _guard(() => getNormStatusReport(params))
  }

  return {
    // state
    needsRequests, total, page, pageSize, filters, loading, error,
    currentDoc, plans, kpis,
    // actions
    clearError, fetchNeedsRequests, fetchOne, create, update,
    score, submitBudget, transition, approve, reject,
    fetchPlans, fetchKpis,
    // P1-E5 định mức
    equipmentTypes, equipmentTypeTotal, modelLinkAvailable, norms, normTotal, currentNorm,
    normLoading, normError, lastApiError, _captureError,
    typeOptions, ensureTypeOptions, typeName,
    fetchEquipmentTypes, saveType, fetchNorms, fetchNorm, saveNorm, applyNormAction,
    evaluateNorm, fetchNormStatusReport,
  }
})
