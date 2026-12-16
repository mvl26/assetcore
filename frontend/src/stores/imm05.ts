// Copyright (c) 2026, AssetCore Team
// Pinia store: IMM-05 Document Repository state management

import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import {
  listDocuments,
  getAssetDocuments,
  getDashboardStats,
  approveDocument as apiApprove,
  rejectDocument as apiReject,
  createDocumentRequest as apiCreateRequest,
  getDocumentRequests,
  getExpiringDocuments,
  getDocument as apiGetDocument,
  updateDocument as apiUpdateDocument,
  createDocument as apiCreateDocument,
  getDocumentHistory as apiGetDocumentHistory,
} from '@/api/imm05'
import { ApiError, toApiError } from '@/api/errors'
import type {
  AssetDocumentItem,
  AssetDossierDocItem,
  AssetDocumentDetail,
  DocumentFilters,
  Pagination,
  DashboardStats,
  DocumentRequest,
} from '@/api/imm05'

export const useImm05Store = defineStore('imm05', () => {

  // ─── State ──────────────────────────────────────────────────────────────────

  const documents = ref<AssetDocumentItem[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  // Notification framework (Sprint 2026-05-29 vòng 5): giữ ApiError đã hydrate
  // (message_code/severity/title/action_hint) để view gọi notify.fromError().
  const lastApiError = ref<ApiError | null>(null)

  const pagination = ref<Pagination>({
    page: 1,
    page_size: 20,
    total: 0,
    total_pages: 0,
  })
  const currentFilters = ref<DocumentFilters>({})

  // Asset detail view — hồ sơ pháp lý theo thiết bị (CR-75)
  const assetDocuments = ref<Record<string, AssetDossierDocItem[]>>({})
  const assetCompletenessPct = ref(0)
  const assetDocumentStatus = ref('')
  const missingRequired = ref<string[]>([])
  /**
   * Khoá máy-đọc `is_compliant` (0|1) — `null` = CHƯA BIẾT (chưa tải xong hoặc BE
   * chưa deploy CR-75). Consumer phải phân biệt `null` với `0`: "chưa biết" KHÔNG
   * được vẽ thành "không tuân thủ" (nháy đỏ giả).
   */
  const assetIsCompliant = ref<number | null>(null)
  /** Loại bắt buộc CÓ bản Active nhưng ĐÃ QUÁ HẠN — cần GIA HẠN (≠ bổ sung mới). */
  const assetExpiredRequired = ref<string[]>([])
  /** Còn hiệu lực nhưng hết hạn ≤ 30 ngày — cảnh báo, KHÔNG chặn. */
  const assetExpiringRequired = ref<string[]>([])
  /** Mẫu số / tử số mức đầy đủ; `null` = BE chưa cấp (không bịa 0). */
  const assetRequiredTotal = ref<number | null>(null)
  const assetRequiredSatisfied = ref<number | null>(null)
  /** Số tài liệu bị ẩn khỏi `documents` do phân quyền (BR-05-20). */
  const assetHiddenCount = ref(0)

  // Dashboard
  const dashboardStats = ref<DashboardStats | null>(null)
  const dashboardLoading = ref(false)

  // Document requests
  const documentRequests = ref<DocumentRequest[]>([])

  // Expiring docs
  const expiringDocs = ref<AssetDocumentItem[]>([])


  // ─── Getters ────────────────────────────────────────────────────────────────

  const totalDocuments = computed(() => pagination.value.total)

  const pendingReviewDocs = computed(() =>
    documents.value.filter(d => d.workflow_state === 'Pending Review')
  )

  const expiredDocs = computed(() =>
    documents.value.filter(d => d.workflow_state === 'Expired')
  )

  const kpis = computed(() => dashboardStats.value?.kpis ?? null)

  const openRequests = computed(() =>
    documentRequests.value.filter(r => r.status === 'Open' || r.status === 'Overdue')
  )

  // ─── Actions ────────────────────────────────────────────────────────────────

  /** Ghi nhận lỗi: vừa set string (legacy banner) vừa giữ ApiError (notify). */
  function _captureError(e: unknown): void {
    const err = toApiError(e)
    lastApiError.value = err
    error.value = err.message
  }

  async function fetchDocuments(filters: DocumentFilters = {}, page = 1) {
    loading.value = true
    error.value = null
    currentFilters.value = filters
    try {
      const res = await listDocuments(filters, page, pagination.value.page_size)
      if (res?.items) {
        documents.value = res.items
        if (res.pagination) pagination.value = res.pagination
      }
    } catch (e: unknown) {
      _captureError(e)
    } finally {
      loading.value = false
    }
  }

  async function fetchAssetDocuments(asset: string) {
    loading.value = true
    error.value = null
    try {
      const res = await getAssetDocuments(asset)
      if (res) {
        // Gán VÔ ĐIỀU KIỆN: payload thiếu `documents` mà giữ lại danh sách của
        // thiết bị xem trước đó = hiển thị hồ sơ (và tệp) của SAI thiết bị.
        assetDocuments.value = res.documents ?? {}
        if (res.completeness_pct != null) assetCompletenessPct.value = res.completeness_pct
        if (res.document_status) assetDocumentStatus.value = res.document_status
        if (res.missing_required) missingRequired.value = res.missing_required
        // Khoá CR-75: gán VÔ ĐIỀU KIỆN (kể cả khi vắng) để không giữ giá trị của
        // thiết bị vừa xem trước đó — dữ liệu cũ của asset khác là nói dối.
        assetIsCompliant.value =
          typeof res.is_compliant === 'number' ? res.is_compliant : null
        assetExpiredRequired.value = res.expired_required ?? []
        assetExpiringRequired.value = res.expiring_required ?? []
        assetRequiredTotal.value =
          typeof res.required_total === 'number' ? res.required_total : null
        assetRequiredSatisfied.value =
          typeof res.required_satisfied === 'number' ? res.required_satisfied : null
        assetHiddenCount.value = res.hidden_count ?? 0
      }
    } catch (e: unknown) {
      _captureError(e)
    } finally {
      loading.value = false
    }
  }

  async function fetchDashboardStats() {
    dashboardLoading.value = true
    error.value = null
    try {
      dashboardStats.value = await getDashboardStats()
    } catch (e: unknown) {
      _captureError(e)
    } finally {
      dashboardLoading.value = false
    }
  }

  async function approveDocument(name: string): Promise<boolean> {
    try {
      await apiApprove(name)
      const doc = documents.value.find(d => d.name === name)
      if (doc) doc.workflow_state = 'Active'
      return true
    } catch (e: unknown) {
      _captureError(e)
      return false
    }
  }

  async function rejectDocument(name: string, reason: string): Promise<boolean> {
    try {
      await apiReject(name, reason)
      const doc = documents.value.find(d => d.name === name)
      if (doc) doc.workflow_state = 'Rejected'
      return true
    } catch (e: unknown) {
      _captureError(e)
      return false
    }
  }

  async function createRequest(payload: Parameters<typeof apiCreateRequest>[0]): Promise<string | null> {
    try {
      const res = await apiCreateRequest(payload)
      return res?.name || null
    } catch (e: unknown) {
      _captureError(e)
      return null
    }
  }

  async function fetchDocumentRequests(assetRef = '', status = '') {
    try {
      const res = await getDocumentRequests(assetRef, status)
      if (res?.items) documentRequests.value = res.items
    } catch (e: unknown) {
      _captureError(e)
    }
  }

  async function fetchExpiringDocuments(days = 30) {
    try {
      const res = await getExpiringDocuments(days)
      if (res?.items) expiringDocs.value = res.items
    } catch (e: unknown) {
      _captureError(e)
    }
  }

  // Single document detail
  const currentDocument = ref<AssetDocumentDetail | null>(null)

  async function fetchDocument(name: string): Promise<void> {
    loading.value = true
    error.value = null
    try {
      const res = await apiGetDocument(name)
      if (res) currentDocument.value = res
    } catch (e: unknown) {
      _captureError(e)
    } finally {
      loading.value = false
    }
  }

  async function updateDocument(name: string, data: Partial<AssetDocumentDetail>) {
    loading.value = true
    error.value = null
    try {
      const res = await apiUpdateDocument(name, data)
      if (currentDocument.value?.name === name) {
        currentDocument.value = { ...currentDocument.value, ...data }
      }
      return { success: true, data: res }
    } catch (e: unknown) {
      _captureError(e)
      return null
    } finally {
      loading.value = false
    }
  }

  async function createDocument(data: Partial<AssetDocumentDetail>) {
    loading.value = true
    error.value = null
    try {
      return await apiCreateDocument(data)
    } catch (e: unknown) {
      _captureError(e)
      return null
    } finally {
      loading.value = false
    }
  }

  function changePage(page: number) {
    fetchDocuments(currentFilters.value, page)
  }

  function clearError() {
    error.value = null
    lastApiError.value = null
  }

  function fetchDocumentHistory(name: string) {
    return apiGetDocumentHistory(name)
      .then(res => res)
      .catch(() => null)
  }

  return {
    // state
    documents, loading, error, lastApiError, pagination, currentFilters,
    assetDocuments, assetCompletenessPct, assetDocumentStatus, missingRequired,
    assetIsCompliant, assetExpiredRequired, assetExpiringRequired,
    assetRequiredTotal, assetRequiredSatisfied, assetHiddenCount,
    dashboardStats, dashboardLoading, documentRequests, expiringDocs,
    currentDocument,
    // getters
    totalDocuments, pendingReviewDocs, expiredDocs, kpis, openRequests,
    // actions
    fetchDocuments, fetchAssetDocuments, fetchDashboardStats,
    approveDocument, rejectDocument, createRequest,
    fetchDocumentRequests, fetchExpiringDocuments,
    fetchDocument, updateDocument, createDocument,
    fetchDocumentHistory,
    changePage, clearError,
  }
})

// ─── P1-E3 — Kiểm kê thiết bị, hồ sơ tài sản bị mất, BC-15 (docs/imm-05/06 §P1-E3) ─────
// Store riêng (cùng file theo quy ước stores IMM-coded) — tách khỏi state Kho hồ sơ.
// Mọi hành động ghi: lỗi → `lastApiError` (view gọi notify.fromError), trả null.

import * as stkApi from '@/api/imm05'
import type {
  StocktakeListItem, StocktakeListFilters, StocktakeDoc, StocktakePayload, StocktakeLine,
  StocktakeLineFilters, ScanResult, SurplusPayload, StocktakeMinutes, LocationRateTrendRow,
  LossCaseListItem, LossCaseDoc, PublicAssetReport, PublicAssetReportFilters, PublicDisclosureReport,
} from '@/types/imm05'

export const useStocktakeStore = defineStore('imm05-stocktake', () => {
  // Danh sách phiên (S-01) + xu hướng tỷ lệ định vị (S-13)
  const items = ref<StocktakeListItem[]>([])
  const total = ref(0)
  const trend = ref<LocationRateTrendRow[]>([])
  // Chi tiết phiên (S-02) + dòng (S-05)
  const current = ref<StocktakeDoc | null>(null)
  const lines = ref<StocktakeLine[]>([])
  const linesTotal = ref(0)
  const linesLoading = ref(false)
  const linesError = ref<string | null>(null)
  // Hồ sơ mất (L-01, L-02)
  const lossItems = ref<LossCaseListItem[]>([])
  const lossTotal = ref(0)
  const currentLoss = ref<LossCaseDoc | null>(null)
  // BC-15 (R-01)
  const report = ref<PublicAssetReport | null>(null)
  // P1 #17 — công khai tài sản công (R-04)
  const disclosure = ref<PublicDisclosureReport | null>(null)

  const loading = ref(false)
  const saving = ref(false)
  const error = ref<string | null>(null)
  const lastApiError = ref<ApiError | null>(null)

  function _capture(e: unknown): void {
    const err = toApiError(e)
    lastApiError.value = err
    error.value = err.message
  }

  async function _act<T>(fn: () => Promise<T>): Promise<T | null> {
    saving.value = true
    lastApiError.value = null
    try {
      return await fn()
    } catch (e: unknown) {
      lastApiError.value = toApiError(e)
      return null
    } finally {
      saving.value = false
    }
  }

  // ── Phiên ──
  async function fetchList(filters: StocktakeListFilters = {}, page = 1, pageSize = 20): Promise<void> {
    loading.value = true
    error.value = null
    try {
      const res = await stkApi.listStocktakes(filters, page, pageSize)
      items.value = res.items
      total.value = res.pagination?.total ?? res.items.length
    } catch (e: unknown) { _capture(e) } finally { loading.value = false }
  }

  /** S-13 — phụ: lỗi không làm hỏng danh sách (fail-safe, chỉ rỗng). */
  async function fetchTrend(): Promise<void> {
    try { trend.value = (await stkApi.getLocationRateTrend()).items ?? [] } catch { trend.value = [] }
  }

  async function fetchOne(name: string): Promise<StocktakeDoc | null> {
    loading.value = true
    error.value = null
    lastApiError.value = null
    try {
      current.value = await stkApi.getStocktake(name)
      return current.value
    } catch (e: unknown) {
      _capture(e)
      return null
    } finally { loading.value = false }
  }

  /** Làm mới chi tiết KHÔNG bật cờ loading (tránh nháy khung xương khi auto-refresh). */
  async function refreshOne(name: string): Promise<void> {
    try { current.value = await stkApi.getStocktake(name) } catch { /* giữ bản cũ */ }
  }

  async function fetchLines(stocktake: string, filters: StocktakeLineFilters = {}, page = 1,
                            pageSize = 50): Promise<void> {
    linesLoading.value = true
    linesError.value = null
    try {
      const res = await stkApi.listStocktakeLines(stocktake, filters, page, pageSize)
      lines.value = res.items
      linesTotal.value = res.pagination?.total ?? res.items.length
    } catch (e: unknown) {
      linesError.value = toApiError(e).message
    } finally { linesLoading.value = false }
  }

  function create(payload: StocktakePayload) { return _act(() => stkApi.createStocktake(payload)) }
  function update(name: string, payload: StocktakePayload) { return _act(() => stkApi.updateStocktake(name, payload)) }
  function transition(name: string, action: string) { return _act(() => stkApi.transitionStocktake(name, action)) }
  function scan(stocktake: string, args: Parameters<typeof stkApi.scanStocktakeAsset>[1]): Promise<ScanResult | null> {
    return _act(() => stkApi.scanStocktakeAsset(stocktake, args))
  }
  function recordSurplus(stocktake: string, payload: SurplusPayload) {
    return _act(() => stkApi.recordStocktakeSurplus(stocktake, payload))
  }
  function markMissing(stocktake: string) { return _act(() => stkApi.markUncheckedMissing(stocktake)) }
  function resolveLine(line: string, resolution: string, note = '', payload: Record<string, unknown> = {}) {
    return _act(() => stkApi.resolveStocktakeLine(line, resolution, note, payload))
  }
  function approveAdjustment(line: string) { return _act(() => stkApi.approveLineAdjustment(line)) }
  function fetchMinutes(stocktake: string, department = ''): Promise<StocktakeMinutes | null> {
    return _act(() => stkApi.getStocktakeMinutes(stocktake, department))
  }
  function exportDiscrepancies(stocktake: string) { return _act(() => stkApi.exportStocktakeDiscrepancies(stocktake)) }

  // ── Hồ sơ mất ──
  async function fetchLossList(filters: Record<string, unknown> = {}, page = 1, pageSize = 20): Promise<void> {
    loading.value = true
    error.value = null
    try {
      const res = await stkApi.listLossCases(filters, page, pageSize)
      lossItems.value = res.items
      lossTotal.value = res.pagination?.total ?? res.items.length
    } catch (e: unknown) { _capture(e) } finally { loading.value = false }
  }

  async function fetchLoss(name: string): Promise<LossCaseDoc | null> {
    loading.value = true
    error.value = null
    lastApiError.value = null
    try {
      currentLoss.value = await stkApi.getLossCase(name)
      return currentLoss.value
    } catch (e: unknown) {
      _capture(e)
      return null
    } finally { loading.value = false }
  }

  async function updateLoss(name: string, payload: Record<string, unknown>) {
    const res = await _act(() => stkApi.updateLossCase(name, payload))
    if (res) currentLoss.value = await stkApi.getLossCase(name).catch(() => currentLoss.value)
    return res
  }

  async function transitionLoss(name: string, action: string) {
    const res = await _act(() => stkApi.transitionLossCase(name, action))
    if (res) currentLoss.value = await stkApi.getLossCase(name).catch(() => currentLoss.value)
    return res
  }

  // ── BC-15 ──
  async function fetchReport(f: PublicAssetReportFilters): Promise<PublicAssetReport | null> {
    loading.value = true
    error.value = null
    lastApiError.value = null
    try {
      report.value = await stkApi.getPublicAssetReport(f)
      return report.value
    } catch (e: unknown) {
      report.value = null
      _capture(e)
      return null
    } finally { loading.value = false }
  }

  function exportReport(f: PublicAssetReportFilters) { return _act(() => stkApi.exportPublicAssetReport(f)) }

  // ── Công khai tài sản công (P1 #17) ──
  async function fetchDisclosure(from: string, to: string): Promise<PublicDisclosureReport | null> {
    loading.value = true
    error.value = null
    lastApiError.value = null
    try {
      disclosure.value = await stkApi.getPublicDisclosureReport(from, to)
      return disclosure.value
    } catch (e: unknown) {
      disclosure.value = null
      _capture(e)
      return null
    } finally { loading.value = false }
  }

  function exportDisclosure(from: string, to: string) {
    return _act(() => stkApi.exportPublicDisclosureReport(from, to))
  }

  return {
    items, total, trend, current, lines, linesTotal, linesLoading, linesError, lossItems, lossTotal,
    currentLoss, report, disclosure, loading, saving, error, lastApiError,
    fetchList, fetchTrend, fetchOne, refreshOne, fetchLines, create, update, transition, scan,
    recordSurplus, markMissing, resolveLine, approveAdjustment, fetchMinutes, exportDiscrepancies,
    fetchLossList, fetchLoss, updateLoss, transitionLoss, fetchReport, exportReport,
    fetchDisclosure, exportDisclosure,
  }
})
