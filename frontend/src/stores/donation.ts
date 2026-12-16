// Copyright (c) 2026, AssetCore Team
// Pinia store — IMM-04 §P1-E7 Tiếp nhận thiết bị tài trợ (docs/imm-04/06 §P1-E7).
// Cặp với `api/donation.ts` (mirror `assetcore.api.donation`). Lỗi ghi giữ `ApiError`
// ở `lastApiError` để view gọi `notify.fromError` (không toast trong store).

import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as api from '@/api/donation'
import { ApiError, toApiError } from '@/api/errors'
import type {
  DonationAnnualReport, DonationAnswer, DonationListFilters, DonationListItem, DonationOfferDoc,
  DonationPrint, DonationPrintTemplate, DonationRulesPreview,
} from '@/types/donation'

export const useDonationStore = defineStore('donation', () => {
  const items = ref<DonationListItem[]>([])
  const total = ref(0)
  const current = ref<DonationOfferDoc | null>(null)
  const loading = ref(false)
  const saving = ref(false)
  const error = ref<string | null>(null)
  const lastApiError = ref<ApiError | null>(null)
  const annualReport = ref<DonationAnnualReport | null>(null)

  function _setError(e: unknown): void {
    error.value = e instanceof Error ? e.message : String(e)
  }

  async function fetchList(filters: DonationListFilters = {}, page = 1, page_size = 20): Promise<void> {
    loading.value = true
    error.value = null
    try {
      const res = await api.listDonationOffers(filters, page, page_size)
      items.value = res.items
      total.value = res.pagination.total
    } catch (e: unknown) {
      _setError(e)
    } finally {
      loading.value = false
    }
  }

  /** Nạp chi tiết — lỗi giữ ApiError (view phân loại 403/404 qua useDetailAccess). */
  async function fetchOne(name: string): Promise<DonationOfferDoc | null> {
    loading.value = true
    error.value = null
    lastApiError.value = null
    try {
      current.value = await api.getDonationOffer(name)
      return current.value
    } catch (e: unknown) {
      lastApiError.value = toApiError(e)
      _setError(e)
      return null
    } finally {
      loading.value = false
    }
  }

  /** Bọc hành động ghi: lỗi → lastApiError, trả null; thành công → cập nhật `current`. */
  async function _act(fn: () => Promise<DonationOfferDoc>): Promise<DonationOfferDoc | null> {
    saving.value = true
    lastApiError.value = null
    try {
      const doc = await fn()
      current.value = doc
      return doc
    } catch (e: unknown) {
      lastApiError.value = toApiError(e)
      return null
    } finally {
      saving.value = false
    }
  }

  function create(payload: Record<string, unknown>, fromNeedsRequest = '') {
    return _act(() => api.createDonationOffer(payload, fromNeedsRequest))
  }

  function update(name: string, payload: Record<string, unknown>) {
    return _act(() => api.updateDonationOffer(name, payload))
  }

  function transition(name: string, action: string, values: Record<string, unknown> = {}) {
    return _act(() => api.transitionDonationOffer(name, action, values))
  }

  function cancel(name: string, reason: string) {
    return _act(() => api.cancelDonationOffer(name, reason))
  }

  /**
   * Chấm tiêu chí — BE trả điểm + danh sách câu mới; nạp lại chi tiết để
   * `allowed_actions[].blocked_reason` / `failed_criteria` đồng bộ với điểm mới.
   */
  async function answer(name: string, answers: DonationAnswer[]): Promise<DonationOfferDoc | null> {
    saving.value = true
    lastApiError.value = null
    try {
      await api.answerDonationCriteria(name, answers)
      current.value = await api.getDonationOffer(name)
      return current.value
    } catch (e: unknown) {
      lastApiError.value = toApiError(e)
      return null
    } finally {
      saving.value = false
    }
  }

  async function print(name: string, template: DonationPrintTemplate): Promise<DonationPrint | null> {
    lastApiError.value = null
    try {
      return await api.getDonationPrint(name, template)
    } catch (e: unknown) {
      lastApiError.value = toApiError(e)
      return null
    }
  }

  /** Xem trước quy tắc (không ghi) — lỗi trả null, KHÔNG đè `lastApiError` của hành động. */
  async function preview(args: { name?: string; payload?: Record<string, unknown> }): Promise<DonationRulesPreview | null> {
    try {
      return await api.previewDonationRules(args)
    } catch {
      return null
    }
  }

  /** Báo cáo tài trợ theo năm — lỗi giữ ApiError ở `lastApiError`, trả null. */
  async function fetchAnnualReport(year: number): Promise<DonationAnnualReport | null> {
    lastApiError.value = null
    try {
      annualReport.value = await api.getAnnualDonationReport(year)
      return annualReport.value
    } catch (e: unknown) {
      annualReport.value = null
      lastApiError.value = toApiError(e)
      return null
    }
  }

  return {
    items, total, current, loading, saving, error, lastApiError, annualReport,
    fetchList, fetchOne, create, update, transition, cancel, answer, print, preview,
    fetchAnnualReport,
  }
})
